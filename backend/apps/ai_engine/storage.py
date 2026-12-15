import hashlib
import uuid
from pathlib import Path

from django.conf import settings

from common.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    SupabaseUnavailable,
    delete_storage_object,
    download_storage_object,
    upload_storage_object,
)


class PrivateStorageError(Exception):
    pass


class PrivateObjectNotFound(PrivateStorageError):
    pass


def uses_test_file_storage():
    return settings.DATABASES['default']['ENGINE'] == 'django.db.backends.sqlite3'


def private_storage_root():
    if not uses_test_file_storage():
        raise PrivateStorageError('Local file storage is available only in SQLite tests.')
    root = Path(settings.PRIVATE_MEDIA_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _owner_prefix(user):
    user_id = getattr(user, 'supabase_user_id', None)
    if not user_id:
        raise PrivateStorageError('The authenticated user is not linked to Supabase Auth.')
    return str(user_id)


def _storage_key(reference, user):
    prefix = f'{_owner_prefix(user)}/'
    if (
        not isinstance(reference, str)
        or not reference.startswith(prefix)
        or any(part in ('', '.', '..') for part in reference.split('/'))
    ):
        raise PrivateObjectNotFound('The private object reference is invalid.')
    return reference


def _storage_call(action):
    try:
        return action()
    except SupabaseRequestError as exc:
        if exc.status_code == 404:
            raise PrivateObjectNotFound('The private object was not found.') from exc
        raise PrivateStorageError('Supabase Storage request failed.') from exc
    except (SupabaseConfigurationError, SupabaseUnavailable) as exc:
        raise PrivateStorageError('Supabase Storage is not available.') from exc


def save_private_upload(upload, user):
    content = upload.read()
    upload.seek(0)
    digest = hashlib.sha256(content).hexdigest()
    extension = Path(upload.name).suffix.lower()
    name = f'{uuid.uuid4().hex}{extension}'

    if uses_test_file_storage():
        path = private_storage_root() / name
        path.write_bytes(content)
        return str(path), digest

    key = f'{_owner_prefix(user)}/original/{name}'
    _storage_call(lambda: upload_storage_object(key, content, upload.content_type))
    return key, digest


def save_private_bytes(content, user, content_type):
    name = f'{uuid.uuid4().hex}.protected.txt'
    if uses_test_file_storage():
        path = private_storage_root() / name
        path.write_bytes(content)
        return str(path)

    key = f'{_owner_prefix(user)}/protected/{name}'
    _storage_call(lambda: upload_storage_object(key, content, content_type))
    return key


def read_private_file(reference, user):
    if uses_test_file_storage():
        path = Path(reference)
        try:
            return path.read_bytes()
        except FileNotFoundError as exc:
            raise PrivateObjectNotFound('The private file was not found.') from exc

    key = _storage_key(reference, user)
    return _storage_call(lambda: download_storage_object(key))


def delete_private_file(reference, user):
    if not reference:
        return
    if uses_test_file_storage():
        path = Path(reference)
        if path.is_file():
            path.unlink()
        return

    key = _storage_key(reference, user)
    _storage_call(lambda: delete_storage_object(key))
