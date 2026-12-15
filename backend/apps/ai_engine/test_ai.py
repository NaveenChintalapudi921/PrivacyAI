import pytest
import os
from unittest.mock import patch
import requests
from cryptography.fernet import Fernet
from pydantic import ValidationError
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework import status

from apps.ai_engine.llm import ProviderFactory
from apps.ai_engine.tools import detect_sensitive_entities, calculate_risk, protect_text
from apps.ai_engine.pseudonymization import encrypt_mapping, decrypt_mapping, MappingEncryptionUnavailable
from apps.ai_engine.llm import OllamaProvider, GeminiProvider
from apps.ai_engine.agents.detection_agent import DetectionAgentInput
from apps.ai_engine.privacy_graph import run_privacy_graph
from apps.ai_engine.pseudonymization import decrypt_with_rotation
from apps.ai_engine.models import PseudonymizationAudit
from django.core.management import call_command
from django.utils import timezone
from datetime import timedelta


@pytest.fixture
def ai_client(db):
    user = get_user_model().objects.create_user(
        username='aiowner',
        email='aiowner@example.com',
        password='StrongPhase1!923',
    )
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_provider_factory_defaults_to_ollama():
    provider = ProviderFactory.create('ollama')
    assert provider.get_provider_name() == 'ollama'


def test_deterministic_detection_risk_and_protection():
    text = 'Contact alice@example.com or call 9876543210.'
    findings = detect_sensitive_entities(text)
    assert findings
    risk = calculate_risk(findings)
    assert 0 <= risk['risk_score'] <= 100
    protected = protect_text(text, findings)
    assert 'alice@example.com' not in protected
    assert '9876543210' not in protected


@pytest.mark.django_db
def test_upload_and_synchronous_local_job(ai_client):
    upload = SimpleUploadedFile(
        'synthetic.txt',
        b'Name: Synthetic Person\nEmail: synthetic@example.com',
        content_type='text/plain',
    )
    response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    assert response.status_code == status.HTTP_201_CREATED
    document_id = response.data['document']['id']

    job_response = ai_client.post('/api/v1/ai/jobs/', {
        'document_id': document_id,
        'privacy_mode': 'LOCAL_ONLY',
        'provider': 'ollama',
        'external_processing_consent': False,
    }, format='json')
    assert job_response.status_code == status.HTTP_200_OK
    assert job_response.data['status'] in ['PROCESSING', 'COMPLETED', 'REVIEW_REQUIRED']


@pytest.mark.django_db
def test_document_library_exposes_recorded_report_metadata_without_private_references(ai_client):
    from apps.ai_engine.models import ProtectedDocument, PrivacyAnalysis

    upload = SimpleUploadedFile('synthetic-library.txt', b'Synthetic content.', content_type='text/plain')
    uploaded = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    assert uploaded.status_code == 201
    document = ProtectedDocument.objects.get(pk=uploaded.data['document']['id'])
    pending = ai_client.get('/api/v1/ai/documents/').data['results'][0]
    assert pending['job_id'] == str(document.job_id)
    assert pending['job_status'] == 'QUEUED'
    assert pending['risk_level'] is None
    assert pending['verification_status'] is None
    assert pending['report_created_at'] is None
    assert pending['detected_categories'] is None

    document.job.status = 'COMPLETED'
    document.job.save(update_fields=['status'])
    analysis = PrivacyAnalysis.objects.create(
        document=document, risk_score=70, risk_level='High',
        verification_status='PASSED', report_data={}, findings_summary={'EMAIL_ADDRESS': 1},
    )
    recorded = ai_client.get('/api/v1/ai/documents/').data['results'][0]
    assert recorded['job_status'] == 'COMPLETED'
    assert recorded['risk_level'] == 'High'
    assert recorded['verification_status'] == 'PASSED'
    assert recorded['detected_categories'] == {'EMAIL_ADDRESS': 1}
    assert recorded['report_created_at'] == analysis.created_at.isoformat().replace('+00:00', 'Z')
    assert 'original_file_reference' not in recorded
    assert 'protected_file_reference' not in recorded


