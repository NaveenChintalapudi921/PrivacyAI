import logging
import uuid
from datetime import timedelta
from threading import RLock

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import close_old_connections, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.enterprise.models import Organization, OrganizationMembership
from apps.enterprise.services import append_audit_for_user

from .agents import (
    AccessControlAgent, DetectionAgent, GatewayBlocked, PolicyIntelligenceAgent,
    ProtectionAgent, RiskIntelligenceAgent, VerificationAgent, digest,
)
from .models import AgentApproval, AgentExecution, AgentMessage, AgentPolicy, RegisteredAgent
from .providers import ProviderFailure, forward_local


logger = logging.getLogger(__name__)
gateway_lock = RLock()
TERMINAL = {'COMPLETED', 'BLOCKED', 'FAILED', 'CANCELLED'}
REVIEW_ROLES = {'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER'}
TRANSITIONS = {
    'PENDING': {'AUTHENTICATING'},
    'AUTHENTICATING': {'ANALYZING'},
    'ANALYZING': {'ANALYZING', 'POLICY_CHECKING'},
    'POLICY_CHECKING': {'PROTECTING'},
    'PROTECTING': {'VERIFYING'},
    'VERIFYING': {'WAITING_FOR_APPROVAL', 'FORWARDING', 'COMPLETED'},
    'FORWARDING': {'COMPLETED'},
}
SERVICE_TASKS = {
    'access_control': ('AUTHENTICATE_AUTHORIZE', 'AUTHENTICATING'),
    'detection': ('DETECT_CLASSIFY_RISK', 'ANALYZING'),
    'risk': ('ASSESS_RISK', 'ANALYZING'),
    'policy': ('EVALUATE_POLICY', 'POLICY_CHECKING'),
    'protection': ('PROTECT', 'PROTECTING'),
    'verification': ('VERIFY_OUTBOUND', 'VERIFYING'),
    'gateway': ('FORWARD', 'FORWARDING'),
    'audit': ('FINALIZE', 'COMPLETED'),
}


class GatewayError(APIException):
    status_code = 403
    default_code = 'gateway_denied'

    def __init__(self, code, http_status=403):
        self.status_code = http_status
        super().__init__({'error_code': code})


def audit(execution, event, result):
    append_audit_for_user(
        execution.requested_by, execution.organization,
        event, f'agent-execution:{execution.id}', result,
    )


class AuditIntelligenceAgent:
    service_id = 'audit'

    def record_message(self, execution, service, state):
        task, expected_state = SERVICE_TASKS[service]
        if expected_state != state:
            raise GatewayBlocked('AGENT_MESSAGE_INVALID')
        # Service identity, references and task are constructed only here, never from document/LLM input.
        message = AgentMessage(
            execution=execution, sequence=execution.step_count,
            sender_agent_id='orchestrator', receiver_agent_id=service,
            task_type=task, input_reference=f'document:{execution.document_id}',
            output_reference=f'execution:{execution.id}',
            status=state, evidence_references=[f'document:{execution.document_id}'],
        )
        message.full_clean()
        message.save()
        audit(execution, f'AGENT_{task}', state)


