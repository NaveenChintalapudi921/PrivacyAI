[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$python = Join-Path $backend 'venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Existing backend virtual environment was not found: $python"
}

$env:DJANGO_SETTINGS_MODULE = 'config.settings'
Push-Location $backend
try {
    $configurationCheck = @'
import os
from django.conf import settings

database = settings.DATABASES['default']
if database['ENGINE'] != 'django.db.backends.postgresql':
    raise SystemExit('Refusing to migrate: runtime must use PostgreSQL/Supabase.')
required = (
    'SUPABASE_URL',
    'SUPABASE_ANON_KEY',
    'SUPABASE_SERVICE_ROLE_KEY',
    'SUPABASE_STORAGE_BUCKET',
)
missing = [name for name in required if not os.getenv(name, '').strip()]
if missing:
    raise SystemExit('Missing required Supabase settings: ' + ', '.join(missing))
if not database.get('HOST') or not database.get('USER') or not database.get('PASSWORD'):
    raise SystemExit('Missing PostgreSQL connection settings; no migration was run.')
print('Supabase PostgreSQL, Auth, and Storage configuration verified.')
'@
    & $python manage.py shell -c $configurationCheck
    if (!$?) { throw 'Supabase configuration verification failed; no migration was run.' }

    & $python manage.py migrate --noinput
    if (!$?) { throw 'Supabase migrations did not complete.' }

    Write-Output 'Supabase setup completed. No local database or demo user was created.'
    Write-Output 'Create users through the application so Supabase Auth remains the identity source.'
}
finally {
    Pop-Location
}
