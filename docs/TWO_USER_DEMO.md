# Two-user PrivacyShield demo

## Processed-document library

**My Protected Documents** lists the caller's processed documents in the active organization, their recorded detection categories, report creation date and verification status. A download request still goes through the existing server-side ownership, verification and release-policy checks. Output is plain text, not a format-preserving PDF or DOCX.

The existing Agent Workspace does **not** yet use the saved protected output: it reads the owned original and runs detection and protection again for each task. This page does not implement document question answering, aggregate analytics, owner self-approval or controlled identity disclosure. Do not treat the requested protected-only agent workflow as complete.

## What is implemented

The existing Supabase Auth, Django profiles, organization invitations, private document storage, default agents, gateway approvals and audit records are reused. There is no separate demo login or approval system.

The backend tests exercise requester -> review -> approve -> resume -> result -> audit with two independently mapped identities. All five profiles support `INSPECT` and `SUMMARIZE` through the same engine. The configured local Ollama provider also completed the five summary flows in isolated test storage.

**This is not a claim that two live Supabase accounts have completed the workflow.** No live invitations, membership changes, uploads or executions were performed by this implementation session. Live identities and Storage still require the explicit setup below.

## 1. Prepare the two accounts

Use two distinct email addresses controlled by the demo participants. Do not use the fictional document addresses for real email confirmation.

1. If the account exists in **Supabase Auth**, sign in at `/login`; do not recreate or reset it.
2. Otherwise, each participant explicitly registers at `/register`, chooses their own password privately and confirms the Supabase email when required.
3. The first authenticated backend request validates the Supabase session and creates or links the Django profile by Supabase user UUID. Linking an existing email profile requires a confirmed Supabase email. A row in the Django user table alone is not a Supabase Auth account.
4. An **existing authorized organization administrator** selects the intended demo organization and opens **Members & Permissions** (`/enterprise?tab=Members`).
5. Reuse an existing active membership with the required role. Otherwise, explicitly create an invitation:
   - User A: **Standard user** (`STANDARD_USER`), the application's organization-member role.
   - User B: **Privacy officer** (`PRIVACY_OFFICER`).
6. Deliver each one-time invitation token securely to the matching person. Do not put it in logs, screenshots, source code or a report.
7. Each participant signs in with the invited email, opens **Members & Permissions**, and uses **Accept an organization invitation**. This works even before the account belongs to any organization.
8. Select the same organization in both sessions. Use separate browser profiles/private sessions to avoid mixing logins.

Invitation creation is an organization-membership invitation, **not an automatic Supabase Auth email invitation**. The account registration step is separate. No Supabase Auth admin invitation API or service-role key is needed for this user setup workflow.

Reaccepting an accepted invitation returns the matching active membership without creating another membership or changing a role. An invitation conflicting with an existing role or inactive membership is refused. The existing administrator must explicitly review such access in Members & Permissions; setup never silently changes it.

Neither User A nor User B needs to be made an organization administrator for the demonstration. An existing administrator can perform the setup without participating in execution/review.

## 2. Create the private synthetic documents

While signed in as **User A**:

1. Select the demo organization.
2. Open **Demo Documents** (`/demo-documents`).
3. Click **Create or verify my demo documents**.
4. Wait for successful private-storage verification. A failure is an error, not a successful upload.

The five TXT files are:

- `demo-hr-employee.txt`
- `demo-customer-support.txt`
- `demo-finance-invoice.txt`
- `demo-legal-contract.txt`
- `demo-privacy-review.txt`

They contain fictional names and `.test` addresses. Setup uses deterministic owner/organization-scoped document IDs and checks content checksums on reuse. It does not overwrite existing uploads or repair a missing/corrupt object silently. Repeated successful setup does not duplicate documents or upload them again.

In the runtime PostgreSQL configuration, setup calls the existing private Supabase Storage service, reads the stored bytes back and verifies them before creating the document record. The Storage bucket must already be private and configured, and the backend-only Storage key must be valid. This change does not create buckets, alter keys or introduce a local runtime fallback. Isolated tests continue to use their existing temporary file storage.

