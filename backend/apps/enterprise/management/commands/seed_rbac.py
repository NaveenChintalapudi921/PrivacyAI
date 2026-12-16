"""Idempotent management command to seed system RBAC roles, permissions, and mappings."""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.enterprise.models import Permission, Role, RolePermission

PERMISSIONS = [
    # DOCUMENT
    ('document.read', 'Read Document', 'DOCUMENT', 'View protected documents and metadata.'),
    ('document.upload', 'Upload Document', 'DOCUMENT', 'Upload new documents for privacy analysis.'),
    ('document.delete', 'Delete Document', 'DOCUMENT', 'Delete protected documents.'),
    ('document.export', 'Export Document', 'DOCUMENT', 'Export protected or redacted documents.'),
    ('document.review', 'Review Document', 'DOCUMENT', 'Review and approve/reject held documents.'),
    # AGENT
    ('agent.execute', 'Execute Agent', 'AGENT', 'Invoke registered AI agents on protected documents.'),
    ('agent.configure', 'Configure Agent', 'AGENT', 'Configure agent restrictions, providers, and policies.'),
    ('agent.register', 'Register Agent', 'AGENT', 'Register new AI agents in the organization.'),
    ('agent.approve', 'Approve Agent Execution', 'AGENT', 'Approve or reject gated agent executions.'),
    # PRIVACY
    ('privacy.analyze', 'Analyze Privacy', 'PRIVACY', 'Run PII/PHI detection and risk analysis.'),
    ('privacy.review', 'Review Privacy', 'PRIVACY', 'Review privacy findings and risk assessments.'),
    ('privacy.manage_policy', 'Manage Privacy Policy', 'PRIVACY', 'Create and update organization privacy policies.'),
    # SECURITY
    ('security.review', 'Review Security', 'SECURITY', 'Review security alerts and access anomalies.'),
    ('security.investigate', 'Investigate Security', 'SECURITY', 'Investigate privacy and security incidents.'),
    # COMPLIANCE
    ('compliance.read', 'Read Compliance', 'COMPLIANCE', 'View compliance frameworks and evidence.'),
    ('compliance.manage', 'Manage Compliance', 'COMPLIANCE', 'Manage compliance frameworks and evidence.'),
    # ORGANIZATION
    ('org.manage_members', 'Manage Members', 'ORGANIZATION', 'Invite, activate, and deactivate organization members.'),
    ('org.manage_roles', 'Manage Roles', 'ORGANIZATION', 'Assign and revoke roles within the organization.'),
    ('org.manage_departments', 'Manage Departments', 'ORGANIZATION', 'Manage organization department structures.'),
    # AUDIT
    ('audit.read', 'Read Audit Logs', 'AUDIT', 'View tamper-evident audit records.'),
    ('audit.export', 'Export Audit Logs', 'AUDIT', 'Export tamper-evident audit records.'),
    # ENTERPRISE RESOURCE.ACTION CATALOG
    ('users.view', 'View Users', 'USERS', 'View organization members and user profiles.'),
    ('users.create', 'Create Users', 'USERS', 'Invite or create organization users.'),
    ('users.update', 'Update Users', 'USERS', 'Update user memberships and attributes.'),
    ('users.delete', 'Delete Users', 'USERS', 'Deactivate or remove organization users.'),
    ('documents.view', 'View Documents', 'DOCUMENT', 'View protected documents and metadata.'),
    ('documents.upload', 'Upload Documents', 'DOCUMENT', 'Upload new documents for privacy analysis.'),
    ('documents.delete', 'Delete Documents', 'DOCUMENT', 'Delete protected documents.'),
    ('ai.analysis.run', 'Run AI Analysis', 'AI', 'Execute AI privacy analysis and agent workflows.'),
    ('ai.findings.view', 'View AI Findings', 'AI', 'View AI privacy findings and risk assessments.'),
    ('privacy.policies.manage', 'Manage Privacy Policies', 'PRIVACY', 'Create and update organization privacy policies.'),
    ('privacy.masking.execute', 'Execute Privacy Masking', 'PRIVACY', 'Run PII/PHI masking and redaction.'),
    ('incidents.view', 'View Incidents', 'INCIDENTS', 'View privacy and security incidents.'),
    ('incidents.manage', 'Manage Incidents', 'INCIDENTS', 'Create, update, and resolve privacy/security incidents.'),
    ('audit.logs.view', 'View Audit Logs', 'AUDIT', 'View tamper-evident audit records.'),
    ('reports.export', 'Export Reports', 'REPORTS', 'Export compliance, audit, and privacy reports.'),
    ('organization.settings.manage', 'Manage Organization Settings', 'ORGANIZATION', 'Manage organization settings and departments.'),
    ('roles.assign', 'Assign Roles', 'ORGANIZATION', 'Assign and revoke roles within the organization.'),
    ('permissions.manage', 'Manage Permissions', 'ORGANIZATION', 'Manage role-permission mappings within the organization.'),
]

