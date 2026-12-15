import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
from .models import Organization, OrganizationMembership, PolicyEvaluation, PrivacyPolicy


@pytest.fixture
def phase5_enterprise_context(db):
    user = get_user_model().objects.create_user(
        username='phase5analytics',
        email='phase5analytics@example.test',
        password='StrongPhaseFive!934',
    )
    organization = Organization.objects.create(name='Phase Five Org', slug='phase-five-org')
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    return client, user, organization


@pytest.mark.django_db
def test_analytics_filters_are_tenant_scoped_and_never_return_report_values(phase5_enterprise_context):
    client, user, organization = phase5_enterprise_context
    job = AIProcessingJob.objects.create(
        user=user,
        organization=organization,
        status=AIProcessingJob.Status.COMPLETED,
    )
    document = ProtectedDocument.objects.create(
        user=user,
        organization=organization,
        job=job,
        original_file_reference='synthetic-original',
        original_filename='synthetic.txt',
        file_type='TXT',
        file_size=20,
        checksum='synthetic-checksum',
    )
    PrivacyAnalysis.objects.create(
        document=document,
        risk_score=88,
        risk_level='Critical',
        findings_summary={'EMAIL': 1},
        protection_summary={},
        verification_status='PASSED',
        report_data={
            'risk_band': 'CRITICAL',
            'findings': [{
                'entity_type': 'EMAIL',
                'sensitivity_category': 'personal',
                'detected_text_or_safe_reference': '[EMAIL_001]',
                'sensitive_value': 'PHASE5_SYNTHETIC_CANARY',
            }],
        },
    )

    response = client.get(
        '/api/v1/enterprise/analytics/',
        {'risk_level': 'CRITICAL', 'entity_category': 'personal'},
    )
    assert response.status_code == 200
    assert response.data['selected_analyses'] == 1
    assert response.data['sensitive_entities'] == 1
    assert response.data['entity_distribution'] == {'EMAIL': 1}
    assert response.data['filters_applied']['risk_level'] == 'CRITICAL'
    assert b'PHASE5_SYNTHETIC_CANARY' not in response.content

    export = client.get('/api/v1/enterprise/analytics/?export=csv')
    assert export.status_code == 200
    assert b'PHASE5_SYNTHETIC_CANARY' not in export.content

    other_organization = Organization.objects.create(name='Unrelated Org', slug='unrelated-org')
    client.credentials(HTTP_X_ORGANIZATION_ID=str(other_organization.id))
    forged_header = client.get('/api/v1/enterprise/analytics/')
    assert forged_header.status_code == 400
    assert forged_header.data['error_code'] == 'ORGANIZATION_REQUIRED'


@pytest.mark.django_db
def test_policy_simulation_is_non_persistent_and_role_protected(phase5_enterprise_context):
    client, user, organization = phase5_enterprise_context
    policy = PrivacyPolicy.objects.create(
        organization=organization,
        name='Simulation only',
        rules={'require_local_only': True},
        created_by=user,
    )
    snapshot = {
        'risk_score': 20,
        'privacy_mode': 'LOCAL_ONLY',
        'verification_status': 'PASSED',
    }

    response = client.post(
        f'/api/v1/enterprise/policies/{policy.id}/simulate/',
        snapshot,
        format='json',
    )
    assert response.status_code == 200
    assert response.data['simulation'] is True
    assert PolicyEvaluation.objects.filter(policy=policy).count() == 0

    reader = get_user_model().objects.create_user(
        username='phase5reader',
        email='phase5reader@example.test',
        password='StrongPhaseFive!934',
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=reader,
        role=OrganizationMembership.Role.READ_ONLY_AUDITOR,
    )
    reader_client = APIClient()
    reader_client.force_authenticate(reader)
    reader_client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    denied = reader_client.post(
        f'/api/v1/enterprise/policies/{policy.id}/simulate/',
        snapshot,
        format='json',
    )
    assert denied.status_code == 403
