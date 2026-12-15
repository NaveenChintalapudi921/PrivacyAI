import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.ai_engine.models import ProtectedDocument
from apps.ai_engine.storage import PrivateStorageError, delete_private_file


class Command(BaseCommand):
    help = 'Securely delete AI documents older than AI_RETENTION_DAYS.'

    def handle(self, *args, **options):
        days = int(os.getenv('AI_RETENTION_DAYS', '30'))
        cutoff = timezone.now() - timedelta(days=days)
        deleted = 0
        for document in ProtectedDocument.objects.filter(created_at__lt=cutoff):
            for reference in (document.original_file_reference, document.protected_file_reference):
                if reference:
                    try:
                        delete_private_file(reference, document.user)
                    except PrivateStorageError as exc:
                        raise CommandError(
                            'Supabase Storage deletion failed; expired records were not removed.'
                        ) from exc
            document.delete()
            deleted += 1
        self.stdout.write(f'Deleted {deleted} retained AI document records.')
