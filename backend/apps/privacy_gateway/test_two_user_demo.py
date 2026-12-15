import os
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.ai_engine.models import ProtectedDocument
from apps.ai_engine.storage import PrivateStorageError, read_private_file
from apps.enterprise.models import Organization, OrganizationMembership
from apps.enterprise.services import verify_audit_chain
from .models import AgentExecution, AgentPolicy
from .providers import ProviderFailure
from .test_default_agents import provision, run_task
from .test_gateway import gateway


@pytest.fixture
def demo_users(gateway):
    identities = {
        uuid.uuid4().hex: {
            'id': str(uuid.uuid4()), 'email': f'{name}@example.test',
            'email_confirmed_at': '2026-01-01T00:00:00Z', 'user_metadata': {'username': name},
        } for name in ('synthetic-requester', 'synthetic-reviewer')
    }
    clients = []
    with patch('apps.accounts.authentication.get_supabase_user', side_effect=identities.__getitem__):
        for (token, identity), role in zip(identities.items(), ('STANDARD_USER', 'PRIVACY_OFFICER')):
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}', HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
            profile = client.get('/api/v1/auth/me/')
            assert profile.status_code == 200
            user = get_user_model().objects.get(supabase_user_id=identity['id'])
            invitation = gateway['client'].post('/api/v1/enterprise/invitations/', {
                'invited_email': user.email, 'role': role,
            }, format='json')
            assert invitation.status_code == 201
            body = {'token': invitation.data['accept_token']}
            accepted = client.post('/api/v1/enterprise/invitations/accept/', body, format='json')
            assert accepted.status_code == 200 and accepted.data['role'] == role
            assert client.post('/api/v1/enterprise/invitations/accept/', body, format='json').status_code == 200
            assert OrganizationMembership.objects.filter(user=user, organization=gateway['org']).count() == 1
            clients.append((client, user))
        OrganizationMembership.objects.filter(organization=gateway['org']).update(department='finance')
        yield clients


