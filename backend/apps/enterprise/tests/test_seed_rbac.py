"""Phase 2 RBAC seed command tests."""

from django.core.management import call_command
from django.test import TestCase

from apps.enterprise.management.commands.seed_rbac import PERMISSIONS, SYSTEM_ROLES
from apps.enterprise.models import Organization, Permission, Role, RolePermission


class SeedRBACTests(TestCase):
    def test_seed_rbac_creates_all_roles_permissions_and_mappings(self):
        call_command('seed_rbac')

        system_roles = Role.objects.filter(organization__isnull=True, is_system=True)
        self.assertEqual(system_roles.count(), 12)
        self.assertEqual(system_roles.filter(identity_type=Role.IdentityType.HUMAN).count(), 8)
        self.assertEqual(system_roles.filter(identity_type=Role.IdentityType.AGENT).count(), 4)

        for spec in SYSTEM_ROLES:
            role = system_roles.get(code=spec['code'])
            self.assertEqual(role.identity_type, spec['identity_type'])
            self.assertIsInstance(role.responsibilities, list)
            self.assertGreater(len(role.responsibilities), 0)
            mapped_codes = set(
                RolePermission.objects.filter(role=role).values_list('permission__code', flat=True)
            )
            self.assertEqual(mapped_codes, set(spec['permissions']))

        self.assertEqual(Permission.objects.count(), len(PERMISSIONS))
        for code, _, _, _ in PERMISSIONS:
            self.assertTrue(Permission.objects.filter(code=code).exists())

    def test_agent_roles_do_not_receive_human_admin_permissions(self):
        call_command('seed_rbac')
        forbidden_for_agents = {
            'org.manage_members',
            'org.manage_roles',
            'org.manage_departments',
            'agent.register',
            'agent.configure',
            'agent.approve',
            'document.delete',
            'privacy.manage_policy',
            'compliance.manage',
        }
        agent_roles = Role.objects.filter(is_system=True, identity_type=Role.IdentityType.AGENT)
        for role in agent_roles:
            mapped_codes = set(
                RolePermission.objects.filter(role=role).values_list('permission__code', flat=True)
            )
            self.assertTrue(mapped_codes.isdisjoint(forbidden_for_agents))

    def test_seed_rbac_is_idempotent_and_preserves_custom_roles(self):
        org = Organization.objects.create(name='Custom Org', slug='custom-org')
        custom_role = Role.objects.create(
            organization=org,
            code='CUSTOM_ROLE',
            name='Custom Role',
            identity_type=Role.IdentityType.HUMAN,
            is_system=False,
        )
        custom_perm = Permission.objects.create(
            code='custom.action',
            name='Custom Action',
            category='CUSTOM',
        )
        RolePermission.objects.create(role=custom_role, permission=custom_perm)

        call_command('seed_rbac')
        first_counts = (Role.objects.count(), Permission.objects.count(), RolePermission.objects.count())

        call_command('seed_rbac')
        second_counts = (Role.objects.count(), Permission.objects.count(), RolePermission.objects.count())

        self.assertEqual(first_counts, second_counts)
        self.assertTrue(Role.objects.filter(id=custom_role.id, name='Custom Role').exists())
        self.assertTrue(RolePermission.objects.filter(role=custom_role, permission=custom_perm).exists())
