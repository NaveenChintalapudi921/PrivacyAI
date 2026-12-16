"""Phase 5 end-to-end security integration tests for document and agent execution."""

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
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
from apps.privacy_gateway.models import RegisteredAgent
from apps.privacy_gateway.runtime import GatewayError, _resolve_and_authorize_documents


class Phase5IntegrationTests(TestCase):
    def setUp(self):
        call_command('seed_rbac')
        User = get_user_model()
        self.org = Organization.objects.create(name='Acme', slug='acme')
        self.fin_user = User.objects.create_user(username='fin', email='fin@acme.com', password='pw')
        self.hr_user = User.objects.create_user(username='hr', email='hr@acme.com', password='pw')
        self.auditor = User.objects.create_user(username='aud', email='aud@acme.com', password='pw')

        OrganizationMembership.objects.create(organization=self.org, user=self.fin_user, role='STANDARD_USER', department='finance', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.hr_user, role='STANDARD_USER', department='hr', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.auditor, role='READ_ONLY_AUDITOR', department='', is_active=True)

        std_role = Role.objects.get(code='STANDARD_USER', is_system=True)
        aud_role = Role.objects.get(code='READ_ONLY_AUDITOR', is_system=True)
        agent_role = Role.objects.get(code='AGENT_PRIVACY_ASSISTANT', is_system=True)

        RoleAssignment.objects.create(user=self.fin_user, organization=self.org, role=std_role, department='finance')
        RoleAssignment.objects.create(user=self.hr_user, organization=self.org, role=std_role, department='hr')
        RoleAssignment.objects.create(user=self.auditor, organization=self.org, role=aud_role, department='')

        job1 = AIProcessingJob.objects.create(user=self.fin_user, organization=self.org)
        self.doc_fin = ProtectedDocument.objects.create(
            user=self.fin_user, organization=self.org, job=job1,
            original_file_reference='r1', original_filename='fin.pdf',
            file_type='pdf', file_size=100, checksum='c1', department='finance',
        )
        job2 = AIProcessingJob.objects.create(user=self.hr_user, organization=self.org)
        self.doc_hr = ProtectedDocument.objects.create(
            user=self.hr_user, organization=self.org, job=job2,
            original_file_reference='r2', original_filename='hr.pdf',
            file_type='pdf', file_size=100, checksum='c2', department='hr',
        )

        self.agent = RegisteredAgent.objects.create(
            organization=self.org,
            owner=self.fin_user,
            name='Fin Bot',
            agent_type='PRIVACY_ASSISTANT',
            status=RegisteredAgent.Status.ACTIVE,
            allowed_operations=['read'],
            allowed_departments=['finance'],
            credential_hash=make_password('secret-key-1234567890'),
        )
        RoleAssignment.objects.create(agent=self.agent, organization=self.org, role=agent_role, department='finance')

    def test_document_list_department_isolation(self):
        client = APIClient()
        client.force_authenticate(user=self.fin_user)
        resp = client.get(reverse('ai_document_list'), HTTP_X_ORGANIZATION_ID=str(self.org.id))
        self.assertEqual(resp.status_code, 200)
        ids = [d['id'] for d in resp.data['results']]
        self.assertIn(str(self.doc_fin.id), ids)
        self.assertNotIn(str(self.doc_hr.id), ids)

    def test_document_detail_denies_cross_department(self):
        client = APIClient()
        client.force_authenticate(user=self.fin_user)
        resp = client.get(reverse('ai_document_detail', args=[self.doc_hr.id]), HTTP_X_ORGANIZATION_ID=str(self.org.id))
        self.assertEqual(resp.status_code, 403)

    def test_multidoc_agent_execution_intersection_enforced(self):
        docs = _resolve_and_authorize_documents(
            self.fin_user, self.org, self.agent,
            {'document_ids': [self.doc_fin.id], 'operation': 'read'},
        )
        self.assertEqual([d.id for d in docs], [self.doc_fin.id])

        with self.assertRaises(GatewayError):
            _resolve_and_authorize_documents(
                self.fin_user, self.org, self.agent,
                {'document_ids': [self.doc_fin.id, self.doc_hr.id], 'operation': 'read'},
            )

        with self.assertRaises(GatewayError):
            _resolve_and_authorize_documents(
                self.auditor, self.org, self.agent,
                {'document_ids': [self.doc_fin.id], 'operation': 'read'},
            )
