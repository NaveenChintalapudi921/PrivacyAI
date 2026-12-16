import hashlib
import json
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160, unique=True)
    profile = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class OrganizationMembership(models.Model):
    class Role(models.TextChoices):
        ORGANIZATION_ADMIN = 'ORGANIZATION_ADMIN', 'Organization Admin'
        PRIVACY_OFFICER = 'PRIVACY_OFFICER', 'Privacy Officer'
        SECURITY_ANALYST = 'SECURITY_ANALYST', 'Security Analyst'
        STANDARD_USER = 'STANDARD_USER', 'Standard User'
        READ_ONLY_AUDITOR = 'READ_ONLY_AUDITOR', 'Read-only Auditor'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enterprise_memberships')
    role = models.CharField(max_length=32, choices=Role.choices, default=Role.STANDARD_USER)
    department = models.CharField(max_length=64, blank=True, default='', db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('organization', 'user')
        indexes = [models.Index(fields=['organization', 'role'])]


class PrivacyPolicy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='policies')
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    rules = models.JSONField(default=dict)
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('organization', 'name')
        ordering = ['-updated_at']


class PolicyVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey(PrivacyPolicy, on_delete=models.CASCADE, related_name='versions')
    version = models.PositiveIntegerField()
    rules = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('policy', 'version')


class PolicyEvaluation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='policy_evaluations')
    policy = models.ForeignKey(PrivacyPolicy, on_delete=models.CASCADE, related_name='evaluations')
    job = models.ForeignKey('ai_engine.AIProcessingJob', on_delete=models.SET_NULL, null=True, blank=True)
    policy_version = models.PositiveIntegerField()
    input_snapshot = models.JSONField(default=dict)
    violations = models.JSONField(default=list)
    result = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)


class PrivacyIncident(models.Model):
    class Severity(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        CRITICAL = 'CRITICAL', 'Critical'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        INVESTIGATING = 'INVESTIGATING', 'Investigating'
        CONTAINED = 'CONTAINED', 'Contained'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='incidents')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=16, choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    evidence_references = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_incidents')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']


class IncidentNote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(PrivacyIncident, on_delete=models.CASCADE, related_name='notes')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class TamperEvidentAuditRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event_type = models.CharField(max_length=64)
    resource_reference = models.CharField(max_length=255)
    result = models.CharField(max_length=32)
    timestamp = models.DateTimeField(default=timezone.now)
    previous_hash = models.CharField(max_length=64, blank=True)
    integrity_hash = models.CharField(max_length=64)

    class Meta:
        ordering = ['timestamp']
        indexes = [models.Index(fields=['organization', 'timestamp'])]

    def compute_hash(self):
        payload = {
            'id': str(self.id),
            'organization': str(self.organization_id) if self.organization_id else '',
            'user': str(self.user_id) if self.user_id else '',
            'event_type': self.event_type,
            'resource_reference': self.resource_reference,
            'result': self.result,
            'timestamp': self.timestamp.isoformat(),
            'previous_hash': self.previous_hash,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


class ComplianceFramework(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='compliance_frameworks')
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=32)
    version = models.CharField(max_length=32)
    active = models.BooleanField(default=True)
    rules = models.JSONField(default=list)

    class Meta:
        unique_together = ('organization', 'code', 'version')


class ComplianceEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='compliance_evidence')
    framework = models.ForeignKey(ComplianceFramework, on_delete=models.CASCADE, related_name='evidence')
    evidence_type = models.CharField(max_length=64)
    resource_reference = models.CharField(max_length=255)
    result = models.CharField(max_length=32)
    evidence = models.JSONField(default=dict)
    technical_only = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentCollection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='collections')
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentFolder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='folders')
    collection = models.ForeignKey(DocumentCollection, on_delete=models.CASCADE, related_name='folders')
    name = models.CharField(max_length=160)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='children')


class OrganizationInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        REVOKED = 'REVOKED', 'Revoked'
        EXPIRED = 'EXPIRED', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invitations')
    invited_email = models.EmailField()
    role = models.CharField(max_length=32, choices=OrganizationMembership.Role.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey('ai_engine.ProtectedDocument', on_delete=models.CASCADE, related_name='versions')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='document_versions')
    version_number = models.PositiveIntegerField()
    original_reference = models.CharField(max_length=512)
    protected_reference = models.CharField(max_length=512, blank=True)
    checksum = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('document', 'version_number')


class DocumentTag(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='document_tags')
    name = models.CharField(max_length=64)
    class Meta:
        unique_together = ('organization', 'name')


