import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Lock
from django.db import transaction
from django.db.utils import OperationalError
from django.db.models import Count
from django.http import HttpResponse
from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .llm import ProviderFactory
from .models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis, PseudonymizationMapping, PseudonymizationAudit
from .privacy import validate_upload, save_private_upload, process_job
from .storage import PrivateObjectNotFound, PrivateStorageError, read_private_file
from .serializers import ProtectedDocumentSerializer, AIProcessingJobSerializer
from .pseudonymization import decrypt_with_rotation, MappingEncryptionUnavailable
from django.core.exceptions import ObjectDoesNotExist
from .services.copilot import answer_privacy_question
from .demo import DEMO_ROLES, demo_catalog, provision_demo_documents


def get_request_organization(request):
    organization_id = request.headers.get('X-Organization-ID')
    memberships = request.user.enterprise_memberships.filter(is_active=True).select_related('organization')
    if organization_id:
        membership = memberships.filter(organization_id=organization_id).first()
    else:
        membership = memberships.order_by('created_at').first()
    return membership.organization if membership else None


worker_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='ai-worker')
queue_job_claim_lock = Lock()


def queue_job(job, *, provider, privacy_mode, consent, consent_timestamp, consent_version, policy_version):
    now = timezone.now()
    celery_enabled = bool(settings.CELERY_BROKER_URL)
    for attempt in range(6):
        try:
            with queue_job_claim_lock:
                claimed = AIProcessingJob.objects.filter(
                    id=job.id,
                    status=AIProcessingJob.Status.QUEUED,
                ).update(
                    provider=provider,
                    privacy_mode=privacy_mode,
                    external_processing_consent=consent,
                    consent_timestamp=consent_timestamp,
                    consent_version=consent_version,
                    policy_version=policy_version,
                    status=AIProcessingJob.Status.PROCESSING,
                    started_at=now,
                    worker_lock_at=None if celery_enabled else now,
                    progress_stage='queued',
                )
                if not claimed:
                    return None
                job.refresh_from_db()
            break
        except OperationalError as exc:
            sqlite_database = settings.DATABASES['default']['ENGINE'] == 'django.db.backends.sqlite3'
            sqlite_table_lock = 'database table is locked' in str(exc).lower()
            if not sqlite_database or not sqlite_table_lock or attempt == 5:
                raise
            time.sleep(0.01 * (2 ** attempt))

    if celery_enabled:
        try:
            from kombu.exceptions import OperationalError as BrokerOperationalError
            from .tasks import process_ai_job
        except ModuleNotFoundError as exc:
            if exc.name not in {'celery', 'kombu'}:
                raise
            AIProcessingJob.objects.filter(
                id=job.id,
                status=AIProcessingJob.Status.PROCESSING,
                worker_lock_at__isnull=True,
            ).update(
                status=AIProcessingJob.Status.FAILED,
                error_code='JOB_QUEUE_UNAVAILABLE',
                completed_at=timezone.now(),
            )
            return False

        try:
            process_ai_job.apply_async(
                args=[str(job.id)],
                kwargs={'organization_id': str(job.organization_id)},
            )
        except BrokerOperationalError:
            AIProcessingJob.objects.filter(
                id=job.id,
                status=AIProcessingJob.Status.PROCESSING,
                worker_lock_at__isnull=True,
            ).update(
                status=AIProcessingJob.Status.FAILED,
                error_code='JOB_QUEUE_UNAVAILABLE',
                completed_at=timezone.now(),
            )
            return False
        return True

    document = job.document

    def run_worker():
        try:
            process_job(job, document)
        except Exception:
            AIProcessingJob.objects.filter(id=job.id).update(
                status=AIProcessingJob.Status.FAILED,
                error_code='PROCESSING_FAILED',
                completed_at=timezone.now(),
            )

    try:
        worker_pool.submit(run_worker)
    except RuntimeError:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='JOB_QUEUE_UNAVAILABLE',
            completed_at=timezone.now(),
        )
        return False
    return True


