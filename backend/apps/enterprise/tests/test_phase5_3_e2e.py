"""Phase 5.3 end-to-end agent execution and LLM context security validation tests."""

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
from apps.enterprise.models import (
    Organization,
    OrganizationMembership,
    Role,
    RoleAssignment,
)
from apps.enterprise.services.authorization import AuthorizationService
from apps.privacy_gateway.models import RegisteredAgent
from apps.privacy_gateway.runtime import GatewayError, _resolve_and_authorize_documents


class Phase53EndToEndTests(TestCase):
    def setUp(self):
        call_command('seed_rbac')
        User = get_user_model()
        self.org = Organization.objects.create(name='PrivacyShield AI', slug='privacyshield-ai-test')
        self.other_org = Organization.objects.create(name='Other Org', slug='other-org-test')
        self.admin = User.objects.create_user(username='adm', email='adm@ps.ai', password='pw')
        OrganizationMembership.objects.create(
            organization=self.org, user=self.admin, role='ORGANIZATION_ADMIN', department='', is_active=True
        )
        admin_role = Role.objects.get(code='ORGANIZATION_ADMIN', is_system=True)
        agent_role = Role.objects.get(code='AGENT_PRIVACY_ASSISTANT', is_system=True)
        RoleAssignment.objects.create(user=self.admin, organization=self.org, role=admin_role, department='')

        self.hr_agent = RegisteredAgent.objects.create(
            organization=self.org,
            owner=self.admin,
            name='HR Assistant',
            agent_type='PRIVACY_ASSISTANT',
            status=RegisteredAgent.Status.ACTIVE,
            allowed_operations=['INSPECT', 'SUMMARIZE'],
            allowed_departments=['hr'],
            credential_hash=make_password('secret-key-1234567890'),
        )
        RoleAssignment.objects.create(agent=self.hr_agent, organization=self.org, role=agent_role, department='')

        self.empty_agent = RegisteredAgent.objects.create(
            organization=self.org,
            owner=self.admin,
            name='Empty Dept Agent',
            agent_type='PRIVACY_ASSISTANT',
            status=RegisteredAgent.Status.ACTIVE,
            allowed_operations=['INSPECT'],
            allowed_departments=[],
            credential_hash=make_password('secret-key-1234567890'),
        )
        RoleAssignment.objects.create(agent=self.empty_agent, organization=self.org, role=agent_role, department='')

        j_hr = AIProcessingJob.objects.create(user=self.admin, organization=self.org)
        self.doc_hr = ProtectedDocument.objects.create(
            user=self.admin, organization=self.org, job=j_hr,
            original_file_reference='r_hr', original_filename='hr_emp.pdf',
            file_type='pdf', file_size=100, checksum='c_hr', department='hr',
        )
        j_fin = AIProcessingJob.objects.create(user=self.admin, organization=self.org)
        self.doc_fin = ProtectedDocument.objects.create(
            user=self.admin, organization=self.org, job=j_fin,
            original_file_reference='r_fin', original_filename='fin.pdf',
            file_type='pdf', file_size=100, checksum='c_fin', department='finance',
        )
        j_un = AIProcessingJob.objects.create(user=self.admin, organization=self.org)
        self.doc_unassigned = ProtectedDocument.objects.create(
            user=self.admin, organization=self.org, job=j_un,
            original_file_reference='r_un', original_filename='un.pdf',
            file_type='pdf', file_size=100, checksum='c_un', department='',
        )
        j_other = AIProcessingJob.objects.create(user=self.admin, organization=self.other_org)
        self.doc_other_org = ProtectedDocument.objects.create(
            user=self.admin, organization=self.other_org, job=j_other,
            original_file_reference='r_o', original_filename='o.pdf',
            file_type='pdf', file_size=100, checksum='c_o', department='hr',
        )

    def test_hr_assistant_allows_hr_and_denies_finance_unassigned_and_cross_org(self):
        docs = _resolve_and_authorize_documents(
            self.admin, self.org, self.hr_agent,
            {'document_ids': [self.doc_hr.id], 'operation': 'INSPECT'},
        )
        self.assertEqual([d.id for d in docs], [self.doc_hr.id])

        with self.assertRaises(GatewayError) as ctx_fin:
            _resolve_and_authorize_documents(
                self.admin, self.org, self.hr_agent,
                {'document_ids': [self.doc_fin.id], 'operation': 'INSPECT'},
            )
        self.assertEqual(ctx_fin.exception.detail['error_code'], 'AGENT_DEPARTMENT_DENIED')

        with self.assertRaises(GatewayError) as ctx_un:
            _resolve_and_authorize_documents(
                self.admin, self.org, self.hr_agent,
                {'document_ids': [self.doc_unassigned.id], 'operation': 'INSPECT'},
            )
        self.assertEqual(ctx_un.exception.detail['error_code'], 'AGENT_UNASSIGNED_DOCUMENT_DENIED')

        with self.assertRaises(GatewayError):
            _resolve_and_authorize_documents(
                self.admin, self.org, self.hr_agent,
                {'document_ids': [self.doc_other_org.id], 'operation': 'INSPECT'},
            )

    def test_empty_allowed_departments_agent_denied(self):
        with self.assertRaises(GatewayError) as ctx:
            _resolve_and_authorize_documents(
                self.admin, self.org, self.empty_agent,
                {'document_ids': [self.doc_hr.id], 'operation': 'INSPECT'},
            )
        self.assertEqual(ctx.exception.detail['error_code'], 'AGENT_EMPTY_ALLOWED_DEPARTMENTS')
