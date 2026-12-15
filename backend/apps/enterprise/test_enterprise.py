import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
from .models import (
    Organization, OrganizationMembership, PrivacyPolicy,
    PrivacyIncident, TamperEvidentAuditRecord, DocumentReview,
)
from .services import (
    append_audit,
    create_document_review_for_job,
    verify_audit_chain,
)


@pytest.fixture
def enterprise_client(db):
    user = get_user_model().objects.create_user(
        username='enterpriseadmin',
        email='enterpriseadmin@example.com',
        password='StrongEnterprise!923',
    )
    organization = Organization.objects.create(name='Synthetic Org', slug='synthetic-org')
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    return client, user, organization


def create_review_job(user, organization, *, violations=None, verification_status='PASSED'):
    violations = violations or ['HUMAN_REVIEW_REQUIRED']
    job = AIProcessingJob.objects.create(
        user=user,
        organization=organization,
        status=AIProcessingJob.Status.REVIEW_REQUIRED,
        policy_version=2,
    )
    document = ProtectedDocument.objects.create(
        user=user,
        organization=organization,
        job=job,
        original_file_reference='synthetic-original.txt',
        protected_file_reference='',
        original_filename='synthetic.txt',
        file_type='TXT',
        file_size=32,
        checksum='synthetic-checksum',
    )
    analysis = PrivacyAnalysis.objects.create(
        document=document,
        risk_score=82,
        risk_level='HIGH',
        findings_summary={'EMAIL': 1},
        protection_summary={'methods': ['masking']},
        verification_status=verification_status,
        report_data={
            'document_id': str(document.id),
            'job_id': str(job.id),
            'verification_status': verification_status,
            'verification': {'failed_checks': []},
            'release_status': 'REVIEW_REQUIRED',
            'policy_evaluation': {
                'result': 'VIOLATION',
                'violations': violations,
                'conflicts': [],
            },
        },
    )
    return job, document, analysis


@pytest.mark.django_db
def test_create_and_evaluate_policy(enterprise_client):
    client, user, organization = enterprise_client
    created = client.post('/api/v1/enterprise/policies/', {
        'name': 'Local-only policy',
        'description': 'Synthetic policy',
        'rules': {'require_local_only': True, 'high_risk_threshold': 75},
    }, format='json')
    assert created.status_code == status.HTTP_201_CREATED

    evaluated = client.post(
        f'/api/v1/enterprise/policies/{created.data["id"]}/evaluate/',
        {'risk_score': 80, 'privacy_mode': 'SANITIZED_CLOUD', 'verification_status': 'PASSED'},
        format='json',
    )
    assert evaluated.status_code == status.HTTP_200_OK
    assert 'HIGH_RISK_REQUIRES_REVIEW' in evaluated.data['violations']
    assert 'LOCAL_ONLY_REQUIRED' in evaluated.data['violations']