LEGACY_TO_NEW_PERMISSION_MAP = {
    'document.read': ['documents.view'],
    'document.upload': ['documents.upload'],
    'document.delete': ['documents.delete'],
    'document.export': ['reports.export'],
    'agent.execute': ['ai.analysis.run'],
    'privacy.analyze': ['ai.analysis.run', 'privacy.masking.execute'],
    'privacy.review': ['ai.findings.view'],
    'privacy.manage_policy': ['privacy.policies.manage'],
    'security.review': ['incidents.view'],
    'security.investigate': ['incidents.manage'],
    'org.manage_members': ['users.view', 'users.create', 'users.update', 'users.delete'],
    'org.manage_roles': ['roles.assign'],
    'org.manage_departments': ['organization.settings.manage'],
    'audit.read': ['audit.logs.view'],
    'audit.export': ['reports.export'],
}

SYSTEM_ROLES = [
    # Human System Roles
    {
        'code': 'ORGANIZATION_OWNER',
        'name': 'Organization Owner',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Top-level owner of the organization with full administrative and permission management authority.',
        'responsibilities': [
            'Full organization ownership, billing/settings, and role/permission management',
            'All administrative, privacy, security, compliance, and audit capabilities',
        ],
        'permissions': [p[0] for p in PERMISSIONS],
    },
    {
        'code': 'ORGANIZATION_ADMIN',
        'name': 'Organization Admin',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Full administrative authority over organization members, roles, policies, and agents.',
        'responsibilities': [
            'Manage organization members, departments, and role assignments',
            'Configure privacy policies, compliance frameworks, and AI agents',
            'Review and export tamper-evident audit logs',
        ],
        'permissions': [
            'document.read', 'document.upload', 'document.delete', 'document.export', 'document.review',
            'agent.execute', 'agent.configure', 'agent.register', 'agent.approve',
            'privacy.analyze', 'privacy.review', 'privacy.manage_policy',
            'security.review', 'security.investigate',
            'compliance.read', 'compliance.manage',
            'org.manage_members', 'org.manage_roles', 'org.manage_departments',
            'audit.read', 'audit.export',
        ],
    },
    {
        'code': 'PRIVACY_OFFICER',
        'name': 'Privacy Officer',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Oversees privacy policies, document reviews, and compliance governance.',
        'responsibilities': [
            'Manage organization privacy policies and compliance frameworks',
            'Review held documents and approve gated agent executions',
            'Audit privacy findings and export compliance evidence',
        ],
        'permissions': [
            'document.read', 'document.export', 'document.review',
            'agent.approve',
            'privacy.analyze', 'privacy.review', 'privacy.manage_policy',
            'compliance.read', 'compliance.manage',
            'audit.read', 'audit.export',
        ],
    },
    {
        'code': 'SECURITY_ANALYST',
        'name': 'Security Analyst',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Monitors security incidents, agent executions, and audit trails.',
        'responsibilities': [
            'Investigate security incidents and anomalous access',
            'Review privacy findings and agent execution logs',
            'Monitor tamper-evident audit records',
        ],
        'permissions': [
            'document.read',
            'privacy.analyze', 'privacy.review',
            'security.review', 'security.investigate',
            'compliance.read',
            'audit.read',
        ],
    },
    {
        'code': 'DEPARTMENT_MANAGER',
        'name': 'Department Manager',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Manages documents, agent executions, and reviews within assigned departments.',
        'responsibilities': [
            'Oversee department document uploads, reads, and exports',
            'Approve department-level agent executions and document reviews',
        ],
        'permissions': [
            'document.read', 'document.upload', 'document.export', 'document.review',
            'agent.execute', 'agent.approve',
            'privacy.analyze', 'privacy.review',
            'audit.read',
        ],
    },
    {
        'code': 'STANDARD_USER',
        'name': 'Standard User',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Standard organization member able to upload, read, and run approved agents on documents.',
        'responsibilities': [
            'Upload and read authorized department documents',
            'Run privacy analysis and execute approved AI agents',
        ],
        'permissions': [
            'document.read', 'document.upload',
            'agent.execute',
            'privacy.analyze',
        ],
    },
    {
        'code': 'READ_ONLY_AUDITOR',
        'name': 'Read-Only Auditor',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Read-only access to documents, compliance records, and audit logs.',
        'responsibilities': [
            'Inspect compliance evidence and tamper-evident audit logs',
            'Review documents without modification or export',
        ],
        'permissions': [
            'document.read',
            'compliance.read',
            'audit.read',
        ],
    },
    {
        'code': 'DATA_GOVERNANCE_MANAGER',
        'name': 'Data Governance Manager',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Manages data classification, privacy policies, and compliance evidence.',
        'responsibilities': [
            'Define privacy policies and data governance standards',
            'Review and export governed documents and compliance evidence',
        ],
        'permissions': [
            'document.read', 'document.export', 'document.review',
            'privacy.analyze', 'privacy.review', 'privacy.manage_policy',
            'compliance.read', 'compliance.manage',
            'audit.read',
        ],
    },
    {
        'code': 'AI_OPERATIONS_MANAGER',
        'name': 'AI Operations Manager',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Manages AI agent registration, configuration, and operational execution.',
        'responsibilities': [
            'Register and configure AI agents and execution policies',
            'Approve and monitor AI agent executions',
        ],
        'permissions': [
            'document.read',
            'agent.execute', 'agent.configure', 'agent.register', 'agent.approve',
            'privacy.analyze',
            'audit.read',
        ],
    },
    {
        'code': 'DATA_ANALYST',
        'name': 'Data Analyst',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Analyzes documents, runs AI privacy analysis, and exports reports.',
        'responsibilities': [
            'View and upload documents for analysis',
            'Run AI privacy analysis and masking',
            'View AI findings and export reports',
        ],
        'permissions': [
            'document.read', 'document.upload', 'document.export',
            'agent.execute',
            'privacy.analyze', 'privacy.review',
            'documents.view', 'documents.upload',
            'ai.analysis.run', 'ai.findings.view',
            'privacy.masking.execute', 'reports.export',
        ],
    },
    {
        'code': 'VIEWER',
        'name': 'Viewer',
        'identity_type': Role.IdentityType.HUMAN,
        'description': 'Read-only viewer of authorized documents and AI findings.',
        'responsibilities': [
            'View authorized documents and AI privacy findings',
        ],
        'permissions': [
            'document.read',
            'documents.view',
            'ai.findings.view',
        ],
    },
    # 4 AI Agent System Roles
    {
        'code': 'AGENT_PRIVACY_ASSISTANT',
        'name': 'Agent: Privacy Assistant',
        'identity_type': Role.IdentityType.AGENT,
        'description': 'AI agent role for assisting with document privacy analysis and redaction.',
        'responsibilities': [
            'Read authorized documents within assigned scope',
            'Execute privacy analysis and redaction workflows',
        ],
        'permissions': [
            'document.read',
            'agent.execute',
            'privacy.analyze',
        ],
    },
    {
        'code': 'AGENT_DOCUMENT_ANALYST',
        'name': 'Agent: Document Analyst',
        'identity_type': Role.IdentityType.AGENT,
        'description': 'AI agent role for analyzing and reviewing document contents.',
        'responsibilities': [
            'Read and analyze authorized documents',
            'Perform automated privacy review checks',
        ],
        'permissions': [
            'document.read',
            'agent.execute',
            'privacy.analyze', 'privacy.review',
        ],
    },
    {
        'code': 'AGENT_COMPLIANCE_AUDITOR',
        'name': 'Agent: Compliance Auditor',
        'identity_type': Role.IdentityType.AGENT,
        'description': 'AI agent role for automated compliance and audit log inspection.',
        'responsibilities': [
            'Read compliance frameworks and audit records',
            'Inspect authorized documents for compliance verification',
        ],
        'permissions': [
            'document.read',
            'agent.execute',
            'compliance.read',
            'audit.read',
        ],
    },
    {
        'code': 'AGENT_SECURITY_ANALYST',
        'name': 'Agent: Security Analyst',
        'identity_type': Role.IdentityType.AGENT,
        'description': 'AI agent role for automated security review and incident triage.',
        'responsibilities': [
            'Read authorized documents and audit logs for security triage',
            'Perform automated security and privacy reviews',
        ],
        'permissions': [
            'document.read',
            'agent.execute',
            'privacy.review',
            'security.review',
            'audit.read',
        ],
    },
]


