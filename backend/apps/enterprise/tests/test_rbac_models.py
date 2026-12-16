"""Phase 1 RBAC model and database integrity tests."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.enterprise.models import (
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RoleAssignment,
    RolePermission,
)
from apps.privacy_gateway.models import RegisteredAgent


class RBACModelTests(TestCase):
    def _setup_org_and_user(self, suffix='1'):
        User = get_user_model()
        user = User.objects.create_user(
            username=f'user{suffix}',
            email=f'user{suffix}@example.com',
            password='strong-password-123',
        )
        org = Organization.objects.create(name=f'Org {suffix}', slug=f'org-{suffix}')
        OrganizationMembership.objects.create(organization=org, user=user, is_active=True)
        return org, user

    def _setup_agent(self, org, owner, name='Agent 1'):
        return RegisteredAgent.objects.create(
            organization=org,
            owner=owner,
            name=name,
            credential_hash='pbkdf2_sha256$600000$salt$hash',
        )

    def test_role_creation(self):
        role = Role.objects.create(code='PRIVACY_OFFICER', name='Privacy Officer', is_system=True)
        self.assertIsNotNone(role.id)

    def test_system_role_uniqueness(self):
        Role.objects.create(code='SYS_ROLE', name='System Role', is_system=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Role.objects.create(code='SYS_ROLE', name='Dup System Role', is_system=True)

    def test_organization_role_uniqueness(self):
        org, _ = self._setup_org_and_user('orgrole')
        Role.objects.create(organization=org, code='CUSTOM_ANALYST', name='Custom Analyst')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Role.objects.create(organization=org, code='CUSTOM_ANALYST', name='Dup Org Role')

    def test_permission_uniqueness(self):
        Permission.objects.create(code='document.read', name='Read Document', category='DOCUMENT')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Permission.objects.create(code='document.read', name='Dup', category='DOCUMENT')

    def test_role_permission_duplicate_prevention(self):
        role = Role.objects.create(code='AUDITOR', name='Auditor', is_system=True)
        perm = Permission.objects.create(code='audit.read', name='Read Audit', category='AUDIT')
        RolePermission.objects.create(role=role, permission=perm)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RolePermission.objects.create(role=role, permission=perm)

    def test_role_assignment_xor_constraint(self):
        org, user = self._setup_org_and_user('xor')
        agent = self._setup_agent(org, user)
        role = Role.objects.create(code='BOTH_ROLE', name='Both', identity_type=Role.IdentityType.BOTH, is_system=True)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoleAssignment.objects.bulk_create([RoleAssignment(organization=org, role=role)])

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoleAssignment.objects.bulk_create([RoleAssignment(organization=org, user=user, agent=agent, role=role)])

    def test_duplicate_human_role_assignment_prevention(self):
        org, user = self._setup_org_and_user('duphuman')
        role = Role.objects.create(code='H_ROLE', name='Human', identity_type=Role.IdentityType.HUMAN, is_system=True)
        RoleAssignment.objects.create(organization=org, user=user, role=role, department='finance')
        with self.assertRaises((IntegrityError, ValidationError)):
            with transaction.atomic():
                RoleAssignment.objects.create(organization=org, user=user, role=role, department='finance')

    def test_duplicate_agent_role_assignment_prevention(self):
        org, user = self._setup_org_and_user('dupagent')
        agent = self._setup_agent(org, user)
        role = Role.objects.create(code='A_ROLE', name='Agent', identity_type=Role.IdentityType.AGENT, is_system=True)
        RoleAssignment.objects.create(organization=org, agent=agent, role=role, department='finance')
        with self.assertRaises((IntegrityError, ValidationError)):
            with transaction.atomic():
                RoleAssignment.objects.create(organization=org, agent=agent, role=role, department='finance')

    def test_human_identity_type_compatibility(self):
        org, user = self._setup_org_and_user('hid')
        agent_role = Role.objects.create(code='AGENT_ONLY', name='Agent Only', identity_type=Role.IdentityType.AGENT, is_system=True)
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(organization=org, user=user, role=agent_role)

    def test_agent_identity_type_compatibility(self):
        org, user = self._setup_org_and_user('aid')
        agent = self._setup_agent(org, user)
        human_role = Role.objects.create(code='HUMAN_ONLY', name='Human Only', identity_type=Role.IdentityType.HUMAN, is_system=True)
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(organization=org, agent=agent, role=human_role)

    def test_role_organization_compatibility(self):
        org1, user1 = self._setup_org_and_user('org1')
        org2, _ = self._setup_org_and_user('org2')
        org2_role = Role.objects.create(organization=org2, code='ORG2_ROLE', name='Org2 Role')
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(organization=org1, user=user1, role=org2_role)

    def test_active_organization_membership_validation(self):
        org, user = self._setup_org_and_user('inactive')
        OrganizationMembership.objects.filter(organization=org, user=user).update(is_active=False)
        role = Role.objects.create(code='STD_USER', name='Standard User', is_system=True)
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(organization=org, user=user, role=role)

    def test_agent_organization_compatibility(self):
        org1, user1 = self._setup_org_and_user('agorg1')
        org2, _ = self._setup_org_and_user('agorg2')
        agent = self._setup_agent(org1, user1)
        agent_role = Role.objects.create(code='AG_ROLE', name='Agent Role', identity_type=Role.IdentityType.AGENT, is_system=True)
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(organization=org2, agent=agent, role=agent_role)

    def test_expired_role_assignment_handling(self):
        org, user = self._setup_org_and_user('exp')
        role = Role.objects.create(code='EXP_ROLE', name='Exp Role', is_system=True)
        with self.assertRaises(ValidationError):
            RoleAssignment.objects.create(
                organization=org,
                user=user,
                role=role,
                expires_at=timezone.now() - timedelta(minutes=5),
            )