The page's uploaded labels reflect authorized document records; setup verifies Storage, and execution rechecks actual retrieval. Only User A's own documents appear in User A's catalog and workspace. User B receives approval metadata and the recorded privacy report through authorized gateway APIs, not unrestricted ownership or direct file access.

## 3. Ensure review is required, without bypassing policy

An agent task creates an approval only when actual policy/risk evaluation requires it. To guarantee a review demonstration, an authorized administrator or privacy officer can explicitly configure an appropriate agent policy with **Require approval** in **Agent Administration -> Policies** (`/agents?tab=Policies`).

Use the existing policy form to create an appropriately restrictive policy if needed; do not weaken another policy. The document setup does not create, replace or change policies. If existing policy blocks an operation or task, resolve that through an authorized policy decision, not a demo bypass.

The gateway records the actual trigger for new approvals: an explicit agent-policy approval requirement, a reached risk threshold, or a reviewable organization-policy hold. Older requests without this recorded detail are identified as older requests rather than given an invented explanation.

## 4. Request, approve and resume

### User A: requester

1. Open **Agent Workspace** (`/workspace`).
2. Choose one of the five agents, an owned demo document and a permitted task.
3. Click **Run Agent**.
4. A policy-required review creates a real `AgentApproval` linked to the execution. The workspace shows **Human Approval Required**, the actual reason, document, operation, organization and submission time.
5. Click **Open Approval Request**. It opens `/approvals?request=<actual-approval-id>`, not a generic unrelated record.
6. The requester can inspect their own request but cannot enter a decision or approve themselves.

### User B: independent reviewer

1. Sign in with User B's different Supabase account.
2. Select the same demo organization.
3. Open **Approvals -> Ready for your review**.
4. Open the request or use the request-specific page while signed in as User B.
5. Review the request ID, requester, agent, document, operation, organization, time, privacy risk and actual approval reason.
6. Enter a decision reason of **8-500 characters** and click **Approve Request** or **Reject Request**.

The page includes **Approved**, **Rejected** and **Expired** filters. Exact request links work even when a request is outside the latest 100 list records. Ordinary members see only their own agent requests; active authorized reviewers see organization-scoped requests. Backend permissions remain authoritative.

### User A: resume and result

1. Return to the task in Agent Workspace or use its task link from Approvals.
2. After approval, the task shows **Approved - Ready to Resume** and **Resume approved task**.
3. Click resume. Approval itself does not complete the task: the execution remains paused until resume, which revalidates identity, organization, document access, policy, content and approval validity.
4. Inspect the actual result and backend-recorded gateway trace. The workspace contains the agent privacy report; permitted events are also available in Activity History.
5. Summaries call only the configured loopback Ollama provider after protection and verification. If unavailable, the execution fails truthfully; there is no invented summary or automatic cloud fallback.

Rejection shows the reviewer reason and prevents resume. Expiry shows **Approval Expired** and requires a new task. Decision controls disappear at expiry independently of whether a polling response changes. Approved requests that expired before resume cannot resume.

Agent inspection does not create a downloadable protected document or a Studio assessment. Use Privacy Studio for its separate verified, release-gated file/report workflow. No format-preserving PDF/DOCX export is claimed.

## 5. Endpoints and access boundaries

- `POST /api/v1/enterprise/invitations/`: existing administrator explicitly invites a role.
- `POST /api/v1/enterprise/invitations/accept/`: authenticated invited email accepts without silently changing existing access.
- `GET|POST /api/v1/ai/demo-documents/`: list own demo records; explicitly provision/verify own synthetic uploads.
- `POST /api/v1/default-agents/`: existing idempotent default-agent setup; no browser-held agent credential.
- `POST /api/v1/default-agents/<agent-id>/execute/`: real gateway execution with organization membership, agent/task scope and document ownership checks.
- `GET /api/v1/agent-approvals/`: permitted requests; capped at the latest 100.
- `GET /api/v1/agent-approvals/<approval-id>/`: authorized exact request.
- `POST /api/v1/agent-approvals/<approval-id>/decision/`: active same-organization admin/officer, non-requester, valid execution state, pending/unexpired approval and validated reason.
- `POST /api/v1/default-executions/<execution-id>/resume/`: original requester resumes using the existing server-managed identity.
- `GET /api/v1/agent-executions/<execution-id>/`: authorized result; model response text is limited to the requester and retention window.
- `GET /api/v1/agent-audit/`: permitted organization/owner-scoped gateway audit events.

