from datetime import timedelta

from celery import shared_task
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from .models import AIProcessingJob, ProtectedDocument
from .privacy import process_job


WORKER_LEASE = timedelta(minutes=10)


@shared_task(
    bind=True,
    name='apps.ai_engine.process_ai_job',
    acks_late=True,
    reject_on_worker_lost=True,
)
def process_ai_job(self, job_id):
    with transaction.atomic():
        job = AIProcessingJob.objects.select_for_update().filter(id=job_id).first()
        if not job or job.status != AIProcessingJob.Status.PROCESSING:
            return 'job_not_runnable'

        now = timezone.now()
        if job.worker_lock_at and job.worker_lock_at > now - WORKER_LEASE:
            return 'worker_lease_active'

        job.worker_lock_at = now
        job.progress_stage = 'worker_claimed'
        job.save(update_fields=['worker_lock_at', 'progress_stage'])
        document_id = ProtectedDocument.objects.filter(job_id=job.id).values_list('id', flat=True).first()
        if not document_id:
            return 'document_missing'

    try:
        document = ProtectedDocument.objects.get(id=document_id)
        process_job(job, document)
    except Exception:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='PROCESSING_FAILED',
            completed_at=timezone.now(),
        )
        return 'processing_failed'
    finally:
        AIProcessingJob.objects.filter(
            id=job.id,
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
