from contextlib import contextmanager
from datetime import timedelta
import uuid

from celery import shared_task
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone

from .models import AIProcessingJob, ProtectedDocument
from .privacy import process_job


WORKER_LEASE = timedelta(minutes=10)


@contextmanager
def worker_tenant_transaction(organization_id):
    """Establish a transaction-local PostgreSQL tenant context for trusted workers."""
    org_uuid = uuid.UUID(str(organization_id))
    with transaction.atomic():
        if connection.vendor == 'postgresql':
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.current_org_id', %s, true)",
                    [str(org_uuid)],
                )
        yield org_uuid


@shared_task(
    bind=True,
    name='apps.ai_engine.process_ai_job',
    acks_late=True,
    reject_on_worker_lost=True,
)
def process_ai_job(self, job_id, organization_id=None):
    if not organization_id:
        return 'missing_organization_context'
    try:
        org_uuid = uuid.UUID(str(organization_id))
    except (ValueError, TypeError):
        return 'invalid_organization_context'

    with worker_tenant_transaction(org_uuid):
        job = (
            AIProcessingJob.objects.select_for_update()
            .filter(id=job_id, organization_id=org_uuid)
            .first()
        )
        if not job or job.status != AIProcessingJob.Status.PROCESSING:
            return 'job_not_runnable'

        now = timezone.now()
        if job.worker_lock_at and job.worker_lock_at > now - WORKER_LEASE:
            return 'worker_lease_active'

        job.worker_lock_at = now
        job.progress_stage = 'worker_claimed'
        job.save(update_fields=['worker_lock_at', 'progress_stage'])
        document_id = (
            ProtectedDocument.objects.filter(job_id=job.id, organization_id=org_uuid)
            .values_list('id', flat=True)
            .first()
        )
        if not document_id:
            return 'document_missing'

    try:
        with worker_tenant_transaction(org_uuid):
            document = ProtectedDocument.objects.get(id=document_id, organization_id=org_uuid)
            process_job(job, document)
    except Exception:
        with worker_tenant_transaction(org_uuid):
            AIProcessingJob.objects.filter(
                id=job.id,
                organization_id=org_uuid,
                status=AIProcessingJob.Status.PROCESSING,
            ).update(
                status=AIProcessingJob.Status.FAILED,
                error_code='PROCESSING_FAILED',
                completed_at=timezone.now(),
            )
        return 'processing_failed'
    finally:
        with worker_tenant_transaction(org_uuid):
            AIProcessingJob.objects.filter(
                id=job.id,
                organization_id=org_uuid,
                status__in=[
                    AIProcessingJob.Status.COMPLETED,
                    AIProcessingJob.Status.CANCELLED,
                    AIProcessingJob.Status.FAILED,
                    AIProcessingJob.Status.REVIEW_REQUIRED,
                ],
            ).update(worker_lock_at=None)

    return 'processing_finished'


@shared_task(name='apps.ai_engine.recover_stale_jobs')
def recover_stale_jobs():
    call_command('recover_ai_jobs', verbosity=0)
