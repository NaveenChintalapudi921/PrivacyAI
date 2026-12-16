"""Phase 4 AuthorizationService comprehensive unit tests."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
from apps.enterprise.models import (
    Organization,
    OrganizationMembership,
    Role,
    RoleAssignment,
)
from apps.enterprise.services.authorization import AuthorizationService
from apps.privacy_gateway.models import RegisteredAgent


class AuthorizationServiceTests(TestCase):
    def setUp(self):
        call_command('seed_rbac')
        User = get_user_model()
        self.org1 = Organization.objects.create(name='Org One', slug='org-one')
        self.org2 = Organization.objects.create(name='Org Two', slug='org-two')

        self.user = User.objects.create_user(username='u1', email='u1@org1.com', password='pw')
        self.other_user = User.objects.create_user(username='u2', email='u2@org1.com', password='pw')
        self.superuser = User.objects.create_superuser(username='su', email='su@org1.com', password='pw')

        OrganizationMembership.objects.create(organization=self.org1, user=self.user, is_active=True)
        OrganizationMembership.objects.create(organization=self.org1, user=self.other_user, is_active=True)

        self.std_role = Role.objects.get(code='STANDARD_USER', is_system=True)
        self.admin_role = Role.objects.get(code='ORGANIZATION_ADMIN', is_system=True)
        self.agent_role = Role.objects.get(code='AGENT_PRIVACY_ASSISTANT', is_system=True)

        self.job = AIProcessingJob.objects.create(user=self.other_user, organization=self.org1)
        self.doc_fin = ProtectedDocument.objects.create(
            user=self.other_user, organization=self.org1, job=self.job,
            original_file_reference='ref1', original_filename='fin.pdf',
            file_type='pdf', file_size=100, checksum='abc', department='finance',
        )
        self.job2 = AIProcessingJob.objects.create(user=self.other_user, organization=self.org1)
        self.doc_unassigned = ProtectedDocument.objects.create(
            user=self.other_user, organization=self.org1, job=self.job2,
            original_file_reference='ref2', original_filename='un.pdf',
            file_type='pdf', file_size=100, checksum='def', department='',
        )
        self.job_org2 = AIProcessingJob.objects.create(user=self.other_user, organization=self.org2)
        self.doc_org2 = ProtectedDocument.objects.create(
            user=self.other_user, organization=self.org2, job=self.job_org2,
            original_file_reference='ref3', original_filename='o2.pdf',
            file_type='pdf', file_size=100, checksum='ghi', department='finance',
        )

        self.agent = RegisteredAgent.objects.create(
            organization=self.org1,
            owner=self.user,
            name='Bot 1',
            agent_type='PRIVACY_ASSISTANT',
            status=RegisteredAgent.Status.ACTIVE,
            allowed_operations=['read'],
            allowed_departments=['finance'],
            allowed_classifications=['INTERNAL'],
            credential_hash='pbkdf2_sha256$600000$salt$hash',
        )

    # --- Human Tests ---
    def test_01_authenticated_user_with_permission_allowed(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_fin)
        self.assertTrue(res.allowed)
        self.assertEqual(res.reason_code, 'ALLOWED')

    def test_02_user_without_permission_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'policy.manage')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'PERMISSION_DENIED')

    def test_03_suspended_assignment_denied(self):
        RoleAssignment.objects.create(
            user=self.user, organization=self.org1, role=self.std_role, status=RoleAssignment.Status.SUSPENDED
        )
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read')
        self.assertFalse(res.allowed)

    def test_04_revoked_assignment_denied(self):
        RoleAssignment.objects.create(
            user=self.user, organization=self.org1, role=self.std_role, status=RoleAssignment.Status.REVOKED
        )
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read')
        self.assertFalse(res.allowed)

    def test_05_expired_assignment_denied(self):
        ra = RoleAssignment.objects.create(
            user=self.user, organization=self.org1, role=self.std_role,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        RoleAssignment.objects.filter(pk=ra.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read')
        self.assertFalse(res.allowed)

    def test_06_missing_assignment_denied(self):
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'NO_ACTIVE_ROLE_ASSIGNMENT')

    def test_07_cross_organization_access_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.admin_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_org2)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'CROSS_ORGANIZATION_DENIED')

    def test_08_matching_department_access_allowed(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='finance')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_fin)
        self.assertTrue(res.allowed)

    def test_09_different_department_access_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='hr')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_fin)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'DEPARTMENT_ACCESS_DENIED')

    def test_10_unassigned_document_denied_for_dept_scoped_user(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='finance')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_unassigned)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'UNASSIGNED_DOCUMENT_DENIED')

    def test_11_inactive_membership_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='')
        OrganizationMembership.objects.filter(user=self.user, organization=self.org1).update(is_active=False)
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'INACTIVE_OR_MISSING_MEMBERSHIP')

    def test_12_superuser_does_not_bypass_rbac(self):
        res = AuthorizationService.authorize_user(self.superuser, self.org1, 'document.read')
        self.assertFalse(res.allowed)

    # --- Agent Tests ---
    def test_13_agent_with_correct_role_and_permission_allowed(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='finance')
        res = AuthorizationService.authorize_agent(
            self.agent, self.org1, 'document.read', resource=self.doc_fin, operation='read', classification='INTERNAL'
        )
        self.assertTrue(res.allowed)

    def test_14_agent_without_permission_denied(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='finance')
        res = AuthorizationService.authorize_agent(self.agent, self.org1, 'policy.manage')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'PERMISSION_DENIED')

    def test_15_agent_does_not_inherit_owner_permissions(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.admin_role, department='')
        res = AuthorizationService.authorize_agent(self.agent, self.org1, 'document.read', resource=self.doc_fin)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'NO_ACTIVE_ROLE_ASSIGNMENT')

    def test_16_agent_organization_mismatch_denied(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='finance')
        res = AuthorizationService.authorize_agent(self.agent, self.org2, 'document.read')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'AGENT_ORGANIZATION_MISMATCH')

    def test_17_agent_operation_restriction_enforced(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='finance')
        res = AuthorizationService.authorize_agent(
            self.agent, self.org1, 'document.read', resource=self.doc_fin, operation='export'
        )
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'AGENT_OPERATION_DENIED')

    def test_18_agent_department_restriction_enforced(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='')
        self.agent.allowed_departments = []
        self.agent.save()
        res = AuthorizationService.authorize_agent(self.agent, self.org1, 'document.read', resource=self.doc_fin)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'AGENT_EMPTY_ALLOWED_DEPARTMENTS')

    def test_19_agent_classification_restriction_enforced(self):
        RoleAssignment.objects.create(agent=self.agent, organization=self.org1, role=self.agent_role, department='finance')
        res = AuthorizationService.authorize_agent(
            self.agent, self.org1, 'document.read', resource=self.doc_fin, classification='RESTRICTED'
        )
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'AGENT_CLASSIFICATION_DENIED')

    def test_20_suspended_agent_assignment_denied(self):
        RoleAssignment.objects.create(
            agent=self.agent, organization=self.org1, role=self.agent_role,
            department='finance', status=RoleAssignment.Status.SUSPENDED,
        )
        res = AuthorizationService.authorize_agent(self.agent, self.org1, 'document.read')
        self.assertFalse(res.allowed)

    # --- Resource Tests ---
    def test_21_unauthorized_document_read_denied(self):
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.read', resource=self.doc_fin)
        self.assertFalse(res.allowed)

    def test_22_unauthorized_document_export_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.std_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.export', resource=self.doc_fin)
        self.assertFalse(res.allowed)

    def test_23_non_owner_document_deletion_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.admin_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'document.delete', resource=self.doc_fin)
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'OWNERSHIP_REQUIRED')

    def test_24_missing_organization_context_denied(self):
        res = AuthorizationService.authorize_user(self.user, None, 'document.read')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'MISSING_ORGANIZATION')

    def test_25_unknown_permission_code_denied(self):
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=self.admin_role, department='')
        res = AuthorizationService.authorize_user(self.user, self.org1, 'nonexistent.perm')
        self.assertFalse(res.allowed)
        self.assertEqual(res.reason_code, 'PERMISSION_DENIED')
