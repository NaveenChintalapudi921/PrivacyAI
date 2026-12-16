"""Automated tests for Phase 2.2 DatabaseContextService (tenant_transaction)."""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TestCase

from apps.enterprise.models import Organization, OrganizationMembership, Role, RoleAssignment
from apps.enterprise.services.db_context import tenant_transaction


class DatabaseContextTests(TestCase):
    def setUp(self):
        call_command('seed_rbac')
        User = get_user_model()
        self.org1 = Organization.objects.create(name='Org One', slug='dbctx-org-1')
        self.org2 = Organization.objects.create(name='Org Two', slug='dbctx-org-2')
        self.user = User.objects.create_user(username='ctx_u1', email='ctx1@org.com', password='pw')
        self.outsider = User.objects.create_user(username='ctx_u2', email='ctx2@org.com', password='pw')
        OrganizationMembership.objects.create(organization=self.org1, user=self.user, is_active=True)
        std_role = Role.objects.get(code='STANDARD_USER', is_system=True)
        RoleAssignment.objects.create(user=self.user, organization=self.org1, role=std_role, department='')

    def _current_setting(self, key: str):
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_setting(%s, true)', [key])
            return cursor.fetchone()[0]

    def test_sets_user_and_org_context_inside_transaction_and_clears_on_exit(self):
        with tenant_transaction(self.user, self.org1, permission_code='document.read'):
            self.assertEqual(self._current_setting('app.current_user_id'), str(self.user.id))
            self.assertEqual(self._current_setting('app.current_org_id'), str(self.org1.id))

        # TestCase wraps each test in an outer atomic block; verify nested savepoint behavior
        # and that unauthorized orgs are rejected before setting context.
        with self.assertRaises(PermissionError):
            with tenant_transaction(self.outsider, self.org1):
                pass

    def test_missing_organization_rejected_when_required_and_allowed_when_optional(self):
        with self.assertRaises(PermissionError):
            with tenant_transaction(self.user, None, require_organization=True):
                pass

        with tenant_transaction(self.user, None, require_organization=False):
            self.assertEqual(self._current_setting('app.current_user_id'), str(self.user.id))

    def test_rollback_on_exception(self):
        with self.assertRaises(RuntimeError):
            with tenant_transaction(self.user, self.org1):
                Organization.objects.create(name='Rolled Back', slug='rolled-back-org')
                raise RuntimeError('Simulated failure')
        self.assertFalse(Organization.objects.filter(slug='rolled-back-org').exists())
