import os
import tempfile
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from config.settings import *


DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    },
}


def _temporary_path_from_env(variable_name):
    value = os.environ.get(variable_name)
    if not value:
        return None

    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ImproperlyConfigured(f'{variable_name} must be an absolute path.')

    temp_root = Path(tempfile.gettempdir()).resolve()
    path = path.resolve()
    try:
        path.relative_to(temp_root)
    except ValueError as exc:
        raise ImproperlyConfigured(
            f'{variable_name} must point inside the system temporary directory.'
        ) from exc
    return path


demo_database_path = _temporary_path_from_env('PHASE5_E2E_DB')
if demo_database_path:
    if demo_database_path.suffix.lower() not in {'.sqlite', '.sqlite3', '.db'}:
        raise ImproperlyConfigured('PHASE5_E2E_DB must use a SQLite file extension.')
    DATABASES['default']['NAME'] = str(demo_database_path)

demo_media_path = _temporary_path_from_env('PHASE5_E2E_MEDIA')
if demo_media_path:
    PRIVATE_MEDIA_ROOT = demo_media_path
