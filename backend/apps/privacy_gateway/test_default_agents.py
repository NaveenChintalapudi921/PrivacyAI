import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.enterprise.models import Organization, OrganizationMembership, TamperEvidentAuditRecord
from .default_agents import provision_defaults
from .models import AgentExecution, AgentPolicy, DefaultAgentSetup, RegisteredAgent
from .runtime import GatewayError, OrchestratorAgent
from .test_gateway import gateway


def provision(client):
    res = client.post('/api/v1/default-agents/', {}, format='json')
    if res.status_code in (200, 201):
        agent_ids = [item['agent']['id'] for item in res.data.get('results', [])]
        if agent_ids:
            RegisteredAgent.objects.filter(pk__in=agent_ids).update(allowed_departments=['finance'])
    return res


def run_task(client, agent, task, document, **changes):
    payload = {
        'document_id': str(document.pk), 'task_id': task['id'],
        'idempotency_key': str(uuid.uuid4()), **changes,
    }
    return client.post(f"/api/v1/default-agents/{agent['id']}/execute/", payload, format='json')


@pytest.mark.django_db
def test_provision_is_idempotent_and_does_not_expose_secrets_or_override_policy(gateway):
    client, org = gateway['client'], gateway['org']
    first = provision(client)
    assert first.status_code == 200
    assert len(first.data['results']) == 5
    assert len({item['code'] for item in first.data['results']}) == 5
    assert all('credential' not in str(item) for item in first.data['results'])
    assert AgentPolicy.objects.filter(organization=org).count() == 1
    first_ids = {item['agent']['id'] for item in first.data['results']}
    agent = RegisteredAgent.objects.get(pk=next(iter(first_ids)))
    agent.status = 'DISABLED'
    agent.save(update_fields=['status'])
    again = provision(client)
    assert again.status_code == 200
    assert {item['agent']['id'] for item in again.data['results']} == first_ids
    agent.refresh_from_db()
    assert agent.status == 'DISABLED'
    assert DefaultAgentSetup.objects.filter(organization=org).count() == 1
    assert TamperEvidentAuditRecord.objects.filter(organization=org, event_type='AGENT_DEFAULT_PROVISIONED').count() == 5


@pytest.mark.django_db
def test_new_default_policy_is_not_recreated_after_admin_removes_it(gateway):
    AgentPolicy.objects.filter(organization=gateway['org']).delete()
    assert provision(gateway['client']).status_code == 200
    assert AgentPolicy.objects.filter(organization=gateway['org']).count() == 1
    AgentPolicy.objects.filter(organization=gateway['org']).delete()
    response = provision(gateway['client'])
    assert response.status_code == 200
    assert all(not profile['tasks'] for profile in response.data['results'])
    assert not AgentPolicy.objects.filter(organization=gateway['org']).exists()


@pytest.mark.django_db
def test_default_provision_rechecks_revoked_membership(gateway):
    OrganizationMembership.objects.filter(organization=gateway['org'], user=gateway['user']).update(is_active=False)
    with pytest.raises(GatewayError, match='ORGANIZATION_ACCESS_DENIED'):
        provision_defaults(gateway['org'], gateway['user'])
    assert not DefaultAgentSetup.objects.filter(organization=gateway['org']).exists()


@pytest.mark.django_db
def test_default_task_list_reflects_existing_policy_restrictions(gateway):
    AgentPolicy.objects.filter(organization=gateway['org']).update(permitted_purposes=['privacy_analysis'])
    response = provision(gateway['client'])
    assert response.status_code == 200
    assert all([task['operation'] for task in profile['tasks']] == ['INSPECT'] for profile in response.data['results'])


@pytest.mark.django_db
def test_name_collision_rolls_back_without_adopting_existing_agent(gateway):
    RegisteredAgent.objects.filter(pk=gateway['agent_id']).update(name='HR Assistant')
    response = provision(gateway['client'])
    assert response.status_code == 409
    assert not RegisteredAgent.objects.filter(organization=gateway['org'], default_code__isnull=False).exists()
    assert not DefaultAgentSetup.objects.filter(organization=gateway['org']).exists()


@pytest.mark.django_db
def test_eligible_member_executes_each_default_task_through_real_gateway(gateway):
    profiles = provision(gateway['client']).data['results']
    member = get_user_model().objects.create_user(username='synthetic-default-member', email='default-member@example.test')
    OrganizationMembership.objects.create(organization=gateway['org'], user=member, role='STANDARD_USER', department='finance')
    gateway['document'].user = member
    gateway['document'].save(update_fields=['user'])
    client = APIClient()
    client.force_authenticate(member)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
    with patch('apps.privacy_gateway.runtime.forward_local', return_value='A safe synthetic summary.'):
        for profile in profiles:
            assert len(profile['tasks']) == 2
            for task in profile['tasks']:
                response = run_task(client, profile['agent'], task, gateway['document'])
                assert response.status_code == 202, response.data
                execution = AgentExecution.objects.get(pk=response.data['id'])
                assert execution.state == 'COMPLETED', execution.error_code
                assert execution.summary['verification_status'] == 'PASSED'
                assert isinstance(execution.summary['residual_risk_score'], (int, float))
                assert execution.default_task_id == task['id']
                assert execution.requested_by == member
                assert execution.messages.exists()
                if task['operation'] == 'SUMMARIZE':
                    assert execution.response_text == 'A safe synthetic summary.'


