# Local demo and migration guide

The demo uses the existing SQLite database under the Windows temporary directory, not Supabase. Do not reset it or run setup scripts that alter existing accounts.

The new migration has **not** been applied to the existing demo database. Before any database change, obtain explicit approval, take and verify an appropriate backup, and review the complete migration plan. The following commands only inspect the plan; they do not apply migrations:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
$env:DJANGO_SETTINGS_MODULE = 'config.test_settings'
$env:PHASE5_E2E_DB = Join-Path $env:TEMP 'privacyshield-demo.sqlite3'
$env:PHASE5_E2E_MEDIA = Join-Path $env:TEMP 'privacyshield-demo-media'
.\backend\venv\Scripts\python.exe .\backend\manage.py migrate --plan
```

Only after explicit approval and review of every planned migration, apply them in the same configured terminal:

```powershell
.\backend\venv\Scripts\python.exe .\backend\manage.py migrate --noinput
```

This applies all pending migrations, not only the default-agent migration. Stop if the configured database is not the intended demo database. For Supabase, follow the separately approved deployment and backup procedure; do not use demo settings.

After migration, restart only the backend process you own so it loads the new code. In a PowerShell terminal:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
.\start_backend.ps1
```

If the frontend is not already running on port 5175, use a second terminal:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

If either port is in use, inspect its owner; do not stop an unrelated process or start a duplicate. Open `http://127.0.0.1:5175/`, sign in with your own account, select the organization and run an inspection on a synthetic document. See the [user guide](DEFAULT_AGENTS_USER_GUIDE.md). Do not promise a successful summary unless the local provider and model are available.

## Five-to-ten-minute demonstration

Prepare a synthetic TXT document containing `Contact: person@example.test` and no real personal information. Sign in with an authorized account in an organization with suitable policies.

1. **Minute 1:** Open Agent Workspace and point out the five automatically provisioned cards. No agent registration or credential entry is needed.
2. **Minutes 2-3:** Choose HR Assistant, attach the synthetic TXT, select its inspection task and run it. Show the real state, risk, policy decision, findings, verification and recorded trace. Do not claim inspection is an AI summary.
3. **Minute 4:** Select each remaining card in turn. Explain that Customer Support, Finance, Legal and Privacy Guardian use the same inspection/summary engine with differently named document tasks. Legal does not provide legal advice.
4. **Minutes 5-6:** Open task history and show the actual record and audit evidence in the authorized security console. If approval is configured, use a separate authorized reviewer, approve there, then have the requester resume. Never self-approve or bypass a hold.
5. **Minutes 7-8:** Show local-provider status. If it is unavailable, explain that inspection still works and show the honest failure state rather than inventing a model response. Only run a summary when the configured local model is available and policy permits it.
6. **Minutes 9-10:** Explain the [illustrative before/after example](DEFAULT_AGENTS_USER_GUIDE.md#illustrative-protection-example), residual-risk caveat, tenant restrictions and limitations. The workspace does not release a downloadable protected document.

## Enabling an already installed local provider

With appropriate permission, start the existing Ollama service on loopback port 11434 and ensure the desired model is already available locally. Configure `OLLAMA_MODEL` in the backend process environment to match that installed model; the default is `llama3.1`. `OLLAMA_BASE_URL` defaults to `http://127.0.0.1:11434`; this gateway accepts loopback HTTP on that port only. Restart the backend only with the process owner's authorization, then check provider status in the workspace. Do not download models or install infrastructure without approval.
