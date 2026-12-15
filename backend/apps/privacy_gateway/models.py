import uuid

from django.conf import settings
from django.db import models


class RegisteredAgent(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE'
        DISABLED = 'DISABLED'
        SUSPENDED = 'SUSPENDED'
        REQUIRES_REVIEW = 'REQUIRES_REVIEW'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('enterprise.Organization', on_delete=models.CASCADE)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    agent_type = models.CharField(max_length=32, default='PRIVACY_ASSISTANT')
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.ACTIVE)
    trust_level = models.CharField(max_length=16, default='RESTRICTED')
    allowed_operations = models.JSONField(default=list)
    allowed_classifications = models.JSONField(default=list)
    allowed_sources = models.JSONField(default=list)
    allowed_providers = models.JSONField(default=list)
    permitted_purposes = models.JSONField(default=list)
    allowed_fields = models.JSONField(default=list)
    allowed_departments = models.JSONField(default=list, blank=True)
    rate_limit = models.PositiveSmallIntegerField(default=10)
    credential_hash = models.CharField(max_length=256)
    default_code = models.CharField(max_length=64, null=True, blank=True)
    credential_generation = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_execution_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='gateway_unique_agent_name'),
            models.UniqueConstraint(fields=['organization', 'default_code'], name='gateway_unique_default_agent'),
        ]
        indexes = [models.Index(fields=['organization', 'status'])]


class AgentPolicy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('enterprise.Organization', on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    permitted_purposes = models.JSONField(default=list)
    allowed_providers = models.JSONField(default=list)
    allowed_classifications = models.JSONField(default=list)
    allowed_fields = models.JSONField(default=list)
    allowed_departments = models.JSONField(default=list, blank=True)
    protection_action = models.CharField(max_length=24, default='full_redaction')
    risk_threshold = models.PositiveSmallIntegerField(default=75)
    require_approval = models.BooleanField(default=False)
    max_document_age_days = models.PositiveIntegerField(default=365)
    response_retention_minutes = models.PositiveIntegerField(default=60)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='gateway_unique_policy_name'),
        ]


class DefaultAgentSetup(models.Model):
    organization = models.OneToOneField('enterprise.Organization', on_delete=models.CASCADE, primary_key=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class AgentExecution(models.Model):
    class State(models.TextChoices):
        PENDING = 'PENDING'
        AUTHENTICATING = 'AUTHENTICATING'
        ANALYZING = 'ANALYZING'
        POLICY_CHECKING = 'POLICY_CHECKING'
        PROTECTING = 'PROTECTING'
        VERIFYING = 'VERIFYING'
        WAITING_FOR_APPROVAL = 'WAITING_FOR_APPROVAL'
        FORWARDING = 'FORWARDING'
        COMPLETED = 'COMPLETED'
        BLOCKED = 'BLOCKED'
        FAILED = 'FAILED'
        CANCELLED = 'CANCELLED'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('enterprise.Organization', on_delete=models.CASCADE)
    agent = models.ForeignKey(RegisteredAgent, on_delete=models.PROTECT, related_name='executions')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    document = models.ForeignKey('ai_engine.ProtectedDocument', on_delete=models.PROTECT, null=True, blank=True)
    documents = models.ManyToManyField('ai_engine.ProtectedDocument', blank=True, related_name='multi_executions')
    operation = models.CharField(max_length=16)
    purpose = models.CharField(max_length=64)
    default_task_id = models.CharField(max_length=64, blank=True)
    provider = models.CharField(max_length=24, default='ollama')
    fields = models.JSONField(default=list)
    privacy_mode = models.CharField(max_length=24, default='LOCAL_ONLY')
    state = models.CharField(max_length=24, choices=State.choices, default=State.PENDING)
    decision = models.CharField(max_length=32, default='DENY')
    error_code = models.CharField(max_length=64, blank=True)
    idempotency_key = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    credential_fingerprint = models.CharField(max_length=64)
    summary = models.JSONField(default=dict)
    response_text = models.TextField(blank=True)
    response_expires_at = models.DateTimeField(null=True)
    step_count = models.PositiveSmallIntegerField(default=0)
    retry_count = models.PositiveSmallIntegerField(default=0)
    attempt_id = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    deadline_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['agent', 'idempotency_key'], name='gateway_execution_idempotency'),
        ]
        indexes = [models.Index(fields=['organization', 'state', 'created_at'])]


class AgentMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    execution = models.ForeignKey(AgentExecution, on_delete=models.CASCADE, related_name='messages')
    sequence = models.PositiveSmallIntegerField()
    sender_agent_id = models.CharField(max_length=32)
    receiver_agent_id = models.CharField(max_length=32)
    task_type = models.CharField(max_length=32)
    input_reference = models.CharField(max_length=80)
    output_reference = models.CharField(max_length=80)
    status = models.CharField(max_length=24)
    evidence_references = models.JSONField(default=list)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sequence']
        constraints = [
            models.UniqueConstraint(fields=['execution', 'sequence'], name='gateway_message_sequence'),
        ]


class AgentApproval(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    execution = models.OneToOneField(AgentExecution, on_delete=models.CASCADE, related_name='approval')
    status = models.CharField(max_length=16, default='PENDING')
    snapshot_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)