@pytest.mark.django_db
@pytest.mark.parametrize('operation', ['INSPECT', 'SUMMARIZE'])
@pytest.mark.parametrize('profile_index', range(5))
def test_two_user_demo_approval_resume_report_and_audit(gateway, demo_users, operation, profile_index):
    (requester, user_a), (reviewer, user_b) = demo_users
    prepared = requester.post('/api/v1/ai/demo-documents/', {}, format='json')
    assert prepared.status_code == 200, prepared.data
    assert len(prepared.data['results']) == 5
    document = ProtectedDocument.objects.get(pk=prepared.data['results'][profile_index]['document']['id'])
    document.department = 'finance'
    document.save(update_fields=['department'])
    assert read_private_file(document.original_file_reference, user_a)
    assert requester.post('/api/v1/ai/demo-documents/', {}, format='json').status_code == 200
    assert ProtectedDocument.objects.filter(user=user_a, organization=gateway['org']).count() == 5
    assert all(item['document'] is None for item in reviewer.get('/api/v1/ai/demo-documents/').data['results'])
    assert reviewer.get(f'/api/v1/ai/documents/{document.id}/download/').status_code == 404
    profile = provision(requester).data['results'][profile_index]
    task = next(item for item in profile['tasks'] if item['operation'] == operation)
    AgentPolicy.objects.filter(organization=gateway['org']).update(require_approval=True)
    real_model = os.getenv('PRIVACYSHIELD_TEST_REAL_MODEL') == '1'
    with patch('apps.privacy_gateway.runtime.forward_local', return_value='A protected synthetic document was reviewed.') as model:
        if real_model:
            from .providers import forward_local
            model.side_effect = forward_local
        response = run_task(requester, profile['agent'], task, document)
        assert response.status_code == 202, response.data
        execution = AgentExecution.objects.get(pk=response.data['id'])
        assert execution.state == 'WAITING_FOR_APPROVAL'
        model.assert_not_called()
        assert execution.summary['approval_reasons']
        approval_url = f'/api/v1/agent-approvals/{execution.approval.id}/'
        decision_url = f'{approval_url}decision/'
        for client in (requester, reviewer):
            detail = client.get(approval_url)
            assert detail.status_code == 200
            assert detail.data['agent_name'] == profile['agent']['name']
            assert detail.data['document_name'] == document.original_filename
            assert detail.data['response_text'] == ''
            assert detail.data['approval']['id'] in {
                item['approval']['id'] for item in client.get('/api/v1/agent-approvals/').data['results']
            }
        body = {'decision': 'APPROVED', 'reason': 'Reviewed synthetic protected report.'}
        assert requester.post(decision_url, body, format='json').status_code == 403
        assert reviewer.post(decision_url, {**body, 'reason': 'short'}, format='json').status_code == 400
        OrganizationMembership.objects.filter(user=user_b, organization=gateway['org']).update(is_active=False)
        assert reviewer.post(decision_url, body, format='json').status_code == 403
        OrganizationMembership.objects.filter(user=user_b, organization=gateway['org']).update(is_active=True)
        assert reviewer.post(decision_url, body, format='json').status_code == 200
        assert reviewer.post(decision_url, body, format='json').status_code == 409
        execution.refresh_from_db()
        assert execution.state == 'WAITING_FOR_APPROVAL'
        assert requester.get(approval_url).data['approval']['status'] == 'APPROVED'
        resumed = requester.post(f'/api/v1/default-executions/{execution.id}/resume/', {}, format='json')
        assert resumed.status_code == 200
        execution.refresh_from_db()
        assert execution.state == 'COMPLETED', execution.error_code
        assert execution.summary['verification_status'] == 'PASSED'
        assert execution.messages.exists()
        if operation == 'SUMMARIZE':
            assert model.call_count == 1
            assert requester.get(f'/api/v1/agent-executions/{execution.id}/').data['response_text']
            assert reviewer.get(f'/api/v1/agent-executions/{execution.id}/').data['response_text'] == ''
        else:
            model.assert_not_called()
        own_audit = requester.get('/api/v1/agent-audit/')
        assert own_audit.status_code == 200
        assert any(item['resource_reference'] == f'agent-execution:{execution.id}' for item in own_audit.data['results'])
        assert verify_audit_chain(gateway['org'])['verified']


