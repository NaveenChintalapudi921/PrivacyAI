[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontend = Join-Path $root 'frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$node = Join-Path $nodeDir 'node.exe'
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
$runtime = Join-Path $env:TEMP 'privacyshield-demo-runtime'
$frontendEnvPath = Join-Path $frontend '.env'

if (-not (Test-Path -LiteralPath $frontendEnvPath -PathType Leaf)) {
    throw 'frontend\.env is missing. Configure VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY first.'
}
$frontendSettings = @{}
foreach ($line in Get-Content -LiteralPath $frontendEnvPath) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
        $frontendSettings[$matches[1]] = $matches[2].Trim().Trim('"').Trim("'")
    }
}
$missingSupabaseSettings = @('VITE_SUPABASE_URL', 'VITE_SUPABASE_ANON_KEY') |
    Where-Object { -not $frontendSettings.ContainsKey($_) -or [string]::IsNullOrWhiteSpace($frontendSettings[$_]) }
if ($missingSupabaseSettings.Count -gt 0) {
    throw ('frontend\.env is missing required Supabase settings: ' + ($missingSupabaseSettings -join ', '))
}
try {
    $supabaseUri = [Uri]$frontendSettings['VITE_SUPABASE_URL']
    if ($supabaseUri.Scheme -ne 'https' -or [string]::IsNullOrWhiteSpace($supabaseUri.Host)) {
        throw 'Invalid Supabase URL.'
    }
}
catch {
    throw 'VITE_SUPABASE_URL in frontend\.env must be a valid HTTPS project URL.'
}
if ($frontendSettings['VITE_SUPABASE_ANON_KEY'] -match '^your-') {
    throw 'Replace the placeholder VITE_SUPABASE_ANON_KEY in frontend\.env.'
}

if (-not (Test-Path -LiteralPath $node -PathType Leaf) -or
    -not (Test-Path -LiteralPath $vite -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules') -PathType Container)) {
    throw 'The existing portable Node installation or frontend node_modules is unavailable. Nothing was installed.'
}
$listener = Get-NetTCPConnection -State Listen -LocalPort 5175 -ErrorAction SilentlyContinue
if ($listener) {
    $owners = ($listener | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
    throw "Port 5175 is already in use by process ID(s) $owners. No process was stopped."
}

$env:PATH = $nodeDir + ';' + $env:PATH
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
Set-Location $frontend

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$manifestPath = Join-Path $runtime 'frontend.json'
if (Test-Path -LiteralPath $manifestPath) {
    $oldManifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $oldProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($oldManifest.processId)" -ErrorAction SilentlyContinue
    if ($oldProcess) {
        throw "A previously started demo frontend is still running as PID $($oldManifest.processId). Use stop_demo.ps1 first."
    }
}

$logId = [guid]::NewGuid().ToString('N')
$stdoutPath = Join-Path $runtime "frontend-$logId.out.log"
$stderrPath = Join-Path $runtime "frontend-$logId.err.log"
$arguments = "`"$vite`" --host 127.0.0.1 --port 5175 --strictPort"
$process = Start-Process -FilePath $node -ArgumentList $arguments -WorkingDirectory $frontend -PassThru `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
$manifest = [ordered]@{
    processId = $process.Id
    executablePath = [IO.Path]::GetFullPath($node)
    commandPattern = 'vite.js*--host 127.0.0.1 --port 5175 --strictPort'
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
        $page = Invoke-WebRequest -Uri 'http://127.0.0.1:5175/' -UseBasicParsing -TimeoutSec 2
        if ($page.StatusCode -eq 200) { $ready = $true; break }
    }
    catch {
        Start-Sleep -Milliseconds 250
    }
}
if (-not $ready) {
    if (-not $process.HasExited) {
        $actual = Get-CimInstance Win32_Process -Filter "ProcessId = $($process.Id)" -ErrorAction SilentlyContinue
        if ($actual -and $actual.ExecutablePath -ieq [IO.Path]::GetFullPath($node) -and
            $actual.CommandLine -like '*vite.js*--host 127.0.0.1 --port 5175 --strictPort*') {
            Stop-Process -Id $process.Id -Force
        }
    }
    throw "Frontend did not become ready. See the project demo logs at $stdoutPath and $stderrPath"
}
Write-Output 'Frontend ready: http://127.0.0.1:5175/'
Write-Output "Owned process ID: $($process.Id)"
Write-Output "Logs: $stdoutPath and $stderrPath"
