# Agentic privacy gateway: implementation and validation

## Status

**Local document gateway implemented and validated; full requested platform validation remains incomplete.**

This is a working additive extension, not an architecture-only proposal. Registration, authenticated agent execution, specialized service coordination, document protection, verification, policy-controlled approval and the frontend use real Django APIs and persisted records.

Successful inference from a real local LLM is **blocked**: the actual browser SUMMARIZE execution returned `PROVIDER_UNAVAILABLE`. Protected forwarding and verified response release passed with mocked transport in automated tests; that is not evidence that a local model is installed or working. External AI forwarding and arbitrary database connectors are deliberately unavailable. Do not describe the complete master-prompt vision as finished or production-ready.

See [architecture compatibility](./AGENTIC_ARCHITECTURE_COMPATIBILITY.md) for the initial inspection and design decisions.

## As-built backend

One new app, `privacy_gateway`, reuses the existing upload extraction, detector, relationship builder, deterministic risk scorer, protection functions, verifier, enterprise policy merge/evaluation, membership roles and audit records. It shares the existing two-worker ThreadPoolExecutor. No broker or new execution infrastructure is introduced.

| Service agent | Input | Output / enforcement |
| --- | --- | --- |
| Orchestrator | Persisted execution reference | Fixed, bounded execution plan; atomic state claims; sequenced service dispatch; final safe summary. No policy override. |
| Access control | User, registered identity, credential fingerprint, organization and document references | Rechecks active user/membership/agent, owner, operation, purpose, source, field and destination. |
| Detection | Authorized private document reference | Local findings, confidence/evidence references, relationships and deterministic classification. |
| Risk intelligence | Findings, relationships, volume, permitted purpose, destination and agent trust | Explainable bounded heuristic score; never a calibrated probability. |
| Policy intelligence | Current gateway and enterprise policies, current membership and analysis | Intersect scopes; strongest protection wins; hard denial or review requirement. |
| Protection | Authorized in-memory text, findings and approved rules | Protected text and verification manifest. Mapping values are discarded, not exposed to agents, APIs or models. |
| Verification | Original/protected values in trusted memory; exact serialized outbound request; inbound response | Independent pattern/original-value checks; failure blocks transport or release. |
| Audit intelligence | Trusted dispatch identities, execution/resource references and decisions | Structured reference-only messages and shared enterprise hash-chain events. |

These are deterministic trusted backend service agents, not independent unconstrained LLM identities. A requesting registered AI agent has no database credentials, tool shell, raw-document API or ability to edit its own permissions.

### Identity and scope

- Both a user JWT and `X-Agent-Credential` are required for new execution, retry and resume.
- A 256-bit random credential is returned once at registration/rotation. Django password hashing stores only its verifier. It is absent from subsequent agent reads.
- Organization administrators create/configure/disable/rotate agents. The creating user owns the identity; this implementation does not delegate ownership to a different member.
- Revocation/status, active membership and permissions are rechecked by the worker and at forwarding/release boundaries. Disabling also revokes the existing credential.
- `X-Organization-ID` is mandatory and membership-validated; forged headers grant no scope.
- Only the owner's uploaded document in that same organization can be inspected. Resource IDs, user IDs and agent names do not establish authorization.
- Supported operations: INSPECT and SUMMARIZE. Supported source: UPLOADED_DOCUMENT. Supported field: `text` only.
- Classification is deterministic: financial/health/credential findings imply RESTRICTED; other configured findings imply CONFIDENTIAL; no configured findings imply INTERNAL. PUBLIC is not inferred automatically.

### Policies and approvals

Gateway policies intersect purposes, destinations, classifications and fields; require the stronger action; set risk-review thresholds; optionally always require review; bound document age and protected-response retention. All active existing enterprise document policies are also evaluated. No applicable gateway policy means DENY.

Mandatory financial/credential/medical redaction remains inherited from the existing protection engine. A review cannot waive failed verification, blocked classifications, forbidden purposes, hard enterprise violations or a forbidden provider.

Gateway approval extends the existing enterprise review pattern using a relation to an agent execution. Existing document reviews are one-to-one with document jobs and cannot safely represent this different approval target. The two workflows share reviewer roles and audit storage but do not grant one another's permissions.

An approval:

