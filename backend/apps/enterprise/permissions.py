"""Reusable DRF permission classes backed by AuthorizationService."""

from rest_framework.permissions import BasePermission

from apps.enterprise.services import get_organization
from apps.enterprise.services.authorization import AuthorizationService


def _resolve_request_organization(request, view=None):
    """Resolve the active organization from request or URL kwargs."""
    org = get_organization(request)
    if org is not None:
        return org
    if view is not None and hasattr(view, 'kwargs'):
        org_id = view.kwargs.get('organization_id')
        if org_id:
            from apps.enterprise.models import Organization
            return Organization.objects.filter(id=org_id).first()
    return None


class IsOrganizationMember(BasePermission):
    """Require an authenticated, active user with an active OrganizationMembership."""

    message = 'Active organization membership is required.'

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated or not getattr(user, 'is_active', False):
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        ok, _ = AuthorizationService.check_organization_access(user, org, is_agent=False)
        return ok


class HasOrganizationPermission(BasePermission):
    """Require a specific permission in the active organization via AuthorizationService."""

    message = 'You do not have permission to perform this action in this organization.'

    def __init__(self, permission_code: str | None = None):
        self.permission_code = permission_code

    def _get_permission_code(self, view):
        if self.permission_code:
            return self.permission_code
        return getattr(view, 'required_permission', None) or getattr(view, 'permission_required', None)

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated or not getattr(user, 'is_active', False):
            return False
        perm_code = self._get_permission_code(view)
        if not perm_code:
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        return AuthorizationService.has_permission(user, org, perm_code)


class HasResourcePermission(HasOrganizationPermission):
    """Require organization-level and object-level permission via AuthorizationService."""

    def has_object_permission(self, request, view, obj):
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated or not getattr(user, 'is_active', False):
            return False
        perm_code = self._get_permission_code(view)
        if not perm_code:
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        return AuthorizationService.has_permission(user, org, perm_code, resource=obj)


def require_permission(permission_code: str):
    """Helper to create a HasOrganizationPermission class bound to a permission code for @permission_classes."""

    class _BoundPermission(HasOrganizationPermission):
        def __init__(self):
            super().__init__(permission_code=permission_code)

    _BoundPermission.__name__ = f'HasPermission_{permission_code.replace(".", "_")}'
    return _BoundPermission


class IsAuthorizedAgent(BasePermission):
    """Require an active RegisteredAgent attached to request.agent in the active organization."""

    message = 'Active, organization-scoped agent identity is required.'

    def has_permission(self, request, view):
        agent = getattr(request, 'agent', None)
        if not agent or not getattr(agent, 'is_active', False):
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        ok, _ = AuthorizationService.check_organization_access(agent, org, is_agent=True)
        return ok


class HasAgentPermission(BasePermission):
    """Require an active RegisteredAgent with a specific permission in the active organization."""

    message = 'Agent does not have permission to perform this action.'

    def __init__(self, permission_code: str | None = None):
        self.permission_code = permission_code

    def _get_permission_code(self, view):
        return self.permission_code or getattr(view, 'required_agent_permission', None) or getattr(view, 'required_permission', None)

    def has_permission(self, request, view):
        agent = getattr(request, 'agent', None)
        perm_code = self._get_permission_code(view)
        if not agent or not perm_code:
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        return AuthorizationService.authorize_agent(agent, org, perm_code).allowed


class HasDelegatedPermission(BasePermission):
    """Require both an authorized human user and an authorized agent for delegated execution."""

    message = 'Delegated permission denied.'

    def __init__(self, permission_code: str | None = None):
        self.permission_code = permission_code

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        agent = getattr(request, 'agent', None)
        perm_code = self.permission_code or getattr(view, 'required_permission', None)
        if not user or not agent or not perm_code:
            return False
        org = _resolve_request_organization(request, view)
        if org is None:
            return False
        task_id = str(request.headers.get('X-Task-ID', '') or getattr(view, 'kwargs', {}).get('task_id', '') or 'default')
        return AuthorizationService.authorize_delegated_action(
            user, agent, org, perm_code, task_id=task_id
        ).allowed
