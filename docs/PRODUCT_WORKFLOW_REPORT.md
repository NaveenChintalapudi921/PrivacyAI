# PrivacyShield AI: product workflow report

## Two-user demo follow-up

See [Two-user demo setup and verification](TWO_USER_DEMO.md) for the implemented synthetic document setup, requester-visible linked approvals, reviewer history, recorded approval reasons, safe invitation retries and exact requester/reviewer instructions. Current validation: 183 backend tests, 74 frontend tests, TypeScript/build, Django checks and migration drift checks passed; all five summary flows also passed separately with the real local model in isolated storage. Live two-account Supabase Auth/Storage execution remains explicitly unverified.

## Agent execution correction

The latest read-only investigation found that authentication was not denying the reported task:

- All five default agents existed, were active, and passed validation of their current server-managed credentials.
- The requester was active, had a confirmed linked Supabase identity and an eligible active organization membership. The agent, task, document ownership and organization bindings passed.
- The latest execution reached step 6 and stopped with `OUTBOUND_VERIFICATION_FAILED`. Presidio interpreted generated `[REDACTED]` text and adjacent content as a `PERSON`; none of the originally detected sensitive values remained.
- Two preceding attempts stopped with `DOCUMENT_REFERENCE_INVALID`, not an identity failure. Re-upload those documents or use an explicitly approved legacy-file migration; local-file fallback remains disabled.
- `AUTHENTICATING` with `DENY` was an intermediate state with the default fail-closed decision, not a completed authorization denial.

The detector now replaces literal redaction markers with equal-length whitespace **only in the NLP input**, preserving offsets and leaving deterministic pattern scans, original-value leakage checks, policy checks and release verification intact. The UI shows **Decision pending** for provisional decisions and explains recorded denial codes in both the result and protection panel.

Validation for this correction:

```powershell
# backend: 92 passed, then 41 passed
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings apps/privacy_gateway apps/ai_engine/test_phase5.py apps/accounts/test_authentication.py -q --tb=short
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings apps/ai_engine/test_ai.py -q --tb=short
.\venv\Scripts\python.exe manage.py check --settings=config.test_settings

# frontend: 11 passed; production build passed
npm run test -- --run src/test/everyday-agent.test.tsx
npm run build
```

The regression reproduced `OUTBOUND_VERIFICATION_FAILED` before the fix and completed authorized execution afterward. Real unprotected names/emails still fail verification; unauthorized users, invalid credentials and cross-organization requests remain denied by the existing gateway tests. Frontend tests verify pending-state wording, recorded verification failures and server rejection explanations.

Read-only reprocessing of the affected Supabase document now passes actual detection/protection/verification. Its existing policy still requires human approval. No live execution was created, resumed or changed; no migrations or database writes were performed. Run a **new task** after the backend loads the correction. Old recorded failures remain unchanged. Production end-to-end rerun is intentionally not claimed; authorized gateway execution was verified end-to-end in isolated tests.

## Approval and workspace usability update

- Agent Workspace now separates agent selection, document/task setup, recent history and results into a guided, responsive layout. Result cards and the recorded gateway trace remain distinct; setup guidance is not presented as execution evidence.
- Eligible reviewers get a labeled, full-width, resizable reason field, an 8-character minimum and a character counter. Approve and Reject enable after a valid reason is entered.
- Prohibited self-review and expired requests show explicit locked-state explanations and recovery links instead of an unusable textarea. Another authorized reviewer is required for self-review restrictions; expired agent approvals require a new task. No permissions or backend authorization rules were changed.
- Approval filters distinguish all requests from those ready for the signed-in reviewer. Expired approved tasks cannot be resumed from the workspace.

Follow-up approval-button correction: expiry was evaluated only on render. An unchanged queue could leave an enabled decision button on screen after expiration, while the submit guard silently refused the click. A timer now updates eligibility at the next expiry independently of API data changes; the click-time check still prevents expired submissions and now reports the reason. Locked cards no longer display Approve/Reject buttons, and eligible cards explain the minimum reason needed to enable them.

Validation: **24 focused frontend tests passed** across `everyday-agent.test.tsx` and `product-workflows.test.tsx`; TypeScript and the production build passed. Tests cover eligible approve/reject submission, prohibited self-review, expired requests, review filtering, automatic expiry without changed API data, guided task selection and expired resume prevention, alongside existing organization isolation and gateway-result checks. The new timer regression failed before the correction. **4 existing backend approval tests passed** using isolated test settings, covering independent review, self-review denial, expiry and requester resumption.

