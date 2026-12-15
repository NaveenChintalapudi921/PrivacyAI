# Default agent workspace diagnosis

## Status: stopped before required migration

The running backend on port 8000 responds **404** to both GET and POST `/api/v1/default-agents/`. The current source defines that route and requires authentication, but the listener is a `--noreload` process started before the default-agent implementation. This version mismatch explains why the workspace cannot reach the provisioning endpoint. The frontend currently translates any 404 into the misleading message that an agent or document is unavailable.

The default demo SQLite database was inspected with a read-only connection. Its `privacy_gateway` migrations 0001 and 0002 are applied, but **0003 is not applied**. The `privacy_gateway_defaultagentsetup` table and the `default_code`, `credential_generation` and `default_task_id` columns are absent. Therefore restarting the backend on this database without migration would not resolve the workspace.

The process matches the recorded demo-backend manifest, and the launcher defaults to this demo database. The manifest does not record database arguments, so the exact database opened by the running process was not independently verified. Supabase migration status was not checked. Do not assume the demo SQLite finding applies to Supabase.

The demo database contains one organization named Demo HR Organization and one active membership. The number of built-in default agents cannot be determined from the missing `default_code` column. The shared browser tab was at login with no access token or selected organization, so the actual authenticated request, selected organization ID, user-specific membership, provider response and execution records were not inspected. An unauthenticated provider-status request returned 401; this does not establish whether Ollama is available or whether the running backend has that specific route.

## Exact migration plan — not executed

1. Confirm with the process owner that the intended database is the default demo SQLite file under `%TEMP%`, not Supabase or another database. Back up the database and associated private media, and verify the backup.
2. Obtain explicit permission to change that specific database. Review its current full migration plan and confirm no later `privacy_gateway` migration is applied; targeting an older migration could otherwise reverse later migrations. `privacy_gateway` 0002 and `enterprise` 0003 were observed as applied in the inspected demo file.
3. Apply `privacy_gateway` migration `0003_defaultagentsetup_agentexecution_default_task_id_and_more` only after that review. It creates `DefaultAgentSetup`, adds `AgentExecution.default_task_id`, adds `RegisteredAgent.default_code` and `credential_generation`, and creates the organization/default-code uniqueness constraint. Existing agents, organizations and documents are not intentionally deleted. The migration depends on the configured user model, `enterprise` 0003 and `privacy_gateway` 0002.
4. Verify schema and migration state, then have the process owner stop and restart only the intended backend. The existing launcher checks *all* pending migrations before startup, so review any additional pending migrations separately; do not run the demo setup script as an automatic repair.
5. Sign in, verify the selected organization and exercise provisioning and the synthetic workflow. Provisioning is a database write and was not attempted during this diagnosis. Check for same-name custom-agent conflicts rather than overwriting them.

## Changes and tests

Only this report was created. No application code, database data, migrations, environment files or running processes were changed. No migration, provisioning, build or test suite was run in this diagnosis; the complete authenticated workflow and provider status remain unverified. No production-readiness claim is made.

## Starting after separate approval and migration

Once the owner has safely stopped the old backend and the approved migrations have been applied:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
.\start_backend.ps1
```

In another terminal, only if the intended frontend is not already running:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

Do not terminate unrelated processes or run `setup_demo.ps1` to bypass a migration warning. The existing `stop_demo.ps1` handles both recorded frontend and backend processes, so do not run it unless stopping both is explicitly authorized.
