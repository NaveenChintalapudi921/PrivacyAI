from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.privacy_gateway.models import AgentExecution, AgentApproval
from apps.privacy_gateway.runtime import TERMINAL, finish_error


class Command(BaseCommand):
    help = 'Fail expired local executions safely without replaying provider requests.'

    def handle(self, *args, **options):
        count = 0
        for execution in AgentExecution.objects.filter(deadline_at__lt=timezone.now()).exclude(
            state__in=TERMINAL | {'WAITING_FOR_APPROVAL'},
        ):
            finish_error(execution.pk, execution.attempt_id, 'FAILED', 'EXECUTION_INTERRUPTED')
            count += 1
        for approval in AgentApproval.objects.filter(
            expires_at__lte=timezone.now(), execution__state='WAITING_FOR_APPROVAL',
        ).select_related('execution'):
            finish_error(approval.execution_id, approval.execution.attempt_id, 'BLOCKED', 'APPROVAL_EXPIRED')
            AgentApproval.objects.filter(pk=approval.pk).update(status='EXPIRED')
        purged = AgentExecution.objects.filter(
            response_expires_at__lte=timezone.now(),
        ).exclude(response_text='').update(response_text='')
        self.stdout.write(f'Marked {count} expired executions failed; no requests were replayed.')
        self.stdout.write(f'Purged {purged} expired protected responses.')
