import uuid
from django.conf import settings
from django.db import models


class AIProcessingJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = 'QUEUED', 'Queued'
        PROCESSING = 'PROCESSING', 'Processing'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        FAILED = 'FAILED', 'Failed'
        REVIEW_REQUIRED = 'REVIEW_REQUIRED', 'Review Required'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_jobs')
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.QUEUED)
    provider = models.CharField(max_length=32, default='ollama')
    model_name = models.CharField(max_length=128, blank=True)
    privacy_mode = models.CharField(max_length=32, default='LOCAL_ONLY')
    external_processing_consent = models.BooleanField(default=False)
    consent_timestamp = models.DateTimeField(null=True, blank=True)
    consent_version = models.CharField(max_length=32, blank=True)
    progress_stage = models.CharField(max_length=32, blank=True)
    error_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    worker_lock_at = models.DateTimeField(null=True, blank=True)
    organization = models.ForeignKey(
        'enterprise.Organization',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='ai_jobs',
    )
    policy_version = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'status']), models.Index(fields=['created_at'])]


class ProtectedDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='protected_documents')
    job = models.OneToOneField(AIProcessingJob, on_delete=models.CASCADE, related_name='document')
    original_file_reference = models.CharField(max_length=512)
    protected_file_reference = models.CharField(max_length=512, blank=True)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=16)
    file_size = models.PositiveIntegerField()
    checksum = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    organization = models.ForeignKey(
        'enterprise.Organization',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='protected_documents',
    )
    collection = models.ForeignKey(
        'enterprise.DocumentCollection',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='documents',
    )
    folder = models.ForeignKey(
        'enterprise.DocumentFolder',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='documents',
    )
    tags = models.ManyToManyField('enterprise.DocumentTag', blank=True, related_name='documents')
    department = models.CharField(max_length=64, blank=True, default='', db_index=True)

    class Meta:
        indexes = [models.Index(fields=['user', 'created_at'])]


class SensitiveFinding(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(ProtectedDocument, on_delete=models.CASCADE, related_name='findings')
    entity_type = models.CharField(max_length=64)
    confidence = models.FloatField()
    start_position = models.IntegerField()
    end_position = models.IntegerField()
    sensitivity_level = models.CharField(max_length=16)
    detection_source = models.CharField(max_length=32)
    safe_reference = models.CharField(max_length=64)
    risk_level = models.CharField(max_length=16, default='Medium')
    explanation = models.CharField(max_length=255, blank=True)
    recommended_protection = models.CharField(max_length=64, blank=True)
    relationships = models.JSONField(default=list, blank=True)


class PrivacyAnalysis(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.OneToOneField(ProtectedDocument, on_delete=models.CASCADE, related_name='analysis')
    risk_score = models.PositiveSmallIntegerField()
    risk_level = models.CharField(max_length=16)
    findings_summary = models.JSONField(default=dict)
    protection_summary = models.JSONField(default=dict)
    verification_status = models.CharField(max_length=24)
    report_data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    risk_components = models.JSONField(default=dict, blank=True)


class PseudonymizationMapping(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(ProtectedDocument, on_delete=models.CASCADE, related_name='mappings')
    encrypted_mapping = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)


class ProcessingAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(AIProcessingJob, on_delete=models.CASCADE, related_name='attempts')
    stage = models.CharField(max_length=32)
    attempt_number = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=24)
    safe_error_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PseudonymizationAudit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='pseudonymization_audits')
    document = models.ForeignKey(ProtectedDocument, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=32)
    result = models.CharField(max_length=32)
    placeholder_hint = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'created_at'])]
