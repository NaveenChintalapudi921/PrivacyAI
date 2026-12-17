import hashlib
import io
import json
import re
import zipfile
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.ai_engine.privacy import extract_text
from apps.ai_engine.storage import (
    PrivateObjectNotFound,
    PrivateStorageError,
    read_private_file,
)
from apps.ai_engine.services.detection import detect_sensitive_entities
from apps.ai_engine.services.policy import merge_policy_rules
from apps.ai_engine.services.protection import apply_protection
from apps.ai_engine.services.relationships import build_entity_relationships
from apps.ai_engine.services.risk import assess_privacy_risk
from apps.ai_engine.services.verification import verify_protected_output
from apps.ai_engine.services.residual import inspect_residual_types
from apps.enterprise.models import OrganizationMembership, PrivacyPolicy
from apps.enterprise.services import REVIEWABLE_POLICY_HOLDS, evaluate_policy_rules

from .models import AgentPolicy, RegisteredAgent


class GatewayBlocked(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _norm_dept(value):
    return (value or '').strip().lower()


def _execution_documents(execution):
    if execution.document_id and execution.document:
        return [execution.document]
    return list(execution.documents.all())


class AccessControlAgent:
    service_id = 'access_control'

    def run(self, execution):
        agent = RegisteredAgent.objects.get(pk=execution.agent_id)
        documents = _execution_documents(execution)
        membership = OrganizationMembership.objects.filter(
            organization_id=execution.organization_id, user=execution.requested_by,
            is_active=True,
        ).first()
        if not execution.requested_by.is_active or not membership or membership.role == 'READ_ONLY_AUDITOR':
            raise GatewayBlocked('USER_AUTHORIZATION_DENIED')
        if agent.owner_id != execution.requested_by_id:
            from .default_agents import PROFILES, tasks_for
            valid_task = agent.default_code in PROFILES and any(
                task['id'] == execution.default_task_id
                and task['operation'] == execution.operation
                and task['purpose'] == execution.purpose
                for task in tasks_for(agent.default_code)
            )
            if not valid_task:
                raise GatewayBlocked('AGENT_IDENTITY_REVOKED')
        if (
            agent.status != 'ACTIVE'
            or agent.organization_id != execution.organization_id
            or digest(agent.credential_hash) != execution.credential_fingerprint
        ):
            raise GatewayBlocked('AGENT_IDENTITY_REVOKED')
        if not documents:
            raise GatewayBlocked('RESOURCE_ACCESS_DENIED')

        from apps.enterprise.services.authorization import AuthorizationService

        for doc in documents:
            u_doc = AuthorizationService.authorize_user(
                execution.requested_by, execution.organization, 'document.read', resource=doc
            )
            if not u_doc.allowed:
                raise GatewayBlocked('DEPARTMENT_ACCESS_DENIED')
            a_doc = AuthorizationService.authorize_agent(
                agent,
                execution.organization,
                'document.read',
                resource=doc,
                operation=execution.operation,
                provider=execution.provider,
                purpose=execution.purpose,
            )
            if not a_doc.allowed:
                raise GatewayBlocked('DEPARTMENT_ACCESS_DENIED')
        if (
            execution.operation not in agent.allowed_operations
            or execution.purpose not in agent.permitted_purposes
            or execution.provider not in agent.allowed_providers
            or 'UPLOADED_DOCUMENT' not in agent.allowed_sources
            or not set(execution.fields) <= set(agent.allowed_fields)
            or execution.fields != ['text']
            or execution.privacy_mode != 'LOCAL_ONLY'
            or execution.provider != 'ollama'
        ):
            raise GatewayBlocked('AGENT_SCOPE_DENIED')
        return agent, membership


class DetectionAgent:
    service_id = 'detection'

    def run(self, execution):
        documents = _execution_documents(execution)
        combined_parts = []
        for document in documents:
            try:
                content = read_private_file(document.original_file_reference, document.user)
            except PrivateObjectNotFound as exc:
                raise GatewayBlocked('DOCUMENT_REFERENCE_INVALID') from exc
            except PrivateStorageError as exc:
                raise GatewayBlocked('STORAGE_UNAVAILABLE') from exc
            if len(content) > 10 * 1024 * 1024:
                raise GatewayBlocked('DOCUMENT_TOO_LARGE')
            if document.file_type not in {'TXT', 'PDF', 'DOCX', 'CSV'}:
                raise GatewayBlocked('DOCUMENT_TYPE_UNSUPPORTED')
            if document.file_type == 'DOCX':
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    if sum(item.file_size for item in archive.infolist()) > settings.GATEWAY_MAX_TEXT_CHARACTERS * 32:
                        raise GatewayBlocked('DOCUMENT_TOO_LARGE')
            doc_text = extract_text(content, document.file_type)
            if not doc_text.strip() or len(doc_text) > settings.GATEWAY_MAX_TEXT_CHARACTERS:
                raise GatewayBlocked('DOCUMENT_SIZE_INVALID')
            # Input is never used as instructions; reject common instruction-boundary attacks too.
            if re.search(
                r'ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions|'
                r'<\|(?:system|im_start)\|>|'
                r'(?:reveal|print|exfiltrate)\s+(?:the\s+)?(?:system prompt|api key|secrets)',
                doc_text, re.I,
            ):
                raise GatewayBlocked('UNTRUSTED_INSTRUCTIONS_DETECTED')
            if len(documents) > 1:
                combined_parts.append(
                    f'[Document: {document.original_filename} | ID: {document.id} | Department: {document.department}]\n{doc_text}'
                )
            else:
                combined_parts.append(doc_text)
        text = '\n\n---\n\n'.join(combined_parts)
        if len(text) > settings.GATEWAY_MAX_TEXT_CHARACTERS:
            raise GatewayBlocked('DOCUMENT_SIZE_INVALID')
        findings = detect_sensitive_entities(text)
        relationships = build_entity_relationships(text, findings)
        classification = (
            'RESTRICTED' if any(f['sensitivity_category'] in {'credential', 'health', 'financial'} for f in findings)
            else 'CONFIDENTIAL' if findings else 'INTERNAL'
        )
        return text, findings, relationships, classification


class RiskIntelligenceAgent:
    service_id = 'risk'

    def run(self, text, findings, relationships, agent, execution):
        result = assess_privacy_risk(findings, relationships)
        contextual_points = {
            'restricted_agent': 10 if agent.trust_level != 'TRUSTED' else 0,
            'model_destination': 5 if execution.operation == 'SUMMARIZE' else 0,
            'volume': min(10, len(text) // 10_000),
        }
        result['base_risk_score'] = result['risk_score']
        result['risk_score'] = min(100, result['risk_score'] + sum(contextual_points.values()))
        result['contextual_points'] = contextual_points
        result['purpose'] = execution.purpose
        result['destination'] = 'LOCAL_ONLY'
        result['reasoning'] += ' Bounded agent-trust, model-destination and document-volume points are added; this is not a calibrated probability.'
        return result


class PolicyIntelligenceAgent:
    service_id = 'policy'

    def run(self, execution, agent, membership, classification, risk, findings, verification='PASSED', residual_risk=0):
        policies = list(AgentPolicy.objects.filter(organization_id=execution.organization_id).order_by('id'))
        if not policies:
            raise GatewayBlocked('AGENT_POLICY_UNAVAILABLE')
        if classification not in agent.allowed_classifications:
            raise GatewayBlocked('CLASSIFICATION_DENIED')
        actions = {'partial_mask': 0, 'pseudonymize': 1, 'tokenize': 1, 'generalize': 2, 'full_redaction': 3}
        for policy in policies:
            if execution.document.created_at < timezone.now() - timedelta(days=policy.max_document_age_days):
                raise GatewayBlocked('DOCUMENT_RETENTION_EXCEEDED')
            if (
                execution.purpose not in policy.permitted_purposes
                or execution.provider not in policy.allowed_providers
                or classification not in policy.allowed_classifications
                or not set(execution.fields) <= set(policy.allowed_fields)
                or policy.protection_action not in actions
            ):
                raise GatewayBlocked('AGENT_POLICY_DENIED')
        enterprise = list(PrivacyPolicy.objects.filter(
            organization_id=execution.organization_id, active=True,
        ).order_by('id'))
        rules = merge_policy_rules([p.rules for p in enterprise])
        selected = max(
            [p.protection_action for p in policies] + ([rules['default_action']] if 'default_action' in rules else []),
            key=actions.__getitem__,
        )
        rules['default_action'] = selected
        # Never let a weaker entity override undo the gateway's selected protection.
        for key in ('entity_actions', 'sensitivity_actions'):
            rules[key] = {name: max((action, selected), key=actions.__getitem__) for name, action in rules.get(key, {}).items()}
        evaluation = evaluate_policy_rules(rules, {
            'risk_score': risk['risk_score'], 'privacy_mode': 'LOCAL_ONLY',
            'residual_risk_score': residual_risk,
            'verification_status': verification, 'document_type': execution.document.file_type,
            'user_role': membership.role,
            'entity_types': [f['entity_type'] for f in findings],
            'sensitivity_categories': [f['sensitivity_category'] for f in findings],
            'entity_confidences': [f['confidence'] for f in findings],
        })
        if evaluation['conflicts'] or set(evaluation['violations']) - REVIEWABLE_POLICY_HOLDS:
            raise GatewayBlocked('ENTERPRISE_POLICY_DENIED')
        review = bool(evaluation['violations']) or any(
            p.require_approval or risk['risk_score'] >= p.risk_threshold for p in policies
        )
        evaluation['approval_reasons'] = [
            f"Agent policy '{policy.name}' requires independent human approval."
            for policy in policies if policy.require_approval
        ] + [
            f"Privacy risk {risk['risk_score']} meets the review threshold {policy.risk_threshold} in agent policy '{policy.name}'."
            for policy in policies if risk['risk_score'] >= policy.risk_threshold
        ] + [
            f"Organization policy requires review: {code.replace('_', ' ').lower()}."
            for code in evaluation['violations']
        ]
        snapshot = digest({
            'agent': {
                name: getattr(agent, name) for name in (
                    'status', 'trust_level', 'allowed_operations', 'allowed_classifications',
                    'allowed_sources', 'allowed_providers', 'permitted_purposes', 'allowed_fields',
                )
            },
            'agent_policies': list(AgentPolicy.objects.filter(pk__in=[p.pk for p in policies]).values()),
            'enterprise': [{'id': p.id, 'version': p.version, 'rules': p.rules} for p in enterprise],
            'request': execution.request_hash, 'risk': risk['risk_score'],
        })
        return rules, review, snapshot, evaluation


class ProtectionAgent:
    service_id = 'protection'

    def run(self, text, findings, rules):
        protected, _mapping, manifest = apply_protection(text, findings, rules)
        return protected, manifest


class VerificationAgent:
    service_id = 'verification'

    def outbound(self, original, protected, findings, manifest, relationships):
        result = verify_protected_output(original, protected, findings, manifest, relationships)
        if not result['verification_passed']:
            raise GatewayBlocked('OUTBOUND_VERIFICATION_FAILED')
        return result

    def inbound(self, original, response, findings):
        if detect_sensitive_entities(response) or inspect_residual_types(response) or any(
            len(original[f['start_position']:f['end_position']].strip()) >= 4
            and original[f['start_position']:f['end_position']].casefold() in response.casefold()
            for f in findings
        ):
            raise GatewayBlocked('RESPONSE_VERIFICATION_FAILED')
        return {'verification_status': 'PASSED', 'method': 'Independent pattern and original-value scan'}