- Is created by the policy-controlled pipeline, never by a caller's arbitrary approval payload.
- Expires after one hour.
- Requires a different active Organization Admin or Privacy Officer; a reason is mandatory for approval and rejection.
- Is bound to the exact request, protected/original input hashes, current agent permissions and policy snapshot.
- Requires an explicit authenticated owner resume; it does not immediately transmit data.
- Is revalidated after rescan and current policy evaluation. Changed input/policy/permissions invalidate it.
- Never enables restoration or document download independently.

### Runtime and transport bounds

- Persisted execution states: PENDING, AUTHENTICATING, ANALYZING, POLICY_CHECKING, PROTECTING, VERIFYING, WAITING_FOR_APPROVAL, FORWARDING, COMPLETED, BLOCKED, FAILED, CANCELLED.
- Default limits: 24 steps, 120-second execution deadline, 20 admitted queued/running executions, 100,000 extracted text characters, 10 MB source file, 16 KB JSON request, 64 KB provider response body, 16,000 response characters.
- Agent-configured persistent admission limit: 1–60 executions/minute. Additional authenticated-user request throttling: 60/minute using Django's configured cache. Cache throttling and the shared local queue are not distributed production controls.
- Only exact-request idempotency replays return the original execution. Reusing the key with a changed request returns 409.
- Cancellation is cooperative. An already-running model request may finish, but its result cannot be released after cancellation, deadline or detected revocation.
- At most one explicit retry is allowed for recognized interrupted/queue failures before any FORWARD event. Unknown/possibly-transmitted model operations are never automatically replayed.
- Recovery marks expired local work failed without replay. It also expires approval holds and purges expired response text. API response access expires even if cleanup has not run.
- This runtime is not durable across backend termination. It does not claim hard process-level CPU/memory isolation for document parsers.

The only new outbound generation adapter uses Ollama configuration, but pins transport to loopback port 11434. It rejects arbitrary endpoints, userinfo, paths, query strings, other ports/schemes, redirects and environment proxies. `localhost` is pinned to a literal loopback address. Fixed instructions wrap protected document data; users cannot provide system prompts or tool instructions. The exact serialized HTTP payload is checked before transmission. Response size, transport timeouts and the execution deadline bound release.

Common instruction-boundary attacks are rejected; document text is always untrusted data. These controls are defense in depth, not proof that all prompt injection, obfuscated PII or semantic reconstruction is prevented.

LOCAL_ONLY remains the only enabled mode. Requests for Gemini, APPROVED_EXTERNAL, arbitrary URLs or unsupported fields are rejected. There is no cloud fallback. Existing deterministic processing/Copilot paths do not call provider generation. The new gateway is the only outbound generation path integrated into application APIs; this is not an OS-level egress sandbox against arbitrary trusted Python code.

## REST APIs

All paths below are under `/api/v1/`. All require JWT and membership-validated `X-Organization-ID`.

| Method / path | Behavior |
| --- | --- |
| GET / POST `agents/` | Tenant registry / admin registration with one-time credential. |
| GET / PATCH `agents/{id}/` | Read identity / admin-only validated configuration update. |
| POST `agents/{id}/disable/` | Disable and revoke credential. |
| POST `agents/{id}/rotate-credential/` | Revoke old credential and return a new secret once. |
| POST `agents/{id}/execute/` | Validate request and agent credential; enqueue bounded local execution. |
| GET `agent-executions/` | Latest 100 authorized execution records. |
| GET `agent-executions/{id}/` | Safe findings, policy/verification evidence, timeline and eligible owner's unexpired verified response. |
| POST `agent-executions/{id}/cancel/` | Cooperative owner/authorized-reviewer cancellation. |
| POST `agent-executions/{id}/resume/` | Owner + credential; resume a valid approved hold with all checks repeated. |
| POST `agent-executions/{id}/retry/` | Owner + credential; bounded pre-forward retry only. |
| POST `privacy-gateway/evaluate/`, `authorize/`, `inspect/` | Full INSPECT pipeline, not an authorization-only shortcut. |
| POST `privacy-gateway/forward/` | Full SUMMARIZE pipeline, including mandatory checks before any local model call. |
| GET `privacy-gateway/overview/` | Actual registry/execution/decision counters, mode and limitations. |
| GET / POST `agent-policies/` | Read policies / admin or privacy-officer creation. |
| PATCH `agent-policies/{id}/` | Authorized policy update; existing approvals are snapshot-bound. |
| GET `agent-approvals/` | Reviewer/auditor-scoped safe approval queue. |
| POST `agent-approvals/{id}/decision/` | Different active authorized reviewer; APPROVED/REJECTED and reason. |
| GET `agent-audit/` | Latest 200 authorized agent metadata events. |