No public Storage URLs, new tables, migrations, infrastructure or dependencies were added.

## 6. Reproducible validation

From `backend`, with the existing virtual environment:

```powershell
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings -q --tb=short
.\venv\Scripts\python.exe manage.py check --settings=config.test_settings
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.test_settings

# Optional: real local-model calls, still using isolated test storage.
$env:PRIVACYSHIELD_TEST_REAL_MODEL = '1'
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings apps/privacy_gateway/test_two_user_demo.py -k 'approval_resume_report_and_audit and SUMMARIZE' -q --tb=short
Remove-Item Env:\PRIVACYSHIELD_TEST_REAL_MODEL
```

From `frontend`, with the existing Node/npm on PATH:

```powershell
npm run test -- --run
npm run build
```

The two-user integration tests use the real backend Supabase authentication-to-profile mapping with a mocked external Auth identity exchange, real application invitations/memberships, stored synthetic files, real approval records and real gateway orchestration. The normal suite mocks model responses; the optional five-summary run uses real Ollama responses. A separate transport-mocked test exercises private Supabase owner-prefixed upload/readback and repeat-setup behavior; it is not a live Storage test.

Covered denials include self-review, ordinary and inactive reviewers, cross-organization requests, another member's request/document, short reasons, repeated decisions, rejected/expired resume and unavailable provider. The audit chain is verified after successful execution.

### Results from this implementation

| Check | Result |
| --- | --- |
| Complete backend suite, isolated settings | 183 passed |
| Complete frontend suite | 74 passed across 10 files |
| Focused frontend recheck after correcting test-query TypeScript options | 15 passed |
| TypeScript and production build | Passed |
| Django system checks | No issues |
| Migration drift check | No changes detected |
| Two-user gateway flow for five profiles and two operations | 10 passed within the backend suite |
| Real local-model summary flows after independent approval | 5 passed, separately |
| Demo Documents and Approvals browser layout at 390px, 840px, 1440px | No horizontal overflow; offline synthetic data only |
| Live Supabase Auth and Storage end-to-end | Not performed |

Browser checks also confirmed five document cards, eligible decision buttons enabling after a valid reason, and separate approved/rejected history. The browser check used an offline temporary query cache, submitted no decisions and was removed afterward. Initial expected test-selector failures were updated for the intentional labels/requester-access change. A TypeScript-only test-query options error was corrected and the build rerun successfully. There are no outstanding test failures.

Non-failing existing warnings remain: missing collected staticfiles in tests, a spaCy/Click deprecation, React Router future flags, zero-sized charts under jsdom and the frontend bundle-size warning.

## 7. Live-demo status and remaining prerequisites

- No live participant emails were supplied or live users invited. The two test roles are `STANDARD_USER` and `PRIVACY_OFFICER` in the same isolated **Synthetic Gateway** organization. These ephemeral test identities/records are not live Supabase demo accounts.
- Choose the intended existing live organization and complete account registration/confirmation and administrator-issued membership invitations explicitly. Actual live roles were not changed or asserted by this session.
- Live Supabase Auth sign-in with both participants was **not tested in this update**.
- Live Supabase Storage upload/retrieval was **not tested in this update**. The explicit document setup action will perform real verification under runtime settings.
- The configured local model was available and all five protected summary flows completed in isolated test storage.
- No migration was generated or applied. A drift check uses isolated settings; the live database migration plan was not queried in this update.
- Production end-to-end status remains **not live-verified** until the two participants complete the exact requester -> independent review -> resume -> result -> audit flow.
