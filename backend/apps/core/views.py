"""
Core app - System health and information endpoints.
"""

import os
from uuid import UUID

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.db import connection
from django.db.utils import OperationalError
from django.utils import timezone


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check_view(request):
    """
    Health check endpoint.
    
    GET /api/v1/health/
    """
    return Response(
        {
            'status': 'healthy',
            'service': 'PrivacyShield AI API',
            'version': '1.0.0',
        },
        status=status.HTTP_200_OK,
    )


@api_view(['GET'])
@permission_classes([AllowAny])
def database_health_view(request):
    """
    Database health check endpoint.
    
    GET /api/v1/health/database/
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        return Response(
            {
                'status': 'connected',
                'message': 'Database connection successful',
            },
            status=status.HTTP_200_OK,
        )
    except OperationalError:
        return Response(
            {
                'status': 'disconnected',
                'message': 'Database connection failed',
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


@api_view(['GET'])
@permission_classes([AllowAny])
def system_info_view(request):
    """
    System information endpoint.
    
    GET /api/v1/system/info/
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        db_status = 'connected'
    except OperationalError:
        db_status = 'disconnected'

    return Response(
        {
            'registered_agents': 0,
            'protected_datasets': 0,
            'blocked_requests': 0,
            'security_events': 0,
            'backend_status': 'healthy',
            'database_status': db_status,
        },
        status=status.HTTP_200_OK,
    )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def operational_health_view(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        database_status = 'connected'
    except OperationalError:
        database_status = 'disconnected'

    media_root = settings.PRIVATE_MEDIA_ROOT
    storage_available = os.path.isdir(media_root) and os.access(
        media_root,
        os.R_OK | os.W_OK,
    )

    redis_status = 'unavailable'
    worker_status = 'unavailable'
    active_workers = 0
    broker_url = getattr(settings, 'CELERY_BROKER_URL', '')
    if broker_url:
        try:
            import redis
        except ModuleNotFoundError as exc:
            if exc.name != 'redis':
                raise
        else:
            client = None
            try:
                client = redis.Redis.from_url(
                    broker_url,
                    socket_connect_timeout=1,
                    socket_timeout=1,
                )
                if client.ping():
                    redis_status = 'connected'
            except redis.exceptions.AuthenticationError:
                redis_status = 'authentication_failed'
            except (redis.exceptions.RedisError, ValueError):
                redis_status = 'disconnected'
            finally:
                if client is not None:
                    client.close()

            if redis_status == 'connected':
                try:
                    from celery.exceptions import CeleryError
                    from kombu.exceptions import OperationalError as BrokerOperationalError
                    from config.celery import app as celery_app
                except ModuleNotFoundError as exc:
                    if exc.name not in {'celery', 'kombu'}:
                        raise
                else:
                    try:
                        active_workers = len(celery_app.control.ping(timeout=1.0))
                        worker_status = 'connected' if active_workers else 'unavailable'
                    except redis.exceptions.AuthenticationError:
                        redis_status = 'authentication_failed'
                    except (BrokerOperationalError, CeleryError, redis.exceptions.RedisError):
                        worker_status = 'disconnected'

    privacy_mode = os.getenv('AI_PRIVACY_MODE', 'LOCAL_ONLY').strip().upper()
    ai_connectivity = 'unavailable'
    ai_error = None
    if privacy_mode == 'LOCAL_ONLY':
        try:
            from apps.ai_engine.llm import ProviderFactory

            health = ProviderFactory.create('ollama').health_check()
            ai_connectivity = 'connected' if health['available'] else 'disconnected'
            ai_error = health['error']
        except (RuntimeError, ValueError):
            ai_connectivity = 'disconnected'
            ai_error = 'AI_PROVIDER_UNAVAILABLE'

    audit_status = 'unavailable'
    audit_chain_valid = None
    organization_id = None
    memberships = request.user.enterprise_memberships.filter(is_active=True)
    requested_organization = request.headers.get('X-Organization-ID')
    if requested_organization:
        try:
            membership = memberships.filter(
                organization_id=UUID(requested_organization),
            ).first()
        except (TypeError, ValueError):
            membership = None
    else:
        membership = memberships.order_by('created_at').first()
    if membership:
        organization_id = str(membership.organization_id)
        from apps.enterprise.services import verify_audit_chain

        verification = verify_audit_chain(membership.organization)
        audit_chain_valid = verification['verified']
        audit_status = 'verified' if audit_chain_valid else 'failed'

    return Response({
        'checked_at': timezone.now().isoformat(),
        'api': {'status': 'connected'},
        'database': {'status': database_status},
        'redis': {'status': redis_status},
        'worker': {
            'status': worker_status,
            'active_workers': active_workers,
            'mode': 'celery' if broker_url else 'local_executor',
        },
        'ai': {
            'mode': privacy_mode,
            'status': 'local_only' if privacy_mode == 'LOCAL_ONLY' else 'unavailable',
            'provider': 'ollama' if privacy_mode == 'LOCAL_ONLY' else None,
            'connectivity': ai_connectivity,
            'safe_error': ai_error,
        },
        'storage': {
            'status': 'available' if storage_available else 'unavailable',
            'writable': bool(storage_available),
        },
        'last_backup': {'status': 'unavailable', 'timestamp': None},
        'audit_integrity': {
            'status': audit_status,
            'chain_valid': audit_chain_valid,
            'organization_id': organization_id,
            'signed_checkpoint': 'unavailable',
            'external_anchor': False,
        },
    })
