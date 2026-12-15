[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$python = Join-Path $backend 'venv\Scripts\python.exe'
$manage = Join-Path $backend 'manage.py'
$runtime = Join-Path $env:TEMP 'privacyshield-demo-runtime'
$manifestPath = Join-Path $runtime 'backend.json'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Existing backend virtual environment was not found: $python"
}

$listener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
if ($listener) {
    $owners = ($listener | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
    throw "Port 8000 is already in use by process ID(s) $owners. No process was stopped."
}

$env:DJANGO_SETTINGS_MODULE = 'config.settings'
$env:CORS_ALLOWED_ORIGINS = 'http://127.0.0.1:5175,http://localhost:5175'
$env:CSRF_TRUSTED_ORIGINS = 'http://127.0.0.1:5175,http://localhost:5175'
Push-Location $backend
try {
    $configurationCheck = @'
import os
from django.conf import settings

database = settings.DATABASES['default']
if database['ENGINE'] != 'django.db.backends.postgresql':
    raise SystemExit('Refusing to start: runtime must use PostgreSQL/Supabase.')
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
    raise SystemExit('Missing PostgreSQL connection settings.')
print('Supabase PostgreSQL, Auth, and Storage configuration verified.')
'@
    & $python manage.py shell -c $configurationCheck
    if (!$?) { throw 'Supabase configuration verification failed.' }

    & $python manage.py check
    if (!$?) { throw 'Django system check failed.' }

    & $python manage.py migrate --check --noinput
    if (!$?) { throw 'Database has unapplied migrations. Run setup_demo.ps1 first.' }
}
finally {
    Pop-Location
}

if (Test-Path -LiteralPath $manifestPath) {
    $oldManifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $oldProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($oldManifest.processId)" -ErrorAction SilentlyContinue
    if ($oldProcess) {
        throw "A previously started backend is still running as PID $($oldManifest.processId). Use stop_demo.ps1 first."
    }
}

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$logId = [guid]::NewGuid().ToString('N')
$stdoutPath = Join-Path $runtime "backend-$logId.out.log"
$stderrPath = Join-Path $runtime "backend-$logId.err.log"
$arguments = "-u `"$manage`" runserver 127.0.0.1:8000 --noreload"
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $backend -PassThru `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
$manifest = [ordered]@{
    processId = $process.Id
    executablePath = [IO.Path]::GetFullPath($python)
    commandPattern = 'manage.py*runserver 127.0.0.1:8000*'
    stdoutPath = $stdoutPath
    stderrPath = $stderrPath
    startedAt = [DateTime]::UtcNow.ToString('o')
}
$manifest | ConvertTo-Json | Set-Content -LiteralPath $manifestPath -Encoding UTF8

$ready = $false
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 500
    $process.Refresh()
    if ($process.HasExited) { break }
    try {
        $health = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/v1/health/' -UseBasicParsing -TimeoutSec 2
        if ($health.StatusCode -eq 200) { $ready = $true; break }
    }
    catch {
        Start-Sleep -Milliseconds 250
    }
}
if (-not $ready) {
    if (-not $process.HasExited) {
        $actual = Get-CimInstance Win32_Process -Filter "ProcessId = $($process.Id)" -ErrorAction SilentlyContinue
        if ($actual -and $actual.ExecutablePath -ieq [IO.Path]::GetFullPath($python) -and
            $actual.CommandLine -like '*manage.py*runserver 127.0.0.1:8000*') {
            Stop-Process -Id $process.Id -Force
        }
    }
    throw "Backend did not become ready. See project logs at $stdoutPath and $stderrPath"
}

Write-Output 'Backend ready: http://127.0.0.1:8000/ (Supabase PostgreSQL and Storage)'
Write-Output "Owned process ID: $($process.Id)"
Write-Output "Logs: $stdoutPath and $stderrPath"