Registry/policy lists are capped at 200. No pagination or arbitrary database connector is claimed. Direct POST to `agent-approvals/` is deliberately rejected with 405 because only the policy-controlled execution pipeline may create a request.

Execution request:

```json
{
  "agent_id": "<registered UUID>",
  "document_id": "<owned organization document UUID>",
  "operation": "INSPECT",
  "purpose": "privacy_analysis",
  "provider": "ollama",
  "privacy_mode": "LOCAL_ONLY",
  "fields": ["text"],
  "idempotency_key": "<fresh UUID>"
}
```

Send the credential in `X-Agent-Credential`, not the JSON body or URL. New execution returns 202 with persisted state; polling is required. Identical replay returns 200. Validation rejects unknown fields, invalid choices and excessive sizes. Authorization failures return 403/404; conflicting state or replay returns 409; capacity/rate limits return 429. Authenticated rejected gateway requests create a safe denial audit event without logging submitted credentials/content.

OpenAPI includes the new gateway request/response contracts and credential header. The new app's schema regression passed. The project-wide schema command exits successfully but still reports pre-existing errors for unannotated older APIViews (49 unique errors, 11 unique warnings); documentation coverage for the entire legacy API is not claimed complete.

## Frontend

`/agents` exposes implemented views only:

- Command Center: actual counts and recent authorized execution history.
- Registry/details: identity, scopes, last activity, registration, permission editing, credential rotation and confirmed disable.
- Gateway: owned-document and identity selection, explicit operation/purpose, memory-only credential, real execution submission.
- Workflow Monitor: state, decision, safe findings, risk reasoning, protection, verification, service timeline, cancellation and eligible resume/retry.
- Policy Center: real scope/protection/review/age/retention configuration.
- Approval Queue: reason and reviewer actions; no self-approval controls.
- Audit Center: safe events with local filtering, explicitly limited to the latest 200 records.

Organization changes clear credentials, details and review state. New credentials can be revealed once or used for the current page session; they are not stored in localStorage. The existing user access-token localStorage behavior remains an XSS exposure and was not replaced in this task.

Browser validation found that the global five-minute React Query freshness setting hid newly uploaded documents on returning to the gateway. The gateway now refreshes document choices on entry and refreshes all relevant context queries through its Refresh action; a regression test covers this.

## Actual validation

Environment: existing Python 3.11.9 virtual environment, portable Node v24.11.1/npm and existing node_modules. No dependencies installed.

### Automated

- **Passed: 149 backend tests**, full suite on isolated Django SQLite, including 50 gateway tests.
- **Passed: 34 frontend tests**, 7 test files, including 8 agent-workspace tests.
- **Passed:** TypeScript (`tsc --noEmit`).
- **Passed:** production frontend build.
- **Passed:** Django system check.
- **Passed:** migration consistency check (`No changes detected`).
- **Passed:** `pip check`.
- **Passed:** both new additive migrations applied on a fresh isolated temporary SQLite database.
- **Passed:** gateway schema request/response regression.
- **Warning:** frontend main bundle 996.54 kB / 292.35 kB gzip; existing Vite chunk-size warning.
- **Warnings:** existing staticfiles directory, spaCy/Click deprecation, React Router future flags and jsdom chart sizing.

Security/functionality tests exercise identity hashing, authentication, disabling/rotation, operation/purpose/source/classification/field checks, tenant and document ownership, real detection/risk/protection, allow/mask/redact/deny, absent/hard policies, approval separation/expiry/policy changes/resume, exact-payload inspection, inbound leakage, revocation/cancellation during transport, idempotency, rate and size limits, timeout/step limits, structured reference-only messages, safe denial/event logging, retention, recovery, SSRF/no redirects/proxies and no unsafe provider retry. Provider successes are mocked; tests are evidence for covered cases, not a proof of universal security.

