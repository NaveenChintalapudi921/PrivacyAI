import uuid

from apps.ai_engine.management.commands.migrate_private_files_to_supabase import Command


def test_storage_migration_dry_run_returns_owner_scoped_destination(tmp_path):
    source = tmp_path / 'legacy.txt'
    source.write_bytes(b'synthetic legacy document')
    owner_id = uuid.uuid4()

    destination, needs_upload = Command()._migrate_reference(
        str(source),
        owner_id,
        'original',
        False,
    )

    assert destination.startswith(f'{owner_id}/migrated/original/')
    assert destination.endswith('.txt')
    assert needs_upload


def test_storage_migration_uploads_before_returning_reference(tmp_path, monkeypatch):
    source = tmp_path / 'legacy.txt'
    content = b'synthetic legacy document'
    source.write_bytes(content)
    owner_id = uuid.uuid4()
    uploads = []
    monkeypatch.setattr(
        'apps.ai_engine.management.commands.migrate_private_files_to_supabase.upload_storage_object',
        lambda *args: uploads.append(args),
    )

    destination, needs_upload = Command()._migrate_reference(
        str(source),
        owner_id,
        'protected',
        True,
    )

    assert destination.startswith(f'{owner_id}/migrated/protected/')
    assert uploads == [(destination, content, 'text/plain')]
    assert needs_upload


def test_storage_migration_skips_existing_owner_scoped_reference():
    owner_id = uuid.uuid4()
    reference = f'{owner_id}/original/object.txt'

    destination, needs_upload = Command()._migrate_reference(
        reference,
        owner_id,
        'original',
        True,
    )

    assert destination == reference
    assert not needs_upload