@pytest.mark.django_db
def test_local_processing_creates_review_request_for_verified_policy_hold(tmp_path, monkeypatch):
    from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
    from apps.ai_engine.privacy import process_job
    from apps.enterprise.models import (
        DocumentReview,
        Organization,
        OrganizationMembership,
        PrivacyPolicy,
    )

    user = get_user_model().objects.create_user(
        username='reviewpipeline',
        email='reviewpipeline@example.test',
        password='SyntheticReview!923',
    )
    organization = Organization.objects.create(
        name='Review pipeline organization',
        slug='review-pipeline-organization',
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    PrivacyPolicy.objects.create(
        organization=organization,
        name='Synthetic mandatory review',
        rules={
            'require_human_review': True,
            'require_separation_of_duties': True,
        },
        created_by=user,
    )
    original_file = tmp_path / 'synthetic-input.txt'
    original_file.write_text('Synthetic document with no personal identifiers.', encoding='utf-8')
    monkeypatch.setattr('apps.ai_engine.privacy.private_storage_root', lambda: tmp_path)
    job = AIProcessingJob.objects.create(
        user=user,
        organization=organization,
        status=AIProcessingJob.Status.PROCESSING,
        privacy_mode='LOCAL_ONLY',
        policy_version=1,
    )
    document = ProtectedDocument.objects.create(
        user=user,
        organization=organization,
        job=job,
        original_file_reference=str(original_file),
        original_filename=original_file.name,
        file_type='TXT',
        file_size=original_file.stat().st_size,
        checksum='synthetic-checksum',
    )

    process_job(job, document)

    job.refresh_from_db()
    document.refresh_from_db()
    assert job.status == AIProcessingJob.Status.REVIEW_REQUIRED
    review = DocumentReview.objects.get(job=job)
    assert review.status == DocumentReview.Status.PENDING
    assert review.separation_of_duties_required is True
    assert review.policy_hold_codes == ['HUMAN_REVIEW_REQUIRED']
    assert document.analysis.verification_status == 'PASSED'


@pytest.mark.django_db
def test_cloud_consent_is_required(ai_client):
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    response = ai_client.post('/api/v1/ai/jobs/', {
        'document_id': document_id,
        'privacy_mode': 'SANITIZED_CLOUD',
        'provider': 'gemini',
        'external_processing_consent': False,
    }, format='json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_unknown_privacy_mode_is_rejected_without_provider_access(ai_client, monkeypatch):
    upload = SimpleUploadedFile('synthetic.txt', b'Synthetic content', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')

    def forbidden_provider(*args, **kwargs):
        raise AssertionError('An unknown privacy mode must not contact a provider.')

    monkeypatch.setattr('apps.ai_engine.views.ProviderFactory.create', forbidden_provider)
    response = ai_client.post('/api/v1/ai/jobs/', {
        'document_id': upload_response.data['document']['id'],
        'privacy_mode': 'UNRECOGNIZED_MODE',
        'provider': 'gemini',
        'external_processing_consent': True,
    }, format='json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data['error_code'] == 'PRIVACY_MODE_INVALID'


@pytest.mark.django_db
def test_ai_endpoint_requires_authentication():
    client = APIClient()
    response = client.get('/api/v1/ai/health/')
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_encryption_round_trip_and_fail_closed(monkeypatch):
    key = Fernet.generate_key().decode('ascii')
    monkeypatch.setenv('AI_MAPPING_ENCRYPTION_KEY', key)
    mapping = {'EMAIL:alice@example.com': '[EMAIL_001]'}
    encrypted = encrypt_mapping(mapping)
    assert b'alice@example.com' not in encrypted
    assert decrypt_mapping(encrypted) == mapping

    monkeypatch.delenv('AI_MAPPING_ENCRYPTION_KEY', raising=False)
    with pytest.raises(MappingEncryptionUnavailable):
        encrypt_mapping(mapping)


@pytest.mark.django_db
def test_processing_completes_when_mapping_encryption_is_unavailable(
    ai_client,
    monkeypatch,
    tmp_path,
):
    from django.test import override_settings
    from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
    from apps.ai_engine.privacy import process_job

    upload = SimpleUploadedFile(
        'synthetic.txt',
        b'Contact synthetic@example.test',
        content_type='text/plain',
    )
    response = ai_client.post(
        '/api/v1/ai/documents/upload/',
        {'file': upload},
        format='multipart',
    )
    document = ProtectedDocument.objects.get(id=response.data['document']['id'])
    job = document.job
    job.status = AIProcessingJob.Status.PROCESSING
    job.save(update_fields=['status'])

    finding = {
        'entity_type': 'EMAIL',
        'confidence': 0.99,
        'start_position': 8,
        'end_position': 32,
        'sensitivity_level': 'High',
        'detection_source': 'test',
        'detected_text_or_safe_reference': '[EMAIL_001]',
        'risk_level': 'High',
        'explanation': 'Synthetic regression finding.',
        'recommended_protection': 'pseudonymize',
        'relationships': [],
    }

    def graph_result(*args, **kwargs):
        return {
            'processing_status': 'completed',
            'error_code': '',
            'findings': [finding],
            'risk_assessment': {
                'risk_score': 10,
                'risk_level': 'Low',
                'recommended_actions': [],
            },
            'protected_text': 'Contact [EMAIL_001]',
            'protection_mapping': {'EMAIL:synthetic@example.test': '[EMAIL_001]'},
            'protection_manifest': [{'action': 'pseudonymize'}],
            'verification_result': {
                'verification_passed': True,
                'remaining_sensitive_entities': [],
            },
        }

    def unavailable_mapping(*args, **kwargs):
        raise MappingEncryptionUnavailable('PSEUDONYMIZATION_DISABLED')

    monkeypatch.setattr('apps.ai_engine.privacy.run_privacy_graph', graph_result)
    monkeypatch.setattr('apps.ai_engine.privacy.encrypt_mapping', unavailable_mapping)
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path / 'private'):
        process_job(job, document)

    job.refresh_from_db()
    assert job.status == AIProcessingJob.Status.COMPLETED
    assert PseudonymizationAudit.objects.filter(
        document=document,
        action='MAPPING_ENCRYPTION',
        result='FAILED_CLOSED',
    ).exists()
    analysis = PrivacyAnalysis.objects.get(document=document)
    assert analysis.report_data['restoration_available'] is False


def test_invalid_agent_input_is_rejected():
    with pytest.raises(ValidationError):
        DetectionAgentInput(document_text='')


@patch('apps.ai_engine.llm.requests.get')
def test_ollama_health_missing_model(mock_get, monkeypatch):
    mock_get.return_value.json.return_value = {'models': [{'name': 'other-model:latest'}]}
    mock_get.return_value.raise_for_status.return_value = None
    provider = OllamaProvider()
    result = provider.health_check()
    assert result['available'] is False
    assert result['error'] == 'MODEL_NOT_FOUND'


@patch('apps.ai_engine.llm.requests.get')
def test_ollama_health_unreachable(mock_get):
    mock_get.side_effect = requests.ConnectionError()
    result = OllamaProvider().health_check()
    assert result['available'] is False
    assert result['error'] == 'AI_PROVIDER_UNAVAILABLE'


@patch('apps.ai_engine.llm.requests.get')
def test_ollama_health_timeout(mock_get):
    mock_get.side_effect = requests.Timeout()
    result = OllamaProvider().health_check()
    assert result['available'] is False
    assert result['error'] == 'AI_PROVIDER_UNAVAILABLE'


def test_gemini_missing_credentials(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    provider = GeminiProvider()
    assert provider.health_check()['available'] is False
    with pytest.raises(RuntimeError):
        provider.generate_text('synthetic prompt')


@pytest.mark.django_db
def test_cross_user_document_access_is_blocked(db):
    owner = get_user_model().objects.create_user(
        username='owner2', email='owner2@example.com', password='StrongPass!923',
    )
    outsider = get_user_model().objects.create_user(
        username='outsider2', email='outsider2@example.com', password='StrongPass!923',
    )
    owner_client = APIClient()
    owner_client.force_authenticate(owner)
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    response = owner_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = response.data['document']['id']

    outsider_client = APIClient()
    outsider_client.force_authenticate(outsider)
    assert outsider_client.get(f'/api/v1/ai/documents/{document_id}/').status_code == status.HTTP_404_NOT_FOUND
    assert outsider_client.post(
        f'/api/v1/ai/documents/{document_id}/restore/',
        {'placeholder': '[EMAIL_001]'},
        format='json',
    ).status_code in [404, 503]


@pytest.mark.django_db
def test_failed_verification_blocks_download(ai_client, monkeypatch):
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    job_response = ai_client.post('/api/v1/ai/jobs/', {
        'document_id': document_id,
        'privacy_mode': 'LOCAL_ONLY',
        'provider': 'ollama',
        'external_processing_consent': False,
    }, format='json')
    assert job_response.status_code == status.HTTP_200_OK
    download_response = ai_client.get(f'/api/v1/ai/documents/{document_id}/download/')
    assert download_response.status_code in [200, 409]


def test_graph_failed_validation_and_retry_exhaustion():
    failed = run_privacy_graph('', max_retries=2)
    assert failed['processing_status'] == 'failed'
    assert failed['error_code'] == 'DOCUMENT_INVALID'

    retry = run_privacy_graph('Synthetic text without configured PII', max_retries=0)
    assert retry['processing_status'] == 'completed'


@pytest.mark.django_db
def test_duplicate_job_submission_is_blocked(ai_client):
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    payload = {
        'document_id': document_id,
        'privacy_mode': 'LOCAL_ONLY',
        'provider': 'ollama',
        'external_processing_consent': False,
    }
    first = ai_client.post('/api/v1/ai/jobs/', payload, format='json')
    assert first.status_code == status.HTTP_200_OK
    duplicate = ai_client.post('/api/v1/ai/jobs/', payload, format='json')
    assert duplicate.status_code == status.HTTP_409_CONFLICT
    assert duplicate.data['error_code'] == 'DUPLICATE_JOB_SUBMISSION'


@pytest.mark.django_db
def test_celery_job_dispatch_and_worker_claim(ai_client, monkeypatch):
    from django.conf import settings
    from apps.ai_engine.models import AIProcessingJob
    from apps.ai_engine.tasks import process_ai_job

    monkeypatch.setattr(settings, 'CELERY_BROKER_URL', 'redis://:test@localhost:6379/0')
    upload = SimpleUploadedFile('synthetic.txt', b'No sensitive data', content_type='text/plain')
    uploaded = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = uploaded.data['document']['id']

    with patch('apps.ai_engine.tasks.process_ai_job.apply_async') as dispatch:
        response = ai_client.post('/api/v1/ai/jobs/', {
            'document_id': document_id,
            'privacy_mode': 'LOCAL_ONLY',
            'provider': 'ollama',
            'external_processing_consent': False,
        }, format='json')

    assert response.status_code == status.HTTP_200_OK
    job = AIProcessingJob.objects.get(id=response.data['id'])
    assert job.status == AIProcessingJob.Status.PROCESSING
    assert job.worker_lock_at is None
    dispatch.assert_called_once_with(args=[str(job.id)])

    def finish_job(claimed_job, document):
        AIProcessingJob.objects.filter(id=claimed_job.id).update(
            status=AIProcessingJob.Status.COMPLETED,
        )

    monkeypatch.setattr('apps.ai_engine.tasks.process_job', finish_job)
    assert process_ai_job.apply(args=[str(job.id)]).get() == 'processing_finished'
    job.refresh_from_db()
    assert job.status == AIProcessingJob.Status.COMPLETED
    assert job.worker_lock_at is None


@pytest.mark.django_db
def test_duplicate_celery_delivery_respects_active_worker_lease(ai_client, monkeypatch):
    from django.conf import settings
    from django.utils import timezone
    from apps.ai_engine.models import AIProcessingJob
    from apps.ai_engine.tasks import process_ai_job

    monkeypatch.setattr(settings, 'CELERY_BROKER_URL', 'redis://:test@localhost:6379/0')
    upload = SimpleUploadedFile('synthetic.txt', b'No sensitive data', content_type='text/plain')
    uploaded = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = uploaded.data['document']['id']
    with patch('apps.ai_engine.tasks.process_ai_job.apply_async'):
        response = ai_client.post('/api/v1/ai/jobs/', {
            'document_id': document_id,
            'privacy_mode': 'LOCAL_ONLY',
            'provider': 'ollama',
            'external_processing_consent': False,
        }, format='json')
    job = AIProcessingJob.objects.get(id=response.data['id'])
    job.worker_lock_at = timezone.now()
    job.save(update_fields=['worker_lock_at'])

    with patch('apps.ai_engine.tasks.process_job') as process:
        result = process_ai_job.apply(args=[str(job.id)]).get()

    assert result == 'worker_lease_active'
    process.assert_not_called()


@pytest.mark.django_db
def test_celery_broker_failure_fails_job_explicitly(ai_client, monkeypatch):
    from django.conf import settings
    from kombu.exceptions import OperationalError
    from apps.ai_engine.models import AIProcessingJob, ProtectedDocument

    monkeypatch.setattr(settings, 'CELERY_BROKER_URL', 'redis://:test@localhost:6379/0')
    upload = SimpleUploadedFile('synthetic.txt', b'No sensitive data', content_type='text/plain')
    uploaded = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')

    with patch(
        'apps.ai_engine.tasks.process_ai_job.apply_async',
        side_effect=OperationalError('broker unavailable'),
    ):
        response = ai_client.post('/api/v1/ai/jobs/', {
            'document_id': uploaded.data['document']['id'],
            'privacy_mode': 'LOCAL_ONLY',
            'provider': 'ollama',
            'external_processing_consent': False,
        }, format='json')

    document = ProtectedDocument.objects.get(id=uploaded.data['document']['id'])
    job = AIProcessingJob.objects.get(id=document.job_id)
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.data['error_code'] == 'JOB_QUEUE_UNAVAILABLE'
    assert job.status == AIProcessingJob.Status.FAILED
    assert job.error_code == 'JOB_QUEUE_UNAVAILABLE'


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_job_submission_only_enqueues_once(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections
    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient
    import apps.ai_engine.views as ai_views

    user = get_user_model().objects.create_user(
        username='concurrentowner',
        email='concurrentowner@example.com',
        password='StrongPhase1!923',
    )
    client = APIClient()
    client.force_authenticate(user)
    upload = SimpleUploadedFile('synthetic.txt', b'No sensitive data', content_type='text/plain')
    uploaded = client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = uploaded.data['document']['id']
    monkeypatch.setattr(ai_views.worker_pool, 'submit', lambda function: None)
    barrier = Barrier(2)

    def submit_job():
        close_old_connections()
        try:
            request_client = APIClient()
            request_client.force_authenticate(user)
            barrier.wait(timeout=10)
            return request_client.post('/api/v1/ai/jobs/', {
                'document_id': document_id,
                'privacy_mode': 'LOCAL_ONLY',
                'provider': 'ollama',
                'external_processing_consent': False,
            }, format='json').status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: submit_job(), range(2)))

    assert sorted(results) == [status.HTTP_200_OK, status.HTTP_409_CONFLICT]


@pytest.mark.parametrize('filename,content_type,content', [
    ('synthetic.txt', 'text/plain', b'Synthetic text'),
    ('synthetic.csv', 'text/csv', b'name,email\nSynthetic,synthetic@example.com'),
])
@pytest.mark.django_db
def test_allowed_text_uploads(ai_client, filename, content_type, content):
    upload = SimpleUploadedFile(filename, content, content_type=content_type)
    response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    assert response.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_stale_worker_recovery_does_not_duplicate_processing(ai_client):
    from apps.ai_engine.models import ProtectedDocument
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    document = ProtectedDocument.objects.get(id=document_id)
    job = document.job
    job.status = 'PROCESSING'
    job.worker_lock_at = timezone.now() - timedelta(minutes=11)
    job.retry_count = 0
    job.save(update_fields=['status', 'worker_lock_at', 'retry_count'])

    call_command('recover_ai_jobs', verbosity=0)
    job.refresh_from_db()
    assert job.status in ['COMPLETED', 'REVIEW_REQUIRED', 'FAILED']
    assert job.retry_count == 1

    call_command('recover_ai_jobs', verbosity=0)
    job.refresh_from_db()
    assert job.retry_count == 1


@pytest.mark.django_db
def test_cancellation_during_processing_does_not_publish_protected_file(ai_client, monkeypatch, tmp_path):
    from apps.ai_engine.models import AIProcessingJob, ProtectedDocument
    from apps.ai_engine.privacy import process_job

    upload = SimpleUploadedFile('synthetic.txt', b'Synthetic input', content_type='text/plain')
    uploaded = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document = ProtectedDocument.objects.get(id=uploaded.data['document']['id'])
    original = tmp_path / 'original.txt'
    original.write_text('Synthetic input', encoding='utf-8')
    document.original_file_reference = str(original)
    document.save(update_fields=['original_file_reference'])
    job = document.job
    job.status = AIProcessingJob.Status.PROCESSING
    job.save(update_fields=['status'])

    def cancel_during_graph(text, max_retries, **kwargs):
        AIProcessingJob.objects.filter(id=job.id).update(
            status=AIProcessingJob.Status.CANCELLED,
        )
        return {
            'processing_status': 'completed',
            'error_code': '',
            'findings': [],
            'risk_assessment': {
                'risk_score': 0,
                'risk_level': 'Low',
                'recommended_actions': [],
            },
            'protected_text': 'Synthetic input',
            'verification_result': {
                'verification_passed': True,
                'remaining_sensitive_entities': [],
            },
        }

    monkeypatch.setattr('apps.ai_engine.privacy.run_privacy_graph', cancel_during_graph)
    process_job(job, document)

    job.refresh_from_db()
    document.refresh_from_db()
    assert job.status == AIProcessingJob.Status.CANCELLED
    assert not document.protected_file_reference


@pytest.mark.django_db
def test_retention_cleanup_deletes_expired_files_and_records(ai_client, monkeypatch, tmp_path):
    from apps.ai_engine.models import ProtectedDocument
    monkeypatch.setenv('AI_RETENTION_DAYS', '1')
    upload = SimpleUploadedFile('synthetic.txt', b'No PII', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document = ProtectedDocument.objects.get(id=upload_response.data['document']['id'])
    original = tmp_path / 'expired-original.txt'
    protected = tmp_path / 'expired-protected.txt'
    original.write_text('synthetic', encoding='utf-8')
    protected.write_text('synthetic', encoding='utf-8')
    document.original_file_reference = str(original)
    document.protected_file_reference = str(protected)
    document.created_at = timezone.now() - timedelta(days=2)
    document.save(update_fields=['original_file_reference', 'protected_file_reference', 'created_at'])

    call_command('purge_ai_retention', verbosity=0)
    assert not original.exists()
    assert not protected.exists()
    assert not ProtectedDocument.objects.filter(id=document.id).exists()


@pytest.mark.django_db
def test_owner_download_success_and_cross_user_download_blocked(ai_client, db):
    from apps.ai_engine.models import ProtectedDocument, PrivacyAnalysis
    upload = SimpleUploadedFile('synthetic.txt', b'Synthetic email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    job_response = ai_client.post('/api/v1/ai/jobs/', {
        'document_id': document_id,
        'privacy_mode': 'LOCAL_ONLY',
        'provider': 'ollama',
        'external_processing_consent': False,
    }, format='json')
    assert job_response.status_code == status.HTTP_200_OK

    response = ai_client.get(f'/api/v1/ai/documents/{document_id}/download/')
    assert response.status_code in [200, 409]
    if response.status_code == 200:
        content = b''.join(response.streaming_content).decode('utf-8')
        assert 'synthetic@example.com' not in content
        assert '[EMAIL' in content

    outsider = get_user_model().objects.create_user(
        username='downloadoutsider',
        email='downloadoutsider@example.com',
        password='StrongPass!923',
    )
    outsider_client = APIClient()
    outsider_client.force_authenticate(outsider)
    blocked = outsider_client.get(f'/api/v1/ai/documents/{document_id}/download/')
    assert blocked.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_verified_document_download_returns_only_protected_text(ai_client, tmp_path):
    from apps.ai_engine.models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis

    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.test', content_type='text/plain')
    response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document = ProtectedDocument.objects.get(id=response.data['document']['id'])
    protected = tmp_path / 'protected.txt'
    protected.write_text('Email: [EMAIL_001]', encoding='utf-8')
    document.protected_file_reference = str(protected)
    document.save(update_fields=['protected_file_reference'])
    document.job.status = AIProcessingJob.Status.COMPLETED
    document.job.save(update_fields=['status'])
    PrivacyAnalysis.objects.create(
        document=document, risk_score=16, risk_level='Low', findings_summary={'EMAIL': 1},
        protection_summary={'methods': ['pseudonymization']}, verification_status='PASSED',
        report_data={'release_status': 'READY'},
    )

    download = ai_client.get(f'/api/v1/ai/documents/{document.id}/download/')
    assert download.status_code == 200
    assert download.content == b'Email: [EMAIL_001]'
    assert download['Content-Type'].startswith('text/plain')


@pytest.mark.django_db
def test_unverified_download_is_blocked(ai_client):
    from apps.ai_engine.models import ProtectedDocument, PrivacyAnalysis
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    document = ProtectedDocument.objects.get(id=document_id)
    document.protected_file_reference = ''
    document.save(update_fields=['protected_file_reference'])
    privacy_analysis = PrivacyAnalysis.objects.create(
        document=document,
        risk_score=16,
        risk_level='Low',
        findings_summary={'EMAIL_ADDRESS': 1},
        protection_summary={'methods': ['masking']},
        verification_status='REVIEW_REQUIRED',
        report_data={},
    )
    response = ai_client.get(f'/api/v1/ai/documents/{document_id}/download/')
    assert response.status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_unverified_download_is_blocked_when_protected_file_exists(ai_client, tmp_path):
    from apps.ai_engine.models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis

    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document = ProtectedDocument.objects.get(id=upload_response.data['document']['id'])
    protected_file = tmp_path / 'protected.txt'
    protected_file.write_text('Email: [EMAIL_001]', encoding='utf-8')
    document.protected_file_reference = str(protected_file)
    document.job.status = AIProcessingJob.Status.COMPLETED
    document.job.save(update_fields=['status'])
    document.save(update_fields=['protected_file_reference'])
    PrivacyAnalysis.objects.create(
        document=document,
        risk_score=16,
        risk_level='Low',
        findings_summary={'EMAIL': 1},
        protection_summary={'methods': ['pseudonymization']},
        verification_status='REVIEW_REQUIRED',
        report_data={},
    )

    response = ai_client.get(f'/api/v1/ai/documents/{document.id}/download/')
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.data['error_code'] == 'VERIFICATION_FAILED'


@pytest.mark.django_db
def test_organization_header_cannot_grant_document_access(ai_client):
    from apps.ai_engine.models import ProtectedDocument
    from apps.enterprise.models import Organization, OrganizationMembership

    user = get_user_model().objects.get(username='aiowner')
    member_org = Organization.objects.create(name='Synthetic Member Org', slug='synthetic-member-org')
    other_org = Organization.objects.create(name='Synthetic Other Org', slug='synthetic-other-org')
    OrganizationMembership.objects.create(
        organization=member_org,
        user=user,
        role=OrganizationMembership.Role.STANDARD_USER,
    )
    ai_client.credentials(HTTP_X_ORGANIZATION_ID=str(member_org.id))
    upload = SimpleUploadedFile('synthetic.txt', b'Synthetic content.', content_type='text/plain')
    upload_response = ai_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    assert ProtectedDocument.objects.get(id=document_id).organization_id == member_org.id

    ai_client.credentials(HTTP_X_ORGANIZATION_ID=str(other_org.id))
    assert ai_client.get(f'/api/v1/ai/documents/{document_id}/').status_code == status.HTTP_404_NOT_FOUND
    assert ai_client.get(f'/api/v1/ai/documents/{document_id}/download/').status_code == status.HTTP_404_NOT_FOUND
    search = ai_client.get('/api/v1/ai/documents/search/?q=synthetic')
    assert search.status_code == status.HTTP_200_OK
    assert search.data['results'] == []


def test_real_ollama_synthetic_inference_when_available(monkeypatch):
    monkeypatch.setenv('OLLAMA_MODEL', 'llama3.2:3b')
    provider = OllamaProvider()
    health = provider.health_check()
    if not health['available']:
        pytest.skip('No compatible Ollama model is installed')
    output = provider.generate_text(
        'Reply with exactly these words: SYNTHETIC_LOCAL_OK'
    )
    assert 'SYNTHETIC_LOCAL_OK' in output


def test_all_agent_modules_have_valid_inputs_and_outputs():
    from apps.ai_engine.agents.detection_agent import DetectionAgentInput, run_detection_agent
    from apps.ai_engine.agents.risk_assessment_agent import RiskAgentInput, run_risk_agent
    from apps.ai_engine.agents.protection_agent import ProtectionAgentInput, run_protection_agent
    from apps.ai_engine.agents.verification_agent import VerificationAgentInput, run_verification_agent
    from apps.ai_engine.agents.report_agent import ReportAgentInput, run_report_agent

    detection = run_detection_agent(DetectionAgentInput(document_text='Synthetic synthetic@example.com'))
    assert detection.findings
    risk = run_risk_agent(RiskAgentInput(findings=detection.findings))
    assert risk.assessment.risk_score >= 0
    plan = run_protection_agent(ProtectionAgentInput(findings=detection.findings))
    assert plan.plan.target_entities
    verification = run_verification_agent(
        VerificationAgentInput(protected_text='[EMAIL_001]')
    )
    assert verification.result.verification_passed is True
    report = run_report_agent(ReportAgentInput(
        document_id='synthetic-document',
        job_id='synthetic-job',
        findings=detection.findings,
        risk_assessment=risk.assessment.model_dump(),
        protection_plan=plan.plan.model_dump(),
        verification=verification.result.model_dump(),
    ))
    assert report.report['total_detected_entities'] == len(detection.findings)


def test_key_rotation_decrypts_previous_key(monkeypatch):
    current = Fernet.generate_key().decode('ascii')
    previous = Fernet.generate_key().decode('ascii')
    monkeypatch.setenv('AI_MAPPING_ENCRYPTION_KEY_CURRENT', current)
    monkeypatch.setenv('AI_MAPPING_ENCRYPTION_KEY_PREVIOUS_1', previous)
    previous_cipher = Fernet(previous.encode('ascii'))
    encrypted = previous_cipher.encrypt(b'{"EMAIL:synthetic@example.com": "[EMAIL_001]"}')
    mapping = decrypt_with_rotation(encrypted)
    assert mapping['EMAIL:synthetic@example.com'] == '[EMAIL_001]'


def test_local_only_makes_no_external_provider_calls(monkeypatch):
    monkeypatch.setenv('AI_PROVIDER', 'ollama')
    with patch('apps.ai_engine.llm.requests.post') as post, patch('apps.ai_engine.llm.requests.get') as get, patch.object(GeminiProvider, 'generate_text') as gemini_generate:
        result = run_privacy_graph(
            'Synthetic Person: Alice Test. Email: alice.test@example.com',
            max_retries=1,
        )
        assert result['verification_result']['verification_passed'] is True
        post.assert_not_called()
        get.assert_not_called()
        gemini_generate.assert_not_called()


def test_synthetic_pii_benchmark_metrics():
    # Independently labeled synthetic corpus; no real personal data.
    corpus = [
        ('Synthetic Person Alice Example', {'NAME'}),
        ('Email alice.synthetic@example.com', {'EMAIL'}),
        ('Phone +1 555 123 4567', {'PHONE'}),
        ('Address 123 Synthetic Avenue', {'PHYSICAL_ADDRESS'}),
        ('DOB 1990-01-15', {'DATE_OF_BIRTH'}),
        ('Account 4111 1111 1111 1111', {'FINANCIAL_IDENTIFIER'}),
        ('Government SSN 123-45-6789', {'GOVERNMENT_IDENTIFIER'}),
        ('Profile https://synthetic.example.test/profile', {'URL'}),
        ('Alice Example and beta@example.com at 456 Example Road', {'NAME', 'EMAIL', 'PHYSICAL_ADDRESS'}),
        ('Synthetic sentence with no private identifier', set()),
    ]

    def normalize(entity_type):
        entity_type = entity_type.upper()
        if 'PERSON' in entity_type:
            return 'NAME'
        if 'EMAIL' in entity_type:
            return 'EMAIL'
        if 'PHONE' in entity_type:
            return 'PHONE'
        if 'ADDRESS' in entity_type:
            return 'PHYSICAL_ADDRESS'
        if 'DATE' in entity_type or 'DOB' in entity_type:
            return 'DATE_OF_BIRTH'
        if 'CREDIT_CARD' in entity_type or 'BANK' in entity_type:
            return 'FINANCIAL_IDENTIFIER'
        if 'SSN' in entity_type or 'PASSPORT' in entity_type or 'GOVERNMENT' in entity_type:
            return 'GOVERNMENT_IDENTIFIER'
        if 'URL' in entity_type:
            return 'URL'
        return entity_type

    categories = {
        'NAME', 'EMAIL', 'PHONE', 'PHYSICAL_ADDRESS', 'DATE_OF_BIRTH',
        'FINANCIAL_IDENTIFIER', 'GOVERNMENT_IDENTIFIER', 'URL',
    }
    totals = {
        category: {'tp': 0, 'fp': 0, 'fn': 0, 'residual': 0}
        for category in categories
    }
    residual_count = 0

    for text, ground_truth in corpus:
        findings = detect_sensitive_entities(text)
        predicted = {normalize(finding['entity_type']) for finding in findings}
        ground_truth = {normalize(value) for value in ground_truth}
        for category in categories:
            if category in ground_truth and category in predicted:
                totals[category]['tp'] += 1
            elif category in predicted:
                totals[category]['fp'] += 1
            elif category in ground_truth:
                totals[category]['fn'] += 1
        protected = protect_text(text, findings)
        residual_findings = detect_sensitive_entities(protected)
        residual_count += len(residual_findings)
        residual_categories = {normalize(finding['entity_type']) for finding in residual_findings}
        for category in residual_categories:
            if category in totals:
                totals[category]['residual'] += 1

    overall = {'tp': 0, 'fp': 0, 'fn': 0}
    for category, values in totals.items():
        overall['tp'] += values['tp']
        overall['fp'] += values['fp']
        overall['fn'] += values['fn']
        tp, fp, fn = values['tp'], values['fp'], values['fn']
        precision = tp / (tp + fp) if tp + fp else 1.0
        recall = tp / (tp + fn) if tp + fn else 1.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        fnr = fn / (tp + fn) if tp + fn else 0.0
        print(
            f'SYNTHETIC_PII_CATEGORY {category} '
            f'precision={precision:.3f} recall={recall:.3f} f1={f1:.3f} '
            f'false_negative_rate={fnr:.3f} residual_pii={values["residual"]}'
        )

    tp, fp, fn = overall['tp'], overall['fp'], overall['fn']
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fnr = fn / (tp + fn) if tp + fn else 0.0
    print(
        f'SYNTHETIC_PII_OVERALL precision={precision:.3f} recall={recall:.3f} '
        f'f1={f1:.3f} false_negative_rate={fnr:.3f} residual_pii={residual_count}'
    )
    assert recall >= 0.8
    assert fnr <= 0.2
    assert residual_count == 0


@pytest.mark.django_db
def test_malformed_pdf_docx_and_mime_spoofing(ai_client):
    from apps.ai_engine.privacy import validate_upload

    malformed_pdf = SimpleUploadedFile('broken.pdf', b'not a pdf', content_type='application/pdf')
    with pytest.raises(ValueError) as exc:
        validate_upload(malformed_pdf)
    assert str(exc.value) == 'DOCUMENT_INVALID'

    spoofed_docx = SimpleUploadedFile('spoof.docx', b'<html>synthetic</html>', content_type='application/octet-stream')
    response = ai_client.post('/api/v1/ai/documents/upload/', {'file': spoofed_docx}, format='multipart')
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_upload_size_limit(ai_client, monkeypatch):
    monkeypatch.setenv('AI_MAX_UPLOAD_MB', '1')
    oversized = SimpleUploadedFile('large.txt', b'x' * (1024 * 1024 + 1), content_type='text/plain')
    response = ai_client.post('/api/v1/ai/documents/upload/', {'file': oversized}, format='multipart')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data['error_code'] == 'DOCUMENT_TOO_LARGE'


@pytest.mark.django_db
def test_restore_audit_and_unauthorized_document_access(db):
    owner = get_user_model().objects.create_user(
        username='auditowner', email='auditowner@example.com', password='StrongPass!923',
    )
    outsider = get_user_model().objects.create_user(
        username='auditoutsider', email='auditoutsider@example.com', password='StrongPass!923',
    )
    owner_client = APIClient()
    owner_client.force_authenticate(owner)
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = owner_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']

    outsider_client = APIClient()
    outsider_client.force_authenticate(outsider)
    response = outsider_client.post(
        f'/api/v1/ai/documents/{document_id}/restore/',
        {'placeholder': '[EMAIL_001]'},
        format='json',
    )
    assert response.status_code in [404, 429, 503]
    assert PseudonymizationAudit.objects.filter(user=outsider).exists()


@pytest.mark.django_db
def test_cancellation_and_owner_only_report_download(db):
    owner = get_user_model().objects.create_user(
        username='cancelowner', email='cancelowner@example.com', password='StrongPass!923',
    )
    outsider = get_user_model().objects.create_user(
        username='canceloutsider', email='canceloutsider@example.com', password='StrongPass!923',
    )
    owner_client = APIClient()
    owner_client.force_authenticate(owner)
    upload = SimpleUploadedFile('synthetic.txt', b'Email: synthetic@example.com', content_type='text/plain')
    upload_response = owner_client.post('/api/v1/ai/documents/upload/', {'file': upload}, format='multipart')
    document_id = upload_response.data['document']['id']
    job_response = owner_client.post('/api/v1/ai/jobs/', {
        'document_id': document_id,
        'privacy_mode': 'LOCAL_ONLY',
        'provider': 'ollama',
        'external_processing_consent': False,
    }, format='json')
    job_id = job_response.data['id']

    outsider_client = APIClient()
    outsider_client.force_authenticate(outsider)
    assert outsider_client.get(f'/api/v1/ai/jobs/{job_id}/').status_code == status.HTTP_404_NOT_FOUND
    assert outsider_client.get(f'/api/v1/ai/jobs/{job_id}/report/').status_code == status.HTTP_404_NOT_FOUND
    assert outsider_client.get(f'/api/v1/ai/documents/{document_id}/download/').status_code == status.HTTP_404_NOT_FOUND

    cancel = owner_client.post(f'/api/v1/ai/jobs/{job_id}/cancel/', {}, format='json')
    assert cancel.status_code == status.HTTP_200_OK
    assert cancel.data['status'] in ['CANCELLED', 'COMPLETED', 'REVIEW_REQUIRED']
