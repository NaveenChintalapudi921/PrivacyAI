import csv
import hashlib
import secrets
from datetime import timedelta

from django.db.models import Count, Avg
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.ai_engine.services.copilot import answer_privacy_question
from apps.ai_engine.models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis
from .models import (
    Organization, OrganizationMembership, PrivacyPolicy, PolicyVersion, DocumentReview,
    PolicyEvaluation, PrivacyIncident, IncidentNote, TamperEvidentAuditRecord,
    ComplianceFramework, ComplianceEvidence, DocumentCollection, DocumentFolder,
    OrganizationInvitation, DocumentVersion, DocumentTag, DocumentActivity,
    Role, RoleAssignment,
)
from .serializers import (
    OrganizationSerializer, MembershipSerializer, PolicySerializer,
    IncidentSerializer, IncidentNoteSerializer, AuditSerializer,
    ComplianceFrameworkSerializer, ComplianceEvidenceSerializer,
    CollectionSerializer, FolderSerializer,
    InvitationSerializer, DocumentVersionSerializer, DocumentActivitySerializer,
)
from .analytics import build_organization_analytics
from .services.authorization import AuthorizationService
from .permissions import IsOrganizationMember, require_permission
from .services import (
    DOCUMENT_REVIEWER_ROLES,
    DocumentReviewDecisionError,
    decide_document_review,
    get_organization,
    require_role,
    append_audit,
    verify_audit_chain,
    evaluate_policy as evaluate_policy_service,
    validate_policy_snapshot,
    serialize_document_review,
)


