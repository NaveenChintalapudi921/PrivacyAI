import secrets
import uuid
import io

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer, OpenApiParameter
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.parsers import JSONParser
from rest_framework.exceptions import ParseError
from rest_framework.exceptions import APIException, Throttled
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.enterprise.models import Organization, OrganizationMembership, TamperEvidentAuditRecord
from apps.enterprise.services import append_audit_for_user

from .models import AgentExecution, AgentPolicy, DefaultAgentSetup, RegisteredAgent
from .runtime import (
    GatewayError, REVIEW_ROLES, cancel_execution, create_execution,
    decide_approval, enqueue, gateway_lock, resume_execution,
)
from .serializers import (
    AgentSerializer, ApprovalDecision, DefaultExecutionRequest, ExecutionRequest, ExecutionSerializer, PolicySerializer,
    AgentAuditSerializer, GatewayOverviewSerializer, SUPPORTED_TASKS,
)
from .default_agents import DEFAULT_USER_ROLES, PROFILES, internal_credential, provision_defaults, rotate_internal_credential, tasks_for
from .providers import local_provider_status


agent_list_schema = inline_serializer('RegisteredAgentList', {'results': AgentSerializer(many=True)})
policy_list_schema = inline_serializer('AgentPolicyList', {'results': PolicySerializer(many=True)})
execution_list_schema = inline_serializer('AgentExecutionList', {'results': ExecutionSerializer(many=True)})
audit_list_schema = inline_serializer('AgentAuditList', {'results': AgentAuditSerializer(many=True)})
credential_schema = inline_serializer('AgentCredentialCreated', {
    'agent': AgentSerializer(), 'credential': serializers.CharField(required=False, help_text='Returned only on creation or rotation; never logged or retrievable.'),
})
task_schema = inline_serializer('SupportedAgentTasks', {
    'results': serializers.ListField(child=inline_serializer('SupportedAgentTask', {
        'task': serializers.CharField(), 'operation': serializers.CharField(), 'purpose': serializers.CharField(),
    })),
})
agent_credential_parameter = OpenApiParameter(
    'X-Agent-Credential', str, OpenApiParameter.HEADER, required=True,
    description='Owner-scoped agent credential. User JWT and X-Organization-ID are also required.',
)


class GatewayThrottle(UserRateThrottle):
    rate = '60/min'
    scope = 'gateway'


class BoundedJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        body = stream.read(16_385)
        if len(body) > 16_384:
            raise ParseError('GATEWAY_REQUEST_TOO_LARGE')
        return super().parse(io.BytesIO(body), media_type, parser_context)


