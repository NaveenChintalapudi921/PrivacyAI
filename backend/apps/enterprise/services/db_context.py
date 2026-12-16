"""Reusable transaction-local PostgreSQL context service for authenticated Django requests and workers."""

from contextlib import contextmanager
from typing import Optional

from django.db import connection, transaction

from apps.enterprise.services.authorization import AuthorizationService


@contextmanager
def tenant_transaction(
    user,
    organization=None,
    *,
    permission_code: Optional[str] = None,
    require_organization: bool = True,
):
    """Execute database operations inside a transaction with validated PostgreSQL session context."""
    if user is None or not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_active', False):
        raise PermissionError('Authenticated active user is required.')

    if organization is None:
        if require_organization:
            raise PermissionError('Organization context is required.')
    else:
        org_ok, reason = AuthorizationService.check_organization_access(user, organization, is_agent=False)
        if not org_ok:
            raise PermissionError(f'Organization access denied: {reason}')
        if permission_code:
            decision = AuthorizationService.authorize_user(user, organization, permission_code)
            if not decision.allowed:
                raise PermissionError(f'Permission denied: {decision.reason_code}')

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('app.current_user_id', %s, true)", [str(user.id)])
            if organization is not None:
                cursor.execute("SELECT set_config('app.current_org_id', %s, true)", [str(organization.id)])
        yield
