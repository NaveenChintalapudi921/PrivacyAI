from common import supabase
import uuid
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.ai_engine import storage


def test_storage_upload_uses_private_bucket_and_idempotent_object_path(monkeypatch):
    monkeypatch.setenv('SUPABASE_URL', 'https://project.example.test')
    monkeypatch.setenv('SUPABASE_SERVICE_ROLE_KEY', 'synthetic-service-role-key')
    monkeypatch.setenv('SUPABASE_STORAGE_BUCKET', 'private documents')
    requests = []

    def fake_request(method, path, **kwargs):
        requests.append((method, path, kwargs))
        return b''

    monkeypatch.setattr(supabase, '_request', fake_request)

    supabase.upload_storage_object(
        'user-id/original/document name.txt',
        b'synthetic document content',
        'text/plain',
    )

    method, path, request = requests[0]
    assert method == 'POST'
    assert path == '/storage/v1/object/private%20documents/user-id/original/document%20name.txt'
    assert request['api_key'] == 'synthetic-service-role-key'
    assert request['bearer_token'] == 'synthetic-service-role-key'
    assert request['body'] == b'synthetic document content'
    assert request['content_type'] == 'text/plain'
    assert request['extra_headers'] == {'x-upsert': 'true'}


def test_private_storage_rejects_local_and_other_owner_references(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, 'uses_test_file_storage', lambda: False)
    owner = SimpleNamespace(supabase_user_id=uuid.uuid4())
    local_file = tmp_path / 'private.txt'
    local_file.write_text('synthetic original', encoding='utf-8')
    for reference in (str(local_file), f'{uuid.uuid4()}/original/doc.txt', f'{owner.supabase_user_id}/../doc.txt'):
        with pytest.raises(storage.PrivateObjectNotFound):
            storage.read_private_file(reference, owner)


def test_private_storage_upload_read_and_outage_are_explicit(monkeypatch):
    monkeypatch.setattr(storage, 'uses_test_file_storage', lambda: False)
    owner = SimpleNamespace(supabase_user_id=uuid.uuid4())
    objects = {}
    monkeypatch.setattr(storage, 'upload_storage_object', lambda key, content, mime: objects.update({key: content}))
    monkeypatch.setattr(storage, 'download_storage_object', lambda key: objects[key])
    upload = SimpleUploadedFile('synthetic.txt', b'Private synthetic content.', content_type='text/plain')
    key, checksum = storage.save_private_upload(upload, owner)
    assert key.startswith(f'{owner.supabase_user_id}/original/')
    assert len(checksum) == 64
    assert storage.read_private_file(key, owner) == b'Private synthetic content.'

    def unavailable(key):
        raise supabase.SupabaseUnavailable('Unavailable')

    monkeypatch.setattr(storage, 'download_storage_object', unavailable)
    with pytest.raises(storage.PrivateStorageError, match='not available'):
        storage.read_private_file(key, owner)