def context(request, roles=None):
    raw_id = request.headers.get('X-Organization-ID', '')
    try:
        organization_id = uuid.UUID(raw_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise GatewayError('VALID_ORGANIZATION_HEADER_REQUIRED') from exc
    membership = OrganizationMembership.objects.select_related('organization').filter(
        user=request.user, organization_id=organization_id, is_active=True,
    ).first()
    if not membership or roles and membership.role not in roles:
        raise GatewayError('ORGANIZATION_ACCESS_DENIED')
    return membership.organization, membership.role


def execution_queryset(request):
    organization, role = context(request)
    queryset = AgentExecution.objects.filter(organization=organization)
    if role not in REVIEW_ROLES | {'READ_ONLY_AUDITOR', 'SECURITY_ANALYST'}:
        queryset = queryset.filter(requested_by=request.user)
    return queryset


def serialize_execution(execution, request):
    return ExecutionSerializer(execution, context={'request': request}).data


class GatewayView(APIView):
    throttle_classes = [GatewayThrottle]
    parser_classes = [BoundedJSONParser]

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if (
            isinstance(exc, APIException) and not isinstance(exc, Throttled)
            and getattr(self.request.user, 'is_authenticated', False)
            and 400 <= response.status_code < 500
        ):
            try:
                organization_id = uuid.UUID(self.request.headers.get('X-Organization-ID', ''))
            except (ValueError, TypeError, AttributeError):
                organization_id = None
            membership = OrganizationMembership.objects.select_related('organization').filter(
                user=self.request.user, organization_id=organization_id, is_active=True,
            ).first()
            append_audit_for_user(
                self.request.user, membership.organization if membership else None,
                'AGENT_REQUEST_DENIED', 'gateway:request', 'DENY',
            )
        return response


class AgentCollection(GatewayView):
    @extend_schema(responses=agent_list_schema)
    def get(self, request):
        organization, _ = context(request)
        agents = RegisteredAgent.objects.filter(organization=organization)
        return Response({'results': AgentSerializer(agents[:200], many=True).data})

    @extend_schema(request=AgentSerializer, responses={201: credential_schema})
    def post(self, request):
        organization, _ = context(request, {'ORGANIZATION_ADMIN'})
        serializer = AgentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        secret = secrets.token_urlsafe(32)
        try:
            with gateway_lock, transaction.atomic():
                Organization.objects.select_for_update().get(pk=organization.pk)
                agent = serializer.save(
                    organization=organization, owner=request.user,
                    credential_hash=make_password(secret),
                )
                append_audit_for_user(request.user, organization, 'AGENT_REGISTERED', f'agent:{agent.pk}', agent.status)
        except IntegrityError as exc:
            raise GatewayError('AGENT_NAME_EXISTS', 409) from exc
        response = Response({'agent': AgentSerializer(agent).data, 'credential': secret}, status=201)
        response['Cache-Control'] = 'no-store'
        return response


class AgentDetail(GatewayView):
    @extend_schema(responses=AgentSerializer)
    def get(self, request, agent_id):
        organization, _ = context(request)
        return Response(AgentSerializer(get_object_or_404(RegisteredAgent, pk=agent_id, organization=organization)).data)

    @extend_schema(request=AgentSerializer, responses=AgentSerializer)
    def patch(self, request, agent_id):
        organization, _ = context(request, {'ORGANIZATION_ADMIN'})
        with gateway_lock, transaction.atomic():
            agent = get_object_or_404(RegisteredAgent.objects.select_for_update(), pk=agent_id, organization=organization)
            serializer = AgentSerializer(agent, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            previous_status = agent.status
            try:
                agent = serializer.save()
                if agent.default_code and agent.status != previous_status:
                    rotate_internal_credential(agent)
                    agent.save(update_fields=['credential_hash', 'credential_generation'])
            except IntegrityError as exc:
                raise GatewayError('AGENT_NAME_EXISTS', 409) from exc
            append_audit_for_user(request.user, organization, 'AGENT_CONFIGURATION_CHANGED', f'agent:{agent.pk}', agent.status)
        return Response(AgentSerializer(agent).data)


class AgentAction(GatewayView):
    @extend_schema(
        request=None, responses=credential_schema,
        parameters=[OpenApiParameter('action', str, OpenApiParameter.PATH, enum=['disable', 'rotate-credential'])],
    )
    def post(self, request, agent_id, action):
        organization, _ = context(request, {'ORGANIZATION_ADMIN'})
        with gateway_lock, transaction.atomic():
            agent = get_object_or_404(RegisteredAgent.objects.select_for_update(), pk=agent_id, organization=organization)
            secret = None
            if action == 'disable':
                agent.status = 'DISABLED'
                if agent.default_code:
                    rotate_internal_credential(agent)
                else:
                    agent.credential_hash = make_password(None)
            elif action == 'rotate-credential':
                if agent.default_code:
                    rotate_internal_credential(agent)
                else:
                    secret = secrets.token_urlsafe(32)
                    agent.credential_hash = make_password(secret)
            else:
                raise GatewayError('AGENT_ACTION_UNSUPPORTED', 400)
            agent.save()
            append_audit_for_user(request.user, organization, 'AGENT_CREDENTIAL_CHANGED', f'agent:{agent.pk}', action.upper())
        response = Response({'agent': AgentSerializer(agent).data, **({'credential': secret} if secret else {})})
        response['Cache-Control'] = 'no-store'
        return response


default_task_schema = inline_serializer('DefaultAgentTask', {
    'id': serializers.CharField(), 'name': serializers.CharField(), 'description': serializers.CharField(),
    'operation': serializers.CharField(), 'purpose': serializers.CharField(),
    'provider_requirement': serializers.CharField(), 'required_inputs': serializers.ListField(child=serializers.CharField()),
    'document_types': serializers.ListField(child=serializers.CharField()),
    'required_permissions': serializers.ListField(child=serializers.CharField()),
    'privacy_requirements': serializers.ListField(child=serializers.CharField()), 'output_format': serializers.CharField(),
})
default_list_schema = inline_serializer('DefaultAgentList', {
    'results': serializers.ListField(child=inline_serializer('DefaultAgentProfile', {
        'code': serializers.CharField(), 'agent': AgentSerializer(), 'tasks': serializers.ListField(child=default_task_schema),
    })),
})
def default_agent_list(organization):
    agents = {agent.default_code: agent for agent in RegisteredAgent.objects.filter(
        organization=organization, default_code__in=PROFILES,
    )}
    if set(agents) != set(PROFILES):
        raise GatewayError('DEFAULT_AGENT_SETUP_INCOMPLETE', 409)
    policies = list(AgentPolicy.objects.filter(organization=organization))

    def available(agent, task):
        classifications = set(agent.allowed_classifications)
        for policy in policies:
            classifications.intersection_update(policy.allowed_classifications)
        return (
            bool(policies) and bool(classifications)
            and task['operation'] in agent.allowed_operations
            and task['purpose'] in agent.permitted_purposes
            and 'ollama' in agent.allowed_providers and 'UPLOADED_DOCUMENT' in agent.allowed_sources
            and 'text' in agent.allowed_fields
            and all(task['purpose'] in policy.permitted_purposes and 'ollama' in policy.allowed_providers
                    and 'text' in policy.allowed_fields for policy in policies)
        )

    return [{
        'code': code,
        'agent': AgentSerializer(agents[code]).data,
        'tasks': [
            task for task in tasks_for(code)
            if available(agents[code], task)
        ],
    } for code in PROFILES]


class DefaultAgentCollection(GatewayView):
    @extend_schema(responses=default_list_schema)
    def get(self, request):
        organization, _ = context(request, DEFAULT_USER_ROLES)
        if not DefaultAgentSetup.objects.filter(organization=organization).exists():
            raise GatewayError('DEFAULT_AGENT_SETUP_REQUIRED', 409)
        return Response({'results': default_agent_list(organization)})

    @extend_schema(request=None, responses=default_list_schema)
    def post(self, request):
        organization, _ = context(request, DEFAULT_USER_ROLES)
        provision_defaults(organization, request.user)
        return Response({'results': default_agent_list(organization)})


class DefaultAgentExecute(GatewayView):
    @extend_schema(request=DefaultExecutionRequest, responses={202: ExecutionSerializer})
    def post(self, request, agent_id):
        organization, _ = context(request, DEFAULT_USER_ROLES)
        serializer = DefaultExecutionRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        agent = get_object_or_404(
            RegisteredAgent, pk=agent_id, organization=organization, default_code__in=PROFILES,
        )
        task = next((item for item in tasks_for(agent.default_code) if item['id'] == serializer.validated_data['task_id']), None)
        if not task:
            raise GatewayError('DEFAULT_TASK_UNSUPPORTED', 400)
        payload = {
            'agent_id': agent.id, 'document_id': serializer.validated_data['document_id'],
            'operation': task['operation'], 'purpose': task['purpose'],
            'provider': 'ollama', 'privacy_mode': 'LOCAL_ONLY', 'fields': ['text'],
            'idempotency_key': serializer.validated_data['idempotency_key'], 'default_task_id': task['id'],
        }
        execution, created = create_execution(
            request.user, organization, payload, internal_credential(agent), shared_default=True,
        )
        if created:
            enqueue(execution)
        return Response(serialize_execution(execution, request), status=202 if created else 200)


class DefaultExecutionAction(GatewayView):
    @extend_schema(request=None, responses=ExecutionSerializer)
    def post(self, request, execution_id, action):
        context(request, DEFAULT_USER_ROLES)
        execution = get_object_or_404(
            execution_queryset(request), pk=execution_id, requested_by=request.user,
            agent__default_code__in=PROFILES,
        )
        if action == 'cancel':
            execution = cancel_execution(execution)
        elif action in {'resume', 'retry'}:
            execution = resume_execution(
                execution, request.user, internal_credential(execution.agent),
                retry=action == 'retry', shared_default=True,
            )
            enqueue(execution)
        else:
            raise GatewayError('EXECUTION_ACTION_UNSUPPORTED', 400)
        return Response(serialize_execution(execution, request))


class PolicyCollection(GatewayView):
    @extend_schema(responses=policy_list_schema)
    def get(self, request):
        organization, _ = context(request)
        return Response({'results': PolicySerializer(AgentPolicy.objects.filter(organization=organization)[:200], many=True).data})

    @extend_schema(request=PolicySerializer, responses={201: PolicySerializer})
    def post(self, request):
        organization, _ = context(request, REVIEW_ROLES)
        serializer = PolicySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with gateway_lock, transaction.atomic():
                Organization.objects.select_for_update().get(pk=organization.pk)
                policy = serializer.save(organization=organization, created_by=request.user)
                append_audit_for_user(request.user, organization, 'AGENT_POLICY_CREATED', f'agent-policy:{policy.pk}', 'ACTIVE')
        except IntegrityError as exc:
            raise GatewayError('AGENT_POLICY_NAME_EXISTS', 409) from exc
        return Response(PolicySerializer(policy).data, status=201)


class PolicyDetail(GatewayView):
    @extend_schema(request=PolicySerializer, responses=PolicySerializer)
    def patch(self, request, policy_id):
        organization, _ = context(request, REVIEW_ROLES)
        with gateway_lock, transaction.atomic():
            policy = get_object_or_404(AgentPolicy.objects.select_for_update(), pk=policy_id, organization=organization)
            serializer = PolicySerializer(policy, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            try:
                policy = serializer.save()
            except IntegrityError as exc:
                raise GatewayError('AGENT_POLICY_NAME_EXISTS', 409) from exc
            append_audit_for_user(request.user, organization, 'AGENT_POLICY_CHANGED', f'agent-policy:{policy.pk}', 'ACTIVE')
        return Response(PolicySerializer(policy).data)


class Execute(GatewayView):
    @extend_schema(
        request=ExecutionRequest, responses={202: ExecutionSerializer},
        parameters=[agent_credential_parameter],
        description='Requires user JWT, X-Organization-ID and X-Agent-Credential. Enqueues a real local execution; poll its detail. Idempotency keys are bound to the exact request.',
    )
    def post(self, request, agent_id=None, operation=None):
        if operation and operation not in {'evaluate', 'authorize', 'inspect', 'forward'}:
            raise GatewayError('GATEWAY_OPERATION_UNSUPPORTED', 404)
        organization, _ = context(request, {
            'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'STANDARD_USER', 'SECURITY_ANALYST',
        })
        serializer = ExecutionRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        if agent_id and payload['agent_id'] != agent_id:
            raise GatewayError('AGENT_ID_MISMATCH', 400)
        if operation and (payload['operation'] == 'SUMMARIZE') != (operation == 'forward'):
            raise GatewayError('GATEWAY_OPERATION_MISMATCH', 400)
        execution, created = create_execution(
            request.user, organization, payload, request.headers.get('X-Agent-Credential', ''),
        )
        if created:
            enqueue(execution)
        return Response(serialize_execution(execution, request), status=202 if created else 200)


class SupportedTasks(GatewayView):
    @extend_schema(responses=task_schema)
    def get(self, request):
        context(request)
        return Response({'results': [
            {'task': task[0].upper() + task[1:] + '.', 'operation': operation, 'purpose': purpose}
            for task, (operation, purpose) in SUPPORTED_TASKS.items()
        ]})


class LocalProviderStatus(GatewayView):
    @extend_schema(responses=inline_serializer('GatewayProviderStatus', {
        'available': serializers.BooleanField(), 'error': serializers.CharField(allow_null=True),
    }))
    def get(self, request):
        context(request)
        return Response(local_provider_status())


class ExecutionCollection(GatewayView):
    @extend_schema(responses=execution_list_schema)
    def get(self, request):
        return Response({'results': ExecutionSerializer(
            execution_queryset(request).select_related('agent')[:100], many=True,
            context={'request': request},
        ).data})


class ExecutionDetail(GatewayView):
    @extend_schema(responses=ExecutionSerializer)
    def get(self, request, execution_id):
        execution = get_object_or_404(execution_queryset(request), pk=execution_id)
        response = Response(serialize_execution(execution, request))
        response['Cache-Control'] = 'no-store'
        return response


class ExecutionAction(GatewayView):
    @extend_schema(
        request=None, responses=ExecutionSerializer,
        parameters=[
            OpenApiParameter('X-Agent-Credential', str, OpenApiParameter.HEADER, description='Required for resume/retry.'),
            OpenApiParameter('action', str, OpenApiParameter.PATH, enum=['cancel', 'resume', 'retry']),
        ],
    )
    def post(self, request, execution_id, action):
        execution = get_object_or_404(execution_queryset(request), pk=execution_id)
        _, role = context(request)
        if execution.requested_by_id != request.user.id and not (action == 'cancel' and role in REVIEW_ROLES):
            raise GatewayError('EXECUTION_OWNER_REQUIRED')
        if action == 'cancel':
            execution = cancel_execution(execution)
        elif action in {'resume', 'retry'}:
            execution = resume_execution(
                execution, request.user, request.headers.get('X-Agent-Credential', ''),
                retry=action == 'retry',
            )
            enqueue(execution)
        else:
            raise GatewayError('EXECUTION_ACTION_UNSUPPORTED', 400)
        return Response(serialize_execution(execution, request))


class ApprovalCollection(GatewayView):
    @extend_schema(responses=execution_list_schema)
    def get(self, request):
        executions = execution_queryset(request).filter(approval__isnull=False).select_related(
            'agent', 'document', 'requested_by', 'organization',
        )[:100]
        return Response({'results': ExecutionSerializer(executions, many=True, context={'request': request}).data})

    @extend_schema(
        request=None, responses={405: dict},
        description='Approval requests are created only by the policy-controlled execution pipeline. Use agents/{id}/execute/; arbitrary approval creation is forbidden.',
    )
    def post(self, request):
        raise GatewayError('APPROVALS_ARE_POLICY_CONTROLLED', 405)


class ApprovalDetail(GatewayView):
    @extend_schema(responses=ExecutionSerializer)
    def get(self, request, approval_id):
        execution = get_object_or_404(
            execution_queryset(request).select_related('agent', 'document', 'requested_by', 'organization'),
            approval__id=approval_id,
        )
        return Response(serialize_execution(execution, request))


class ApprovalAction(GatewayView):
    @extend_schema(request=ApprovalDecision, responses=ExecutionSerializer)
    def post(self, request, approval_id):
        organization, _ = context(request, REVIEW_ROLES)
        serializer = ApprovalDecision(data=request.data)
        serializer.is_valid(raise_exception=True)
        execution = decide_approval(
            approval_id, organization, request.user,
            serializer.validated_data['decision'], serializer.validated_data['reason'],
        )
        if serializer.validated_data['decision'] == 'APPROVED' and execution.agent.default_code:
            execution = resume_execution(
                execution,
                execution.requested_by,
                internal_credential(execution.agent),
                shared_default=True,
            )
            enqueue(execution)
        return Response(serialize_execution(execution, request))


class CommandCenter(GatewayView):
    @extend_schema(responses=GatewayOverviewSerializer)
    def get(self, request):
        organization, _ = context(request)
        executions = execution_queryset(request)
        agents = RegisteredAgent.objects.filter(organization=organization)
        return Response({
            'mode': 'LOCAL_ONLY', 'external_forwarding': 'BLOCKED_BY_POLICY',
            'registered_agents': agents.count(), 'active_agents': agents.filter(status='ACTIVE').count(),
            'executions': executions.count(),
            'blocked_requests': executions.filter(state='BLOCKED').count(),
            'pending_approvals': executions.filter(state='WAITING_FOR_APPROVAL', approval__status='PENDING').count(),
            'privacy_violations': executions.filter(error_code__in=[
                'OUTBOUND_VERIFICATION_FAILED', 'RESPONSE_VERIFICATION_FAILED', 'ENTERPRISE_POLICY_DENIED',
            ]).count(),
            'allowed': executions.filter(state='COMPLETED', decision='ALLOW').count(),
            'protected': executions.filter(state='COMPLETED', decision__in=[
                'ALLOW_WITH_MASKING', 'ALLOW_WITH_REDACTION',
            ]).count(),
            'failed': executions.filter(state='FAILED').count(),
            'execution_limitations': 'Local threads are not durable workers; interrupted forwarding is never automatically replayed.',
        })


class AgentAudit(GatewayView):
    @extend_schema(responses=audit_list_schema)
    def get(self, request):
        organization, role = context(request)
        records = TamperEvidentAuditRecord.objects.filter(organization=organization, event_type__startswith='AGENT_')
        if role not in REVIEW_ROLES | {'READ_ONLY_AUDITOR', 'SECURITY_ANALYST'}:
            records = records.filter(user=request.user)
        return Response({'results': list(records.order_by('-timestamp', '-id').values(
            'id', 'event_type', 'resource_reference', 'result', 'timestamp', 'integrity_hash',
        )[:200])})