ADMIN_ROLES = (
    OrganizationMembership.Role.ORGANIZATION_ADMIN,
    OrganizationMembership.Role.PRIVACY_OFFICER,
)
EDIT_ROLES = ADMIN_ROLES + (
    OrganizationMembership.Role.SECURITY_ANALYST,
)
INCIDENT_EDIT_ROLES = EDIT_ROLES


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def effective_permissions(request):
    """Return the authenticated user's active organization, assigned roles, and effective permissions."""
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    org_ok, reason = AuthorizationService.check_organization_access(request.user, organization, is_agent=False)
    if not org_ok:
        return Response({'error_code': reason}, status=status.HTTP_403_FORBIDDEN)
    assignments = AuthorizationService.get_active_assignments(request.user, organization, is_agent=False)
    roles = sorted(set(assignments.values_list('role__code', flat=True)))
    permissions = sorted(AuthorizationService.get_effective_permissions(assignments))
    return Response({
        'user': {
            'id': str(request.user.id),
            'email': getattr(request.user, 'email', ''),
            'username': getattr(request.user, 'username', ''),
        },
        'organization': {
            'id': str(organization.id),
            'name': organization.name,
            'slug': organization.slug,
        },
        'roles': roles,
        'permissions': permissions,
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def organizations(request):
    memberships = request.user.enterprise_memberships.filter(is_active=True).values_list('organization_id', flat=True)
    owned = Organization.objects.filter(id__in=memberships)
    if request.method == 'GET':
        return Response({'results': OrganizationSerializer(owned, many=True).data})
    serializer = OrganizationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        organization = serializer.save()
        OrganizationMembership.objects.create(
            organization=organization,
            user=request.user,
            role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
        )
        owner_role = (
            Role.objects.filter(organization__isnull=True, code='ORGANIZATION_OWNER').first()
            or Role.objects.filter(organization__isnull=True, code='ORGANIZATION_ADMIN').first()
        )
        if owner_role is not None:
            RoleAssignment.objects.create(
                user=request.user,
                organization=organization,
                role=owner_role,
                assigned_by=request.user,
                status=RoleAssignment.Status.ACTIVE,
            )
    append_audit(request, organization, 'ORGANIZATION_CREATED', str(organization.id), 'SUCCESS')
    return Response(OrganizationSerializer(organization).data, status=status.HTTP_201_CREATED)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def memberships(request, organization_id):
    organization = get_organization(request)
    if not organization or str(organization.id) != str(organization_id):
        return Response({'error_code': 'ORGANIZATION_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'POST':
        if not AuthorizationService.has_permission(request.user, organization, 'users.create'):
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    else:
        if not AuthorizationService.has_permission(request.user, organization, 'users.view'):
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    rows = OrganizationMembership.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': MembershipSerializer(rows, many=True).data})
    serializer = MembershipSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    membership = serializer.save(organization=organization)
    append_audit(request, organization, 'MEMBERSHIP_CHANGED', str(membership.id), 'SUCCESS')
    return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def membership_detail(request, organization_id, membership_id):
    organization = get_organization(request)
    if not organization or str(organization.id) != str(organization_id):
        return Response({'error_code': 'ORGANIZATION_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'DELETE':
        if not AuthorizationService.has_permission(request.user, organization, 'users.delete'):
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    else:
        if not AuthorizationService.has_permission(request.user, organization, 'users.update'):
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    try:
        membership = OrganizationMembership.objects.get(id=membership_id, organization=organization)
    except OrganizationMembership.DoesNotExist:
        return Response({'error_code': 'MEMBERSHIP_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if membership.user_id == request.user.id and (
        request.method == 'DELETE' or 'role' in request.data or 'is_active' in request.data
    ):
        return Response(
            {'error_code': 'SELF_PRIVILEGE_ESCALATION_DENIED', 'detail': 'Users cannot modify their own role or membership status.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    if request.method == 'DELETE':
        membership.is_active = False
        membership.save(update_fields=['is_active'])
        append_audit(request, organization, 'MEMBERSHIP_REMOVED', str(membership.id), 'SUCCESS')
        return Response({'detail': 'Membership removed'})
    serializer = MembershipSerializer(membership, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    membership = serializer.save()
    append_audit(request, organization, 'MEMBERSHIP_ROLE_CHANGED', str(membership.id), 'SUCCESS')
    return Response(MembershipSerializer(membership).data)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def invitations(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = OrganizationInvitation.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': InvitationSerializer(rows, many=True).data})
    if not AuthorizationService.has_permission(request.user, organization, 'users.create'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    serializer = InvitationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    raw_token = secrets.token_urlsafe(32)
    invitation = serializer.save(
        organization=organization,
        invited_by=request.user,
        expires_at=timezone.now() + timedelta(days=7),
        token_hash=hashlib.sha256(raw_token.encode('utf-8')).hexdigest(),
    )
    append_audit(request, organization, 'INVITATION_CREATED', str(invitation.id), 'SUCCESS')
    return Response({
        'invitation': InvitationSerializer(invitation).data,
        'accept_token': raw_token,
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def accept_invitation(request):
    token = str(request.data.get('token', '')).strip()
    if not token:
        return Response({'error_code': 'INVITATION_INVALID'}, status=status.HTTP_400_BAD_REQUEST)
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    try:
        invitation = OrganizationInvitation.objects.select_for_update().get(token_hash=token_hash)
    except OrganizationInvitation.DoesNotExist:
        return Response({'error_code': 'INVITATION_INVALID'}, status=status.HTTP_404_NOT_FOUND)
    if request.user.email.lower() != invitation.invited_email.lower():
        return Response({'error_code': 'INVITATION_EMAIL_MISMATCH'}, status=status.HTTP_403_FORBIDDEN)
    membership = OrganizationMembership.objects.select_for_update().filter(
        organization=invitation.organization, user=request.user,
    ).first()
    if membership and (not membership.is_active or membership.role != invitation.role):
        return Response({'error_code': 'INVITATION_MEMBERSHIP_CONFLICT'}, status=status.HTTP_409_CONFLICT)
    if invitation.status == OrganizationInvitation.Status.ACCEPTED and membership:
        return Response(MembershipSerializer(membership).data)
    if invitation.status != OrganizationInvitation.Status.PENDING:
        return Response({'error_code': 'INVITATION_INVALID'}, status=status.HTTP_409_CONFLICT)
    if invitation.expires_at <= timezone.now():
        invitation.status = OrganizationInvitation.Status.EXPIRED
        invitation.save(update_fields=['status'])
        return Response({'error_code': 'INVITATION_EXPIRED'}, status=status.HTTP_410_GONE)
    membership, _ = OrganizationMembership.objects.get_or_create(
        organization=invitation.organization,
        user=request.user,
        defaults={'role': invitation.role},
    )
    if not membership.is_active or membership.role != invitation.role:
        return Response({'error_code': 'INVITATION_MEMBERSHIP_CONFLICT'}, status=status.HTTP_409_CONFLICT)
    invitation.status = OrganizationInvitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=['status', 'accepted_at'])
    append_audit(request, invitation.organization, 'INVITATION_ACCEPTED', str(invitation.id), 'SUCCESS')
    return Response(MembershipSerializer(membership).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def revoke_invitation(request, invitation_id):
    organization = get_organization(request)
    if not AuthorizationService.has_permission(request.user, organization, 'users.create'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    try:
        invitation = OrganizationInvitation.objects.get(id=invitation_id, organization=organization)
    except OrganizationInvitation.DoesNotExist:
        return Response({'error_code': 'INVITATION_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    invitation.status = OrganizationInvitation.Status.REVOKED
    invitation.save(update_fields=['status'])
    append_audit(request, organization, 'INVITATION_REVOKED', str(invitation.id), 'SUCCESS')
    return Response(InvitationSerializer(invitation).data)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def policies(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = PrivacyPolicy.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': PolicySerializer(rows, many=True).data})
    if not AuthorizationService.has_permission(request.user, organization, 'privacy.policies.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    serializer = PolicySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    policy = serializer.save(
        organization=organization,
        created_by=request.user,
    )
    PolicyVersion.objects.create(policy=policy, version=1, rules=policy.rules, created_by=request.user)
    append_audit(request, organization, 'POLICY_CREATED', str(policy.id), 'SUCCESS')
    return Response(PolicySerializer(policy).data, status=status.HTTP_201_CREATED)


@api_view(['PATCH', 'POST'])
@permission_classes([IsAuthenticated])
def policy_detail(request, policy_id):
    organization = get_organization(request)
    try:
        policy = PrivacyPolicy.objects.get(id=policy_id, organization=organization)
    except PrivacyPolicy.DoesNotExist:
        return Response({'error_code': 'POLICY_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if not AuthorizationService.has_permission(request.user, organization, 'privacy.policies.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    if request.method == 'PATCH':
        serializer = PolicySerializer(policy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        policy = serializer.save()
        policy.version += 1
        policy.save(update_fields=['version', 'updated_at'])
        PolicyVersion.objects.create(policy=policy, version=policy.version, rules=policy.rules, created_by=request.user)
        append_audit(request, organization, 'POLICY_UPDATED', str(policy.id), 'SUCCESS')
        return Response(PolicySerializer(policy).data)
    policy.active = not policy.active
    policy.save(update_fields=['active', 'updated_at'])
    append_audit(request, organization, 'POLICY_TOGGLED', str(policy.id), 'SUCCESS')
    return Response(PolicySerializer(policy).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def evaluate_policy(request, policy_id):
    organization = get_organization(request)
    try:
        policy = PrivacyPolicy.objects.get(id=policy_id, organization=organization, active=True)
    except PrivacyPolicy.DoesNotExist:
        return Response({'error_code': 'POLICY_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if not AuthorizationService.has_permission(request.user, organization, 'privacy.policies.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    try:
        snapshot = validate_policy_snapshot(request.data)
        outcome = evaluate_policy_service(policy, snapshot)
    except ValueError:
        return Response({'error_code': 'POLICY_SNAPSHOT_INVALID'}, status=status.HTTP_400_BAD_REQUEST)
    evaluation = PolicyEvaluation.objects.create(
        organization=organization,
        policy=policy,
        policy_version=policy.version,
        input_snapshot=snapshot,
        violations=outcome['violations'],
        result=outcome['result'],
    )
    append_audit(request, organization, 'POLICY_EVALUATED', str(evaluation.id), outcome['result'])
    return Response({
        'policy_id': str(policy.id),
        'policy_version': policy.version,
        **outcome,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def simulate_policy(request, policy_id):
    organization = get_organization(request)
    try:
        policy = PrivacyPolicy.objects.get(id=policy_id, organization=organization, active=True)
    except PrivacyPolicy.DoesNotExist:
        return Response({'error_code': 'POLICY_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if not AuthorizationService.has_permission(request.user, organization, 'privacy.policies.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    try:
        snapshot = validate_policy_snapshot(request.data)
        outcome = evaluate_policy_service(policy, snapshot)
    except ValueError:
        return Response({'error_code': 'POLICY_SNAPSHOT_INVALID'}, status=status.HTTP_400_BAD_REQUEST)
    return Response({
        'policy_id': str(policy.id),
        'policy_version': policy.version,
        'simulation': True,
        **outcome,
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def incidents(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = PrivacyIncident.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': IncidentSerializer(rows, many=True).data})
    if not AuthorizationService.has_permission(request.user, organization, 'incidents.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    serializer = IncidentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    incident = serializer.save(
        organization=organization,
        created_by=request.user,
    )
    append_audit(request, organization, 'INCIDENT_CREATED', str(incident.id), 'SUCCESS')
    return Response(IncidentSerializer(incident).data, status=status.HTTP_201_CREATED)


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def incident_detail(request, incident_id):
    organization = get_organization(request)
    try:
        incident = PrivacyIncident.objects.get(id=incident_id, organization=organization)
    except PrivacyIncident.DoesNotExist:
        return Response({'error_code': 'INCIDENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'GET':
        return Response(IncidentSerializer(incident).data)
    if not AuthorizationService.has_permission(request.user, organization, 'incidents.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    serializer = IncidentSerializer(incident, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    incident = serializer.save()
    append_audit(request, organization, 'INCIDENT_UPDATED', str(incident.id), 'SUCCESS')
    return Response(IncidentSerializer(incident).data)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def incident_notes(request, incident_id):
    organization = get_organization(request)
    try:
        incident = PrivacyIncident.objects.get(id=incident_id, organization=organization)
    except PrivacyIncident.DoesNotExist:
        return Response({'error_code': 'INCIDENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'GET':
        return Response({'results': IncidentNoteSerializer(incident.notes.all(), many=True).data})
    if not AuthorizationService.has_permission(request.user, organization, 'incidents.manage'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    serializer = IncidentNoteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    note = serializer.save(incident=incident, author=request.user)
    append_audit(request, organization, 'INCIDENT_NOTE_ADDED', str(note.id), 'SUCCESS')
    return Response(IncidentNoteSerializer(note).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def audit_records(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = TamperEvidentAuditRecord.objects.filter(organization=organization)
    event_type = request.query_params.get('event_type')
    user_id = request.query_params.get('user')
    start = request.query_params.get('start')
    end = request.query_params.get('end')
    if event_type:
        rows = rows.filter(event_type=event_type)
    if user_id:
        rows = rows.filter(user_id=user_id)
    if start:
        rows = rows.filter(timestamp__gte=start)
    if end:
        rows = rows.filter(timestamp__lte=end)
    rows = rows.order_by('-timestamp')
    if request.query_params.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="privacy-audit.csv"'
        writer = csv.writer(response)
        writer.writerow(['id', 'event_type', 'timestamp', 'resource_reference', 'result'])
        for record in rows:
            writer.writerow([record.id, record.event_type, record.timestamp.isoformat(), record.resource_reference, record.result])
        return response
    return Response({'results': AuditSerializer(rows[:200], many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def verify_audit(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    return Response(verify_audit_chain(organization))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_review_queue(request):
    organization = get_organization(request)
    if not organization or not AuthorizationService.has_permission(request.user, organization, 'document.review'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    reviews = DocumentReview.objects.filter(
        organization=organization,
    ).select_related(
        'job',
        'job__document',
        'job__document__analysis',
        'requested_by',
    )
    if request.query_params.get('status') != 'all':
        reviews = reviews.filter(status=DocumentReview.Status.PENDING)
    return Response({'results': [serialize_document_review(review) for review in reviews]})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def decide_document_review_view(request, review_id):
    organization = get_organization(request)
    if not organization or not AuthorizationService.has_permission(request.user, organization, 'document.review'):
        return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
    if not isinstance(request.data, dict):
        return Response({'error_code': 'REVIEW_DECISION_INVALID'}, status=status.HTTP_400_BAD_REQUEST)

    decision_value = request.data.get('decision')
    if not isinstance(decision_value, str):
        return Response({'error_code': 'REVIEW_DECISION_INVALID'}, status=status.HTTP_400_BAD_REQUEST)
    decision = decision_value.strip().upper()
    reason = request.data.get('reason', '')
    try:
        review = decide_document_review(
            review_id,
            organization,
            request.user,
            decision,
            reason,
        )
    except DocumentReviewDecisionError as exc:
        return Response({'error_code': exc.error_code}, status=exc.http_status)

    review = DocumentReview.objects.select_related(
        'job',
        'job__document',
        'job__document__analysis',
        'requested_by',
    ).get(id=review.id, organization=organization)
    return Response(serialize_document_review(review))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def compliance(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    if request.method == 'GET':
        frameworks = ComplianceFramework.objects.filter(organization=organization)
        evidence = ComplianceEvidence.objects.filter(organization=organization)
        return Response({
            'frameworks': ComplianceFrameworkSerializer(frameworks, many=True).data,
            'evidence': ComplianceEvidenceSerializer(evidence, many=True).data,
        })
    serializer = ComplianceEvidenceSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    evidence = serializer.save(organization=organization)
    append_audit(request, organization, 'COMPLIANCE_EVIDENCE_CREATED', str(evidence.id), 'SUCCESS')
    return Response(ComplianceEvidenceSerializer(evidence).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    jobs = AIProcessingJob.objects.filter(organization=organization)
    documents = ProtectedDocument.objects.filter(organization=organization)
    analyses = PrivacyAnalysis.objects.filter(document__organization=organization)
    incidents = PrivacyIncident.objects.filter(organization=organization)
    violations = PolicyEvaluation.objects.filter(
        organization=organization,
        result='VIOLATION',
    ).count()
    jobs_by_status = dict(jobs.values_list('status').annotate(count=Count('id')).values_list('status', 'count'))
    risk_trends = list(analyses.order_by('created_at').values('created_at', 'risk_score')[:90])
    return_trends = [
        {
            'date': item['created_at'].date().isoformat(),
            'risk': item['risk_score'],
        }
        for item in risk_trends
    ]
    return Response({
        'total_documents': documents.count(),
        'jobs_processed': jobs.filter(status='COMPLETED').count(),
        'successful_protections': documents.filter(
            job__status='COMPLETED',
            analysis__verification_status='PASSED',
        ).count(),
        'awaiting_approval': DocumentReview.objects.filter(
            organization=organization,
            status=DocumentReview.Status.PENDING,
        ).count(),
        'failed_jobs': jobs.filter(status='FAILED').count(),
        'sensitive_entities': sum(
            sum(analysis.findings_summary.values())
            if isinstance(analysis.findings_summary, dict)
            else 0
            for analysis in analyses
        ),
        'high_risk_documents': analyses.filter(risk_score__gte=75).count(),
        'active_incidents': incidents.exclude(status__in=['RESOLVED', 'CLOSED']).count(),
        'policy_violations': violations,
        'verification_failures': analyses.exclude(verification_status='PASSED').count(),
        'recent_audit': AuditSerializer(
            TamperEvidentAuditRecord.objects.filter(organization=organization).order_by('-timestamp')[:10],
            many=True,
        ).data,
        'risk_trends': return_trends,
        'job_status_breakdown': jobs_by_status,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def enterprise_analytics(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        analytics = build_organization_analytics(organization, request.query_params)
    except ValueError as exc:
        return Response({'error_code': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    if request.query_params.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="privacy-analytics.csv"'
        writer = csv.writer(response)
        writer.writerow(['metric', 'dimension', 'value'])
        for key in (
            'total_documents',
            'processed_documents',
            'successful_protections',
            'awaiting_approval',
            'failed_jobs',
            'sensitive_entities',
            'policy_violations',
            'verification_failures',
        ):
            writer.writerow([key, '', analytics[key]])
        for dimension in ('risk_distribution', 'entity_distribution', 'entity_category_distribution', 'verification_distribution'):
            for label, count in sorted(analytics[dimension].items()):
                writer.writerow([dimension, label, count])
        return response
    return Response(analytics)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def enterprise_copilot(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    question = request.data.get('question', '')
    try:
        analytics = build_organization_analytics(organization, {})
        answer = answer_privacy_question(question, analytics=analytics)
    except ValueError as exc:
        return Response({'error_code': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(answer)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def collections(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = DocumentCollection.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': CollectionSerializer(rows, many=True).data})
    serializer = CollectionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    collection = serializer.save(
        organization=organization,
        owner=request.user,
    )
    append_audit(request, organization, 'COLLECTION_CREATED', str(collection.id), 'SUCCESS')
    return Response(CollectionSerializer(collection).data, status=status.HTTP_201_CREATED)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def folders(request):
    organization = get_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    rows = DocumentFolder.objects.filter(organization=organization)
    if request.method == 'GET':
        return Response({'results': FolderSerializer(rows, many=True).data})
    serializer = FolderSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    folder = serializer.save(organization=organization)
    append_audit(request, organization, 'FOLDER_CREATED', str(folder.id), 'SUCCESS')
    return Response(FolderSerializer(folder).data, status=status.HTTP_201_CREATED)
