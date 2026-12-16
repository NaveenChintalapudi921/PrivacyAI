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
    '/api/v1/auth/register/',
    '/api/v1/auth/token/refresh/',
])
def test_unimplemented_auth_endpoints_return_404(path):
    response = APIClient().post(path, {}, format='json')
    assert response.status_code == 404


@pytest.mark.django_db
def test_session_login_logout_and_current_user():
    user = get_user_model().objects.create_user(
        username='session-user',
        email='session@example.test',
        password='Synthetic-Strong-Password-753!',
    )
    client = APIClient()

    # Unauthenticated request is rejected
    assert client.get('/api/v1/auth/me/').status_code in (401, 403)

    # Successful login
    login_resp = client.post(
        '/api/v1/auth/login/',
        {'email': 'SESSION@example.test', 'password': 'Synthetic-Strong-Password-753!'},
        format='json',
    )
    assert login_resp.status_code == 200
    assert login_resp.data['user']['email'] == 'session@example.test'
    assert 'password' not in login_resp.data['user']
    assert 'sessionid' in login_resp.cookies

    # Authenticated current-user endpoint
    me_resp = client.get('/api/v1/auth/me/')
    assert me_resp.status_code == 200
    assert me_resp.data['id'] == user.id

    # Successful logout invalidates session
    logout_resp = client.post('/api/v1/auth/logout/', {}, format='json')
    assert logout_resp.status_code == 200
    assert client.get('/api/v1/auth/me/').status_code in (401, 403)


@pytest.mark.django_db
def test_session_login_invalid_password_and_inactive_user():
    user = get_user_model().objects.create_user(
        username='inactive-user',
        email='inactive@example.test',
        password='Synthetic-Strong-Password-753!',
    )
    client = APIClient()

    bad_pw = client.post(
        '/api/v1/auth/login/',
        {'email': 'inactive@example.test', 'password': 'Wrong-Password-123!'},
        format='json',
    )
    assert bad_pw.status_code == 401

    user.is_active = False
    user.save(update_fields=['is_active'])

    inactive_resp = client.post(
        '/api/v1/auth/login/',
        {'email': 'inactive@example.test', 'password': 'Synthetic-Strong-Password-753!'},
        format='json',
    )
    assert inactive_resp.status_code == 401


@pytest.mark.django_db
def test_csrf_enforcement_for_session_authenticated_requests():
    get_user_model().objects.create_user(
        username='csrf-user',
        email='csrf@example.test',
        password='Synthetic-Strong-Password-753!',
    )
    client = APIClient(enforce_csrf_checks=True)

    csrf_resp = client.get('/api/v1/auth/csrf/')
    assert csrf_resp.status_code == 200
    csrf_token = csrf_resp.cookies['csrftoken'].value

    login_resp = client.post(
        '/api/v1/auth/login/',
        {'email': 'csrf@example.test', 'password': 'Synthetic-Strong-Password-753!'},
        format='json',
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert login_resp.status_code == 200

    # State-changing request without CSRF token is rejected
    no_csrf_logout = client.post('/api/v1/auth/logout/', {}, format='json')
    assert no_csrf_logout.status_code == 403

    # State-changing request with valid CSRF token succeeds
    # Note: login() rotates the CSRF token or keeps it valid; fetch fresh cookie if updated
    active_csrf = client.cookies.get('csrftoken').value
    ok_logout = client.post(
        '/api/v1/auth/logout/',
        {},
        format='json',
        HTTP_X_CSRFTOKEN=active_csrf,
    )
    assert ok_logout.status_code == 200


@pytest.mark.django_db
def test_session_cookie_settings_and_org_membership_preservation(settings):
    from apps.enterprise.models import Organization, OrganizationMembership

    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_SAMESITE in ('Lax', 'None', 'Strict')
    assert settings.CSRF_COOKIE_SAMESITE in ('Lax', 'None', 'Strict')

    user = get_user_model().objects.create_user(
        username='org-user',
        email='org@example.test',
        password='Synthetic-Strong-Password-753!',
    )
    org = Organization.objects.create(name='Test Org', slug='test-org-session')
    OrganizationMembership.objects.create(
        organization=org,
        user=user,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )

    client = APIClient()
    client.post(
        '/api/v1/auth/login/',
        {'email': 'org@example.test', 'password': 'Synthetic-Strong-Password-753!'},
        format='json',
    )
    me_resp = client.get('/api/v1/auth/me/')
    assert me_resp.status_code == 200
    assert OrganizationMembership.objects.filter(
        organization=org,
        user_id=me_resp.data['id'],
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
        is_active=True,
    ).exists()
