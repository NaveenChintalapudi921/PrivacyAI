import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils.crypto import salted_hmac

from apps.enterprise.models import Organization, OrganizationMembership
from apps.enterprise.services import append_audit_for_user

from .models import AgentPolicy, DefaultAgentSetup, RegisteredAgent
from .runtime import GatewayError, gateway_lock


PROFILES = {
    'default-hr-assistant': ('HR Assistant', 'Inspect employee documents or request a protected local summary.', 'employee document'),
    'default-customer-support': ('Customer Support Agent', 'Inspect support documents or request a protected local summary.', 'support document'),
    'default-finance-assistant': ('Finance Assistant', 'Inspect financial documents or request a protected local summary.', 'financial document'),
    'default-legal-document': ('Legal Document Agent', 'Inspect legal documents or request a protected local summary. This is not legal advice.', 'legal document'),
    'default-privacy-guardian': ('Privacy Guardian', 'Inspect documents for sensitive information and see the privacy report.', 'document'),
}
DEFAULT_USER_ROLES = {'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'STANDARD_USER', 'SECURITY_ANALYST'}


def tasks_for(code):
    profile = PROFILES[code]
    return [
        {
            'id': f'{code}-inspect', 'name': f'Inspect {profile[2]}',
            'description': 'Detect sensitive information, apply policy and verify protection.',
            'operation': 'INSPECT', 'purpose': 'privacy_analysis', 'provider_requirement': 'none',
            'required_inputs': ['document'], 'document_types': ['TXT', 'PDF', 'DOCX', 'CSV'],
            'required_permissions': ['active organization membership', 'owned document'],
            'privacy_requirements': ['LOCAL_ONLY', 'policy', 'verification'],
            'output_format': 'privacy_report',
        },
        {
            'id': f'{code}-summarize', 'name': f'Summarize {profile[2]}',
            'description': 'Request a privacy-protected summary from the configured local model.',
            'operation': 'SUMMARIZE', 'purpose': 'summarization', 'provider_requirement': 'ollama',
            'required_inputs': ['document'], 'document_types': ['TXT', 'PDF', 'DOCX', 'CSV'],
            'required_permissions': ['active organization membership', 'owned document'],
            'privacy_requirements': ['LOCAL_ONLY', 'policy', 'verification'],
            'output_format': 'verified_text',
        },
    ]


def internal_credential(agent):
    if not agent.default_code or agent.default_code not in PROFILES:
        raise GatewayError('DEFAULT_AGENT_REQUIRED')
    return salted_hmac(
        'privacy-gateway.default-agent.v1',
        f'{agent.organization_id}:{agent.id}:{agent.credential_generation}',
        algorithm='sha256',
    ).hexdigest()


def rotate_internal_credential(agent):
    agent.credential_generation += 1
    agent.credential_hash = make_password(internal_credential(agent))


def provision_defaults(organization, user):
    try:
        with gateway_lock, transaction.atomic():
            Organization.objects.select_for_update().get(pk=organization.pk)
            if not get_user_model().objects.select_for_update().filter(pk=user.pk, is_active=True).exists() or not OrganizationMembership.objects.select_for_update().filter(
                organization=organization, user=user, is_active=True, role__in=DEFAULT_USER_ROLES,
            ).exists():
                raise GatewayError('ORGANIZATION_ACCESS_DENIED')
            if DefaultAgentSetup.objects.filter(organization=organization).exists():
                return
            for code, (name, description, _) in PROFILES.items():
                agent = RegisteredAgent(
                    id=uuid.uuid4(), organization=organization, owner=user,
                    default_code=code, name=name, description=description,
                    agent_type='PRIVACY_ASSISTANT', trust_level='RESTRICTED',
                    allowed_operations=['INSPECT', 'SUMMARIZE'],
                    allowed_classifications=['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED'],
                    allowed_sources=['UPLOADED_DOCUMENT'], allowed_providers=['ollama'],
                    permitted_purposes=['privacy_analysis', 'summarization'],
                    allowed_fields=['text'], rate_limit=10,
                )
                agent.credential_hash = make_password(internal_credential(agent))
                agent.save(force_insert=True)
                append_audit_for_user(user, organization, 'AGENT_DEFAULT_PROVISIONED', f'agent:{agent.pk}', 'ACTIVE')
            if not AgentPolicy.objects.filter(organization=organization).exists():
                policy = AgentPolicy.objects.create(
                    organization=organization, created_by=user, name='Default privacy protection',
                    permitted_purposes=['privacy_analysis', 'summarization'],
                    allowed_providers=['ollama'],
                    allowed_classifications=['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED'],
                    allowed_fields=['text'], protection_action='full_redaction',
                    risk_threshold=75, require_approval=False,
                )
                append_audit_for_user(user, organization, 'AGENT_POLICY_CREATED', f'agent-policy:{policy.pk}', 'ACTIVE')
            DefaultAgentSetup.objects.create(organization=organization, created_by=user)
    except IntegrityError as exc:
        raise GatewayError('DEFAULT_AGENT_PROVISIONING_CONFLICT', 409) from exc