@pytest.mark.django_db
def test_redaction_markers_do_not_create_false_person_denial(gateway, monkeypatch):
    profile = provision(gateway['client']).data['results'][0]

    def analyze(*, text, language):
        marker = text.find('[REDACTED]')
        if marker < 0:
            return []
        return [SimpleNamespace(
            entity_type='PERSON', start=max(0, marker - 4),
            end=marker + len('[REDACTED]') - 1, score=0.85,
        )]

    monkeypatch.setattr(
        'apps.ai_engine.services.detection._presidio_analyzer',
        lambda: SimpleNamespace(analyze=analyze),
    )
    result = run_task(gateway['client'], profile['agent'], profile['tasks'][0], gateway['document'])
    assert result.status_code == 202
    execution = AgentExecution.objects.get(pk=result.data['id'])
    assert execution.state == 'COMPLETED', execution.error_code
    assert execution.summary['verification_status'] == 'PASSED'
    assert execution.messages.filter(task_type='VERIFY_OUTBOUND').exists()


@pytest.mark.django_db
def test_default_tasks_enforce_tenant_user_document_scope_and_task_binding(gateway):
    profiles = provision(gateway['client']).data['results']
    agent, task = profiles[0]['agent'], profiles[0]['tasks'][0]
    client = APIClient()
    outsider = get_user_model().objects.create_user(username='synthetic-outsider', email='outsider@example.test')
    client.force_authenticate(outsider)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
    assert provision(client).status_code == 403
    assert run_task(client, agent, task, gateway['document']).status_code == 403
    other_org = Organization.objects.create(name='Other synthetic org', slug='other-synthetic-default')
    OrganizationMembership.objects.create(organization=other_org, user=outsider, role='STANDARD_USER')
    client.credentials(HTTP_X_ORGANIZATION_ID=str(other_org.pk))
    assert run_task(client, agent, task, gateway['document']).status_code in (403, 404)
    OrganizationMembership.objects.create(organization=gateway['org'], user=outsider, role='STANDARD_USER')
    client.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
    assert run_task(client, agent, task, gateway['document']).status_code in (403, 404)
    assert run_task(gateway['client'], agent, profiles[1]['tasks'][0], gateway['document']).status_code == 400
    assert run_task(gateway['client'], agent, task, gateway['document'], operation='SUMMARIZE').status_code == 400


@pytest.mark.django_db
def test_disabled_and_rotated_default_agent_revokes_existing_execution(gateway):
    client = gateway['client']
    profile = provision(client).data['results'][0]
    agent = profile['agent']
    row = RegisteredAgent.objects.get(pk=agent['id'])
    with patch('apps.privacy_gateway.views.enqueue'):
        accepted = run_task(client, agent, profile['tasks'][0], gateway['document'])
    assert accepted.status_code == 202
    previous_hash = row.credential_hash
    response = client.post(f"/api/v1/agents/{row.id}/rotate-credential/", {}, format='json')
    assert response.status_code == 200
    assert 'credential' not in response.data
    row.refresh_from_db()
    assert row.credential_hash != previous_hash
    OrchestratorAgent().run(accepted.data['id'])
    assert AgentExecution.objects.get(pk=accepted.data['id']).error_code == 'AGENT_IDENTITY_REVOKED'
    assert client.post(f"/api/v1/agents/{row.id}/disable/", {}, format='json').status_code == 200
    task = provision(client).data['results'][0]['tasks'][0]
    assert run_task(client, agent, task, gateway['document']).status_code == 403


@pytest.mark.django_db
def test_shared_default_approval_requires_different_reviewer_and_requester_resume(gateway):
    profile = provision(gateway['client']).data['results'][0]
    AgentPolicy.objects.filter(organization=gateway['org']).update(require_approval=True)
    member = get_user_model().objects.create_user(username='synthetic-requester', email='requester-default@example.test')
    OrganizationMembership.objects.create(organization=gateway['org'], user=member, role='STANDARD_USER', department='finance')
    gateway['document'].user = member
    gateway['document'].save(update_fields=['user'])
    requester = APIClient()
    requester.force_authenticate(member)
    requester.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
    result = run_task(requester, profile['agent'], profile['tasks'][0], gateway['document'])
    execution = AgentExecution.objects.get(pk=result.data['id'])
    assert execution.state == 'WAITING_FOR_APPROVAL'
    approval_url = f'/api/v1/agent-approvals/{execution.approval.id}/decision/'
    assert requester.post(approval_url, {'decision': 'APPROVED', 'reason': 'Synthetic review'}, format='json').status_code == 403
    assert gateway['client'].post(approval_url, {'decision': 'APPROVED', 'reason': 'Synthetic review'}, format='json').status_code == 200
    assert gateway['client'].post(f'/api/v1/default-executions/{execution.id}/resume/', {}, format='json').status_code == 404
    assert requester.post(f'/api/v1/default-executions/{execution.id}/resume/', {}, format='json').status_code == 200
    execution.refresh_from_db()
    assert execution.state == 'COMPLETED'


@pytest.mark.django_db
def test_read_only_auditor_cannot_provision_defaults(gateway):
    auditor = get_user_model().objects.create_user(username='synthetic-auditor', email='auditor-default@example.test')
    OrganizationMembership.objects.create(organization=gateway['org'], user=auditor, role='READ_ONLY_AUDITOR')
    client = APIClient()
    client.force_authenticate(auditor)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(gateway['org'].pk))
    assert provision(client).status_code == 403
    assert not DefaultAgentSetup.objects.filter(organization=gateway['org']).exists()


@pytest.mark.django_db
def test_local_provider_status_rejects_non_loopback_without_network(gateway, monkeypatch):
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://example.invalid:11434')
    with patch('apps.privacy_gateway.providers.requests.Session') as session:
        response = gateway['client'].get('/api/v1/privacy-gateway/provider-status/')
    assert response.status_code == 200
    assert response.data == {'available': False, 'error': 'PROVIDER_ENDPOINT_BLOCKED'}
    session.assert_not_called()
