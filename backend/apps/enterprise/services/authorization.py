"""Centralized, fail-closed AuthorizationService for human users and AI agents."""

from dataclasses import dataclass, field
from typing import Any, Optional

from django.db.models import Q
from django.utils import timezone

from apps.enterprise.models import (
    OrganizationMembership,
    Permission,
    RoleAssignment,
    RolePermission,
)
from apps.enterprise.services import append_audit_for_user


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason_code: str
    message: str
    principal_type: str
    principal_id: str
    organization_id: Optional[str]
    permission_code: str
    role_codes: list[str] = field(default_factory=list)
    resource_id: Optional[str] = None


class AuthorizationService:
    """Centralized RBAC + policy authorization engine (fail-closed)."""

    @staticmethod
    def _deny(
        principal_type: str,
        principal_id: Any,
        organization_id: Any,
        permission_code: str,
        reason_code: str,
        message: str,
        role_codes: Optional[list[str]] = None,
        resource_id: Any = None,
        audit_user: Any = None,
        audit_org: Any = None,
    ) -> AuthorizationDecision:
        decision = AuthorizationDecision(
            allowed=False,
            reason_code=reason_code,
            message=message,
            principal_type=principal_type,
            principal_id=str(principal_id) if principal_id is not None else '',
            organization_id=str(organization_id) if organization_id is not None else None,
            permission_code=permission_code,
            role_codes=role_codes or [],
            resource_id=str(resource_id) if resource_id is not None else None,
        )
        AuthorizationService._record_audit(decision, audit_user, audit_org)
        return decision

    @staticmethod
    def _allow(
        principal_type: str,
        principal_id: Any,
        organization_id: Any,
        permission_code: str,
        role_codes: list[str],
        resource_id: Any = None,
        audit_user: Any = None,
        audit_org: Any = None,
    ) -> AuthorizationDecision:
        decision = AuthorizationDecision(
            allowed=True,
            reason_code='ALLOWED',
            message='Authorization granted.',
            principal_type=principal_type,
            principal_id=str(principal_id),
            organization_id=str(organization_id),
            permission_code=permission_code,
            role_codes=sorted(set(role_codes)),
            resource_id=str(resource_id) if resource_id is not None else None,
        )
        AuthorizationService._record_audit(decision, audit_user, audit_org)
        return decision

    @staticmethod
    def _record_audit(decision: AuthorizationDecision, user: Any, organization: Any) -> None:
        if organization is None:
            return
        try:
            ref = (
                f'document:{decision.resource_id}'
                if decision.resource_id
                else f'{decision.principal_type.lower()}:{decision.principal_id}'
            )
            raw_result = 'ALLOW' if decision.allowed else f'DENY:{decision.reason_code}'
            append_audit_for_user(
                user=user,
                organization=organization,
                event_type=f'AUTHZ_{decision.permission_code.upper()}'[:64],
                resource_reference=ref[:255],
                result=raw_result[:32],
            )
        except Exception:
            # Audit failure must never crash or grant access.
            pass

    @classmethod
    def get_active_assignments(cls, principal, organization, *, is_agent: bool = False):
        if organization is None:
            return RoleAssignment.objects.none()
        now = timezone.now()
        qs = RoleAssignment.objects.select_related('role', 'organization').filter(
            organization=organization,
            status=RoleAssignment.Status.ACTIVE,
        ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        if is_agent:
            return qs.filter(agent=principal, user__isnull=True)
        return qs.filter(user=principal, agent__isnull=True)

    @classmethod
    def get_effective_permissions(cls, assignments) -> set[str]:
        role_ids = list(assignments.values_list('role_id', flat=True))
        if not role_ids:
            return set()
        return set(
            RolePermission.objects.filter(role_id__in=role_ids).values_list('permission__code', flat=True)
        )

    @classmethod
    def get_user_effective_permissions(cls, user, organization) -> set[str]:
        """Return the set of effective permission codes for a user in an organization (fail-closed)."""
        if user is None or not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_active', False):
            return set()
        org_ok, _ = cls.check_organization_access(user, organization, is_agent=False)
        if not org_ok:
            return set()
        assignments = cls.get_active_assignments(user, organization, is_agent=False)
        return cls.get_effective_permissions(assignments)

    @classmethod
    def get_agent_effective_permissions(cls, agent, organization) -> set[str]:
        """Return the set of effective permission codes for an AI agent in an organization (fail-closed)."""
        if agent is None or not getattr(agent, 'is_active', True):
            return set()
        org_ok, _ = cls.check_organization_access(agent, organization, is_agent=True)
        if not org_ok:
            return set()
        assignments = cls.get_active_assignments(agent, organization, is_agent=True)
        return cls.get_effective_permissions(assignments)

    @classmethod
    def has_permission(cls, user_or_assignments, org_or_perm=None, permission: Optional[str] = None, resource=None) -> bool:
        """Check whether a user has a permission in an organization (fail-closed).

        Supports both:
        - ``has_permission(user, organization, permission, resource=None)``
        - Legacy ``has_permission(assignments, permission_code)``
        """
        if permission is None and isinstance(org_or_perm, str):
            # Legacy signature: has_permission(assignments, permission_code)
            permission_code = org_or_perm
            if not permission_code or not Permission.objects.filter(code=permission_code).exists():
                return False
            return permission_code in cls.get_effective_permissions(user_or_assignments)

        if not permission or not isinstance(permission, str):
            return False
        return cls.authorize_user(
            user_or_assignments,
            org_or_perm,
            permission,
            resource=resource,
        ).allowed

    @classmethod
    def check_organization_access(cls, principal, organization, *, is_agent: bool = False) -> tuple[bool, str]:
        if organization is None:
            return False, 'MISSING_ORGANIZATION'
        if is_agent:
            if getattr(principal, 'organization_id', None) != organization.id:
                return False, 'AGENT_ORGANIZATION_MISMATCH'
            return True, 'OK'
        is_member = OrganizationMembership.objects.filter(
            organization=organization,
            user=principal,
            is_active=True,
        ).exists()
        if not is_member:
            return False, 'INACTIVE_OR_MISSING_MEMBERSHIP'
        return True, 'OK'

    @classmethod
    def check_department_access(
        cls,
        assignments,
        resource_department: str,
        *,
        is_owner: bool = False,
        is_agent: bool = False,
        agent=None,
    ) -> tuple[bool, str]:
        dept = (resource_department or '').strip().lower()
        depts = {((a.department or '').strip().lower()) for a in assignments}

        if is_agent and agent is not None:
            allowed_depts = {(str(d).strip().lower()) for d in (agent.allowed_departments or []) if str(d).strip()}
            if not allowed_depts:
                return False, 'AGENT_EMPTY_ALLOWED_DEPARTMENTS'
            if not dept:
                return False, 'AGENT_UNASSIGNED_DOCUMENT_DENIED'
            if dept not in allowed_depts:
                return False, 'AGENT_DEPARTMENT_DENIED'

        if '' in depts:
            return True, 'OK'
        if not dept:
            if not is_agent and is_owner and len(depts) > 0:
                return True, 'OK'
            return False, 'UNASSIGNED_DOCUMENT_DENIED'
        if dept in depts:
            return True, 'OK'
        return False, 'DEPARTMENT_ACCESS_DENIED'

    @classmethod
    def check_classification_access(
        cls,
        classification: Optional[str],
        *,
        agent=None,
        policy=None,
    ) -> tuple[bool, str]:
        if not classification:
            return True, 'OK'
        norm = classification.strip().upper()
        if agent is not None:
            allowed = {str(c).strip().upper() for c in (agent.allowed_classifications or []) if str(c).strip()}
            if allowed and norm not in allowed:
                return False, 'AGENT_CLASSIFICATION_DENIED'
        if policy is not None:
            p_allowed = {str(c).strip().upper() for c in (policy.allowed_classifications or []) if str(c).strip()}
            if p_allowed and norm not in p_allowed:
                return False, 'POLICY_CLASSIFICATION_DENIED'
        return True, 'OK'

    @classmethod
    def check_agent_restrictions(
        cls,
        agent,
        *,
        operation: Optional[str] = None,
        classification: Optional[str] = None,
        provider: Optional[str] = None,
        purpose: Optional[str] = None,
        policy=None,
    ) -> tuple[bool, str]:
        if operation:
            allowed_ops = {str(op).strip().lower() for op in (agent.allowed_operations or []) if str(op).strip()}
            if allowed_ops and operation.strip().lower() not in allowed_ops:
                return False, 'AGENT_OPERATION_DENIED'
        if provider:
            allowed_provs = {str(p).strip().lower() for p in (agent.allowed_providers or []) if str(p).strip()}
            if allowed_provs and provider.strip().lower() not in allowed_provs:
                return False, 'AGENT_PROVIDER_DENIED'
        if purpose:
            allowed_purp = {str(p).strip().lower() for p in (agent.permitted_purposes or []) if str(p).strip()}
            if allowed_purp and purpose.strip().lower() not in allowed_purp:
                return False, 'AGENT_PURPOSE_DENIED'
        return cls.check_classification_access(classification, agent=agent, policy=policy)

    @classmethod
    def check_resource_access(
        cls,
        principal,
        organization,
        assignments,
        permission_code: str,
        resource,
        *,
        is_agent: bool = False,
        classification: Optional[str] = None,
        policy=None,
    ) -> tuple[bool, str]:
        if resource is None:
            return True, 'OK'
        res_org_id = getattr(resource, 'organization_id', None)
        if res_org_id != organization.id:
            return False, 'CROSS_ORGANIZATION_DENIED'

        is_owner = (not is_agent) and (getattr(resource, 'user_id', None) == getattr(principal, 'id', None))
        if permission_code == 'document.delete' and not is_owner:
            return False, 'OWNERSHIP_REQUIRED'

        res_dept = getattr(resource, 'department', '')
        dept_ok, dept_reason = cls.check_department_access(
            assignments,
            res_dept,
            is_owner=is_owner,
            is_agent=is_agent,
            agent=principal if is_agent else None,
        )
        if not dept_ok:
            return False, dept_reason

        return cls.check_classification_access(
            classification,
            agent=principal if is_agent else None,
            policy=policy,
        )

    @classmethod
    def authorize_delegated_action(
        cls,
        user,
        agent,
        organization,
        permission_code: str,
        *,
        task_id: str,
        delegated_permissions: Optional[set[str]] = None,
        expected_task_id: Optional[str] = None,
        expires_at=None,
        revoked: bool = False,
        resource=None,
    ) -> AuthorizationDecision:
        """Authorize a human-to-agent delegated action using the intersection of human, delegated, and agent permissions."""
        if not task_id or (expected_task_id and task_id != expected_task_id):
            return cls._deny(
                'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'DELEGATION_TASK_MISMATCH',
                'Delegation task scope does not match.',
                audit_user=user, audit_org=organization,
            )
        if revoked:
            return cls._deny(
                'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'DELEGATION_REVOKED',
                'Delegation has been revoked.',
                audit_user=user, audit_org=organization,
            )
        if expires_at is not None and expires_at <= timezone.now():
            return cls._deny(
                'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'DELEGATION_EXPIRED',
                'Delegation has expired.',
                audit_user=user, audit_org=organization,
            )

        human_decision = cls.authorize_user(user, organization, permission_code, resource=resource)
        if not human_decision.allowed:
            return human_decision

        if delegated_permissions is not None and permission_code not in delegated_permissions:
            return cls._deny(
                'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'DELEGATION_SCOPE_DENIED',
                'Permission is outside the explicitly delegated scope.',
                audit_user=user, audit_org=organization,
            )

        return cls.authorize_agent(agent, organization, permission_code, resource=resource)

    @classmethod
    def authorize_a2a_invocation(
        cls,
        caller_agent,
        receiver_agent,
        organization,
        permission_code: str,
        *,
        task_id: str,
        resource=None,
    ) -> AuthorizationDecision:
        """Independently authorize an agent-to-agent (A2A) invocation at the receiving agent."""
        if caller_agent is None or not getattr(caller_agent, 'is_active', True):
            return cls._deny(
                'AGENT', getattr(caller_agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'INACTIVE_CALLER_AGENT',
                'Calling agent must be active.',
                audit_org=organization,
            )
        caller_org_ok, caller_reason = cls.check_organization_access(caller_agent, organization, is_agent=True)
        if not caller_org_ok:
            return cls._deny(
                'AGENT', getattr(caller_agent, 'id', None), getattr(organization, 'id', None),
                permission_code, caller_reason,
                'Calling agent does not belong to the target organization.',
                audit_org=organization,
            )
        if not task_id:
            return cls._deny(
                'AGENT', getattr(receiver_agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'MISSING_TASK_ID',
                'A2A invocation requires a valid task_id.',
                audit_org=organization,
            )
        return cls.authorize_agent(receiver_agent, organization, permission_code, resource=resource)

    @classmethod
    def authorize_user(
        cls,
        user,
        organization,
        permission_code: str,
        *,
        resource=None,
        department: Optional[str] = None,
        classification: Optional[str] = None,
        policy=None,
    ) -> AuthorizationDecision:
        try:
            if user is None or not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_active', False):
                return cls._deny(
                    'HUMAN', getattr(user, 'id', None), getattr(organization, 'id', None),
                    permission_code, 'INACTIVE_OR_UNAUTHENTICATED_USER',
                    'User must be authenticated and active.',
                )
            org_ok, org_reason = cls.check_organization_access(user, organization, is_agent=False)
            if not org_ok:
                return cls._deny(
                    'HUMAN', user.id, getattr(organization, 'id', None),
                    permission_code, org_reason, 'Organization membership is missing or inactive.',
                    audit_user=user, audit_org=organization,
                )

            assignments = cls.get_active_assignments(user, organization, is_agent=False)
            role_codes = list(assignments.values_list('role__code', flat=True))
            if not role_codes:
                return cls._deny(
                    'HUMAN', user.id, organization.id, permission_code,
                    'NO_ACTIVE_ROLE_ASSIGNMENT', 'No active role assignments in organization.',
                    audit_user=user, audit_org=organization,
                )

            if not cls.has_permission(assignments, permission_code):
                return cls._deny(
                    'HUMAN', user.id, organization.id, permission_code,
                    'PERMISSION_DENIED', 'Assigned roles do not grant the requested permission.',
                    role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                    audit_user=user, audit_org=organization,
                )

            # Filter assignments that grant the specific permission for department checks.
            perm_role_ids = list(
                RolePermission.objects.filter(
                    role_id__in=assignments.values_list('role_id', flat=True),
                    permission__code=permission_code,
                ).values_list('role_id', flat=True)
            )
            matching_assignments = assignments.filter(role_id__in=perm_role_ids)

            if resource is not None:
                res_ok, res_reason = cls.check_resource_access(
                    user, organization, matching_assignments, permission_code, resource,
                    is_agent=False, classification=classification, policy=policy,
                )
                if not res_ok:
                    return cls._deny(
                        'HUMAN', user.id, organization.id, permission_code,
                        res_reason, 'Resource access denied.',
                        role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                        audit_user=user, audit_org=organization,
                    )
            elif department is not None:
                dept_ok, dept_reason = cls.check_department_access(
                    matching_assignments, department, is_owner=False, is_agent=False,
                )
                if not dept_ok:
                    return cls._deny(
                        'HUMAN', user.id, organization.id, permission_code,
                        dept_reason, 'Department access denied.',
                        role_codes=role_codes, audit_user=user, audit_org=organization,
                    )

            return cls._allow(
                'HUMAN', user.id, organization.id, permission_code,
                role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                audit_user=user, audit_org=organization,
            )
        except Exception:
            return cls._deny(
                'HUMAN', getattr(user, 'id', None), getattr(organization, 'id', None),
                permission_code, 'AUTHORIZATION_ERROR', 'Authorization failed closed.',
            )

    @classmethod
    def authorize_agent(
        cls,
        agent,
        organization,
        permission_code: str,
        *,
        resource=None,
        department: Optional[str] = None,
        operation: Optional[str] = None,
        classification: Optional[str] = None,
        provider: Optional[str] = None,
        purpose: Optional[str] = None,
        policy=None,
    ) -> AuthorizationDecision:
        try:
            if agent is None or getattr(agent, 'status', None) != 'ACTIVE':
                return cls._deny(
                    'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                    permission_code, 'INACTIVE_AGENT', 'Agent must be active.',
                )
            org_ok, org_reason = cls.check_organization_access(agent, organization, is_agent=True)
            if not org_ok:
                return cls._deny(
                    'AGENT', agent.id, getattr(organization, 'id', None),
                    permission_code, org_reason, 'Agent organization mismatch.',
                    audit_org=organization,
                )

            assignments = cls.get_active_assignments(agent, organization, is_agent=True)
            role_codes = list(assignments.values_list('role__code', flat=True))
            if not role_codes:
                return cls._deny(
                    'AGENT', agent.id, organization.id, permission_code,
                    'NO_ACTIVE_ROLE_ASSIGNMENT', 'No active role assignments for agent.',
                    audit_org=organization,
                )

            if not cls.has_permission(assignments, permission_code):
                return cls._deny(
                    'AGENT', agent.id, organization.id, permission_code,
                    'PERMISSION_DENIED', 'Agent roles do not grant the requested permission.',
                    role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                    audit_org=organization,
                )

            rest_ok, rest_reason = cls.check_agent_restrictions(
                agent, operation=operation, classification=classification,
                provider=provider, purpose=purpose, policy=policy,
            )
            if not rest_ok:
                return cls._deny(
                    'AGENT', agent.id, organization.id, permission_code,
                    rest_reason, 'Agent execution restriction denied.',
                    role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                    audit_org=organization,
                )

            perm_role_ids = list(
                RolePermission.objects.filter(
                    role_id__in=assignments.values_list('role_id', flat=True),
                    permission__code=permission_code,
                ).values_list('role_id', flat=True)
            )
            matching_assignments = assignments.filter(role_id__in=perm_role_ids)

            if resource is not None:
                res_ok, res_reason = cls.check_resource_access(
                    agent, organization, matching_assignments, permission_code, resource,
                    is_agent=True, classification=classification, policy=policy,
                )
                if not res_ok:
                    return cls._deny(
                        'AGENT', agent.id, organization.id, permission_code,
                        res_reason, 'Agent resource access denied.',
                        role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                        audit_org=organization,
                    )
            elif department is not None:
                dept_ok, dept_reason = cls.check_department_access(
                    matching_assignments, department, is_owner=False, is_agent=True, agent=agent,
                )
                if not dept_ok:
                    return cls._deny(
                        'AGENT', agent.id, organization.id, permission_code,
                        dept_reason, 'Agent department access denied.',
                        role_codes=role_codes, audit_org=organization,
                    )

            return cls._allow(
                'AGENT', agent.id, organization.id, permission_code,
                role_codes=role_codes, resource_id=getattr(resource, 'id', None),
                audit_org=organization,
            )
        except Exception:
            return cls._deny(
                'AGENT', getattr(agent, 'id', None), getattr(organization, 'id', None),
                permission_code, 'AUTHORIZATION_ERROR', 'Authorization failed closed.',
            )
