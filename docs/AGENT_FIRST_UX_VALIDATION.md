# Agent-first experience: implementation and validation

## Changes

- The dashboard introduces the product and links directly to the Agent Command Center. Its workflow describes local documents and a local model, not an external provider or database connector.
- The sidebar places six working agent destinations above enterprise governance. The existing workflow-detail URL remains available for execution results and historical links.
- The Command Center provides real API-backed metrics, a seven-step explanation, actions and a first-time checklist. The checklist reports available records, not whether a person actually read a decision.
- Registry guidance explains scoped identities and one-time credentials. Rotation now requires confirmation, just like disabling. Credentials remain in React memory, not browser storage.
- The gateway guides agent, document, operation and purpose selection. Operations and purposes are restricted to the selected agent's reported permissions; the backend remains authoritative. Progress and decisions come from recorded executions rather than simulated steps. Failure messages explain unavailable providers and keep technical details expandable.
- Policies explain actual enforced controls; approvals explain separation of duties and link to available execution details. Audit offers date, event and result filters over the latest 200 returned records.
- Backend authorization, LOCAL_ONLY, protected data handling and existing APIs were not changed. Polling intervals were lengthened after rapid browser navigation triggered the existing rate limiter; no rate limit was weakened.

Changed files: `frontend/src/components/layout/AppHeader.tsx`, `frontend/src/modules/dashboard/DashboardPage.tsx`, `frontend/src/modules/agents/AgentForms.tsx`, `frontend/src/modules/agents/AgentWorkspacePage.tsx`, and `frontend/src/test/agents.test.tsx`. Existing page headers, metric cards, tables, empty/error states, buttons and confirmation dialogs were reused. No dependencies or migrations were added.

## Validation

Using the existing Python 3.11.9 environment, Node v24.11.1, installed frontend packages and a **new isolated SQLite database**:

- Backend: **149 tests passed**, with 113 warnings.
- Frontend: **36 tests passed**; TypeScript check and production build passed. Vite still warns about the large JavaScript chunk.
- Browser: registered a synthetic user, created a synthetic organization, registered a scoped agent, observed its masked one-time credential, created a policy and ran an INSPECT task using a synthetic TXT document. The document was uploaded through the real API from the browser; it was not uploaded via the Privacy Studio UI in this run. The real execution completed with ALLOW and PASSED verification.
- Browser: visited the six agent sections at widths 1440, 1280, 768 and 390 pixels and measured no page-level horizontal overflow. At 390 pixels, mobile navigation opened and closed with Escape. Dashboard, System Status, Privacy Studio and organization route headings were also observed at 390 pixels. Rapid repeated navigation triggered HTTP 429 responses, so the responsive checks do not establish that every data state loaded successfully at every width.
- Automated tests cover one-time credential handling, operation scoping, rotation confirmation, self-approval hiding, denial and provider-unavailable messaging. A separate reviewer approval/resume and real provider-unavailable result were previously observed in the isolated gateway validation, not repeated in this UI run; see [agentic implementation report](./AGENTIC_IMPLEMENTATION_REPORT.md).

No live database or existing records were changed. No secrets or `.env` files were inspected, and no packages or infrastructure were installed.

## Remaining limitations

- The existing overview API does not provide exact disabled-agent or executions-today totals. They are explicitly identified as unavailable rather than estimated from a capped list.
- The document-list response does not provide classification or processing status. Classification is shown after gateway inspection; the UI does not invent either value.
- The audit API exposes event, result, resource reference and timestamp, not fields needed for reliable agent, operation or policy-decision filters. Date filtering uses the UTC date.
- The policy model cannot configure per-policy agent classifications, per-policy operations or optional response verification; agent permissions and mandatory verification remain enforced by the backend.
- Successful live Ollama inference, current-run reviewer approval/rejection, full keyboard accessibility and all detailed responsive states were not revalidated. External AI forwarding and database connectors remain unavailable.
- A high rate of manual navigation produced HTTP 429 in browser validation. Polling was reduced, but the effectiveness of the new cadence under prolonged activity or multiple tabs is unverified.
- The existing demo database requires the previously introduced additive gateway migrations before these screens can use agent APIs. This task did not apply them; do not migrate an existing or live database without a separately approved backup and deployment decision.

## Commands executed

Backend, with the temporary SQLite test database settings:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
$env:SECRET_KEY = 'synthetic-ui-validation-key-not-for-deployment'
Remove-Item Env:PHASE5_E2E_DB -ErrorAction SilentlyContinue
Remove-Item Env:PHASE5_E2E_MEDIA -ErrorAction SilentlyContinue
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings -q --tb=short
```

Frontend:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run test -- --run
& "$nodeDir\npm.cmd" run type-check
& "$nodeDir\npm.cmd" run build
```

## Run the existing local demo

After confirming the existing demo SQLite database has the additive gateway migrations and port 8000 is free:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
.\start_backend.ps1
```

In another PowerShell terminal, if the existing project frontend is not already running on port 5175:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

Open `http://127.0.0.1:5175/`. Do not stop or reuse unrelated processes. The previous report contains migration details, but applying migrations to an existing database is a separate user decision.
