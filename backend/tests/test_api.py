"""Backend API tests."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def test_user(db):
    return User.objects.create_user(
        email='test@example.com',
        username='testuser',
        password='testpass123',
    )


@pytest.mark.django_db
def test_health_check(api_client):
    response = api_client.get('/api/v1/health/')
    assert response.status_code == status.HTTP_200_OK
    assert response.data['status'] == 'healthy'
    assert response.data['service'] == 'PrivacyShield AI API'


@pytest.mark.django_db
def test_database_health(api_client):
    response = api_client.get('/api/v1/health/database/')
    assert response.status_code == status.HTTP_200_OK
    assert response.data['status'] in ['connected', 'disconnected']


@pytest.mark.django_db
def test_current_user(api_client, test_user):
    api_client.force_authenticate(user=test_user)
    response = api_client.get('/api/v1/auth/me/')
    assert response.status_code == status.HTTP_200_OK
    assert response.data['email'] == 'test@example.com'


@pytest.mark.django_db
def test_current_user_unauthenticated(api_client):
    response = api_client.get('/api/v1/auth/me/')
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_system_info(api_client):
    response = api_client.get('/api/v1/system/info/')
    assert response.status_code == status.HTTP_200_OK
    assert 'registered_agents' in response.data
    assert 'protected_datasets' in response.data
    assert 'blocked_requests' in response.data
    assert 'security_events' in response.data
    assert 'backend_status' in response.data
    assert 'database_status' in response.data


@pytest.mark.django_db
def test_operational_health_requires_authentication(api_client):
    response = api_client.get('/api/v1/system/operational/')
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_operational_health_reports_real_unavailable_services(api_client, test_user, monkeypatch):
    from django.conf import settings
    from unittest.mock import patch

    class LocalProvider:
        def health_check(self):
            return {'available': False, 'error': 'AI_PROVIDER_UNAVAILABLE'}

    monkeypatch.setattr(settings, 'CELERY_BROKER_URL', '')
    monkeypatch.setenv('AI_PRIVACY_MODE', 'LOCAL_ONLY')
    monkeypatch.setenv('AI_PROVIDER', 'gemini')
    api_client.force_authenticate(user=test_user)
    with patch(
        'apps.ai_engine.llm.ProviderFactory.create',
        return_value=LocalProvider(),
    ) as create_provider:
        response = api_client.get(
            '/api/v1/system/operational/',
            HTTP_X_ORGANIZATION_ID='not-a-uuid',
        )

    create_provider.assert_called_once_with('ollama')
    assert response.status_code == status.HTTP_200_OK
    assert response.data['api']['status'] == 'connected'
    assert response.data['database']['status'] == 'connected'
    assert response.data['redis']['status'] == 'unavailable'
    assert response.data['worker']['status'] == 'unavailable'
    assert response.data['worker']['mode'] == 'local_executor'
    assert response.data['ai']['status'] == 'local_only'
    assert response.data['ai']['connectivity'] == 'disconnected'
    assert response.data['last_backup'] == {'status': 'unavailable', 'timestamp': None}
    assert response.data['audit_integrity']['status'] == 'unavailable'
    assert response.data['audit_integrity']['external_anchor'] is False
    assert 'SECRET_KEY' not in response.data


@pytest.mark.django_db
def test_profile_patch_and_privileged_fields(api_client, test_user):
    api_client.force_authenticate(user=test_user)
    response = api_client.patch('/api/v1/auth/me/', {
        'first_name': 'Privacy',
        'last_name': 'Shield',
        'is_staff': True,
        'is_superuser': True,
    })
    assert response.status_code == status.HTTP_200_OK
    assert response.data['first_name'] == 'Privacy'
    test_user.refresh_from_db()
    assert not test_user.is_staff
    assert not test_user.is_superuser


def test_schema_and_documentation(api_client):
    assert api_client.get('/api/schema/').status_code == status.HTTP_200_OK
    assert api_client.get('/api/docs/').status_code == status.HTTP_200_OK
    assert api_client.get('/api/redoc/').status_code == status.HTTP_200_OK
