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
            process_ai_job.apply_async(args=[str(job.id)])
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


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def providers(request):
    names = ['ollama', 'gemini']
    return Response({'providers': names, 'configured': ProviderFactory.configured_name()})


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


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_detail(request, document_id):
    try:
        organization = get_request_organization(request)
        document = ProtectedDocument.objects.get(
            id=document_id,
            organization=organization,
        )
    except ProtectedDocument.DoesNotExist:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    if organization is not None:
        from apps.enterprise.services.authorization import AuthorizationService
        auth_decision = AuthorizationService.authorize_user(
            request.user, organization, 'document.read', resource=document
        )
        if not auth_decision.allowed:
            return Response({'error_code': auth_decision.reason_code}, status=status.HTTP_403_FORBIDDEN)
    elif document.user_id != request.user.id:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    return Response(ProtectedDocumentSerializer(document).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def document_search(request):
    organization = get_request_organization(request)
    documents = ProtectedDocument.objects.filter(user=request.user)
    if organization:
        documents = documents.filter(organization=organization)
    else:
        documents = documents.filter(organization__isnull=True)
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
    jobs = AIProcessingJob.objects.filter(user=request.user)
    if organization:
        jobs = jobs.filter(organization=organization)
    else:
        jobs = jobs.filter(organization__isnull=True)
    return Response({'results': AIProcessingJobSerializer(jobs, many=True).data})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def job_detail(request, job_id):
    try:
        organization = get_request_organization(request)
        job = AIProcessingJob.objects.get(id=job_id, user=request.user, organization=organization)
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
    try:
        organization = get_request_organization(request)
        job = AIProcessingJob.objects.select_related('document').get(
            id=job_id,
            user=request.user,
            organization=organization,
        )
        analysis = PrivacyAnalysis.objects.get(document=job.document)
    except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
        return Response({'error_code': 'REPORT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    return Response(analysis.report_data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def job_copilot(request, job_id):
    organization = get_request_organization(request)
    try:
        job = AIProcessingJob.objects.get(
            id=job_id,
            user=request.user,
            organization=organization,
        )
        analysis = PrivacyAnalysis.objects.get(document__job=job)
    except (AIProcessingJob.DoesNotExist, PrivacyAnalysis.DoesNotExist):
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
    try:
        organization = get_request_organization(request)
        document = ProtectedDocument.objects.select_related('analysis', 'job').get(
            id=document_id,
            user=request.user,
            organization=organization,
        )
    except ProtectedDocument.DoesNotExist:
        return Response({'error_code': 'DOCUMENT_NOT_FOUND'}, status=status.HTTP_404_NOT_FOUND)
    except PrivacyAnalysis.DoesNotExist:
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
