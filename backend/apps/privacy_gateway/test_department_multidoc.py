import uuid
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
from apps.ai_engine.storage import save_private_bytes
from apps.enterprise.models import Organization, OrganizationMembership
from apps.privacy_gateway.models import AgentExecution, RegisteredAgent


def _make_doc(org, user, filename, text, department=''):
    job = AIProcessingJob.objects.create(
        user=user, organization=org, status='COMPLETED',
    )
    ref = save_private_bytes(text.encode('utf-8'), user, 'text/plain')
    return ProtectedDocument.objects.create(
        user=user, organization=org, job=job,
        original_file_reference=ref, original_filename=filename,
        file_type='TXT', file_size=len(text), checksum='a' * 64,
        department=department,
    )


@pytest.fixture
def dept_env(db):
    User = get_user_model()
    org = Organization.objects.create(name='Dept Test Org', slug=f'dept-org-{uuid.uuid4().hex[:6]}')
    fin_user_a = User.objects.create_user(username=f'fin_a_{uuid.uuid4().hex[:6]}', email='fina@example.test')
    fin_user_b = User.objects.create_user(username=f'fin_b_{uuid.uuid4().hex[:6]}', email='finb@example.test')
    unassigned_user = User.objects.create_user(username=f'unassigned_{uuid.uuid4().hex[:6]}', email='un@example.test')

    OrganizationMembership.objects.create(organization=org, user=fin_user_a, role='STANDARD_USER', department='Finance')
    OrganizationMembership.objects.create(organization=org, user=fin_user_b, role='STANDARD_USER', department='finance')
    OrganizationMembership.objects.create(organization=org, user=unassigned_user, role='STANDARD_USER', department='')

    secret = 'test-agent-secret-123'
    fin_agent = RegisteredAgent.objects.create(
        organization=org, owner=fin_user_a, name='Finance Agent',
        allowed_operations=['INSPECT'], allowed_classifications=['INTERNAL', 'CONFIDENTIAL'],
        allowed_sources=['UPLOADED_DOCUMENT'], allowed_providers=['ollama'],
        permitted_purposes=['privacy_analysis'], allowed_fields=['text'],
        allowed_departments=['finance'], credential_hash=make_password(secret),
    )
    empty_dept_agent = RegisteredAgent.objects.create(
        organization=org, owner=fin_user_a, name='Empty Dept Agent',
        allowed_operations=['INSPECT'], allowed_classifications=['INTERNAL'],
        allowed_sources=['UPLOADED_DOCUMENT'], allowed_providers=['ollama'],
        permitted_purposes=['privacy_analysis'], allowed_fields=['text'],
        allowed_departments=[], credential_hash=make_password(secret),
    )

    fin_doc_1 = _make_doc(org, fin_user_a, 'fin1.txt', 'Employee Alice works in Finance.', department='finance')
    fin_doc_2 = _make_doc(org, fin_user_b, 'fin2.txt', 'Employee Bob works in Finance.', department='Finance')
    hr_doc = _make_doc(org, fin_user_a, 'hr1.txt', 'Employee Carol works in HR.', department='hr')
    unassigned_doc = _make_doc(org, fin_user_a, 'legacy.txt', 'Legacy doc without dept.', department='')

    client_a = APIClient()
    client_a.force_authenticate(fin_user_a)
    client_a.credentials(HTTP_X_ORGANIZATION_ID=str(org.pk), HTTP_X_AGENT_CREDENTIAL=secret)

    client_b = APIClient()
    client_b.force_authenticate(fin_user_b)
    client_b.credentials(HTTP_X_ORGANIZATION_ID=str(org.pk), HTTP_X_AGENT_CREDENTIAL=secret)

    client_unassigned = APIClient()
    client_unassigned.force_authenticate(unassigned_user)
    client_unassigned.credentials(HTTP_X_ORGANIZATION_ID=str(org.pk), HTTP_X_AGENT_CREDENTIAL=secret)

    return {
        'org': org, 'fin_agent': fin_agent, 'empty_dept_agent': empty_dept_agent,
        'fin_doc_1': fin_doc_1, 'fin_doc_2': fin_doc_2, 'hr_doc': hr_doc, 'unassigned_doc': unassigned_doc,
        'client_a': client_a, 'client_b': client_b, 'client_unassigned': client_unassigned,
    }


def _payload(agent_id, **extra):
    data = {
        'agent_id': str(agent_id),
        'operation': 'INSPECT',
        'purpose': 'privacy_analysis',
        'provider': 'ollama',
        'fields': ['text'],
        'privacy_mode': 'LOCAL_ONLY',
        'idempotency_key': str(uuid.uuid4()),
    }
    data.update(extra)
    return data


@pytest.mark.django_db
def test_unassigned_membership_denied(dept_env):
    res = dept_env['client_unassigned'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_id=str(dept_env['fin_doc_1'].id)),
        format='json',
    )
    assert res.status_code == 403, res.data


@pytest.mark.django_db
def test_unassigned_document_denied(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_id=str(dept_env['unassigned_doc'].id)),
        format='json',
    )
    assert res.status_code == 403, res.data


@pytest.mark.django_db
def test_empty_agent_allowed_departments_denied(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['empty_dept_agent'].id, document_id=str(dept_env['fin_doc_1'].id)),
        format='json',
    )
    assert res.status_code == 403, res.data


@pytest.mark.django_db
def test_finance_user_cannot_access_hr_doc_even_if_owner(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_id=str(dept_env['hr_doc'].id)),
        format='json',
    )
    assert res.status_code == 403, res.data


@pytest.mark.django_db
def test_authorized_legacy_single_doc_and_cross_user_finance(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_id=str(dept_env['fin_doc_2'].id)),
        format='json',
    )
    assert res.status_code in (200, 201, 202)
    execution = AgentExecution.objects.get(pk=res.data['id'])
    assert execution.document_id == dept_env['fin_doc_2'].id
    assert execution.documents.count() == 0


@pytest.mark.django_db
def test_multi_document_execution_persists_m2m_and_null_fk(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_ids=[str(dept_env['fin_doc_1'].id), str(dept_env['fin_doc_2'].id)]),
        format='json',
    )
    assert res.status_code in (200, 201, 202)
    execution = AgentExecution.objects.get(pk=res.data['id'])
    assert execution.document_id is None
    assert set(execution.documents.values_list('id', flat=True)) == {dept_env['fin_doc_1'].id, dept_env['fin_doc_2'].id}


@pytest.mark.django_db
def test_one_unauthorized_doc_rejects_entire_multidoc_request(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(dept_env['fin_agent'].id, document_ids=[str(dept_env['fin_doc_1'].id), str(dept_env['hr_doc'].id)]),
        format='json',
    )
    assert res.status_code == 403, res.data


@pytest.mark.django_db
def test_conflicting_document_id_and_document_ids_rejected(dept_env):
    res = dept_env['client_a'].post(
        '/api/v1/privacy-gateway/evaluate/',
        _payload(
            dept_env['fin_agent'].id,
            document_id=str(dept_env['fin_doc_1'].id),
            document_ids=[str(dept_env['fin_doc_2'].id)],
        ),
        format='json',
    )
    assert res.status_code == 400
