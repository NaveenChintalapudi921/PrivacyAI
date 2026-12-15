# Dual workspace implementation and validation

## Architecture and user journey

Previously, using an agent required navigating the registry and gateway tabs. The authenticated landing page is now `/workspace`: select an active agent owned by the current user, select or attach a document, choose a supported task, enter the agent credential, and run it. Results and trace steps come from real gateway executions. The security console remains available at `/agents`; existing dashboard, Privacy Studio, enterprise and system-status routes are retained.

The workspace reuses the authenticated organization, agent registry, upload, document list, gateway execution, approval and audit APIs. The new `GET /api/v1/privacy-gateway/tasks/` endpoint returns supported task phrases and their operation/purpose pairs to authenticated organization members. The existing execution request accepts an optional task. The backend checks the exact normalized phrase and rejects mismatched operation or purpose before existing credential, tenant, ownership, scope, policy and verification checks. Existing clients can continue omitting the task.

Navigation uses the current organization's membership to show relevant security links. This is a usability feature, not an authorization boundary: the backend remains authoritative, and existing direct URLs are retained. The gateway still requires both the user session and the owner's agent credential. That credential is held in page memory, not browser storage. The existing short-lived access token remains in localStorage and therefore remains exposed to XSS; the refresh token uses the existing HttpOnly cookie mechanism.

## Files and dependencies

Created:

- `frontend/src/modules/agents/EverydayAgentPage.tsx`
- `frontend/src/services/organization.ts`
- `frontend/src/test/everyday-agent.test.tsx`
- This report.

Modified:

- `backend/apps/privacy_gateway/serializers.py`, `views.py`, `urls.py`, `test_gateway.py`
- `frontend/src/app/router.tsx`
- `frontend/src/components/layout/AppHeader.tsx`
- `frontend/src/modules/authentication/LoginPage.tsx`, `RegisterPage.tsx`
- `frontend/src/modules/agents/AgentWorkspacePage.tsx`
- `frontend/src/modules/enterprise/EnterpriseWorkspacePage.tsx`
- `frontend/src/modules/dashboard/DashboardPage.tsx`
- `frontend/src/services/api/agentApi.ts`, `axios.ts`
- `frontend/src/types/agents.ts`
- `frontend/src/test/layout.test.tsx`

No dependencies or migrations were added. The existing demo database was not changed during this redesign. The earlier, separately approved demo migration is not repeated here.

## Implemented and tested

- Server-validated supported task mapping, including rejection of unsupported, additional or mismatched instructions, and enforcement of agent scope.
- An actual uploaded document was submitted from the new workspace to the gateway in an isolated browser session. INSPECT completed with `ALLOW`, `PASSED` verification and backend-recorded trace steps. The browser displayed the result as deterministic inspection, not an AI summary.
- A synthetic standard member saw the workspace without the policy-management navigation; an attempted policy-creation API request returned 403. The browser also rejected an unsupported task before submission.
- The new page clears credentials when the organization changes, avoids scoped data requests for a stale saved organization, and retains an uploaded document for retry after a failed execution submission. Automated UI tests cover supported tasks, uploads, results, unsupported input, provider-unavailable display and organization switching.
- The mobile document-history link navigated to the actual section. The workspace showed no page-level horizontal overflow at viewport widths 1440, 1280, 768 and 390 pixels in the tested state.
- Backend: **156 tests passed**, 120 warnings, using `config.test_settings` and an isolated SQLite test database. Django system checks passed and `makemigrations --check --dry-run` reported no changes. The focused gateway suite separately passed **57 tests**.
- Frontend: **44 tests passed**; TypeScript check and production build passed. Existing React Router and test-chart warnings appeared, and Vite warned that the JavaScript chunk exceeds 500 KB.

The browser fixture and its temporary database/media were removed, the isolated servers were stopped, and the synthetic browser session was logged out. A temporary synthetic agent credential appeared in a browser tool snapshot during the test; the isolated fixture containing that credential has been destroyed. No real user credentials were used for this validation.

## Implemented but not verified end-to-end in this run

- Approval, rejection, resume, existing enterprise management and Privacy Studio flows have automated coverage, but a separate human reviewer was not exercised in this browser run.
- SUMMARIZE and provider-unavailable display are implemented and covered by tests. A successful live Ollama summary was not verified. The isolated status page reported that the configured local model was unavailable.
- The last organization-switch and file-input fixes were validated by frontend tests and build, not repeated in the browser.
- The existing demo database and its running backend were not used for the browser checks. The demo backend uses `--noreload`; it must be restarted by its owner to load the new task endpoint. No shared process was restarted.

## Not implemented or limitations

- Conversation creation, naming, search, deletion and retention are not implemented. Existing executions do not constitute editable conversations; task history displays only the latest 100 authorized execution records, filtered to the requester.
- Natural language is a conservative exact-phrase whitelist, not arbitrary language understanding. Unsupported or compound instructions are rejected rather than remapped. Only uploaded documents and the text field are supported.
- The gateway does not produce a downloadable protected document. Privacy Studio has a separate verified-release workflow; this change does not add a download or pretend inspection creates a summary.
- An ordinary member cannot use an agent owned by someone else under the current credential model. An administrator must create an appropriately owned agent using the existing workflow.
- The existing in-process executor is not durable production infrastructure. No external provider fallback, new broker or production-readiness claim is introduced.
- Browser testing does not establish full accessibility, all responsive states, or every role and approval path.

## Run the existing local demo

Use the existing demo database, not the temporary browser-test database. If ports are already in use, do not start a second server or stop an unrelated process. The backend must be restarted by its owner to pick up the new endpoint; the script checks migrations but does not apply them.

Backend, from a PowerShell terminal:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
.\start_backend.ps1
```

Frontend, in a separate PowerShell terminal if the project frontend is not already running on port 5175:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

Open `http://127.0.0.1:5175/` and sign in with your own existing account. Do not run setup or migrations against an existing database without a separate backup and approval.

## Demonstrate an HR inspection

1. Sign in as an organization administrator and select the intended organization. Use synthetic data only for a demo.
2. In **Agent Registry**, register an HR privacy assistant with `INSPECT`, `privacy_analysis`, `UPLOADED_DOCUMENT`, `text`, Ollama and appropriate classifications. Record its one-time credential securely; do not share it.
3. In **Agent Policies**, configure an active policy permitting the same purpose and classifications, with appropriate protection and review settings. Existing organization policies also apply.
4. Open **Agent Workspace**, choose the agent, and enter its credential. Attach a synthetic employee document or select an authorized existing document.
5. Choose **Inspect this employee document and identify sensitive information.** and select **Run Agent**.
6. Observe the actual state, decision, findings and trace. If policy requires approval, a different authorized reviewer must use the existing approval workflow before the requester can resume. If the task is denied, use the displayed reason and configured policy; do not bypass the gateway.

The demonstrated INSPECT path is deterministic. A local-model summary needs a separately available and tested Ollama model.
