import os
import uuid
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.enterprise.models import Organization, OrganizationMembership, Role, RoleAssignment
from apps.privacy_gateway.models import RegisteredAgent

HUMAN_ACCOUNTS = [
    ('owner@privacy.ai', 'ORGANIZATION_OWNER', ''),
    ('admin@privacy.ai', 'ORGANIZATION_ADMIN', ''),
    ('privacy.officer@privacy.ai', 'PRIVACY_OFFICER', 'hr'),
    ('ai.operations@privacy.ai', 'AI_OPERATIONS_MANAGER', 'ai_operations'),
    ('department.manager@privacy.ai', 'DEPARTMENT_MANAGER', 'hr'),
    ('data.governance@privacy.ai', 'DATA_GOVERNANCE_MANAGER', 'compliance'),
    ('security.analyst@privacy.ai', 'SECURITY_ANALYST', 'security'),
    ('data.analyst@privacy.ai', 'DATA_ANALYST', 'analytics'),
    ('standard.user@privacy.ai', 'STANDARD_USER', 'hr'),
    ('auditor@privacy.ai', 'READ_ONLY_AUDITOR', 'compliance'),
    ('viewer@privacy.ai', 'VIEWER', 'hr'),
]

AGENT_IDENTITIES = [
    ('AGENT_PRIVACY_ASSISTANT', 'Privacy Assistant Agent', 'PRIVACY_ASSISTANT'),
    ('AGENT_DOCUMENT_ANALYST', 'Document Analyst Agent', 'PRIVACY_ASSISTANT'),
    ('AGENT_COMPLIANCE_AUDITOR', 'Compliance Auditor Agent', 'PRIVACY_ASSISTANT'),
    ('AGENT_SECURITY_ANALYST', 'Security Analyst Agent', 'PRIVACY_ASSISTANT'),
]


class Command(BaseCommand):
    help = 'Idempotently seed all 11 human RBAC demo accounts and 4 AI agent identities.'

    def add_arguments(self, parser):
        parser.add_argument('--organization', default='88e2aa90-cb33-4b5a-bde9-57a4af38a726')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--reset-password', action='store_true')

    def handle(self, *args, **options):
        org_id = options['organization']
        dry_run = options['dry_run']
        reset_pw = options['reset_password']
        demo_pw = os.getenv('DEMO_USER_PASSWORD', '')
        if not dry_run and not demo_pw:
            raise CommandError('Set DEMO_USER_PASSWORD in the environment before running without --dry-run.')

        try:
            org = Organization.objects.get(id=org_id)
        except Organization.DoesNotExist as exc:
            raise CommandError(f'Organization {org_id} not found.') from exc

        User = get_user_model()
        counts = {'users_created': 0, 'users_reused': 0, 'memberships': 0, 'assignments': 0, 'agents': 0}

        if dry_run:
            for email, role_code, dept in HUMAN_ACCOUNTS:
                exists = User.objects.filter(email=email).exists()
                self.stdout.write(f'[DRY-RUN] {email} -> {role_code} (dept={dept or "org-wide"}) exists={exists}')
            for code, name, _ in AGENT_IDENTITIES:
                self.stdout.write(f'[DRY-RUN] Agent {code} ({name})')
            return

        with transaction.atomic():
            for email, role_code, dept in HUMAN_ACCOUNTS:
                username = email.split('@')[0]
                user, created = User.objects.get_or_create(
                    email=email,
                    defaults={'username': username, 'is_active': True, 'is_staff': False, 'is_superuser': False},
                )
                if created or reset_pw:
                    user.set_password(demo_pw)
                    user.save(update_fields=['password'])
                counts['users_created' if created else 'users_reused'] += 1

                OrganizationMembership.objects.update_or_create(
                    organization=org,
                    user=user,
                    defaults={'role': role_code, 'department': dept, 'is_active': True},
                )
                counts['memberships'] += 1

                role = Role.objects.filter(code=role_code).first()
                if role:
                    RoleAssignment.objects.update_or_create(
                        organization=org,
                        user=user,
                        role=role,
                        defaults={'department': dept, 'status': 'ACTIVE'},
                    )
                    counts['assignments'] += 1

            owner = User.objects.filter(email='owner@privacy.ai').first()
            for code, name, agent_type in AGENT_IDENTITIES:
                if not RegisteredAgent.objects.filter(organization=org, name=name).exists():
                    RegisteredAgent.objects.create(
                        id=uuid.uuid4(),
                        organization=org,
                        owner=owner,
                        name=name,
                        description=f'Seeded {code} identity',
                        agent_type=agent_type,
                        trust_level='RESTRICTED',
                        allowed_operations=['INSPECT', 'SUMMARIZE'],
                        allowed_classifications=['PUBLIC', 'INTERNAL'],
                        allowed_sources=['UPLOADED_DOCUMENT'],
                        allowed_providers=['ollama'],
                        permitted_purposes=['privacy_analysis', 'summarization'],
                        allowed_fields=['text'],
                        credential_hash=make_password(str(uuid.uuid4())),
                    )
                    counts['agents'] += 1

        self.stdout.write(self.style.SUCCESS(f'Seed complete: {counts}'))
