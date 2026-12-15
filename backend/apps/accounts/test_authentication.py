import uuid

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from common.supabase import SupabaseRequestError, SupabaseUnavailable


@pytest.mark.django_db
def test_supabase_token_links_existing_profile(monkeypatch):
    user = get_user_model().objects.create_user(
        username='existing-user',
        email='existing@example.test',
        password='Synthetic-Strong-Password-753!',
    )
    supabase_id = uuid.uuid4()
    monkeypatch.setattr(
        'apps.accounts.authentication.get_supabase_user',
        lambda token: {
            'id': str(supabase_id),
            'email': 'EXISTING@example.test',
            'email_confirmed_at': '2026-01-01T00:00:00Z',
            'user_metadata': {'username': 'existing-user'},
        },
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer synthetic-access-token')

    response = client.get('/api/v1/auth/me/')

    assert response.status_code == 200
    assert response.data['email'] == 'existing@example.test'
    user.refresh_from_db()
    assert user.supabase_user_id == supabase_id
    assert user.check_password('Synthetic-Strong-Password-753!')


@pytest.mark.django_db
def test_unconfirmed_supabase_email_cannot_claim_existing_profile(monkeypatch):
    user = get_user_model().objects.create_user(
        username='existing-unlinked', email='unlinked@example.test',
    )
    monkeypatch.setattr(
        'apps.accounts.authentication.get_supabase_user',
        lambda token: {'id': str(uuid.uuid4()), 'email': user.email, 'email_confirmed_at': None},
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer synthetic-access-token')
    assert client.get('/api/v1/auth/me/').status_code == 401
    user.refresh_from_db()
    assert user.supabase_user_id is None


@pytest.mark.django_db
def test_supabase_token_creates_profile_without_local_password(monkeypatch):
    supabase_id = uuid.uuid4()
    monkeypatch.setattr(
        'apps.accounts.authentication.get_supabase_user',
        lambda token: {'id': str(supabase_id), 'email': 'new@example.test'},
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer synthetic-access-token')

    response = client.get('/api/v1/auth/me/')

    assert response.status_code == 200
    user = get_user_model().objects.get(supabase_user_id=supabase_id)
    assert user.email == 'new@example.test'
    assert not user.has_usable_password()


@pytest.mark.django_db
def test_supabase_invalid_token_is_unauthorized(monkeypatch):
    def reject_token(token):
        raise SupabaseRequestError(401)

    monkeypatch.setattr('apps.accounts.authentication.get_supabase_user', reject_token)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer expired-token')

    response = client.get('/api/v1/auth/me/')

    assert response.status_code == 401


@pytest.mark.django_db
def test_supabase_auth_outage_is_service_unavailable(monkeypatch):
    def unavailable(token):
        raise SupabaseUnavailable('Supabase could not be reached.')

    monkeypatch.setattr('apps.accounts.authentication.get_supabase_user', unavailable)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer synthetic-access-token')

    response = client.get('/api/v1/auth/me/')

    assert response.status_code == 503


@pytest.mark.parametrize('path', [
    '/api/v1/auth/login/',
    '/api/v1/auth/register/',
    '/api/v1/auth/token/refresh/',
    '/api/v1/auth/logout/',
])
def test_django_auth_endpoints_are_removed(path):
    response = APIClient().post(path, {}, format='json')
    assert response.status_code == 404
