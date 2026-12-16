"""Comprehensive RBAC security, API enforcement, and tenant-isolation tests."""

from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
from apps.enterprise import views as enterprise_views
from apps.enterprise.models import (
    Organization,
    OrganizationMembership,
    Role,
    RoleAssignment,
)
from apps.enterprise.services.authorization import AuthorizationService
from apps.privacy_gateway.models import RegisteredAgent

User = get_user_model()


class CompleteRBACTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_rbac')

    def setUp(self):
        self.factory = APIRequestFactory()
        self.org1 = Organization.objects.create(name='Acme Corp', slug='acme-corp')
        self.org2 = Organization.objects.create(name='Globex Corp', slug='globex-corp')

        self.owner = User.objects.create_user(
            username='owner', email='owner@acme.test', password='Password123!'
        )
        self.admin = User.objects.create_user(
            username='admin', email='admin@acme.test', password='Password123!'
        )
        self.analyst = User.objects.create_user(
            username='analyst', email='analyst@acme.test', password='Password123!'
        )
        self.viewer = User.objects.create_user(
            username='viewer', email='viewer@acme.test', password='Password123!'
        )
        self.outsider = User.objects.create_user(
            username='outsider', email='outsider@globex.test', password='Password123!'
        )

        self.m_owner = OrganizationMembership.objects.create(
            organization=self.org1, user=self.owner, role=OrganizationMembership.Role.ORGANIZATION_ADMIN
        )
        self.m_admin = OrganizationMembership.objects.create(
            organization=self.org1, user=self.admin, role=OrganizationMembership.Role.ORGANIZATION_ADMIN
        )
        self.m_analyst = OrganizationMembership.objects.create(
            organization=self.org1, user=self.analyst, role=OrganizationMembership.Role.SECURITY_ANALYST
        )
        self.m_viewer = OrganizationMembership.objects.create(
            organization=self.org1, user=self.viewer, role=OrganizationMembership.Role.STANDARD_USER
        )
        self.m_outsider = OrganizationMembership.objects.create(
            organization=self.org2, user=self.outsider, role=OrganizationMembership.Role.ORGANIZATION_ADMIN
        )

        RoleAssignment.objects.create(
            user=self.owner,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='ORGANIZATION_OWNER'),
            assigned_by=self.owner,
        )
        RoleAssignment.objects.create(
            user=self.admin,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='ORGANIZATION_ADMIN'),
            assigned_by=self.owner,
        )
        self.analyst_assignment = RoleAssignment.objects.create(
            user=self.analyst,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='DATA_ANALYST'),
            assigned_by=self.owner,
        )
        RoleAssignment.objects.create(
            user=self.viewer,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='VIEWER'),
            assigned_by=self.owner,
        )
        RoleAssignment.objects.create(
            user=self.outsider,
            organization=self.org2,
            role=Role.objects.get(organization__isnull=True, code='ORGANIZATION_OWNER'),
            assigned_by=self.outsider,
        )

        job1 = AIProcessingJob.objects.create(user=self.owner)
        job2 = AIProcessingJob.objects.create(user=self.outsider)
        self.doc_org1 = ProtectedDocument.objects.create(
            user=self.owner,
            organization=self.org1,
            job=job1,
            original_filename='acme_report.pdf',
            file_size=1024,
            department='',
        )
        self.doc_org2 = ProtectedDocument.objects.create(
            user=self.outsider,
            organization=self.org2,
            job=job2,
            original_filename='globex_secret.pdf',
            file_size=1024,
            department='',
        )

    def test_unauthenticated_api_access_denied(self):
        request = self.factory.get('/api/enterprise/permissions/me/')
        res = enterprise_views.effective_permissions(request)
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_missing_organization_membership_denied(self):
        self.assertFalse(AuthorizationService.has_permission(self.outsider, self.org1, 'documents.view'))
        self.assertEqual(AuthorizationService.get_user_effective_permissions(self.outsider, self.org1), set())

    def test_suspended_membership_denied(self):
        self.m_viewer.is_active = False
        self.m_viewer.save(update_fields=['is_active'])
        self.assertFalse(AuthorizationService.has_permission(self.viewer, self.org1, 'documents.view'))
        self.assertEqual(AuthorizationService.get_user_effective_permissions(self.viewer, self.org1), set())

    def test_viewer_permissions(self):
        self.assertTrue(AuthorizationService.has_permission(self.viewer, self.org1, 'documents.view'))
        self.assertTrue(AuthorizationService.has_permission(self.viewer, self.org1, 'ai.findings.view'))
        self.assertFalse(AuthorizationService.has_permission(self.viewer, self.org1, 'documents.upload'))
        self.assertFalse(AuthorizationService.has_permission(self.viewer, self.org1, 'users.create'))

    def test_analyst_permissions(self):
        self.assertTrue(AuthorizationService.has_permission(self.analyst, self.org1, 'documents.view'))
        self.assertTrue(AuthorizationService.has_permission(self.analyst, self.org1, 'documents.upload'))
        self.assertTrue(AuthorizationService.has_permission(self.analyst, self.org1, 'ai.analysis.run'))
        self.assertFalse(AuthorizationService.has_permission(self.analyst, self.org1, 'roles.assign'))

    def test_admin_and_owner_permissions(self):
        self.assertTrue(AuthorizationService.has_permission(self.admin, self.org1, 'users.create'))
        self.assertTrue(AuthorizationService.has_permission(self.admin, self.org1, 'roles.assign'))
        self.assertTrue(AuthorizationService.has_permission(self.owner, self.org1, 'permissions.manage'))
        self.assertTrue(AuthorizationService.has_permission(self.owner, self.org1, 'audit.logs.view'))

    def test_cross_tenant_document_and_api_access_denied(self):
        self.assertFalse(
            AuthorizationService.has_permission(self.owner, self.org1, 'documents.view', resource=self.doc_org2)
        )
        request = self.factory.get(
            f'/api/enterprise/organizations/{self.org1.id}/memberships/',
            HTTP_X_ORGANIZATION_ID=str(self.org1.id),
        )
        force_authenticate(request, user=self.outsider)
        res = enterprise_views.memberships(request, organization_id=self.org1.id)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_self_privilege_escalation_blocked(self):
        request = self.factory.patch(
            f'/api/enterprise/organizations/{self.org1.id}/memberships/{self.m_admin.id}/',
            data={'role': 'ORGANIZATION_ADMIN', 'is_active': False},
            format='json',
            HTTP_X_ORGANIZATION_ID=str(self.org1.id),
        )
        force_authenticate(request, user=self.admin)
        res = enterprise_views.membership_detail(
            request, organization_id=self.org1.id, membership_id=self.m_admin.id
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data.get('error_code'), 'SELF_PRIVILEGE_ESCALATION_DENIED')

    def test_unauthorized_role_assignment_blocked(self):
        request = self.factory.post(
            f'/api/enterprise/organizations/{self.org1.id}/memberships/',
            data={'user': str(self.outsider.id), 'role': 'ORGANIZATION_ADMIN'},
            format='json',
            HTTP_X_ORGANIZATION_ID=str(self.org1.id),
        )
        force_authenticate(request, user=self.viewer)
        res = enterprise_views.memberships(request, organization_id=self.org1.id)
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_permission_revocation(self):
        self.assertTrue(AuthorizationService.has_permission(self.analyst, self.org1, 'ai.analysis.run'))
        self.analyst_assignment.status = RoleAssignment.Status.REVOKED
        self.analyst_assignment.save(update_fields=['status'])
        self.assertFalse(AuthorizationService.has_permission(self.analyst, self.org1, 'ai.analysis.run'))

    def test_effective_permissions_endpoint_and_org_switching(self):
        request = self.factory.get(
            '/api/enterprise/permissions/me/',
            HTTP_X_ORGANIZATION_ID=str(self.org1.id),
        )
        force_authenticate(request, user=self.viewer)
        res = enterprise_views.effective_permissions(request)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['organization']['id'], str(self.org1.id))
        self.assertIn('VIEWER', res.data['roles'])
        self.assertIn('documents.view', res.data['permissions'])
        self.assertNotIn('users.create', res.data['permissions'])

        # Switching to org2 where viewer has no membership must fail closed
        request2 = self.factory.get(
            '/api/enterprise/permissions/me/',
            HTTP_X_ORGANIZATION_ID=str(self.org2.id),
        )
        force_authenticate(request2, user=self.viewer)
        res2 = enterprise_views.effective_permissions(request2)
        self.assertIn(res2.status_code, (status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN))

    def test_organization_creation_assigns_owner_role(self):
        request = self.factory.post(
            '/api/enterprise/organizations/',
            data={'name': 'NewCo', 'slug': 'newco-test'},
            format='json',
        )
        force_authenticate(request, user=self.viewer)
        res = enterprise_views.organizations(request)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        new_org = Organization.objects.get(slug='newco-test')
        self.assertTrue(
            RoleAssignment.objects.filter(
                user=self.viewer,
                organization=new_org,
                role__code='ORGANIZATION_OWNER',
                status=RoleAssignment.Status.ACTIVE,
            ).exists()
        )

    def test_agent_effective_permissions_and_a2a_and_delegation(self):
        agent1 = RegisteredAgent.objects.create(
            organization=self.org1,
            owner=self.owner,
            name='Privacy Assistant',
            allowed_departments=['finance'],
        )
        agent2 = RegisteredAgent.objects.create(
            organization=self.org1,
            owner=self.owner,
            name='Security Agent',
            allowed_departments=['finance'],
        )
        RoleAssignment.objects.create(
            agent=agent1,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='AGENT_PRIVACY_ASSISTANT'),
            assigned_by=self.owner,
        )
        RoleAssignment.objects.create(
            agent=agent2,
            organization=self.org1,
            role=Role.objects.get(organization__isnull=True, code='AGENT_SECURITY_ANALYST'),
            assigned_by=self.owner,
        )

        perms = AuthorizationService.get_agent_effective_permissions(agent1, self.org1)
        self.assertIn('documents.view', perms)
        self.assertNotIn('roles.assign', perms)

        # Delegation: valid
        res = AuthorizationService.authorize_delegated_action(
            self.owner, agent1, self.org1, 'ai.analysis.run',
            task_id='task-1', expected_task_id='task-1',
            delegated_permissions={'ai.analysis.run'},
        )
        self.assertTrue(res.allowed)

        # Delegation: expired
        res_exp = AuthorizationService.authorize_delegated_action(
            self.owner, agent1, self.org1, 'ai.analysis.run',
            task_id='task-1', expected_task_id='task-1',
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.assertFalse(res_exp.allowed)
        self.assertEqual(res_exp.reason_code, 'DELEGATION_EXPIRED')

        # Delegation: revoked
        res_rev = AuthorizationService.authorize_delegated_action(
            self.owner, agent1, self.org1, 'ai.analysis.run',
            task_id='task-1', expected_task_id='task-1',
            revoked=True,
        )
        self.assertFalse(res_rev.allowed)
        self.assertEqual(res_rev.reason_code, 'DELEGATION_REVOKED')

        # A2A: valid
        a2a_ok = AuthorizationService.authorize_a2a_invocation(
            agent1, agent2, self.org1, 'security.review', task_id='task-1'
        )
        self.assertTrue(a2a_ok.allowed)

        # A2A: unauthorized permission
        a2a_deny = AuthorizationService.authorize_a2a_invocation(
            agent1, agent2, self.org1, 'roles.assign', task_id='task-1'
        )
        self.assertFalse(a2a_deny.allowed)
