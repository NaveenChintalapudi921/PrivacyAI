from django.contrib.auth import authenticate, login, logout
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.serializers import LoginSerializer, UserSerializer


class LoginRateThrottle(ScopedRateThrottle):
    scope = 'auth_login'


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf_token_view(request):
    """Issue a CSRF cookie for session-authenticated clients."""
    return Response({'detail': 'CSRF cookie set.'})


@api_view(['POST'])
@permission_classes([AllowAny])
def register_view(request):
    """Register a new user in public.users and establish a Django session."""
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError as DjangoValidationError
    from django.db import transaction
    from .models import CustomUser

    data = request.data or {}
    email = str(data.get('email') or '').strip().lower()
    first_name = str(data.get('first_name') or '').strip()
    last_name = str(data.get('last_name') or '').strip()
    password = data.get('password') or ''
    confirm_password = data.get('confirm_password') or data.get('password_confirmation') or ''

    if not email or not password:
        return Response({'detail': 'Email and password are required.'}, status=status.HTTP_400_BAD_REQUEST)
    if password != confirm_password:
        return Response({'detail': 'Passwords do not match.'}, status=status.HTTP_400_BAD_REQUEST)
    if CustomUser.objects.filter(email__iexact=email).exists():
        return Response({'detail': 'A user with this email already exists.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        validate_password(password)
    except DjangoValidationError as exc:
        return Response({'detail': ' '.join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

    username_base = email.split('@')[0] or 'user'
    username = username_base
    suffix = 1
    while CustomUser.objects.filter(username=username).exists():
        username = f'{username_base}_{suffix}'
        suffix += 1

    with transaction.atomic():
        user = CustomUser(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
            is_staff=False,
            is_superuser=False,
        )
        user.set_password(password)
        user.save()

    login(request, user)
    return Response({'user': UserSerializer(user).data}, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def login_view(request):
    """Authenticate a user with email/password and establish a Django session."""
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    email = serializer.validated_data['email'].strip().lower()
    password = serializer.validated_data['password']
    user = authenticate(request, username=email, password=password)
    if user is None:
        return Response(
            {'detail': 'Invalid email or password.'},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        return Response(
            {'detail': 'This account is inactive.'},
            status=status.HTTP_403_FORBIDDEN,
        )

    from .authentication import issue_tab_token
    login(request, user)
    return Response({'user': UserSerializer(user).data, 'access_token': issue_tab_token(user)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """Flush the current Django session or revoke the per-tab bearer token."""
    from .authentication import revoke_tab_token
    auth = request.META.get('HTTP_AUTHORIZATION', '')
    if auth.startswith('Bearer '):
        revoke_tab_token(auth[7:].strip())
    else:
        logout(request)
    return Response({'detail': 'Logged out.'})


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def current_user_view(request):
    if request.method == 'PATCH':
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
    return Response(UserSerializer(request.user).data)
