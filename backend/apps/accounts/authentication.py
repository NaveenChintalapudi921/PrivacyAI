import re
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed

from common.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    SupabaseUnavailable,
    get_supabase_user,
)


class SupabaseAuthUnavailable(APIException):
    status_code = 503
    default_detail = 'Supabase authentication is temporarily unavailable.'
    default_code = 'supabase_auth_unavailable'


def _username_for(auth_user, email, user_id):
    metadata = auth_user.get('user_metadata')
    requested = metadata.get('username') if isinstance(metadata, dict) else None
    candidate = requested or email.split('@', 1)[0]
    username = re.sub(r'[^A-Za-z0-9.@+_-]', '-', str(candidate)).strip('.-+_')[:140]
    username = username or 'user'
    User = get_user_model()
    if User.objects.filter(username__iexact=username).exists():
        username = f'{username[:140]}-{user_id.hex[:8]}'
    return username


@transaction.atomic
def _get_or_link_user(auth_user):
    User = get_user_model()
    try:
        user_id = uuid.UUID(str(auth_user.get('id')))
    except (ValueError, TypeError, AttributeError) as exc:
        raise AuthenticationFailed('Supabase returned an invalid user identity.') from exc

    email = auth_user.get('email')
    if not isinstance(email, str) or not email.strip():
        raise AuthenticationFailed('This Supabase account must have an email address.')
    email = email.strip().lower()

    user = User.objects.select_for_update().filter(supabase_user_id=user_id).first()
    if user:
        conflicting_email = User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists()
        if conflicting_email:
            raise AuthenticationFailed('The Supabase account email is already linked to another profile.')
        if user.email != email:
            user.email = email
            user.save(update_fields=['email', 'updated_at'])
        return user

    user = User.objects.select_for_update().filter(email__iexact=email).first()
    if user:
        if user.supabase_user_id:
            raise AuthenticationFailed('This profile is linked to a different Supabase account.')
        if not auth_user.get('email_confirmed_at'):
            raise AuthenticationFailed('Confirm your Supabase email before linking an existing profile.')
        if not user.is_active:
            raise AuthenticationFailed('This account is inactive.')
        user.supabase_user_id = user_id
        user.save(update_fields=['supabase_user_id', 'updated_at'])
        return user

    user = User(
        username=_username_for(auth_user, email, user_id),
        email=email,
        supabase_user_id=user_id,
    )
    user.set_unusable_password()
    user.save()
    return user


class SupabaseAuthentication(BaseAuthentication):
    def authenticate(self, request):
        authorization = get_authorization_header(request).split()
        if not authorization:
            return None
        if authorization[0].lower() != b'bearer':
            return None
        if len(authorization) != 2:
            raise AuthenticationFailed('Invalid authorization header.')

        try:
            access_token = authorization[1].decode('utf-8')
            auth_user = get_supabase_user(access_token)
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed('Invalid authorization token.') from exc
        except SupabaseRequestError as exc:
            if exc.status_code in (401, 403):
                raise AuthenticationFailed('Invalid or expired Supabase session.') from exc
            raise SupabaseAuthUnavailable() from exc
        except (SupabaseConfigurationError, SupabaseUnavailable) as exc:
            raise SupabaseAuthUnavailable() from exc

        user = _get_or_link_user(auth_user)
        if not user.is_active:
            raise AuthenticationFailed('This account is inactive.')
        return user, access_token

    def authenticate_header(self, request):
        return 'Bearer'