@pytest.mark.django_db
@pytest.mark.parametrize('outcome', ['REJECTED', 'EXPIRED', 'PROVIDER_UNAVAILABLE'])
def test_demo_denials_and_truthful_provider_failure(gateway, demo_users, outcome):
    (requester, user_a), (reviewer, _) = demo_users
    document_data = requester.post('/api/v1/ai/demo-documents/', {}, format='json').data['results'][0]['document']
    document = ProtectedDocument.objects.get(pk=document_data['id'])
    document.department = 'finance'
    document.save(update_fields=['department'])
    profile = provision(requester).data['results'][0]
    task = next(item for item in profile['tasks'] if item['operation'] == 'SUMMARIZE')
    AgentPolicy.objects.filter(organization=gateway['org']).update(require_approval=True)
    result = run_task(requester, profile['agent'], task, document)
    execution = AgentExecution.objects.get(pk=result.data['id'])
    approval = execution.approval
    other_org = Organization.objects.create(name='Other demo tenant', slug='other-demo-tenant')
    outsider = get_user_model().objects.create_user(username='other-demo-reviewer', email='other-demo@example.test')
    OrganizationMembership.objects.create(organization=other_org, user=outsider, role='PRIVACY_OFFICER')
    outside_client = APIClient()
    outside_client.force_authenticate(outsider)
    outside_client.credentials(HTTP_X_ORGANIZATION_ID=str(other_org.id))
    approval_url = f'/api/v1/agent-approvals/{approval.id}/'
    body = {'decision': 'APPROVED', 'reason': 'Reviewed the synthetic report.'}
    assert outside_client.get(approval_url).status_code == 404
    assert outside_client.post(f'{approval_url}decision/', body, format='json').status_code == 404
    outside_client.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].id))
    assert outside_client.get(approval_url).status_code == 403
    other_member = get_user_model().objects.create_user(username='other-demo-member', email='member-demo@example.test')
    OrganizationMembership.objects.create(organization=gateway['org'], user=other_member, role='STANDARD_USER', department='finance')
    outside_client.force_authenticate(other_member)
    assert outside_client.get(approval_url).status_code == 404
    assert outside_client.post(f'{approval_url}decision/', body, format='json').status_code == 403
    assert outside_client.get(f'/api/v1/ai/documents/{document.id}/download/').status_code == 404
    if outcome == 'EXPIRED':
        approval.expires_at = timezone.now() - timedelta(seconds=1)
        approval.save(update_fields=['expires_at'])
        assert reviewer.post(f'{approval_url}decision/', body, format='json').status_code == 409
    else:
        body['decision'] = 'REJECTED' if outcome == 'REJECTED' else 'APPROVED'
        assert reviewer.post(f'{approval_url}decision/', body, format='json').status_code == 200
    with patch('apps.privacy_gateway.runtime.forward_local', side_effect=ProviderFailure('PROVIDER_UNAVAILABLE')) as model:
        resumed = requester.post(f'/api/v1/default-executions/{execution.id}/resume/', {}, format='json')
        execution.refresh_from_db()
        if outcome == 'PROVIDER_UNAVAILABLE':
            assert resumed.status_code == 200
            assert execution.state == 'FAILED' and execution.error_code == outcome
            assert execution.response_text == ''
            model.assert_called_once()
        else:
            assert resumed.status_code == 409
            model.assert_not_called()


@pytest.mark.django_db
def test_demo_setup_reports_storage_failure_and_preserves_existing_uploads(gateway):
    existing_id = gateway['document'].id
    with patch('apps.ai_engine.demo.save_private_upload', side_effect=PrivateStorageError('Synthetic storage outage')):
        response = gateway['client'].post('/api/v1/ai/demo-documents/', {}, format='json')
    assert response.status_code == 503
    assert response.data['error_code'] == 'DEMO_STORAGE_UNAVAILABLE'
    assert ProtectedDocument.objects.filter(pk=existing_id).exists()
    assert ProtectedDocument.objects.count() == 1


@pytest.mark.django_db
def test_demo_uses_owner_scoped_supabase_storage_without_public_urls(gateway, monkeypatch):
    gateway['user'].supabase_user_id = uuid.uuid4()
    gateway['user'].save(update_fields=['supabase_user_id'])
    objects = {}
    monkeypatch.setattr('apps.ai_engine.storage.uses_test_file_storage', lambda: False)

    def upload(key, content, content_type):
        assert key.startswith(f"{gateway['user'].supabase_user_id}/original/")
        assert content_type == 'text/plain'
        objects[key] = content

    with patch('apps.ai_engine.storage.upload_storage_object', side_effect=upload) as uploads, patch(
        'apps.ai_engine.storage.download_storage_object', side_effect=objects.__getitem__,
    ):
        for _ in range(2):
            response = gateway['client'].post('/api/v1/ai/demo-documents/', {}, format='json')
            assert response.status_code == 200
            assert all(item['document'] for item in response.data['results'])
            assert 'original_file_reference' not in str(response.data)
            assert 'https://' not in str(response.data)
        assert uploads.call_count == 5


@pytest.mark.django_db
def test_read_only_members_cannot_create_demo_uploads(gateway):
    OrganizationMembership.objects.filter(user=gateway['user'], organization=gateway['org']).update(role='READ_ONLY_AUDITOR')
    response = gateway['client'].post('/api/v1/ai/demo-documents/', {}, format='json')
    assert response.status_code == 403
    assert ProtectedDocument.objects.count() == 1
