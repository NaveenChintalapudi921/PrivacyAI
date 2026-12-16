from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from .models import AgentExecution, AgentPolicy, RegisteredAgent


PURPOSES = ('privacy_analysis', 'summarization', 'compliance_review')
CLASSIFICATIONS = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED')
OPERATIONS = ('INSPECT', 'SUMMARIZE')

SUPPORTED_TASKS = {
    'inspect this employee document and identify sensitive information': ('INSPECT', 'privacy_analysis'),
    'inspect this document and identify sensitive information': ('INSPECT', 'privacy_analysis'),
    'identify sensitive financial information in this report': ('INSPECT', 'privacy_analysis'),
    'check this document against our configured privacy policies': ('INSPECT', 'compliance_review'),
    'prepare a privacy-safe overview of this employee record': ('SUMMARIZE', 'summarization'),
    'provide a privacy-safe summary of this document': ('SUMMARIZE', 'summarization'),
    'review this employee document, identify sensitive information, and provide a privacy-safe summary': ('SUMMARIZE', 'summarization'),
}


class StrictSerializerMixin:
    def to_internal_value(self, data):
        unknown = set(data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError({key: 'Unknown field.' for key in sorted(unknown)})
        return super().to_internal_value(data)


def choices_list(choices):
    return serializers.ListField(child=serializers.ChoiceField(choices=choices), allow_empty=False, max_length=16)


class AgentSerializer(StrictSerializerMixin, serializers.ModelSerializer):
    allowed_operations = choices_list(OPERATIONS)
    allowed_classifications = choices_list(CLASSIFICATIONS)
    allowed_sources = choices_list(('UPLOADED_DOCUMENT',))
    allowed_providers = choices_list(('ollama',))
    permitted_purposes = choices_list(PURPOSES)
    allowed_fields = choices_list(('text',))
    rate_limit = serializers.IntegerField(min_value=1, max_value=60)
    agent_type = serializers.ChoiceField(choices=('PRIVACY_ASSISTANT', 'COMPLIANCE_ASSISTANT'))
    trust_level = serializers.ChoiceField(choices=('RESTRICTED', 'TRUSTED'))

    class Meta:
        model = RegisteredAgent
        fields = (
            'id', 'organization', 'owner', 'name', 'description', 'agent_type',
            'status', 'default_code', 'trust_level', 'allowed_operations', 'allowed_classifications',
            'allowed_sources', 'allowed_providers', 'permitted_purposes', 'allowed_fields', 'allowed_departments',
            'rate_limit', 'created_at', 'last_execution_at',
        )
        read_only_fields = ('id', 'organization', 'owner', 'default_code', 'created_at', 'last_execution_at')


class PolicySerializer(StrictSerializerMixin, serializers.ModelSerializer):
    permitted_purposes = choices_list(PURPOSES)
    allowed_providers = choices_list(('ollama',))
    allowed_classifications = choices_list(CLASSIFICATIONS)
    allowed_fields = choices_list(('text',))
    protection_action = serializers.ChoiceField(choices=(
        'full_redaction', 'partial_mask', 'pseudonymize', 'generalize', 'tokenize',
    ))
    risk_threshold = serializers.IntegerField(min_value=0, max_value=100)
    max_document_age_days = serializers.IntegerField(min_value=1, max_value=3650, default=365)
    response_retention_minutes = serializers.IntegerField(min_value=1, max_value=1440, default=60)

    class Meta:
        model = AgentPolicy
        fields = (
            'id', 'organization', 'name', 'permitted_purposes', 'allowed_providers',
            'allowed_classifications', 'allowed_fields', 'protection_action',
            'risk_threshold', 'require_approval', 'max_document_age_days', 'response_retention_minutes', 'created_at',
        )
        read_only_fields = ('id', 'organization', 'created_at')


class ExecutionRequest(StrictSerializerMixin, serializers.Serializer):
    agent_id = serializers.UUIDField()
    document_id = serializers.UUIDField(required=False)
    document_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=False,
    )
    operation = serializers.ChoiceField(choices=OPERATIONS)
    purpose = serializers.ChoiceField(choices=PURPOSES)
    provider = serializers.ChoiceField(choices=('ollama',))
    fields = choices_list(('text',))
    privacy_mode = serializers.ChoiceField(choices=('LOCAL_ONLY',), default='LOCAL_ONLY')
    idempotency_key = serializers.UUIDField()
    task = serializers.CharField(required=False, max_length=500, write_only=True)

    def validate(self, attrs):
        doc_id = attrs.get('document_id')
        doc_ids = attrs.get('document_ids')
        if doc_id is None and doc_ids is None:
            raise serializers.ValidationError({
                'document_id': 'Provide document_id or document_ids.',
            })
        if doc_ids is not None:
            deduped = list(dict.fromkeys(doc_ids))
            if doc_id is not None and doc_id not in deduped:
                raise serializers.ValidationError({
                    'document_ids': 'INVALID_DOCUMENT_SELECTION: document_id must be included in document_ids.',
                })
            attrs['document_ids'] = deduped
        task = attrs.get('task')
        if task is not None:
            normalized = ' '.join(task.casefold().split()).rstrip('.!?')
            expected = SUPPORTED_TASKS.get(normalized)
            if not expected:
                raise serializers.ValidationError({
                    'task': 'This task is not supported. Choose one of the suggested requests.',
                })
            if (attrs['operation'], attrs['purpose']) != expected:
                raise serializers.ValidationError({
                    'task': 'The selected operation and purpose do not match this task.',
                })
        return attrs