### Actual browser UI

Used a separate frontend on `127.0.0.1:5176` against a real Django backend on `127.0.0.1:8001`, with newly created synthetic SQLite/media under the system temporary directory. No API responses were replaced with mock data.

- **Passed:** synthetic registration, logout, login, dashboard and organization creation.
- **Passed:** agent registration, one-time credential dismissal/session use, rotation, details and confirmed disabling.
- **Passed:** gateway policy creation and editing.
- **Passed:** existing Privacy Studio TXT, PDF and DOCX uploads/processing reached READY.
- **Passed:** TXT and DOCX gateway INSPECT executions completed with ALLOW_WITH_REDACTION, PASSED verification and reference-only service timelines. TXT/DOCX had three configured findings, contextual risk 78 and no raw finding values in the report.
- **Passed:** PDF gateway inspection verified and held as WAITING_FOR_APPROVAL; self-approval controls were absent. A different synthetic Privacy Officer approved using real APIs invoked through the browser; the requester then used the actual UI resume control. PDF execution completed after 13 persisted service steps.
- **Passed:** audit view/filter showed both approval events; shared audit verification returned HTTP 200 / verified true.
- **Passed:** real dashboard counters showed four executions, three protected completions, one provider failure and zero pending approvals after the approved execution resumed.
- **Passed:** tested desktop destinations and mobile navigation had no horizontal page overflow.
- **Observed safe failure, not successful inference:** actual SUMMARIZE execution reached the local provider boundary then FAILED / DENY / PROVIDER_UNAVAILABLE. No model response was released and no cloud fallback occurred.

### Real API checks invoked through the browser

These checks used browser `fetch` with actual authenticated API responses, not UI clicks:

- Owner protected download: **200**.
- Cross-user protected download: **404**.
- Forged-tenant agent-registry access: **403**.
- Unverified document download: **409**.
- Synthetic invitation acceptance and different-reviewer approval: **passed**.

### Not tested / unavailable

- Successful live Ollama generation, semantic model quality and adversarial model behavior.
- External AI adapters, database inspection, per-column database permissions and arbitrary tools: not implemented/enabled.
- Native browser file persistence on disk.
- Hard interruption of a running request, process-isolated parser limits, distributed workers/rate limits, multi-process stress and independent network-egress enforcement.
- Production deployment, live PostgreSQL migration, monitoring, backups and recovery drills.

Existing limitations also remain: the legacy `/ai/jobs/` list endpoint was previously observed returning 500 (the working dashboard uses document APIs), global legacy schema annotations are incomplete, and audit hashes are not externally anchored. Audit-chain multi-process concurrency guarantees and encryption of document storage at rest were not established by this task.

Browser probe timeouts caused by incorrect selector/response assumptions were corrected before recording the successful results. No timeout is counted as a pass.

## Commands executed

From `backend`, with `PHASE5_E2E_DB`/`PHASE5_E2E_MEDIA` unset for test execution:

```powershell
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings -q --tb=short
.\venv\Scripts\python.exe manage.py check --settings=config.test_settings
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.test_settings
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe manage.py spectacular --settings=config.test_settings --file "$env:TEMP\privacyshield-agentic-schema.yaml"
```

The two `makemigrations privacy_gateway --settings=config.test_settings --noinput` executions generated only new additive migrations. Test settings selected SQLite, not PostgreSQL.

From `frontend`:

```powershell
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run test -- --run
& "$nodeDir\npm.cmd" run type-check
& "$nodeDir\npm.cmd" run build
```

## Windows startup and migration

The new migrations have **not** been applied to the user's existing demo or any live database. The extension requires them before agent APIs can work on that database. Existing users/documents are not copied from the isolated validation database.