class Command(BaseCommand):
    help = 'Idempotently seed system RBAC roles, permissions, and role-permission mappings.'

    @transaction.atomic
    def handle(self, *args, **options):
        perm_map = {}
        perms_created = 0
        for code, name, category, description in PERMISSIONS:
            perm, created = Permission.objects.update_or_create(
                code=code,
                defaults={
                    'name': name,
                    'category': category,
                    'description': description,
                },
            )
            perm_map[code] = perm
            if created:
                perms_created += 1

        roles_created = 0
        mappings_created = 0
        for role_spec in SYSTEM_ROLES:
            role, created = Role.objects.update_or_create(
                organization=None,
                code=role_spec['code'],
                defaults={
                    'name': role_spec['name'],
                    'description': role_spec['description'],
                    'identity_type': role_spec['identity_type'],
                    'responsibilities': role_spec['responsibilities'],
                    'is_system': True,
                },
            )
            if created:
                roles_created += 1

            expanded_perms = set(role_spec['permissions'])
            for legacy_code in list(expanded_perms):
                expanded_perms.update(LEGACY_TO_NEW_PERMISSION_MAP.get(legacy_code, []))

            desired_perm_ids = {perm_map[p_code].id for p_code in expanded_perms}
            for p_id in desired_perm_ids:
                _, rp_created = RolePermission.objects.get_or_create(
                    role=role,
                    permission_id=p_id,
                )
                if rp_created:
                    mappings_created += 1

            # Synchronize only mappings owned by this seed specification for system roles.
            RolePermission.objects.filter(role=role).exclude(permission_id__in=desired_perm_ids).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f'RBAC seed complete: {roles_created} roles created, '
                f'{perms_created} permissions created, {mappings_created} mappings created.'
            )
        )