@pytest.mark.django_db
def test_cross_tenant_incident_isolation(enterprise_client):
    client, user, organization = enterprise_client
    incident = client.post('/api/v1/enterprise/incidents/', {
        'title': 'Synthetic incident',
        'description': 'Synthetic evidence only',
        'severity': 'MEDIUM',
        'status': 'OPEN',
        'evidence_references': [],
    }, format='json')
    assert incident.status_code == status.HTTP_201_CREATED

    outsider = get_user_model().objects.create_user(
        username='otherenterprise',
        email='otherenterprise@example.com',
        password='StrongOther!923',
    )
    other_org = Organization.objects.create(name='Other Org', slug='other-org')
    OrganizationMembership.objects.create(
        organization=other_org,
        user=outsider,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    outsider_client = APIClient()
    outsider_client.force_authenticate(outsider)
    outsider_client.credentials(HTTP_X_ORGANIZATION_ID=str(other_org.id))
    blocked = outsider_client.get(f'/api/v1/enterprise/incidents/{incident.data["id"]}/')
    assert blocked.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_audit_chain_verify_and_tamper_detection(enterprise_client):
    client, user, organization = enterprise_client
    append_audit(
        type('Request', (), {'user': user})(),
        organization,
        'DOCUMENT_UPLOADED',
        'synthetic-resource',
        'SUCCESS',
    )
    append_audit(
        type('Request', (), {'user': user})(),
        organization,
        'DOCUMENT_ACCESSED',
        'synthetic-resource',
        'SUCCESS',
    )
    assert verify_audit_chain(organization)['verified'] is True

    record = TamperEvidentAuditRecord.objects.filter(organization=organization).order_by('timestamp').first()
    record.resource_reference = 'tampered-resource'
    record.save(update_fields=['resource_reference'])
    result = verify_audit_chain(organization)
    assert result['verified'] is False
    assert str(record.id) in result['tampered_record_ids']


@pytest.mark.django_db
def test_audit_chain_remains_ordered_when_clock_timestamps_tie(enterprise_client, monkeypatch):
    from datetime import datetime, timezone as datetime_timezone

    _, user, organization = enterprise_client
    fixed_timestamp = datetime(2026, 1, 1, tzinfo=datetime_timezone.utc)
    monkeypatch.setattr('apps.enterprise.services.timezone.now', lambda: fixed_timestamp)
    request = type('Request', (), {'user': user})()
    append_audit(request, organization, 'SYNTHETIC_EVENT_ONE', 'synthetic-one', 'SUCCESS')
    append_audit(request, organization, 'SYNTHETIC_EVENT_TWO', 'synthetic-two', 'SUCCESS')

    records = list(
        TamperEvidentAuditRecord.objects.filter(organization=organization).order_by('timestamp', 'id')
    )
    assert records[1].timestamp > records[0].timestamp
    assert verify_audit_chain(organization)['verified'] is True


@pytest.mark.django_db
def test_rbac_denies_standard_user_policy_creation(db):
    user = get_user_model().objects.create_user(
        username='standardenterprise',
        email='standardenterprise@example.com',
        password='StrongStandard!923',
    )
    organization = Organization.objects.create(name='Standard Org', slug='standard-org')
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    response = client.post('/api/v1/enterprise/policies/', {
        'name': 'Unauthorized policy',
        'rules': {},
    }, format='json')
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_rbac_denies_standard_user_policy_evaluation_and_incident_changes(enterprise_client):
    admin_client, _, organization = enterprise_client
    policy = admin_client.post('/api/v1/enterprise/policies/', {
        'name': 'Role protected policy',
        'rules': {'require_local_only': True},
    }, format='json')
    incident = admin_client.post('/api/v1/enterprise/incidents/', {
        'title': 'Role protected incident',
        'description': 'Synthetic incident',
        'severity': 'LOW',
        'status': 'OPEN',
        'evidence_references': [],
    }, format='json')
    assert policy.status_code == status.HTTP_201_CREATED
    assert incident.status_code == status.HTTP_201_CREATED

    standard_user = get_user_model().objects.create_user(
        username='rolelimiteduser',
        email='rolelimiteduser@example.com',
        password='StrongRoleLimited!923',
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=standard_user,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    client = APIClient()
    client.force_authenticate(standard_user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))

    evaluate = client.post(
        f'/api/v1/enterprise/policies/{policy.data["id"]}/evaluate/',
        {'risk_score': 10, 'privacy_mode': 'LOCAL_ONLY', 'verification_status': 'PASSED'},
        format='json',
    )
    create_incident = client.post('/api/v1/enterprise/incidents/', {
        'title': 'Unauthorized incident',
        'description': 'Must be rejected',
        'severity': 'LOW',
        'status': 'OPEN',
        'evidence_references': [],
    }, format='json')
    update_incident = client.patch(
        f'/api/v1/enterprise/incidents/{incident.data["id"]}/',
        {'status': 'RESOLVED'},
        format='json',
    )
    add_note = client.post(
        f'/api/v1/enterprise/incidents/{incident.data["id"]}/notes/',
        {'note': 'Unauthorized note'},
        format='json',
    )

    assert evaluate.status_code == status.HTTP_403_FORBIDDEN
    assert create_incident.status_code == status.HTTP_403_FORBIDDEN
    assert update_incident.status_code == status.HTTP_403_FORBIDDEN
    assert add_note.status_code == status.HTTP_403_FORBIDDEN
    assert client.get(f'/api/v1/enterprise/incidents/{incident.data["id"]}/').status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_invitation_accept_expire_revoke(enterprise_client):
    client, user, organization = enterprise_client
    invite = client.post('/api/v1/enterprise/invitations/', {
        'invited_email': 'invited.synthetic@example.com',
        'role': 'STANDARD_USER',
    }, format='json')
    assert invite.status_code == status.HTTP_201_CREATED
    token = invite.data['accept_token']
    invited = get_user_model().objects.create_user(
        username='invitedsynthetic',
        email='invited.synthetic@example.com',
        password='StrongInvited!923',
    )
    invited_client = APIClient()
    invited_client.force_authenticate(invited)
    accepted = invited_client.post('/api/v1/enterprise/invitations/accept/', {'token': token}, format='json')
    assert accepted.status_code == status.HTTP_200_OK
    assert accepted.data['role'] == 'STANDARD_USER'

    revoke_invite = client.post('/api/v1/enterprise/invitations/', {
        'invited_email': 'revoke.synthetic@example.com',
        'role': 'READ_ONLY_AUDITOR',
    }, format='json')
    invitation_id = revoke_invite.data['invitation']['id']
    revoked = client.post(f'/api/v1/enterprise/invitations/{invitation_id}/revoke/', {}, format='json')
    assert revoked.status_code == status.HTTP_200_OK
    assert revoked.data['status'] == 'REVOKED'


@pytest.mark.django_db
@pytest.mark.parametrize('existing_role,is_active', [('STANDARD_USER', True), ('PRIVACY_OFFICER', False)])
def test_invitation_does_not_replace_existing_role_or_reactivate_membership(enterprise_client, existing_role, is_active):
    client, _, organization = enterprise_client
    invited = get_user_model().objects.create_user(username='synthetic-existing-invitee', email='existing-invitee@example.test')
    membership = OrganizationMembership.objects.create(
        organization=organization, user=invited, role=existing_role, is_active=is_active,
    )
    invitation = client.post('/api/v1/enterprise/invitations/', {
        'invited_email': invited.email, 'role': 'PRIVACY_OFFICER',
    }, format='json')
    invited_client = APIClient()
    invited_client.force_authenticate(invited)
    response = invited_client.post('/api/v1/enterprise/invitations/accept/', {
        'token': invitation.data['accept_token'],
    }, format='json')
    assert response.status_code == 409
    assert response.data['error_code'] == 'INVITATION_MEMBERSHIP_CONFLICT'
    membership.refresh_from_db()
    assert membership.role == existing_role and membership.is_active == is_active


@pytest.mark.django_db
def test_verified_review_hold_creates_one_audited_request(enterprise_client):
    _, user, organization = enterprise_client
    job, _, analysis = create_review_job(user, organization)

    first = create_document_review_for_job(job.id, separation_of_duties_required=True)
    second = create_document_review_for_job(job.id, separation_of_duties_required=True)

    assert first is not None
    assert second.id == first.id
    assert first.status == DocumentReview.Status.PENDING
    assert first.policy_hold_codes == ['HUMAN_REVIEW_REQUIRED']
    assert first.separation_of_duties_required is True
    analysis.refresh_from_db()
    assert analysis.report_data['approval']['status'] == 'PENDING'
    assert TamperEvidentAuditRecord.objects.filter(
        organization=organization,
        event_type='DOCUMENT_REVIEW_REQUESTED',
    ).count() == 1


@pytest.mark.django_db
def test_review_queue_and_decisions_are_role_and_tenant_scoped(enterprise_client):
    _, requester, organization = enterprise_client
    job, _, _ = create_review_job(requester, organization)
    review = create_document_review_for_job(job.id)

    reviewer_response = enterprise_client[0].get('/api/v1/enterprise/reviews/')
    assert reviewer_response.status_code == status.HTTP_200_OK
    queued = reviewer_response.data['results'][0]
    assert queued['id'] == str(review.id)
    assert queued['entity_summary'] == {'EMAIL': 1}
    assert 'original_filename' not in queued
    assert 'protected_file_reference' not in queued

    standard_user = get_user_model().objects.create_user(
        username='reviewstandard',
        email='reviewstandard@example.com',
        password='StrongReviewStandard!923',
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=standard_user,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    standard_client = APIClient()
    standard_client.force_authenticate(standard_user)
    standard_client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    assert standard_client.get('/api/v1/enterprise/reviews/').status_code == status.HTTP_403_FORBIDDEN
    assert standard_client.post(
        f'/api/v1/enterprise/reviews/{review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    ).status_code == status.HTTP_403_FORBIDDEN

    other_admin = get_user_model().objects.create_user(
        username='reviewotheradmin',
        email='reviewotheradmin@example.com',
        password='StrongReviewOther!923',
    )
    other_organization = Organization.objects.create(name='Other Review Org', slug='other-review-org')
    OrganizationMembership.objects.create(
        organization=other_organization,
        user=other_admin,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )
    other_client = APIClient()
    other_client.force_authenticate(other_admin)
    other_client.credentials(HTTP_X_ORGANIZATION_ID=str(other_organization.id))
    assert other_client.get('/api/v1/enterprise/reviews/').data['results'] == []
    assert other_client.post(
        f'/api/v1/enterprise/reviews/{review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    ).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_approval_releases_only_verified_review_hold(enterprise_client, tmp_path):
    client, user, organization = enterprise_client
    job, document, analysis = create_review_job(user, organization)
    protected_file = tmp_path / 'protected-output.txt'
    protected_file.write_text('Synthetic protected output', encoding='utf-8')
    document.protected_file_reference = str(protected_file)
    document.save(update_fields=['protected_file_reference'])
    review = create_document_review_for_job(job.id)

    response = client.post(
        f'/api/v1/enterprise/reviews/{review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data['status'] == DocumentReview.Status.APPROVED
    assert response.data['reviewer_id'] == str(user.id)
    assert response.data['decided_at']
    job.refresh_from_db()
    analysis.refresh_from_db()
    assert job.status == AIProcessingJob.Status.COMPLETED
    assert analysis.report_data['release_status'] == 'READY'
    assert analysis.report_data['policy_evaluation']['result'] == 'VIOLATION'
    assert client.get(
        f'/api/v1/ai/documents/{document.id}/download/',
    ).status_code == status.HTTP_200_OK
    restoration = client.post(
        f'/api/v1/ai/documents/{document.id}/restore/',
        {'placeholder': '[EMAIL_001]'},
        format='json',
    )
    assert restoration.status_code == status.HTTP_409_CONFLICT
    assert restoration.data['error_code'] == 'MAPPING_RESTORE_BLOCKED'
    assert verify_audit_chain(organization)['verified'] is True


@pytest.mark.django_db
def test_rejection_requires_reason_and_keeps_download_blocked(enterprise_client, tmp_path):
    client, user, organization = enterprise_client
    job, document, analysis = create_review_job(user, organization)
    protected_file = tmp_path / 'protected-output.txt'
    protected_file.write_text('Synthetic protected output', encoding='utf-8')
    document.protected_file_reference = str(protected_file)
    document.save(update_fields=['protected_file_reference'])
    review = create_document_review_for_job(job.id)
    url = f'/api/v1/enterprise/reviews/{review.id}/decision/'

    missing_reason = client.post(url, {'decision': 'REJECTED'}, format='json')
    assert missing_reason.status_code == status.HTTP_400_BAD_REQUEST
    assert missing_reason.data['error_code'] == 'REVIEW_REASON_REQUIRED'

    rejected = client.post(
        url,
        {'decision': 'REJECTED', 'reason': 'Synthetic review declined.'},
        format='json',
    )
    assert rejected.status_code == status.HTTP_200_OK
    assert rejected.data['status'] == DocumentReview.Status.REJECTED
    assert rejected.data['decision_reason'] == 'Synthetic review declined.'
    job.refresh_from_db()
    analysis.refresh_from_db()
    assert job.status == AIProcessingJob.Status.REVIEW_REQUIRED
    assert analysis.report_data['release_status'] == 'REJECTED'
    assert client.post(
        url,
        {'decision': 'APPROVED'},
        format='json',
    ).status_code == status.HTTP_409_CONFLICT
    assert client.get(
        f'/api/v1/ai/documents/{document.id}/download/',
    ).status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_separation_of_duties_and_hard_policy_holds_fail_closed(enterprise_client):
    client, requester, organization = enterprise_client
    job, _, _ = create_review_job(requester, organization)
    review = create_document_review_for_job(job.id, separation_of_duties_required=True)
    own_approval = client.post(
        f'/api/v1/enterprise/reviews/{review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    )
    assert own_approval.status_code == status.HTTP_403_FORBIDDEN
    assert own_approval.data['error_code'] == 'REQUESTER_CANNOT_APPROVE'

    privacy_officer = get_user_model().objects.create_user(
        username='reviewofficer',
        email='reviewofficer@example.com',
        password='StrongReviewOfficer!923',
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=privacy_officer,
        role=OrganizationMembership.Role.PRIVACY_OFFICER,
    )
    officer_client = APIClient()
    officer_client.force_authenticate(privacy_officer)
    officer_client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    assert officer_client.post(
        f'/api/v1/enterprise/reviews/{review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    ).status_code == status.HTTP_200_OK

    blocked_job, _, _ = create_review_job(
        requester,
        organization,
        violations=['BLOCKED_ENTITY_TYPE_PRESENT'],
    )
    assert create_document_review_for_job(blocked_job.id) is None
    blocked_review = DocumentReview.objects.create(
        organization=organization,
        job=blocked_job,
        requested_by=requester,
        policy_hold_codes=['BLOCKED_ENTITY_TYPE_PRESENT'],
    )
    blocked_approval = officer_client.post(
        f'/api/v1/enterprise/reviews/{blocked_review.id}/decision/',
        {'decision': 'APPROVED'},
        format='json',
    )
    assert blocked_approval.status_code == status.HTTP_409_CONFLICT
    assert blocked_approval.data['error_code'] == 'REVIEW_NOT_ELIGIBLE'


@pytest.mark.django_db
def test_failed_verification_never_creates_approval_request(enterprise_client):
    _, user, organization = enterprise_client
    job, _, _ = create_review_job(
        user,
        organization,
        verification_status='REVIEW_REQUIRED',
    )

    assert create_document_review_for_job(job.id) is None
    assert not DocumentReview.objects.filter(job=job).exists()


@pytest.mark.django_db
def test_separation_of_duties_is_a_valid_restrictively_merged_policy_rule(enterprise_client):
    client, _, _ = enterprise_client
    response = client.post('/api/v1/enterprise/policies/', {
        'name': 'Separated review policy',
        'rules': {
            'require_human_review': True,
            'require_separation_of_duties': True,
        },
    }, format='json')

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data['rules']['require_separation_of_duties'] is True


@pytest.mark.django_db
def test_organization_analytics_reports_real_review_and_job_counts(enterprise_client):
    client, user, organization = enterprise_client
    pending_job, _, _ = create_review_job(user, organization)
    create_document_review_for_job(pending_job.id)

    completed_job = AIProcessingJob.objects.create(
        user=user,
        organization=organization,
        status=AIProcessingJob.Status.COMPLETED,
    )
    completed_document = ProtectedDocument.objects.create(
        user=user,
        organization=organization,
        job=completed_job,
        original_file_reference='synthetic-completed-original.txt',
        protected_file_reference='synthetic-completed-protected.txt',
        original_filename='synthetic-completed.txt',
        file_type='TXT',
        file_size=20,
        checksum='synthetic-completed-checksum',
    )
    PrivacyAnalysis.objects.create(
        document=completed_document,
        risk_score=15,
        risk_level='LOW',
        findings_summary={},
        protection_summary={'methods': ['masking']},
        verification_status='PASSED',
        report_data={
            'risk_band': 'LOW',
            'findings': [],
            'entity_summary': {},
            'verification_status': 'PASSED',
            'release_status': 'READY',
            'policy_evaluation': {'result': 'COMPLIANT', 'violations': []},
        },
    )
    AIProcessingJob.objects.create(
        user=user,
        organization=organization,
        status=AIProcessingJob.Status.FAILED,
    )

    response = client.get('/api/v1/enterprise/analytics/')

    assert response.status_code == status.HTTP_200_OK
    assert response.data['awaiting_approval'] == 1
    assert response.data['successful_protections'] == 1
    assert response.data['failed_jobs'] == 1
    assert response.data['policy_violations'] == 1
