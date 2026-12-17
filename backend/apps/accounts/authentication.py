import uuid
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

_SIGNER = TimestampSigner(salt='privacyshield.tab_session')
_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 days


def issue_tab_token(user) -> str:
    jti = uuid.uuid4().hex
    return _SIGNER.sign(f'{user.pk}:{jti}')


def revoke_tab_token(raw_token: str) -> None:
    try:
        payload = _SIGNER.unsign(raw_token, max_age=_MAX_AGE_SECONDS)
        _, jti = payload.split(':', 1)
        cache.set(f'revoked_tab_token:{jti}', True, timeout=_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired, ValueError):
        pass


class PerTabBearerAuthentication(BaseAuthentication):
    keyword = 'Bearer'

    def authenticate(self, request):
        auth = request.META.get('HTTP_AUTHORIZATION', '')
        if not auth.startswith(f'{self.keyword} '):
            return None
        raw_token = auth[len(self.keyword) + 1:].strip()
        if not raw_token:
            return None
        try:
            payload = _SIGNER.unsign(raw_token, max_age=_MAX_AGE_SECONDS)
            user_id, jti = payload.split(':', 1)
        except (BadSignature, SignatureExpired, ValueError) as exc:
            raise AuthenticationFailed('Invalid or expired session token.') from exc
        if cache.get(f'revoked_tab_token:{jti}'):
            raise AuthenticationFailed('Session token has been revoked.')
        User = get_user_model()
        try:
            user = User.objects.get(pk=user_id, is_active=True)
        except User.DoesNotExist as exc:
            raise AuthenticationFailed('User not found or inactive.') from exc
        return (user, raw_token)