class DefaultExecutionRequest(StrictSerializerMixin, serializers.Serializer):
    document_id = serializers.UUIDField()
    task_id = serializers.CharField(max_length=64)
    idempotency_key = serializers.UUIDField()


class ApprovalDecision(StrictSerializerMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=('APPROVED', 'REJECTED'))
    reason = serializers.CharField(min_length=8, max_length=500)


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import AgentMessage
        model = AgentMessage
        fields = (
            'id', 'execution_id', 'sequence', 'sender_agent_id', 'receiver_agent_id',
            'task_type', 'input_reference', 'output_reference', 'timestamp',
            'status', 'evidence_references',
        )


class ExecutionSerializer(serializers.ModelSerializer):
    agent_name = serializers.CharField(source='agent.name', read_only=True)
    document_name = serializers.SerializerMethodField()
    document_ids = serializers.SerializerMethodField()
    requester_name = serializers.CharField(source='requested_by.username', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    messages = MessageSerializer(many=True, read_only=True)
    approval = serializers.SerializerMethodField()
    response_text = serializers.SerializerMethodField()

    class Meta:
        model = AgentExecution
        fields = (
            'id', 'organization_id', 'agent_id', 'document_id', 'document_ids', 'requested_by_id',
            'operation', 'purpose', 'default_task_id', 'provider', 'privacy_mode', 'fields', 'state',
            'decision', 'error_code', 'summary', 'response_text', 'response_expires_at', 'step_count',
            'retry_count', 'created_at', 'started_at', 'deadline_at', 'completed_at',
            'messages', 'approval',
            'agent_name', 'document_name', 'requester_name', 'organization_name',
        )

    def get_document_name(self, obj) -> str:
        if obj.document_id and obj.document:
            return obj.document.original_filename
        count = obj.documents.count()
        return f'{count} documents' if count else ''

    def get_document_ids(self, obj) -> list[str]:
        if obj.document_id:
            return [str(obj.document_id)]
        return [str(doc_id) for doc_id in obj.documents.values_list('id', flat=True)]

    def get_response_text(self, obj) -> str:
        from django.utils import timezone
        request = self.context.get('request')
        return obj.response_text if (
            request and obj.requested_by_id == request.user.id and obj.state == 'COMPLETED'
            and obj.response_expires_at and obj.response_expires_at > timezone.now()
        ) else ''

    @extend_schema_field({
        'type': 'object', 'nullable': True,
        'properties': {
            'id': {'type': 'string', 'format': 'uuid'}, 'status': {'type': 'string'},
            'expires_at': {'type': 'string', 'format': 'date-time'},
            'reviewer_id': {'type': 'integer', 'nullable': True}, 'reason': {'type': 'string'},
            'decided_at': {'type': 'string', 'format': 'date-time', 'nullable': True},
        },
    })
    def get_approval(self, obj):
        from .models import AgentApproval
        approval = AgentApproval.objects.filter(execution=obj).first()
        if not approval:
            return None
        return {
            'id': str(approval.id), 'status': approval.status,
            'expires_at': approval.expires_at, 'reviewer_id': approval.reviewer_id,
            'reason': approval.reason, 'decided_at': approval.decided_at,
        }


class GatewayOverviewSerializer(serializers.Serializer):
    mode = serializers.CharField()
    external_forwarding = serializers.CharField()
    registered_agents = serializers.IntegerField()
    active_agents = serializers.IntegerField()
    executions = serializers.IntegerField()
    blocked_requests = serializers.IntegerField()
    pending_approvals = serializers.IntegerField()
    privacy_violations = serializers.IntegerField()
    allowed = serializers.IntegerField()
    protected = serializers.IntegerField()
    failed = serializers.IntegerField()
    execution_limitations = serializers.CharField()


class AgentAuditSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    event_type = serializers.CharField()
    resource_reference = serializers.CharField()
    result = serializers.CharField()
    timestamp = serializers.DateTimeField()
    integrity_hash = serializers.CharField()