Use the existing demo SQLite configuration. Stop/restart only your own backend terminal when updating it; do not start a duplicate server or terminate unrelated processes. In a root PowerShell terminal, choose the actual existing temporary demo filename (replace the default below if using a custom one):

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
$env:PHASE5_E2E_DB = Join-Path $env:TEMP 'privacyshield-demo.sqlite3'
$env:PHASE5_E2E_MEDIA = Join-Path $env:TEMP 'privacyshield-demo-media'
if (-not (Test-Path -LiteralPath $env:PHASE5_E2E_DB -PathType Leaf)) {
    throw 'Select your existing demo SQLite database; do not create or reset one.'
}
.\backend\venv\Scripts\python.exe backend\manage.py migrate --settings=config.test_settings --noinput
if ($LASTEXITCODE -ne 0) { throw 'Migration failed; do not start the server.' }
.\start_backend.ps1 -DatabasePath $env:PHASE5_E2E_DB -MediaPath $env:PHASE5_E2E_MEDIA
```

That migration command explicitly uses SQLite test settings and does not target Supabase. It applies additive migrations; it does not reset/flush existing records. Do not substitute production settings without a separate reviewed migration/backup plan.

In another terminal:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
& "$nodeDir\npm.cmd" run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

If port 5175 is already serving your frontend, reuse it instead of launching a duplicate. Ports 5173/5174 and unrelated processes were not changed during validation.

Recovery/expiry cleanup uses the same explicitly selected SQLite settings:

```powershell
.\backend\venv\Scripts\python.exe backend\manage.py recover_agent_executions --settings=config.test_settings
```

No automatic cleanup scheduler is installed. Run this command periodically using an approved existing scheduling mechanism if needed.

## Hackathon demonstration

1. Sign in, select/create an organization, and upload a synthetic document in Privacy Studio.
2. Register an agent with INSPECT, permitted purpose `privacy_analysis`, uploaded-document/text scope and the needed classifications. Save its credential securely or use it for the current page session.
3. Configure a matching gateway policy; choose full redaction and a review threshold.
4. Execute INSPECT in the gateway. Show real findings, heuristic risk, policy, verification and the reference-only timeline.
5. Enable mandatory review, submit another inspection, and show that the requester cannot self-approve. A different authorized reviewer supplies a reason, then the owner resumes.
6. Show command-center counters and audit evidence. Disable the agent and demonstrate that new authenticated execution is denied.
7. Attempt SUMMARIZE only if the existing Ollama model is available. If unavailable, show the real failure and explain that no cloud fallback occurs. Do not simulate a successful model answer.

## Complete extension file inventory

Created:

- `backend/apps/privacy_gateway/__init__.py`
- `backend/apps/privacy_gateway/apps.py`
- `backend/apps/privacy_gateway/models.py`
- `backend/apps/privacy_gateway/serializers.py`
- `backend/apps/privacy_gateway/agents.py`
- `backend/apps/privacy_gateway/providers.py`
- `backend/apps/privacy_gateway/runtime.py`
- `backend/apps/privacy_gateway/views.py`
- `backend/apps/privacy_gateway/urls.py`
- `backend/apps/privacy_gateway/test_gateway.py`
- `backend/apps/privacy_gateway/migrations/__init__.py`
- `backend/apps/privacy_gateway/migrations/0001_initial.py`
- `backend/apps/privacy_gateway/migrations/0002_agentexecution_response_expires_at_and_more.py`
- `backend/apps/privacy_gateway/management/__init__.py`
- `backend/apps/privacy_gateway/management/commands/__init__.py`
- `backend/apps/privacy_gateway/management/commands/recover_agent_executions.py`
- `frontend/src/types/agents.ts`
- `frontend/src/services/api/agentApi.ts`
- `frontend/src/modules/agents/AgentForms.tsx`
- `frontend/src/modules/agents/AgentWorkspacePage.tsx`
- `frontend/src/test/agents.test.tsx`
- `docs/AGENTIC_ARCHITECTURE_COMPATIBILITY.md`
- `docs/AGENTIC_IMPLEMENTATION_REPORT.md`

Modified:

- `backend/config/settings.py`: register app, credential CORS header and bounded gateway settings.
- `backend/config/api_urls.py`: include real gateway/agent routes.
- `frontend/src/app/router.tsx`: protected agent workspace route.
- `frontend/src/components/layout/AppHeader.tsx`: implemented agent navigation and route context.
- `README.md`: extension entry point and truthful scope.

No existing migrations were deleted/rewritten. No dependencies were added. No `.env` files were inspected/printed/edited. No live PostgreSQL/Supabase data or schema was changed. Temporary validation servers and generated fixtures are cleaned up after validation; the user's existing servers are not intentionally stopped.