def authenticate_agent(agent, user, secret, *, shared_default=False):
    eligible_member = shared_default and agent.default_code and user.is_active and OrganizationMembership.objects.filter(
        organization_id=agent.organization_id, user=user, is_active=True,
        role__in={'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'STANDARD_USER', 'SECURITY_ANALYST'},
    ).exists()
    if (
        (shared_default and not eligible_member)
        or (not shared_default and agent.owner_id != user.id)
        or agent.status != 'ACTIVE'
        or not isinstance(secret, str) or not 20 <= len(secret) <= 256
        or not check_password(secret, agent.credential_hash)
    ):
        raise GatewayError('AGENT_AUTHENTICATION_FAILED')


def check_live(execution, attempt):
    execution.refresh_from_db()
    if execution.attempt_id != attempt or execution.state in TERMINAL:
        raise GatewayBlocked('EXECUTION_STOPPED')
    if execution.deadline_at and timezone.now() >= execution.deadline_at:
        raise GatewayBlocked('EXECUTION_TIMEOUT')
    if execution.step_count >= settings.GATEWAY_MAX_STEPS:
        raise GatewayBlocked('EXECUTION_STEP_LIMIT')


def advance(execution, attempt, state, service, **updates):
    with gateway_lock, transaction.atomic():
        execution = AgentExecution.objects.select_for_update().get(pk=execution.pk)
        check_live(execution, attempt)
        if state not in TRANSITIONS.get(execution.state, set()):
            raise GatewayBlocked('EXECUTION_TRANSITION_INVALID')
        execution.state = state
        execution.step_count += 1
        for key, value in updates.items():
            setattr(execution, key, value)
        execution.save()
        AuditIntelligenceAgent().record_message(execution, service, state)
    return execution


def finish_error(execution_id, attempt, state, code):
    with gateway_lock, transaction.atomic():
        execution = AgentExecution.objects.select_for_update().get(pk=execution_id)
        if execution.attempt_id != attempt or execution.state in TERMINAL:
            return
        execution.state = state
        execution.error_code = code
        execution.decision = 'DENY'
        execution.response_text = ''
        execution.completed_at = timezone.now()
        execution.save()
        audit(execution, 'AGENT_EXECUTION_STOPPED', code)


def _resolve_and_authorize_documents(user, organization, agent, payload):
    from apps.ai_engine.models import ProtectedDocument
    from apps.enterprise.models import OrganizationMembership
    from .agents import _norm_dept

    raw_ids = payload.get('document_ids')
    if raw_ids is not None:
        doc_ids = list(dict.fromkeys(raw_ids))
    elif payload.get('document_id') is not None:
        doc_ids = [payload['document_id']]
    else:
        raise GatewayError('INVALID_DOCUMENT_SELECTION', 400)

    docs_by_id = {
        doc.id: doc
        for doc in ProtectedDocument.objects.filter(pk__in=doc_ids, organization=organization)
    }
    if len(docs_by_id) != len(doc_ids):
        raise GatewayError('DOCUMENT_NOT_FOUND', 404)
    documents = [docs_by_id[doc_id] for doc_id in doc_ids]

    from apps.enterprise.services.authorization import AuthorizationService

    user_exec = AuthorizationService.authorize_user(user, organization, 'agent.execute')
    if not user_exec.allowed:
        raise GatewayError('USER_AUTHORIZATION_DENIED', 403)

    agent_exec = AuthorizationService.authorize_agent(
        agent,
        organization,
        'agent.execute',
        operation=payload.get('operation'),
        provider=payload.get('provider'),
        purpose=payload.get('purpose'),
    )
    if not agent_exec.allowed:
        raise GatewayError(agent_exec.reason_code, 403)

    for doc in documents:
        u_doc = AuthorizationService.authorize_user(user, organization, 'document.read', resource=doc)
        if not u_doc.allowed:
            raise GatewayError('DEPARTMENT_ACCESS_DENIED', 403)
        a_doc = AuthorizationService.authorize_agent(
            agent,
            organization,
            'document.read',
            resource=doc,
            operation=payload.get('operation'),
            provider=payload.get('provider'),
            purpose=payload.get('purpose'),
        )
        if not a_doc.allowed:
            raise GatewayError(a_doc.reason_code, 403)
    return documents


def create_execution(user, organization, payload, secret, *, shared_default=False):
    from apps.enterprise.services.db_context import tenant_transaction
    with tenant_transaction(user, organization):
        return _create_execution_impl(user, organization, payload, secret, shared_default=shared_default)


def _create_execution_impl(user, organization, payload, secret, *, shared_default=False):
    with gateway_lock, transaction.atomic():
        Organization.objects.select_for_update().get(pk=organization.pk)
        agent = RegisteredAgent.objects.filter(pk=payload['agent_id'], organization=organization).first()
        if not agent:
            raise GatewayError('AGENT_NOT_FOUND', 404)
        if shared_default and not agent.default_code:
            raise GatewayError('DEFAULT_AGENT_REQUIRED')
        authenticate_agent(agent, user, secret, shared_default=shared_default)
        documents = _resolve_and_authorize_documents(user, organization, agent, payload)
        request_hash = digest(payload)
        existing = AgentExecution.objects.filter(agent=agent, idempotency_key=payload['idempotency_key']).first()
        if existing:
            if existing.request_hash != request_hash:
                raise GatewayError('IDEMPOTENCY_CONFLICT', 409)
            return existing, False
        now = timezone.now()
        if AgentExecution.objects.filter(agent=agent, created_at__gte=now - timedelta(minutes=1)).count() >= agent.rate_limit:
            raise GatewayError('AGENT_RATE_LIMIT', 429)
        if AgentExecution.objects.exclude(state__in=TERMINAL | {'WAITING_FOR_APPROVAL'}).count() >= settings.GATEWAY_MAX_QUEUED:
            raise GatewayError('EXECUTION_QUEUE_FULL', 429)
        single_doc = documents[0] if len(documents) == 1 else None
        execution = AgentExecution.objects.create(
            agent=agent, organization=organization, requested_by=user, document=single_doc,
            operation=payload['operation'], purpose=payload['purpose'], provider=payload['provider'],
            default_task_id=payload.get('default_task_id', ''),
            fields=payload['fields'], privacy_mode=payload['privacy_mode'],
            idempotency_key=payload['idempotency_key'], request_hash=request_hash,
            credential_fingerprint=digest(agent.credential_hash),
            deadline_at=now + timedelta(seconds=settings.GATEWAY_EXECUTION_TIMEOUT_SECONDS),
        )
        if len(documents) > 1:
            execution.documents.add(*documents)
        agent.last_execution_at = now
        agent.save(update_fields=['last_execution_at'])
        audit(execution, 'AGENT_EXECUTION_CREATED', 'PENDING')
        return execution, True


def require_current_access(execution):
    execution.requested_by.refresh_from_db()
    agent, membership = AccessControlAgent().run(execution)
    return agent, membership


class OrchestratorAgent:
    service_id = 'orchestrator'

    def run(self, execution_id):
        attempt = uuid.uuid4()
        claimed = AgentExecution.objects.filter(pk=execution_id, state='PENDING').update(
            state='AUTHENTICATING', attempt_id=attempt, started_at=timezone.now(), step_count=F('step_count') + 1,
        )
        if not claimed:
            return
        execution = AgentExecution.objects.select_related('requested_by', 'organization', 'document', 'agent').get(pk=execution_id)
        try:
            with gateway_lock, transaction.atomic():
                check_live(execution, attempt)
                AuditIntelligenceAgent().record_message(execution, 'access_control', 'AUTHENTICATING')
            agent, membership = require_current_access(execution)
            execution = advance(execution, attempt, 'ANALYZING', 'detection')
            text, findings, relationships, classification = DetectionAgent().run(execution)
            execution = advance(execution, attempt, 'ANALYZING', 'risk')
            risk = RiskIntelligenceAgent().run(text, findings, relationships, agent, execution)
            execution = advance(execution, attempt, 'POLICY_CHECKING', 'policy')
            rules, review, snapshot, evaluation = PolicyIntelligenceAgent().run(
                execution, agent, membership, classification, risk, findings,
            )
            execution = advance(execution, attempt, 'PROTECTING', 'protection')
            protected, manifest = ProtectionAgent().run(text, findings, rules)
            execution = advance(execution, attempt, 'VERIFYING', 'verification')
            verification = VerificationAgent().outbound(text, protected, findings, manifest, relationships)
            rules, review, snapshot, evaluation = PolicyIntelligenceAgent().run(
                execution, agent, membership, classification, risk, findings,
                verification=verification['verification_status'],
                residual_risk=verification['residual_risk_score'],
            )
            snapshot = digest([snapshot, digest(text), digest(protected)])
            from .agents import _execution_documents
            exec_docs = _execution_documents(execution)
            summary = {
                'classification': classification, 'risk': risk,
                'finding_count': len(findings),
                'findings': [{
                    'entity_type': f['entity_type'], 'confidence': f['confidence'],
                    'safe_reference': f.get('detected_text_or_safe_reference', ''),
                    'explanation': f['explanation'],
                } for f in findings],
                'sources': [{
                    'document_id': str(d.id),
                    'title': d.original_filename,
                    'department': d.department,
                } for d in exec_docs],
                'protection_actions': sorted({m['action'] for m in manifest}),
                'verification_status': verification['verification_status'],
                'residual_risk_score': verification['residual_risk_score'],
                'policy_evaluation': evaluation,
                'approval_reasons': evaluation['approval_reasons'],
                'execution_mode': 'LOCAL_ONLY', 'approval_required': review,
            }
            decision = (
                'ALLOW_WITH_REDACTION' if any(m['action'] == 'full_redaction' for m in manifest)
                else 'ALLOW_WITH_MASKING' if manifest else 'ALLOW'
            )
            with gateway_lock, transaction.atomic():
                check_live(execution, attempt)
                approval = AgentApproval.objects.filter(execution=execution).first()
                if review and not (
                    approval and approval.status == 'APPROVED'
                    and approval.expires_at > timezone.now()
                    and approval.snapshot_hash == snapshot
                    and approval.reviewer_id != execution.requested_by_id
                    and OrganizationMembership.objects.filter(
                        organization=execution.organization, user_id=approval.reviewer_id,
                        user__is_active=True, is_active=True, role__in=REVIEW_ROLES,
                    ).exists()
                ):
                    if approval:
                        raise GatewayBlocked('APPROVAL_INVALID_OR_EXPIRED')
                    AgentApproval.objects.create(
                        execution=execution, snapshot_hash=snapshot,
                        expires_at=timezone.now() + timedelta(hours=1),
                    )
                    execution.state = 'WAITING_FOR_APPROVAL'
                    execution.decision = 'REQUIRE_HUMAN_APPROVAL'
                    execution.summary = summary
                    execution.save()
                    audit(execution, 'AGENT_APPROVAL_REQUESTED', 'PENDING')
                    return
            # Reevaluate live authorization and policy immediately at the release boundary.
            agent, membership = require_current_access(execution)
            _, current_review, current_snapshot, _ = PolicyIntelligenceAgent().run(
                execution, agent, membership, classification, risk, findings,
                residual_risk=verification['residual_risk_score'],
            )
            if digest([current_snapshot, digest(text), digest(protected)]) != snapshot or current_review != review:
                raise GatewayBlocked('POLICY_CHANGED_DURING_EXECUTION')
            output = ''
            if execution.operation == 'SUMMARIZE':
                execution = advance(execution, attempt, 'FORWARDING', 'gateway', summary=summary, decision=decision)
                check_live(execution, attempt)
                from apps.ai_engine.models import LLMProviderConfig, LLMUsageRecord
                from apps.ai_engine.providers.router import LLMRouter, ProviderRouteConfig
                from apps.ai_engine.providers.schemas import LLMRequest
                active_cfgs = list(LLMProviderConfig.objects.filter(organization=execution.organization, is_active=True))
                if active_cfgs:
                    route_cfgs = [
                        ProviderRouteConfig(
                            id=str(c.id),
                            name=c.name,
                            provider_type=c.provider_type,
                            base_url=c.base_url,
                            model=c.model,
                            api_key=c.get_api_key(),
                            timeout=getattr(c, 'timeout_seconds', 60),
                            max_tokens=c.max_tokens,
                            is_active=c.is_active,
                            is_default=c.is_default,
                            is_local=c.is_local,
                        )
                        for c in active_cfgs
                    ]
                    router = LLMRouter(route_cfgs)
                    user_prompt = (
                        f"User request: {execution.purpose or 'Provide a structured summary of the protected document.'}\n\n"
                        "Extract facts from the protected document below and format your response with these exact sections:\n"
                        "### Employee Overview\n"
                        "### Employment Information\n"
                        "### Compensation\n"
                        "### Privacy Protection\n"
                        "### Missing Information\n\n"
                        "Rules: Extract actual facts only. Do not invent missing information—explicitly mark absent fields "
                        "(such as joining date or employment status if missing) as Unavailable. Keep masked identifiers masked.\n\n"
                        f"Protected document:\n{protected}"
                    )
                    VerificationAgent().outbound(text, user_prompt, findings, manifest, relationships)
                    llm_resp = router.invoke(
                        LLMRequest(
                            system_prompt=(
                                'You are a privacy-safe enterprise AI assistant. Extract factual information '
                                'using only the protected document context provided. Never invent missing fields '
                                'and never infer or reconstruct masked identifiers.'
                            ),
                            prompt=user_prompt,
                            model=route_cfgs[0].model,
                        ),
                        classification=classification,
                        privacy_verified=True,
                    )
                    output = getattr(llm_resp, 'text', '') or getattr(llm_resp, 'content', '') or ''
                    usage = getattr(llm_resp, 'usage', None)
                    in_tok = getattr(usage, 'input_tokens', 0) if usage else 0
                    out_tok = getattr(usage, 'output_tokens', 0) if usage else 0
                    tot_tok = getattr(usage, 'total_tokens', 0) if usage else (in_tok + out_tok)
                    LLMUsageRecord.objects.create(
                        organization=execution.organization,
                        user=execution.requested_by,
                        agent_id=execution.agent_id,
                        provider_config=active_cfgs[0],
                        provider_type=llm_resp.provider,
                        model=llm_resp.model,
                        task_name=execution.default_task_id or execution.operation,
                        execution_id=execution.id,
                        status='SUCCESS',
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        total_tokens=tot_tok,
                        latency_ms=llm_resp.latency_ms,
                    )
                    summary['llm_execution'] = {
                        'provider': llm_resp.provider,
                        'model': llm_resp.model,
                        'latency_ms': llm_resp.latency_ms,
                        'input_tokens': in_tok,
                        'output_tokens': out_tok,
                        'total_tokens': tot_tok,
                        'llm_invocation_completed': True,
                    }
                else:
                    output = forward_local(
                        protected, timeout=max(1, (execution.deadline_at - timezone.now()).total_seconds()),
                        inspect_payload=lambda payload: VerificationAgent().outbound(
                            text, payload, findings, manifest, relationships,
                        ),
                    )
                VerificationAgent().inbound(text, output, findings)
                summary['response_verification'] = 'PASSED'
            # Cancellation, credential revocation and policy changes during transport block release.
            agent, membership = require_current_access(execution)
            _, _, final_snapshot, _ = PolicyIntelligenceAgent().run(
                execution, agent, membership, classification, risk, findings,
                residual_risk=verification['residual_risk_score'],
            )
            if digest([final_snapshot, digest(text), digest(protected)]) != snapshot:
                raise GatewayBlocked('POLICY_CHANGED_DURING_EXECUTION')
            advance(
                execution, attempt, 'COMPLETED', 'audit', summary=summary,
                decision=decision, response_text=output, completed_at=timezone.now(),
                response_expires_at=timezone.now() + timedelta(minutes=min(
                    AgentPolicy.objects.filter(organization=execution.organization).values_list('response_retention_minutes', flat=True),
                )),
            )
        except GatewayBlocked as exc:
            finish_error(execution_id, attempt, 'BLOCKED', exc.code)
        except ProviderFailure as exc:
            finish_error(execution_id, attempt, 'FAILED', str(exc))
        except Exception as exc:
            # A worker boundary must persist a safe terminal failure without logging document-bearing exceptions.
            logger.error('Gateway execution %s failed (%s)', execution_id, type(exc).__name__)
            finish_error(execution_id, attempt, 'FAILED', 'GATEWAY_PROCESSING_FAILED')


def enqueue(execution):
    from apps.ai_engine.views import worker_pool

    def work():
        close_old_connections()
        try:
            OrchestratorAgent().run(execution.pk)
        finally:
            close_old_connections()
    try:
        worker_pool.submit(work)
    except RuntimeError as exc:
        AgentExecution.objects.filter(pk=execution.pk, state='PENDING').update(
            state='FAILED', decision='DENY', error_code='LOCAL_EXECUTOR_UNAVAILABLE',
            completed_at=timezone.now(),
        )
        audit(execution, 'AGENT_QUEUE_FAILED', 'LOCAL_EXECUTOR_UNAVAILABLE')
        raise GatewayError('LOCAL_EXECUTOR_UNAVAILABLE', 503) from exc


def cancel_execution(execution):
    from apps.enterprise.services.db_context import tenant_transaction
    with tenant_transaction(execution.requested_by, execution.organization):
        with gateway_lock, transaction.atomic():
            execution = AgentExecution.objects.select_for_update().get(pk=execution.pk)
            if execution.state in TERMINAL:
                raise GatewayError('EXECUTION_ALREADY_TERMINAL', 409)
            execution.state = 'CANCELLED'
            execution.decision = 'DENY'
            execution.error_code = 'EXECUTION_CANCELLED'
            execution.response_text = ''
            execution.completed_at = timezone.now()
            execution.save()
            audit(execution, 'AGENT_EXECUTION_CANCELLED', 'CANCELLED')
            return execution


def decide_approval(approval_id, organization, reviewer, decision, reason):
    from apps.enterprise.services.db_context import tenant_transaction
    with tenant_transaction(reviewer, organization):
        return _decide_approval_impl(approval_id, organization, reviewer, decision, reason)


def _decide_approval_impl(approval_id, organization, reviewer, decision, reason):
    with gateway_lock, transaction.atomic():
        approval = AgentApproval.objects.select_for_update().select_related('execution').filter(
            pk=approval_id, execution__organization=organization,
        ).first()
        if not approval:
            raise GatewayError('APPROVAL_NOT_FOUND', 404)
        execution = AgentExecution.objects.select_for_update().get(pk=approval.execution_id)
        if execution.requested_by_id == reviewer.id:
            raise GatewayError('SEPARATION_OF_DUTIES_REQUIRED')
        if approval.status != 'PENDING' or execution.state != 'WAITING_FOR_APPROVAL':
            raise GatewayError('APPROVAL_ALREADY_DECIDED', 409)
        if approval.expires_at <= timezone.now():
            raise GatewayError('APPROVAL_EXPIRED', 409)
        approval.status = decision
        approval.reason = reason
        approval.reviewer = reviewer
        approval.decided_at = timezone.now()
        approval.save()
        audit(execution, 'AGENT_APPROVAL_DECIDED', decision)
        if decision == 'REJECTED':
            execution.state = 'BLOCKED'
            execution.error_code = 'HUMAN_REVIEW_REJECTED'
            execution.decision = 'DENY'
            execution.completed_at = timezone.now()
            execution.save()
        return execution


def resume_execution(execution, user, secret, *, retry=False, shared_default=False):
    from apps.enterprise.services.db_context import tenant_transaction
    with tenant_transaction(user, execution.organization):
        return _resume_execution_impl(execution, user, secret, retry=retry, shared_default=shared_default)


def _resume_execution_impl(execution, user, secret, *, retry=False, shared_default=False):
    with gateway_lock, transaction.atomic():
        execution = AgentExecution.objects.select_for_update().select_related('agent').get(pk=execution.pk)
        if shared_default and (not execution.agent.default_code or not execution.default_task_id):
            raise GatewayError('DEFAULT_AGENT_REQUIRED')
        authenticate_agent(execution.agent, user, secret, shared_default=shared_default)
        if retry:
            if (
                execution.state != 'FAILED' or execution.retry_count >= 1
                or execution.messages.filter(task_type='FORWARD').exists()
                or execution.error_code not in {'LOCAL_EXECUTOR_UNAVAILABLE', 'EXECUTION_INTERRUPTED'}
            ):
                raise GatewayError('EXECUTION_NOT_RETRYABLE', 409)
            execution.retry_count += 1
        elif execution.state != 'WAITING_FOR_APPROVAL' or not AgentApproval.objects.filter(
            execution=execution, status='APPROVED', expires_at__gt=timezone.now(),
        ).exists():
            raise GatewayError('APPROVAL_REQUIRED', 409)
        if AgentExecution.objects.exclude(state__in=TERMINAL | {'WAITING_FOR_APPROVAL'}).count() >= settings.GATEWAY_MAX_QUEUED:
            raise GatewayError('EXECUTION_QUEUE_FULL', 429)
        execution.state = 'PENDING'
        execution.error_code = ''
        execution.decision = 'DENY'
        execution.deadline_at = timezone.now() + timedelta(seconds=settings.GATEWAY_EXECUTION_TIMEOUT_SECONDS)
        execution.save()
        # New attempt uses monotonically increasing message sequences.
        audit(execution, 'AGENT_EXECUTION_RESUMED', 'PENDING')
        return execution
