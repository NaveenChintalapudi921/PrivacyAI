import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class SupabaseConfigurationError(Exception):
    pass


class SupabaseRequestError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code
        super().__init__('Supabase request failed.')


class SupabaseUnavailable(Exception):
    pass


def _required_setting(name):
    value = os.getenv(name, '').strip()
    if not value:
        raise SupabaseConfigurationError(f'{name} is not configured.')
    return value


def _request(
    method,
    path,
    *,
    api_key,
    bearer_token,
    body=None,
    content_type=None,
    extra_headers=None,
):
    base_url = _required_setting('SUPABASE_URL').rstrip('/')
    headers = {
        'apikey': api_key,
        'Authorization': f'Bearer {bearer_token}',
    }
    if content_type:
        headers['Content-Type'] = content_type
    if extra_headers:
        headers.update(extra_headers)
    request = Request(
        f'{base_url}{path}',
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=20) as response:
            return response.read()
    except HTTPError as exc:
        raise SupabaseRequestError(exc.code) from exc
    except (TimeoutError, URLError) as exc:
        raise SupabaseUnavailable('Supabase could not be reached.') from exc


def get_supabase_user(access_token):
    api_key = _required_setting('SUPABASE_ANON_KEY')
    response = _request(
        'GET',
        '/auth/v1/user',
        api_key=api_key,
        bearer_token=access_token,
    )
    try:
        user = json.loads(response)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SupabaseUnavailable('Supabase returned an invalid auth response.') from exc
    if not isinstance(user, dict):
        raise SupabaseUnavailable('Supabase returned an invalid auth response.')
    return user


def _storage_config():
    api_key = _required_setting('SUPABASE_SERVICE_ROLE_KEY')
    bucket = _required_setting('SUPABASE_STORAGE_BUCKET')
    return api_key, quote(bucket, safe='')


def upload_storage_object(path, content, content_type):
    api_key, bucket = _storage_config()
    object_path = quote(path, safe='/')
    _request(
        'POST',
        f'/storage/v1/object/{bucket}/{object_path}',
        api_key=api_key,
        bearer_token=api_key,
        body=content,
        content_type=content_type,
        extra_headers={'x-upsert': 'true'},
    )


def download_storage_object(path):
    api_key, bucket = _storage_config()
    object_path = quote(path, safe='/')
    return _request(
        'GET',
        f'/storage/v1/object/{bucket}/{object_path}',
        api_key=api_key,
        bearer_token=api_key,
    )


def delete_storage_object(path):
    api_key, bucket = _storage_config()
    body = json.dumps({'prefixes': [path]}).encode('utf-8')
    _request(
        'DELETE',
        f'/storage/v1/object/{bucket}',
        api_key=api_key,
        bearer_token=api_key,
        body=body,
        content_type='application/json',
    )
