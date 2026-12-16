"""Idempotent management command to backfill RoleAssignment records for existing humans and AI agents."""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.enterprise.models import OrganizationMembership, Role, RoleAssignment
from apps.privacy_gateway.models import RegisteredAgent

LEGACY_HUMAN_ROLE_MAP = {
    'ORGANIZATION_ADMIN': 'ORGANIZATION_ADMIN',
    'PRIVACY_OFFICER': 'PRIVACY_OFFICER',
    'SECURITY_ANALYST': 'SECURITY_ANALYST',
    'DEPARTMENT_MANAGER': 'DEPARTMENT_MANAGER',
    'STANDARD_USER': 'STANDARD_USER',
    'READ_ONLY_AUDITOR': 'READ_ONLY_AUDITOR',
    'DATA_GOVERNANCE_MANAGER': 'DATA_GOVERNANCE_MANAGER',
    'AI_OPERATIONS_MANAGER': 'AI_OPERATIONS_MANAGER',
}

AGENT_TYPE_ROLE_MAP = {
    'PRIVACY_ASSISTANT': 'AGENT_PRIVACY_ASSISTANT',
    'DOCUMENT_ANALYST': 'AGENT_DOCUMENT_ANALYST',
    'COMPLIANCE_AUDITOR': 'AGENT_COMPLIANCE_AUDITOR',
    'SECURITY_ANALYST': 'AGENT_SECURITY_ANALYST',
}


class Command(BaseCommand):
    help = 'Backfill RoleAssignment records from OrganizationMembership and RegisteredAgent (dry-run by default).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            default=False,
            help='Preview backfill without writing to the database (default).',
        )
        parser.add_argument(
            '--apply',
            action='store_true',
            default=False,
            help='Apply the backfill inside a database transaction.',
        )

    def handle(self, *args, **options):
        apply_changes = bool(options.get('apply'))
        system_roles = {
            r.code: r
            for r in Role.objects.filter(organization__isnull=True, is_system=True)
        }

        summary = {
            'human_total': 0,
            'human_created': 0,
            'human_skipped_existing': 0,
            'human_skipped_unknown_role': [],
            'human_suspended': 0,
            'agent_total': 0,
            'agent_created': 0,
            'agent_skipped_existing': 0,
            'agent_unclassified': [],
            'agent_inactive': 0,
        }

        def _process():
            for m in OrganizationMembership.objects.select_related('organization', 'user').all():
                summary['human_total'] += 1
                role_code = LEGACY_HUMAN_ROLE_MAP.get(m.role)
                if not role_code or role_code not in system_roles:
                    summary['human_skipped_unknown_role'].append(f'{m.id}:{m.role}')
                    continue

                role = system_roles[role_code]
                status = RoleAssignment.Status.ACTIVE if m.is_active else RoleAssignment.Status.SUSPENDED
                if not m.is_active:
                    summary['human_suspended'] += 1

                exists = RoleAssignment.objects.filter(
                    organization=m.organization,
                    user=m.user,
                    role=role,
                    department=m.department,
                ).exists()
                if exists:
                    summary['human_skipped_existing'] += 1
                    continue

                if apply_changes:
                    RoleAssignment.objects.create(
                        user=m.user,
                        organization=m.organization,
                        role=role,
                        department=m.department,
                        status=status,
                        assigned_by=None,
                        expires_at=None,
                    )
                summary['human_created'] += 1

            for a in RegisteredAgent.objects.select_related('organization').all():
                summary['agent_total'] += 1
                role_code = AGENT_TYPE_ROLE_MAP.get(a.agent_type)
                if not role_code or role_code not in system_roles:
                    summary['agent_unclassified'].append(f'{a.id}:{a.agent_type}')
                    continue

                role = system_roles[role_code]
                status = (
                    RoleAssignment.Status.ACTIVE
                    if a.status == RegisteredAgent.Status.ACTIVE
                    else RoleAssignment.Status.SUSPENDED
                )
                if a.status != RegisteredAgent.Status.ACTIVE:
                    summary['agent_inactive'] += 1

                # Preserve department scope only if unambiguously single-valued; otherwise org-wide ('').
                dept = ''
                if isinstance(a.allowed_departments, list) and len(a.allowed_departments) == 1:
                    dept = str(a.allowed_departments[0])

                exists = RoleAssignment.objects.filter(
                    organization=a.organization,
                    agent=a,
                    role=role,
                    department=dept,
                ).exists()
                if exists:
                    summary['agent_skipped_existing'] += 1
                    continue

                if apply_changes:
                    RoleAssignment.objects.create(
                        agent=a,
                        organization=a.organization,
                        role=role,
                        department=dept,
                        status=status,
                        assigned_by=None,
                        expires_at=None,
                    )
                summary['agent_created'] += 1

        if apply_changes:
            with transaction.atomic():
                _process()
        else:
            _process()

        mode = 'APPLY' if apply_changes else 'DRY-RUN'
        self.stdout.write(
            self.style.SUCCESS(
                f'[{mode}] Humans: {summary["human_created"]} to create/created, '
                f'{summary["human_skipped_existing"]} existing, '
                f'{len(summary["human_skipped_unknown_role"])} unknown, '
                f'{summary["human_suspended"]} suspended | '
                f'Agents: {summary["agent_created"]} to create/created, '
                f'{summary["agent_skipped_existing"]} existing, '
                f'{len(summary["agent_unclassified"])} unclassified, '
                f'{summary["agent_inactive"]} inactive.'
            )
        )
