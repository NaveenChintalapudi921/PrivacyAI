import hashlib
import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.ai_engine.models import ProtectedDocument
from apps.enterprise.models import DocumentVersion
from common.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    SupabaseUnavailable,
    upload_storage_object,
)


class Command(BaseCommand):
    help = 'Copy legacy local document files to the configured private Supabase Storage bucket.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Upload files and update database references. Without this flag, only inspect.',
        )

    def handle(self, *args, **options):
        if settings.DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
            raise CommandError('This migration command requires the PostgreSQL runtime settings.')

        apply_changes = options['apply']
        object_count = 0
        migrated_count = 0

        for document in ProtectedDocument.objects.select_related('user').iterator():
            owner_id = document.user.supabase_user_id
            if not owner_id:
                raise CommandError(
                    f'Document {document.pk} belongs to an account not yet linked to Supabase Auth.'
                )

            old_to_new = {}
            updates = {}
            references = (
                ('original_file_reference', 'original'),
                ('protected_file_reference', 'protected'),
            )
            for field, category in references:
                reference = getattr(document, field)
                if not reference:
                    continue
                new_reference, uploaded = self._migrate_reference(
                    reference,
                    owner_id,
                    category,
                    apply_changes,
                )
                object_count += int(uploaded)
                if new_reference != reference:
                    updates[field] = new_reference
                    old_to_new[reference] = new_reference

            versions = DocumentVersion.objects.filter(document=document)
            version_updates_by_id = {}
            for version in versions:
                version_updates = {}
                for field, category in (
                    ('original_reference', 'original'),
                    ('protected_reference', 'protected'),
                ):
                    reference = getattr(version, field)
                    if not reference:
                        continue
                    if reference in old_to_new:
                        version_updates[field] = old_to_new[reference]
                        continue
                    new_reference, needs_upload = self._migrate_reference(
                        reference,
                        owner_id,
                        category,
                        apply_changes,
                    )
                    object_count += int(needs_upload)
                    if new_reference != reference:
                        old_to_new[reference] = new_reference
                        version_updates[field] = new_reference
                if version_updates:
                    version_updates_by_id[version.pk] = version_updates

            if not updates and not version_updates_by_id:
                continue
            if apply_changes:
                with transaction.atomic():
                    for field, value in updates.items():
                        setattr(document, field, value)
                    if updates:
                        document.save(update_fields=list(updates))
                    for version_id, version_updates in version_updates_by_id.items():
                        DocumentVersion.objects.filter(pk=version_id).update(**version_updates)
            migrated_count += len(updates) + sum(
                len(changes) for changes in version_updates_by_id.values()
            )

        mode = 'Uploaded and updated' if apply_changes else 'Would upload and update'
        self.stdout.write(
            f'{mode} {migrated_count} document references ({object_count} object references).'
        )
        if not apply_changes:
            self.stdout.write('Review the result, then rerun with --apply to make changes.')

    def _migrate_reference(self, reference, owner_id, category, apply_changes):
        prefix = f'{owner_id}/'
        if reference.startswith(prefix) and all(
            part not in ('', '.', '..') for part in reference.split('/')
        ):
            return reference, False

        source = Path(reference)
        if not source.is_file():
            raise CommandError(f'Legacy file is missing; no reference was changed: {reference}')

        content = source.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        suffix = source.suffix.lower()
        destination = f'{owner_id}/migrated/{category}/{digest}{suffix}'
        if apply_changes:
            content_type = mimetypes.guess_type(source.name)[0] or 'application/octet-stream'
            try:
                upload_storage_object(destination, content, content_type)
            except (SupabaseConfigurationError, SupabaseRequestError, SupabaseUnavailable) as exc:
                raise CommandError(
                    'Supabase Storage upload failed; this reference was not updated.'
                ) from exc
        return destination, True