Browser checks rendered the real components with temporary, in-memory synthetic API fixtures at 390px, 840px and 1440px widths. Neither page had horizontal overflow. The reason field remained full-width and at least 120px high; typing enabled both decisions for an eligible request while an expired request remained locked. No task or decision was submitted. These are isolated UI checks, not signed-in Supabase end-to-end verification.

Follow-up browser checks at the same widths confirmed that a short reason keeps eligible actions disabled, a valid reason enables both actions, and expired cards contain no decision buttons. Temporary fixtures were removed afterward. No live Supabase records, credentials, policies or permissions were changed.

The original product-validation results below are a historical baseline, not a current claim that Auth/Storage settings remain absent.

## 1. Working within the verified scope

- Product navigation: Dashboard, Privacy Studio, Agent Workspace, Documents, Approvals, Privacy Reports, Activity History. Administrative navigation follows organization roles.
- Dashboard: recorded document/agent totals, pending approvals, risk bands, recent owned documents and organization audit activity. Unavailable data is not replaced by zero.
- Privacy Studio: existing extraction, detection, risk assessment, protection, verification, recorded report, release-gated download and authorized restoration workflows remain in place.
- Document library: owner/organization-scoped listings, filename search, processing/risk/verification metadata, existing report reopening and starting analysis of queued uploads.
- Approvals: combined document-release and agent-task queues, reviewer permission checks, decision reasons, expiry indicators and prohibited self-review prevention. Backend authorization remains authoritative.
- Activity History: authenticated organization events, filtering and evidence references, without exposing document content.
- Session isolation: successful login clears previous-user caches; organization changes reset page-local drafts/results; failed sign-out remains an explicit failure.
- Five default agents share organization-scoped identities and the existing gateway. Provisioning is idempotent. Standard users do not enter agent credentials.
- All five profiles completed synthetic inspection through the real gateway. One summary completed through the real local Ollama model, including protection, verification, response inspection, persisted execution and verified audit chain in isolated test storage.

These are implementation and isolated-validation results, not proof of a working signed-in Supabase deployment.

## 2. Partially working or not yet live-verified

- Supabase PostgreSQL is reachable. The subsequent gateway investigation confirmed the linked Supabase Auth identity and read the affected original through private Storage. A new complete signed-in execution was not run against live Supabase because live writes were prohibited.
- Frontend tests exercise real components with mocked API responses. The signed-in product pages were not browser-verified against live Supabase during this correction. The earlier browser login check reported missing configuration before it was supplied.
- The five agents expose supported inspection/report and protected-summary tasks through a shared engine. They are not independent models or general autonomous HR, accounting, support or legal experts.
- Agent inspection reports remain in workspace task history; Privacy Reports lists recorded Studio assessments. Agent inspection alone does not produce a downloadable protected document.
- Approvals identify requesters/documents by authorized record IDs where the API does not provide display names or filenames.

## 3. Not implemented

- Format-preserving PDF/DOCX export: protected downloads are UTF-8 TXT.
- Arbitrary autonomous tasks, external-provider forwarding, legal advice, guaranteed anonymization or scientific calibration of risk scores.
- Durable distributed job execution, automatic recovery/replay of interrupted model forwarding, or production security certification.

No dependencies, services, new database schemas or additional infrastructure were introduced for this product-workflow update.

## 4. Actual validation

| Validation | Result |
| --- | --- |
| Complete backend regression suite, isolated SQLite | 163 passed |
| Complete frontend suite | 59 passed across 10 files |
| Focused frontend checks after selector lifecycle changes | 23 passed |
| One-off synthetic five-profile/real-local-model gateway smoke | 1 passed |
| TypeScript and production frontend build | Passed |
| Django system check | No issues |
| Migration generation dry run | No changes detected |
| Selected changed-file editor diagnostics | No errors |
| Read-only runtime PostgreSQL `SELECT 1` | Passed |
| Runtime migration-plan inspection | Zero pending migrations |
| Real browser login attempt using synthetic input | Explicitly blocked: Supabase authentication is not configured |

The local-model smoke used an authenticated test client, deterministic recognizers and temporary test storage. The model response was real and not mocked; Supabase Auth and Storage were not part of that smoke test. Existing automated tests separately cover unauthorized documents, organization isolation, policy holds, approval/rejection/resumption, provider failure, verification failures and private-storage failures.

Reproducible regression commands, from the respective folders:

```powershell
# backend
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings -q --tb=short
.\venv\Scripts\python.exe manage.py check --settings=config.test_settings
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.test_settings

# frontend, with Node/npm on PATH
npm run test -- --run
npm run build
```

