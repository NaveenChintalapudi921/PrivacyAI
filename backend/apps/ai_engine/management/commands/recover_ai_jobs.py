from datetime import timedelta

from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.ai_engine.models import AIProcessingJob
from apps.ai_engine.privacy import process_job


class Command(BaseCommand):
    help = 'Recover stale AI jobs whose worker lease expired.'

    def handle(self, *args, **options):
        now = timezone.now()
        cutoff = now - timedelta(minutes=10)
        stale_query = (
            AIProcessingJob.objects.filter(status=AIProcessingJob.Status.PROCESSING)
            .filter(
                Q(worker_lock_at__lt=cutoff)
                | Q(worker_lock_at__isnull=True, started_at__lt=cutoff)
            )
            .order_by('started_at', 'id')
        )
        use_celery = bool(settings.CELERY_BROKER_URL)
        from apps.enterprise.models import Organization
        from apps.ai_engine.tasks import worker_tenant_transaction

        retry_items = []
        local_jobs = []
        count = 0
        for org_id in Organization.objects.values_list('id', flat=True):
            with worker_tenant_transaction(org_id):
                stale_jobs = list(
                    stale_query.filter(organization_id=org_id).select_for_update(skip_locked=True)
                )
                for job in stale_jobs:
                    count += 1
                    if job.retry_count >= 2:
                        job.status = AIProcessingJob.Status.FAILED
                        job.error_code = 'WORKER_RECOVERY_FAILED'
                        job.completed_at = now
                        job.worker_lock_at = None
                        job.save(update_fields=['status', 'error_code', 'completed_at', 'worker_lock_at'])
                        continue

                    job.retry_count += 1
                    job.progress_stage = 'worker_recovery_queued' if use_celery else 'worker_recovery'
                    job.worker_lock_at = None if use_celery else now
                    job.started_at = now
                    job.save(update_fields=[
                        'retry_count',
                        'progress_stage',
                        'worker_lock_at',
                        'started_at',
                    ])
                    if use_celery:
                        retry_items.append((str(job.id), str(org_id)))
                    else:
                        local_jobs.append((job, str(org_id)))

        if use_celery:
            try:
                from kombu.exceptions import OperationalError as BrokerOperationalError
                from apps.ai_engine.tasks import process_ai_job
            except ModuleNotFoundError as exc:
                if exc.name not in {'celery', 'kombu'}:
                    raise
                for job_id, org_id in retry_items:
                    with worker_tenant_transaction(org_id):
                        AIProcessingJob.objects.filter(
                            id=job_id,
                            organization_id=org_id,
                            status=AIProcessingJob.Status.PROCESSING,
                            worker_lock_at__isnull=True,
                        ).update(
                            status=AIProcessingJob.Status.FAILED,
                            error_code='WORKER_RECOVERY_FAILED',
                            completed_at=timezone.now(),
                        )
                self.stdout.write(
                    self.style.ERROR(
                        f'Failed {len(retry_items)} stale jobs because Celery support is unavailable.'
                    )
                )
                return

            for job_id, org_id in retry_items:
                try:
                    process_ai_job.apply_async(args=[job_id], kwargs={'organization_id': org_id})
                except BrokerOperationalError:
                    with worker_tenant_transaction(org_id):
                        AIProcessingJob.objects.filter(
                            id=job_id,
                            organization_id=org_id,
                            status=AIProcessingJob.Status.PROCESSING,
                            worker_lock_at__isnull=True,
                        ).update(
                            status=AIProcessingJob.Status.FAILED,
                            error_code='WORKER_RECOVERY_FAILED',
                            completed_at=timezone.now(),
                        )
        else:
            for job, org_id in local_jobs:
                try:
                    process_job(job, job.document)
                except Exception:
                    AIProcessingJob.objects.filter(
                        id=job.id,
                        status=AIProcessingJob.Status.PROCESSING,
                    ).update(
                        status=AIProcessingJob.Status.FAILED,
                        error_code='WORKER_RECOVERY_FAILED',
                        completed_at=timezone.now(),
                        worker_lock_at=None,
                    )

        self.stdout.write(f'Recovered or failed {count} stale AI jobs.')