class DocumentActivity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='document_activity')
    document = models.ForeignKey('ai_engine.ProtectedDocument', on_delete=models.CASCADE, related_name='enterprise_activity')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentReview(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='document_reviews')
    job = models.OneToOneField(
        'ai_engine.AIProcessingJob',
        on_delete=models.CASCADE,
        related_name='document_review',
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='requested_document_reviews',
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='decided_document_reviews',
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    policy_hold_codes = models.JSONField(default=list)
    policy_version = models.PositiveIntegerField(null=True, blank=True)
    separation_of_duties_required = models.BooleanField(default=False)
    reviewer_role = models.CharField(max_length=32, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['requested_at']
        indexes = [models.Index(fields=['organization', 'status', 'requested_at'])]


class Role(models.Model):
    """Normalized RBAC role for human users and AI agents."""

    class IdentityType(models.TextChoices):
        HUMAN = 'HUMAN', 'Human'
        AGENT = 'AGENT', 'Agent'
        BOTH = 'BOTH', 'Both'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='roles',
    )
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    identity_type = models.CharField(
        max_length=16,
        choices=IdentityType.choices,
        default=IdentityType.HUMAN,
    )
    responsibilities = models.JSONField(default=list, blank=True)
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['code'],
                condition=models.Q(organization__isnull=True),
                name='enterprise_unique_system_role_code',
            ),
            models.UniqueConstraint(
                fields=['organization', 'code'],
                condition=models.Q(organization__isnull=False),
                name='enterprise_unique_org_role_code',
            ),
        ]

    def __str__(self):
        return f'{self.code} ({self.identity_type})'


class Permission(models.Model):
    """Atomic enforceable operation permission."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=32)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.code


class RolePermission(models.Model):
    """Many-to-many mapping between Role and Permission."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_permissions')
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name='role_permissions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['role', 'permission'], name='enterprise_unique_role_permission'),
        ]


class RoleAssignment(models.Model):
    """Scoped role assignment for either a human CustomUser or a RegisteredAgent."""

    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        SUSPENDED = 'SUSPENDED', 'Suspended'
        REVOKED = 'REVOKED', 'Revoked'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='role_assignments',
    )
    agent = models.ForeignKey(
        'privacy_gateway.RegisteredAgent',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='role_assignments',
    )
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='role_assignments')
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name='assignments')
    department = models.CharField(max_length=64, blank=True, default='', db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='granted_role_assignments',
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=(
                    (models.Q(user__isnull=False) & models.Q(agent__isnull=True))
                    | (models.Q(user__isnull=True) & models.Q(agent__isnull=False))
                ),
                name='enterprise_role_assignment_xor_identity',
            ),
            models.UniqueConstraint(
                fields=['organization', 'user', 'role', 'department'],
                condition=models.Q(user__isnull=False),
                name='enterprise_unique_human_role_assignment',
            ),
            models.UniqueConstraint(
                fields=['organization', 'agent', 'role', 'department'],
                condition=models.Q(agent__isnull=False),
                name='enterprise_unique_agent_role_assignment',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'organization', 'status', 'department'], name='idx_ra_user_org_status_dept'),
            models.Index(fields=['agent', 'organization', 'status', 'department'], name='idx_ra_agent_org_status_dept'),
            models.Index(fields=['organization', 'status'], name='idx_ra_org_status'),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        has_user = self.user_id is not None
        has_agent = self.agent_id is not None
        if has_user == has_agent:
            raise ValidationError('Exactly one of user or agent must be populated.')

        if self.role_id and self.role.organization_id is not None and self.role.organization_id != self.organization_id:
            raise ValidationError('Role organization must be NULL or match the assignment organization.')

        if has_user:
            if self.role_id and self.role.identity_type not in (Role.IdentityType.HUMAN, Role.IdentityType.BOTH):
                raise ValidationError('Role identity_type is not compatible with a human user.')
            if not OrganizationMembership.objects.filter(
                organization_id=self.organization_id,
                user_id=self.user_id,
                is_active=True,
            ).exists():
                raise ValidationError('Human role assignment requires an active OrganizationMembership.')

        if has_agent:
            if self.role_id and self.role.identity_type not in (Role.IdentityType.AGENT, Role.IdentityType.BOTH):
                raise ValidationError('Role identity_type is not compatible with an AI agent.')
            if self.agent.organization_id != self.organization_id:
                raise ValidationError('Agent organization must match the assignment organization.')

        if self.expires_at is not None and self.expires_at <= timezone.now():
            raise ValidationError('Cannot create or save an already-expired role assignment.')

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