Non-failing warnings remain: missing collected staticfiles in backend tests, a spaCy/Click deprecation, React Router future flags, zero-sized legacy charts under jsdom and the frontend bundle-size warning.

## 5. Supabase status and migration safety

At the original product-workflow validation, before local configuration was supplied, presence-only checks found:

- Runtime PostgreSQL connection: successful.
- Pending migrations: **0**.
- Backend `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`: absent.
- Frontend local environment file: absent.
- Browser behavior: sign-in fails explicitly rather than falling back to local authentication.

Runtime records use Supabase PostgreSQL; original/protected files use private Supabase Storage. SQLite/local files are limited to isolated tests. Browser session state and the selected organization are not an alternate application database.

Configure values locally using [Supabase setup](./SUPABASE_SETUP.md); never send secret values through chat or put the service-role key in the frontend. A Django profile row alone is not a Supabase Auth account. Linking an existing profile requires the same confirmed email in Supabase Auth.

This product-workflow update made no live database modifications, ran no live migrations and migrated no existing files. It adds no migrations. Existing migration files were preserved. Do not run setup or file migration commands on live data without an approved backup/migration plan.

## 6. Security limitations

- Detection is heuristic and can miss sensitive content. Confidence labels and risk bands are not guarantees or calibrated probabilities.
- Approval does not bypass current ownership, organization, policy or verification checks. Agent approval requires another reviewer and requester-controlled resumption.
- Private Storage access relies on backend authorization because the backend service-role credential is privileged. Keep the bucket private and the credential server-side.
- Reversible mappings require secure backend encryption-key management. Browser-session storage remains exposed to successful XSS.
- Audit hash chaining is local tamper evidence, not an external certification or independently signed trust anchor.
- Execution uses the existing local thread pool, not durable workers. Do not assume interrupted tasks will resume automatically.
- No production deployment, comprehensive penetration test or dependency remediation was performed in this update.

## 7. Exact product demonstration

### Prerequisites

1. Complete local Auth/Storage configuration from [Supabase setup](./SUPABASE_SETUP.md). Do not share keys. No migration is currently pending.
2. Use two confirmed Supabase Auth identities in the same organization: a requester and a different Organization Admin or Privacy Officer for review.
3. Keep the existing local Ollama service and configured model available for summaries. Inspection does not need a model. No cloud fallback is used.
4. From the project root, start the backend and frontend in separate PowerShell windows:

   ```powershell
   .\start_backend.ps1
   .\start_frontend.ps1
   ```

   If a port is already in use, inspect/reuse the existing application or explicitly stop only its verified process; do not terminate arbitrary services.

### Walkthrough

1. Sign in as requester. Select the intended organization. Open **Dashboard**; empty-state totals must reflect that organization's actual records.
2. Open **Privacy Studio**. Upload a synthetic TXT document containing:

   ```text
   Contact: alex.morgan@example.test
   Bank account: 123456789012
   Internal note: Please review the invoice before Friday.
   ```

3. Select **Analyze and Protect**. Review recorded findings, confidence/explanation, risk, protection, verification and policy/release status. Download only when the server permits release. Protected output is TXT.
4. Open **Documents**, find the filename and select **View report**. Open **Privacy Reports** to revisit the same recorded assessment without re-uploading.
5. Open **Agent Workspace**. Confirm five default cards. Select **Use Agent**, an authorized document and an offered inspection task. Run it; inspect actual progress, findings, policy decision and recorded result.
6. Select an offered summary task. Run it and review the actual local-model response. If the provider is unavailable, the task must report that honestly; do not substitute a demonstration answer.
7. For approval demonstration, have an authorized administrator deliberately enable the relevant existing document-review or agent-approval policy in the demo organization. This is an explicit data change for the demonstrator, not something applied by this update.
8. Request the restricted operation as requester. Confirm it pauses and cannot release held output. Sign in as the other reviewer, select the same organization and open **Approvals**. Enter a reason and approve or reject.
9. After agent approval, return as requester to **Agent Workspace**, select the waiting task and resume it. For document approval, reopen the Studio report and refresh status; download still requires successful release checks. Rejection keeps the restricted operation blocked.
10. Open **Activity History** and filter for the recorded events. Return to Dashboard to see real updated metrics/activity.
11. Switch organizations and confirm page-local document/results are cleared. Use a user without membership to verify access rejection; another member must not see the requester's owned document contents.

If Auth/Storage configuration is missing, stop at the configuration error rather than claiming a complete live demonstration. For the corrected agent execution described above, a new task may legitimately pause for the existing human-approval policy.