def fail_queued_job(job, error_code, **extra_fields):
    updated = AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.QUEUED,
    ).update(
        status=AIProcessingJob.Status.FAILED,
        error_code=error_code,
        completed_at=timezone.now(),
        **extra_fields,
    )
    if updated:
        job.refresh_from_db()
    return bool(updated)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_health(request):
    return Response({
        'status': 'healthy',
        'local_processing': True,
        'presidio': 'available',
        'synchronous_processing': True,
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def providers(request):
    from .models import LLMProviderConfig
    from .providers.registry import ProviderRegistry
    from .serializers import LLMProviderConfigSerializer
    organization = get_request_organization(request)
    if request.method == 'POST':
        if organization is None:
            return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
        from apps.enterprise.services import append_audit
        from apps.enterprise.services.authorization import AuthorizationService
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            auth_decision = AuthorizationService.authorize_user(request.user, organization, 'organization.settings.manage')
            if not auth_decision.allowed:
                return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
            serializer = LLMProviderConfigSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            if serializer.validated_data.get('is_default'):
                LLMProviderConfig.objects.filter(organization=organization, is_default=True).update(is_default=False)
            instance = serializer.save(organization=organization, created_by=request.user)
            append_audit(request, organization, 'LLM_PROVIDER_CREATED', str(instance.id), 'SUCCESS')
            return Response(LLMProviderConfigSerializer(instance).data, status=status.HTTP_201_CREATED)

    names = ProviderRegistry.supported_types()
    results = []
    if organization is not None:
        from apps.enterprise.services.authorization import AuthorizationService
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            auth_decision = AuthorizationService.authorize_user(request.user, organization, 'compliance.read')
            if auth_decision.allowed:
                qs = LLMProviderConfig.objects.filter(organization=organization)
                results = LLMProviderConfigSerializer(qs, many=True).data
    return Response({'providers': names, 'configured': ProviderFactory.configured_name(), 'results': results})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def provider_availability(request):
    explicit = request.query_params.get('provider')
    try:
        provider = ProviderFactory.create(explicit)
        health = provider.health_check()
        return Response({
            'configured_provider': provider.get_provider_name(),
            'model_name': getattr(provider, 'model', ''),
            'provider_available': bool(health['available']),
            'classification': 'local' if provider.get_provider_name() == 'ollama' else 'cloud',
            'external_processing_enabled': os.getenv('AI_ALLOW_EXTERNAL_PROCESSING', 'false').lower() == 'true',
            'safe_error': health['error'],
        })
    except ValueError:
        return Response({
            'provider_available': False,
            'safe_error': 'AI_PROVIDER_UNAVAILABLE',
        }, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_config(request):
    return Response({
        'privacy_mode': os.getenv('AI_PRIVACY_MODE', 'LOCAL_ONLY'),
        'allow_external_processing': os.getenv('AI_ALLOW_EXTERNAL_PROCESSING', 'false').lower() == 'true',
        'require_external_consent': os.getenv('AI_REQUIRE_EXTERNAL_CONSENT', 'true').lower() == 'true',
        'max_upload_mb': int(os.getenv('AI_MAX_UPLOAD_MB', '10')),
        'max_protection_attempts': int(os.getenv('AI_MAX_PROTECTION_ATTEMPTS', '2')),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_document(request):
    organization = get_request_organization(request)
    dept = (request.data.get('department') or '').strip().lower() if hasattr(request, 'data') else ''
    if organization is not None:
        from apps.enterprise.services.authorization import AuthorizationService
        auth_decision = AuthorizationService.authorize_user(
            request.user, organization, 'document.upload', department=dept
        )
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)

    upload = request.FILES.get('file')
    if not upload:
        return Response({'error_code': 'DOCUMENT_INVALID'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        file_type = validate_upload(upload)
        reference, checksum = save_private_upload(upload, request.user)
    except ValueError as exc:
        return Response({'error_code': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except PrivateStorageError:
        return Response({'error_code': 'STORAGE_UNAVAILABLE'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    organization = get_request_organization(request)
    dept = (request.data.get('department') or '').strip().lower() if hasattr(request, 'data') else ''
    if organization is not None:
        from apps.enterprise.services.authorization import AuthorizationService
        from apps.enterprise.services.db_context import tenant_transaction
        auth_decision = AuthorizationService.authorize_user(
            request.user, organization, 'document.upload', department=dept
        )
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        with tenant_transaction(request.user, organization):
            job = AIProcessingJob.objects.create(user=request.user, organization=organization)
            document = ProtectedDocument.objects.create(
                user=request.user,
                job=job,
                organization=organization,
                department=dept,
                original_file_reference=reference,
                original_filename=upload.name,
                file_type=file_type,
                file_size=upload.size,
                checksum=checksum,
            )
    else:
        job = AIProcessingJob.objects.create(user=request.user, organization=None)
        document = ProtectedDocument.objects.create(
            user=request.user,
            job=job,
            organization=None,
            department=dept,
            original_file_reference=reference,
            original_filename=upload.name,
            file_type=file_type,
            file_size=upload.size,
            checksum=checksum,
        )
    return Response({
        'document': ProtectedDocumentSerializer(document).data,
        'job': AIProcessingJobSerializer(job, context={'request': request}).data,
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_list(request):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.authorization import AuthorizationService
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            qs = ProtectedDocument.objects.filter(organization=organization).select_related('job', 'analysis').order_by('-created_at')
            documents = [
                doc for doc in qs
                if AuthorizationService.authorize_user(request.user, organization, 'document.read', resource=doc).allowed
            ]
    else:
        documents = ProtectedDocument.objects.filter(user=request.user, organization__isnull=True).select_related('job', 'analysis').order_by('-created_at')
    return Response({'results': ProtectedDocumentSerializer(documents, many=True).data})


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def demo_documents(request):
    organization = get_request_organization(request)
    if not organization:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_403_FORBIDDEN)
    if request.method == 'POST':
        if not request.user.enterprise_memberships.filter(
            organization=organization, is_active=True, role__in=DEMO_ROLES,
        ).exists():
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
        try:
            provision_demo_documents(organization, request.user)
        except PermissionError:
            return Response({'error_code': 'PERMISSION_DENIED'}, status=status.HTTP_403_FORBIDDEN)
        except PrivateStorageError:
            return Response({'error_code': 'DEMO_STORAGE_UNAVAILABLE'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({'results': [{
        'code': item['code'], 'name': item['name'], 'file_type': item['file_type'],
        'document': ProtectedDocumentSerializer(item['document']).data if item['document'] else None,
    } for item in demo_catalog(organization, request.user)]})


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def document_detail(request, document_id):
    organization = get_request_organization(request)
    if organization is not None:
        from apps.enterprise.services import append_audit
        from apps.enterprise.services.authorization import AuthorizationService
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            try:
                document = ProtectedDocument.objects.get(
                    id=document_id,
                    organization=organization,
                )
            except ProtectedDocument.DoesNotExist:
                return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
            if request.method == 'PATCH':
                dept = (request.data.get('department') or '').strip().lower()
                auth_decision = AuthorizationService.authorize_user(
                    request.user, organization, 'document.upload', resource=document, department=dept
                )
                if not auth_decision.allowed:
                    return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
                document.department = dept
                document.save(update_fields=['department'])
                append_audit(request, organization, 'DOCUMENT_DEPARTMENT_UPDATED', str(document.id), 'SUCCESS')
                return Response(ProtectedDocumentSerializer(document).data)
            auth_decision = AuthorizationService.authorize_user(
                request.user, organization, 'document.read', resource=document
            )
            if not auth_decision.allowed:
                return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
            return Response(ProtectedDocumentSerializer(document).data)
    try:
        document = ProtectedDocument.objects.get(
            id=document_id,
            organization__isnull=True,
            user=request.user,
        )
    except ProtectedDocument.DoesNotExist:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    return Response(ProtectedDocumentSerializer(document).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_search(request):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            documents = ProtectedDocument.objects.filter(user=request.user, organization=organization)
            query = request.query_params.get('q', '').strip()
            file_type = request.query_params.get('file_type')
            if query:
                documents = documents.filter(original_filename__icontains=query)
            if file_type:
                documents = documents.filter(file_type=file_type)
            serialized = ProtectedDocumentSerializer(list(documents.order_by('-created_at')), many=True).data
        return Response({'results': serialized})
    documents = ProtectedDocument.objects.filter(user=request.user, organization__isnull=True)
    query = request.query_params.get('q', '').strip()
    file_type = request.query_params.get('file_type')
    if query:
        documents = documents.filter(original_filename__icontains=query)
    if file_type:
        documents = documents.filter(file_type=file_type)
    return Response({'results': ProtectedDocumentSerializer(documents.order_by('-created_at')[:200], many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_versions(request, document_id):
    organization = get_request_organization(request)
    try:
        document = ProtectedDocument.objects.get(
            id=document_id,
            user=request.user,
            organization=organization,
        )
    except ProtectedDocument.DoesNotExist:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    from apps.enterprise.serializers import DocumentVersionSerializer
    from apps.enterprise.models import DocumentVersion
    versions = DocumentVersion.objects.filter(document=document).order_by('-version_number')
    return Response({'results': DocumentVersionSerializer(versions, many=True).data})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def start_job(request):
    return start_job_impl(request)


def start_job_impl(request):
    serializer = AIProcessingJobSerializer(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    organization = get_request_organization(request)
    document = ProtectedDocument.objects.select_related('job').get(
        id=serializer.validated_data['document_id'],
        user=request.user,
        organization=organization,
    )
    job = document.job
    if job.status == AIProcessingJob.Status.PROCESSING:
        return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
    if job.status != AIProcessingJob.Status.QUEUED:
        return Response({
            'error_code': 'DUPLICATE_JOB_SUBMISSION',
        }, status=status.HTTP_409_CONFLICT)
    privacy_mode = request.data.get('privacy_mode', 'LOCAL_ONLY')
    consent = bool(request.data.get('external_processing_consent', False))
    if privacy_mode not in ('LOCAL_ONLY', 'SANITIZED_CLOUD', 'CLOUD_DISABLED'):
        if not fail_queued_job(job, 'PRIVACY_MODE_INVALID'):
            return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
        job.refresh_from_db()
        return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_400_BAD_REQUEST)
    if privacy_mode == 'CLOUD_DISABLED':
        if not fail_queued_job(job, 'EXTERNAL_CONSENT_REQUIRED'):
            return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
        job.refresh_from_db()
        return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_400_BAD_REQUEST)
    consent_timestamp = None
    consent_version = ''
    if privacy_mode == 'SANITIZED_CLOUD':
        if os.getenv('AI_ALLOW_EXTERNAL_PROCESSING', 'false').lower() != 'true' or not consent:
            if not fail_queued_job(job, 'EXTERNAL_CONSENT_REQUIRED'):
                return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
            job.refresh_from_db()
            return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_400_BAD_REQUEST)
        consent_timestamp = timezone.now()
        consent_version = str(request.data.get('consent_version', 'v1'))
    provider = request.data.get('provider', 'ollama')
    if provider not in ('ollama', 'gemini'):
        return Response({'error_code': 'AI_PROVIDER_UNAVAILABLE'}, status=status.HTTP_400_BAD_REQUEST)
    if privacy_mode != 'LOCAL_ONLY':
        try:
            provider_health = ProviderFactory.create(provider).health_check()
            if not provider_health['available']:
                if not fail_queued_job(job, provider_health['error'] or 'AI_PROVIDER_UNAVAILABLE'):
                    return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
                job.refresh_from_db()
                return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except (ValueError, RuntimeError):
            if not fail_queued_job(job, 'AI_PROVIDER_UNAVAILABLE'):
                return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
            job.refresh_from_db()
            return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    from apps.enterprise.models import OrganizationMembership, PrivacyPolicy
    from apps.enterprise.services import evaluate_policy_admission
    policy_version = job.policy_version
    active_policies = PrivacyPolicy.objects.filter(organization=organization, active=True)
    user_role = OrganizationMembership.objects.filter(
        organization=organization,
        user=request.user,
        is_active=True,
    ).values_list('role', flat=True).first() or ''
    for policy in active_policies:
        outcome = evaluate_policy_admission(policy, {
            'risk_score': 0,
            'privacy_mode': privacy_mode,
            'verification_status': 'PENDING',
            'document_type': document.file_type,
            'user_role': user_role,
        })
        if outcome['result'] == 'VIOLATION':
            if not fail_queued_job(
                job,
                'POLICY_VIOLATION',
                provider=provider,
                privacy_mode=privacy_mode,
                external_processing_consent=consent,
                consent_timestamp=consent_timestamp,
                consent_version=consent_version,
                policy_version=policy.version,
            ):
                return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
            job.refresh_from_db()
            return Response(AIProcessingJobSerializer(job).data, status=status.HTTP_400_BAD_REQUEST)
        policy_version = policy.version

    queued = queue_job(
        job,
        provider=provider,
        privacy_mode=privacy_mode,
        consent=consent,
        consent_timestamp=consent_timestamp,
        consent_version=consent_version,
        policy_version=policy_version,
    )
    if queued is None:
        return Response({'error_code': 'DUPLICATE_JOB_SUBMISSION'}, status=status.HTTP_409_CONFLICT)
    if not queued:
        return Response({'error_code': 'JOB_QUEUE_UNAVAILABLE'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    job.refresh_from_db()
    return Response(AIProcessingJobSerializer(job).data)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def job_collection(request):
    if request.method == 'POST':
        return start_job_impl(request)
    return job_list(request)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def job_list(request):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            jobs = list(AIProcessingJob.objects.filter(user=request.user, organization=organization))
            return Response({'results': AIProcessingJobSerializer(jobs, many=True).data})
    jobs = AIProcessingJob.objects.filter(user=request.user, organization__isnull=True)
    return Response({'results': AIProcessingJobSerializer(jobs, many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def job_detail(request, job_id):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            try:
                job = AIProcessingJob.objects.get(id=job_id, user=request.user, organization=organization)
            except AIProcessingJob.DoesNotExist:
                return Response({'error_code': 'JOB_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
            return Response(AIProcessingJobSerializer(job).data)
    try:
        job = AIProcessingJob.objects.get(id=job_id, user=request.user, organization__isnull=True)
    except AIProcessingJob.DoesNotExist:
        return Response({'error_code': 'JOB_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    return Response(AIProcessingJobSerializer(job).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancel_job(request, job_id):
    try:
        organization = get_request_organization(request)
        job = AIProcessingJob.objects.get(id=job_id, user=request.user, organization=organization)
    except AIProcessingJob.DoesNotExist:
        return Response({'error_code': 'JOB_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    AIProcessingJob.objects.filter(
        id=job.id,
        status__in=[AIProcessingJob.Status.QUEUED, AIProcessingJob.Status.PROCESSING],
    ).update(
        status=AIProcessingJob.Status.CANCELLED,
        error_code='PROCESSING_CANCELLED',
        completed_at=timezone.now(),
        worker_lock_at=None,
    )
    job.refresh_from_db()
    return Response(AIProcessingJobSerializer(job).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def job_report(request, job_id):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            try:
                job = AIProcessingJob.objects.select_related('document').get(
                    id=job_id,
                    user=request.user,
                    organization=organization,
                )
                analysis = PrivacyAnalysis.objects.get(document=job.document)
            except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
                return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
            return Response(analysis.report_data)
    try:
        job = AIProcessingJob.objects.select_related('document').get(
            id=job_id,
            user=request.user,
            organization__isnull=True,
        )
        analysis = PrivacyAnalysis.objects.get(document=job.document)
    except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
        return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    return Response(analysis.report_data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def job_copilot(request, job_id):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            try:
                job = AIProcessingJob.objects.get(
                    id=job_id,
                    user=request.user,
                    organization=organization,
                )
                analysis = PrivacyAnalysis.objects.get(document__job=job)
            except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
                return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    else:
        try:
            job = AIProcessingJob.objects.get(
                id=job_id,
                user=request.user,
                organization__isnull=True,
            )
            analysis = PrivacyAnalysis.objects.get(document__job=job)
        except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
            return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    try:
        answer = answer_privacy_question(
            request.data.get('question', ''),
            report=analysis.report_data,
        )
    except ValueError as exc:
        return Response({'error_code': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(answer)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def download_document(request, document_id):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            try:
                document = ProtectedDocument.objects.select_related('analysis', 'job').get(
                    id=document_id,
                    user=request.user,
                    organization=organization,
                )
            except ProtectedDocument.DoesNotExist:
                return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    else:
        try:
            document = ProtectedDocument.objects.select_related('analysis', 'job').get(
                id=document_id,
                user=request.user,
                organization__isnull=True,
            )
        except ProtectedDocument.DoesNotExist:
            return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if (
        document.job.organization_id != document.organization_id
        or document.job.user_id != document.user_id
    ):
        return Response({'error_code': 'DOCUMENT_RELEASE_BLOCKED'}, status=status.HTTP_409_CONFLICT)
    if (
        document.job.status != AIProcessingJob.Status.COMPLETED
        or not document.protected_file_reference
        or document.analysis.verification_status != 'PASSED'
    ):
        return Response({'error_code': 'VERIFICATION_FAILED'}, status=status.HTTP_409_CONFLICT)
    report = document.analysis.report_data if isinstance(document.analysis.report_data, dict) else {}
    if report.get('release_status') in ('REVIEW_REQUIRED', 'REJECTED'):
        return Response({'error_code': 'RELEASE_NOT_APPROVED'}, status=status.HTTP_409_CONFLICT)

    approval = report.get('approval')
    if isinstance(approval, dict) and approval.get('status') in ('PENDING', 'REJECTED'):
        return Response({'error_code': 'RELEASE_NOT_APPROVED'}, status=status.HTTP_409_CONFLICT)

    policy_evaluation = report.get('policy_evaluation')
    if isinstance(policy_evaluation, dict):
        policy_result = policy_evaluation.get('result')
        if policy_result == 'VIOLATION':
            from apps.enterprise.models import DocumentReview
            from apps.enterprise.services import REVIEWABLE_POLICY_HOLDS

            review = DocumentReview.objects.filter(
                job=document.job,
                organization=document.organization,
            ).first()
            violations = policy_evaluation.get('violations')
            review_codes = review.policy_hold_codes if review else None
            if (
                not review
                or review.status != DocumentReview.Status.APPROVED
                or not isinstance(violations, list)
                or not violations
                or any(not isinstance(code, str) or code not in REVIEWABLE_POLICY_HOLDS for code in violations)
                or not isinstance(review_codes, list)
                or sorted(set(violations)) != sorted(set(review_codes))
                or policy_evaluation.get('conflicts')
            ):
                return Response({'error_code': 'RELEASE_NOT_APPROVED'}, status=status.HTTP_409_CONFLICT)
        elif policy_result not in (None, 'COMPLIANT'):
            return Response({'error_code': 'POLICY_RELEASE_BLOCKED'}, status=status.HTTP_409_CONFLICT)

    try:
        protected_content = read_private_file(document.protected_file_reference, request.user)
    except PrivateObjectNotFound:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    except PrivateStorageError:
        return Response({'error_code': 'STORAGE_UNAVAILABLE'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    from .services.residual import inspect_residual_types
    try:
        residual_types = inspect_residual_types(protected_content.decode('utf-8'))
    except UnicodeDecodeError:
        residual_types = {'INVALID_PROTECTED_OUTPUT'}
    if residual_types:
        from apps.enterprise.services import append_audit_for_user
        append_audit_for_user(
            request.user, organization, 'DOCUMENT_RELEASE_BLOCKED',
            f'document:{document.id}', 'VERIFICATION_FAILED',
        )
        return Response({'error_code': 'VERIFICATION_FAILED'}, status=status.HTTP_409_CONFLICT)
    response = HttpResponse(protected_content, content_type='text/plain')
    response['Content-Disposition'] = 'attachment; filename="protected.txt"'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def restore_pseudonym(request, document_id):
    organization = get_request_organization(request)
    if organization:
        from apps.enterprise.services.db_context import tenant_transaction
        with tenant_transaction(request.user, organization):
            return _restore_pseudonym_impl(request, document_id)
    return _restore_pseudonym_impl(request, document_id)


def _restore_pseudonym_impl(request, document_id):
    placeholder = str(request.data.get('placeholder', '')).strip()
    if not placeholder:
        PseudonymizationAudit.objects.create(
            user=request.user,
            action='RESTORE',
            result='DENIED',
            placeholder_hint='',
        )
        return Response({'error_code': 'MAPPING_RESTORE_FAILED'}, status=status.HTTP_400_BAD_REQUEST)
    recent_failures = PseudonymizationAudit.objects.filter(
        user=request.user,
        created_at__gte=timezone.now() - timedelta(minutes=10),
        result='DENIED',
    ).count()
    if recent_failures >= 10:
        PseudonymizationAudit.objects.create(
            user=request.user,
            action='RESTORE',
            result='RATE_LIMITED',
            placeholder_hint='',
        )
        return Response({'error_code': 'RESTORE_RATE_LIMITED'}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    try:
        organization = get_request_organization(request)
        document = ProtectedDocument.objects.select_related('job').get(
            id=document_id,
            user=request.user,
            organization=organization,
        )
        from apps.enterprise.models import DocumentReview
        if DocumentReview.objects.filter(
            job=document.job,
            organization=organization,
        ).exists():
            PseudonymizationAudit.objects.create(
                user=request.user,
                document=document,
                action='RESTORE',
                result='DENIED',
                placeholder_hint='',
            )
            return Response({'error_code': 'MAPPING_RESTORE_BLOCKED'}, status=status.HTTP_409_CONFLICT)
        mapping_row = PseudonymizationMapping.objects.filter(document=document).latest('created_at')
        mapping = decrypt_with_rotation(mapping_row.encrypted_mapping)
    except (ProtectedDocument.DoesNotExist, PseudonymizationMapping.DoesNotExist):
        PseudonymizationAudit.objects.create(
            user=request.user,
            action='RESTORE',
            result='DENIED',
            placeholder_hint='',
        )
        return Response({'error_code': 'MAPPING_RESTORE_FAILED'}, status=status.HTTP_404_NOT_FOUND)


        return Response({'error_code': 'MAPPING_RESTORE_FAILED'}, status=status.HTTP_404_NOT_FOUND)
    except MappingEncryptionUnavailable:
        PseudonymizationAudit.objects.create(
            user=request.user,
            action='RESTORE',
            result='FAILED_CLOSED',
            placeholder_hint='',
        )
        return Response({'error_code': 'PSEUDONYMIZATION_DISABLED'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    for key, value in mapping.items():
        if value == placeholder:
            entity_type, original = key.split(':', 1)
            PseudonymizationAudit.objects.create(
                user=request.user,
                document=document,
                action='RESTORE',
                result='SUCCESS',
                placeholder_hint=placeholder[:64],
            )
            return Response({'entity_type': entity_type, 'restored_value': original})
    PseudonymizationAudit.objects.create(
        user=request.user,
        document=document,
        action='RESTORE',
        result='DENIED',
        placeholder_hint='',
    )
    return Response({'error_code': 'MAPPING_RESTORE_FAILED'}, status=status.HTTP_404_NOT_FOUND)


def _get_org_provider_or_404(request, provider_id, permission_code='compliance.read'):
    from .models import LLMProviderConfig
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return None, None, Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, permission_code)
        if not auth_decision.allowed:
            return organization, None, Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        try:
            config = LLMProviderConfig.objects.get(id=provider_id, organization=organization)
        except LLMProviderConfig.DoesNotExist:
            return organization, None, Response({'error_code': 'PROVIDER_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
        return organization, config, None


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def provider_detail(request, provider_id):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services import append_audit
    perm = 'compliance.read' if request.method == 'GET' else 'organization.settings.manage'
    organization, config, err = _get_org_provider_or_404(request, provider_id, perm)
    if err is not None:
        return err
    if request.method == 'GET':
        return Response(LLMProviderConfigSerializer(config).data)
    if request.method == 'DELETE':
        config.delete()
        append_audit(request, organization, 'LLM_PROVIDER_DELETED', str(provider_id), 'SUCCESS')
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = LLMProviderConfigSerializer(config, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    if serializer.validated_data.get('is_default'):
        LLMProviderConfig.objects.filter(organization=organization, is_default=True).exclude(id=config.id).update(is_default=False)
    updated = serializer.save()
    append_audit(request, organization, 'LLM_PROVIDER_UPDATED', str(updated.id), 'SUCCESS')
    return Response(LLMProviderConfigSerializer(updated).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def provider_test(request, provider_id):
    from django.utils import timezone
    from .providers.registry import ProviderRegistry
    from apps.enterprise.services import append_audit
    organization, config, err = _get_org_provider_or_404(request, provider_id, 'organization.settings.manage')
    if err is not None:
        return err
    adapter = ProviderRegistry.create(
        config.provider_type,
        base_url=config.base_url,
        model=config.model,
        api_key=config.get_api_key(),
        timeout=config.timeout_seconds,
        max_tokens=config.max_tokens,
    )
    health = adapter.health_check()
    config.last_health_status = health.available
    config.last_health_error = health.error or ''
    config.last_health_checked_at = timezone.now()
    config.save(update_fields=['last_health_status', 'last_health_error', 'last_health_checked_at'])
    append_audit(request, organization, 'LLM_PROVIDER_TESTED', str(config.id), 'SUCCESS' if health.available else 'FAILED')
    return Response({
        'available': health.available,
        'provider': health.provider,
        'model': health.model,
        'latency_ms': health.latency_ms,
        'error': health.error,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def provider_models(request, provider_id):
    from .providers.registry import ProviderRegistry
    from .providers.exceptions import ProviderError
    _, config, err = _get_org_provider_or_404(request, provider_id, 'compliance.read')
    if err is not None:
        return err
    adapter = ProviderRegistry.create(
        config.provider_type,
        base_url=config.base_url,
        model=config.model,
        api_key=config.get_api_key(),
        timeout=config.timeout_seconds,
    )
    try:
        models = adapter.list_models()
        return Response({'results': [{'id': m.id, 'name': m.name, 'provider': m.provider, 'capabilities': m.capabilities} for m in models]})
    except ProviderError as exc:
        return Response({'error_code': exc.code, 'results': []}, status=exc.status_code or status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def provider_health(request, provider_id):
    _, config, err = _get_org_provider_or_404(request, provider_id, 'compliance.read')
    if err is not None:
        return err
    return Response({
        'id': str(config.id),
        'provider_type': config.provider_type,
        'model': config.model,
        'available': config.last_health_status,
        'error': config.last_health_error or None,
        'checked_at': config.last_health_checked_at,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def provider_activate(request, provider_id):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services import append_audit
    organization, config, err = _get_org_provider_or_404(request, provider_id, 'organization.settings.manage')
    if err is not None:
        return err
    is_active = bool(request.data.get('is_active', True))
    is_default = bool(request.data.get('is_default', False))
    if is_default:
        LLMProviderConfig.objects.filter(organization=organization, is_default=True).exclude(id=config.id).update(is_default=False)
        config.is_default = True
        config.is_active = True
    else:
        config.is_active = is_active
    config.save(update_fields=['is_active', 'is_default', 'updated_at'])
    append_audit(request, organization, 'LLM_PROVIDER_ACTIVATED', str(config.id), 'SUCCESS')
    return Response(LLMProviderConfigSerializer(config).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_list(request):
    from .models import LLMUsageRecord
    from .serializers import LLMUsageRecordSerializer
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'audit.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        qs = LLMUsageRecord.objects.filter(organization=organization)[:100]
        return Response({'results': LLMUsageRecordSerializer(qs, many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_summary(request):
    from django.db.models import Avg, Count, Sum
    from .models import LLMUsageRecord
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'audit.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        agg = LLMUsageRecord.objects.filter(organization=organization).aggregate(
            total_requests=Count('id'),
            total_input_tokens=Sum('input_tokens'),
            total_output_tokens=Sum('output_tokens'),
            total_tokens=Sum('total_tokens'),
            avg_latency_ms=Avg('latency_ms'),
        )
        return Response({
            'total_requests': agg['total_requests'] or 0,
            'total_input_tokens': agg['total_input_tokens'] or 0,
            'total_output_tokens': agg['total_output_tokens'] or 0,
            'total_tokens': agg['total_tokens'] or 0,
            'avg_latency_ms': round(agg['avg_latency_ms'] or 0),
        })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def routing_status(request):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'compliance.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        active = LLMProviderConfig.objects.filter(organization=organization, is_active=True)
        default_provider = active.filter(is_default=True).first() or active.first()
        return Response({
            'default_provider': LLMProviderConfigSerializer(default_provider).data if default_provider else None,
            'active_providers': LLMProviderConfigSerializer(active, many=True).data,
        })


def _get_org_provider_or_404(request, provider_id, permission_code='compliance.read'):
    from .models import LLMProviderConfig
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return None, None, Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, permission_code)
        if not auth_decision.allowed:
            return organization, None, Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        try:
            config = LLMProviderConfig.objects.get(id=provider_id, organization=organization)
        except LLMProviderConfig.DoesNotExist:
            return organization, None, Response({'error_code': 'PROVIDER_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
        return organization, config, None


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def provider_detail(request, provider_id):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services import append_audit
    perm = 'compliance.read' if request.method == 'GET' else 'organization.settings.manage'
    organization, config, err = _get_org_provider_or_404(request, provider_id, perm)
    if err is not None:
        return err
    if request.method == 'GET':
        return Response(LLMProviderConfigSerializer(config).data)
    if request.method == 'DELETE':
        config.delete()
        append_audit(request, organization, 'LLM_PROVIDER_DELETED', str(provider_id), 'SUCCESS')
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = LLMProviderConfigSerializer(config, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    if serializer.validated_data.get('is_default'):
        LLMProviderConfig.objects.filter(organization=organization, is_default=True).exclude(id=config.id).update(is_default=False)
    updated = serializer.save()
    append_audit(request, organization, 'LLM_PROVIDER_UPDATED', str(updated.id), 'SUCCESS')
    return Response(LLMProviderConfigSerializer(updated).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def provider_test(request, provider_id):
    from django.utils import timezone
    from .providers.registry import ProviderRegistry
    from apps.enterprise.services import append_audit
    organization, config, err = _get_org_provider_or_404(request, provider_id, 'organization.settings.manage')
    if err is not None:
        return err
    adapter = ProviderRegistry.create(
        config.provider_type,
        base_url=config.base_url,
        model=config.model,
        api_key=config.get_api_key(),
        timeout=config.timeout_seconds,
        max_tokens=config.max_tokens,
    )
    health = adapter.health_check()
    config.last_health_status = health.available
    config.last_health_error = health.error or ''
    config.last_health_checked_at = timezone.now()
    config.save(update_fields=['last_health_status', 'last_health_error', 'last_health_checked_at'])
    append_audit(request, organization, 'LLM_PROVIDER_TESTED', str(config.id), 'SUCCESS' if health.available else 'FAILED')
    return Response({
        'available': health.available,
        'provider': health.provider,
        'model': health.model,
        'latency_ms': health.latency_ms,
        'error': health.error,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def provider_models(request, provider_id):
    from .providers.registry import ProviderRegistry
    from .providers.exceptions import ProviderError
    _, config, err = _get_org_provider_or_404(request, provider_id, 'compliance.read')
    if err is not None:
        return err
    adapter = ProviderRegistry.create(
        config.provider_type,
        base_url=config.base_url,
        model=config.model,
        api_key=config.get_api_key(),
        timeout=config.timeout_seconds,
    )
    try:
        models = adapter.list_models()
        return Response({'results': [{'id': m.id, 'name': m.name, 'provider': m.provider, 'capabilities': m.capabilities} for m in models]})
    except ProviderError as exc:
        return Response({'error_code': exc.code, 'results': []}, status=exc.status_code or status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def provider_health(request, provider_id):
    _, config, err = _get_org_provider_or_404(request, provider_id, 'compliance.read')
    if err is not None:
        return err
    return Response({
        'id': str(config.id),
        'provider_type': config.provider_type,
        'model': config.model,
        'available': config.last_health_status,
        'error': config.last_health_error or None,
        'checked_at': config.last_health_checked_at,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def provider_activate(request, provider_id):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services import append_audit
    organization, config, err = _get_org_provider_or_404(request, provider_id, 'organization.settings.manage')
    if err is not None:
        return err
    is_active = bool(request.data.get('is_active', True))
    is_default = bool(request.data.get('is_default', False))
    if is_default:
        LLMProviderConfig.objects.filter(organization=organization, is_default=True).exclude(id=config.id).update(is_default=False)
        config.is_default = True
        config.is_active = True
    else:
        config.is_active = is_active
    config.save(update_fields=['is_active', 'is_default', 'updated_at'])
    append_audit(request, organization, 'LLM_PROVIDER_ACTIVATED', str(config.id), 'SUCCESS')
    return Response(LLMProviderConfigSerializer(config).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_list(request):
    from .models import LLMUsageRecord
    from .serializers import LLMUsageRecordSerializer
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'audit.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        qs = LLMUsageRecord.objects.filter(organization=organization)[:100]
        return Response({'results': LLMUsageRecordSerializer(qs, many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_summary(request):
    from django.db.models import Avg, Count, Sum
    from .models import LLMUsageRecord
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'audit.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        agg = LLMUsageRecord.objects.filter(organization=organization).aggregate(
            total_requests=Count('id'),
            total_input_tokens=Sum('input_tokens'),
            total_output_tokens=Sum('output_tokens'),
            total_tokens=Sum('total_tokens'),
            avg_latency_ms=Avg('latency_ms'),
        )
        return Response({
            'total_requests': agg['total_requests'] or 0,
            'total_input_tokens': agg['total_input_tokens'] or 0,
            'total_output_tokens': agg['total_output_tokens'] or 0,
            'total_tokens': agg['total_tokens'] or 0,
            'avg_latency_ms': round(agg['avg_latency_ms'] or 0),
        })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def routing_status(request):
    from .models import LLMProviderConfig
    from .serializers import LLMProviderConfigSerializer
    from apps.enterprise.services.authorization import AuthorizationService
    from apps.enterprise.services.db_context import tenant_transaction
    organization = get_request_organization(request)
    if organization is None:
        return Response({'error_code': 'ORGANIZATION_REQUIRED'}, status=status.HTTP_400_BAD_REQUEST)
    with tenant_transaction(request.user, organization):
        auth_decision = AuthorizationService.authorize_user(request.user, organization, 'compliance.read')
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
        active = LLMProviderConfig.objects.filter(organization=organization, is_active=True)
        default_provider = active.filter(is_default=True).first() or active.first()
        return Response({
            'default_provider': LLMProviderConfigSerializer(default_provider).data if default_provider else None,
            'active_providers': LLMProviderConfigSerializer(active, many=True).data,
        })
