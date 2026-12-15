# PrivacyShield AI — 8-Minute Hackathon Demo Script

## Before the room

- Follow [FINAL_SETUP_GUIDE.md](./FINAL_SETUP_GUIDE.md); confirm the browser points to `127.0.0.1:5174` and the API to the isolated local backend.
- Use a dedicated synthetic demo database and private-media folder. Never use a production/Supabase database or a real document.
- Prepare two synthetic accounts and separate requester/reviewer browser profiles if demonstrating human approval.
- Use `demo/customer.txt` for the core walkthrough. The other sample files are optional synthetic examples.
- Keep processing `LOCAL_ONLY`; do not switch to cloud mode to recover from a local error.
- Set up the organization and review policy before the presentation, or reserve time for those steps.

## Timed walkthrough

### 0:00–0:45 — Problem and boundary

Say: “PrivacyShield AI demonstrates a document privacy control path, not a guarantee of anonymity. This run uses synthetic text, a local-only deterministic pipeline, and an isolated local database.”

Open the dashboard. Point out that service statuses come from the backend and that unavailable optional services are not presented as healthy.

### 0:45–1:45 — Organization and roles

Open **Enterprise Workspace**. Select the demo organization and show the current role. If not preconfigured, create the organization with synthetic values. Briefly explain that the backend checks active membership; changing an organization header alone does not grant access.

### 1:45–3:30 — Upload and analysis

Open **Privacy Studio** and upload `demo/customer.txt`. Click **Analyze and Protect**.

While processing, explain:

- `LOCAL_ONLY` is the selected mode.
- The API validates and stores the original privately.
- The local pipeline extracts text and applies the configured recognizers.
- The browser displays safe references rather than requiring the audience to inspect raw values.

When complete, show entity type/confidence/source, heuristic risk score and contributors, recommendations, protection methods, and verification.

### 3:30–4:30 — Verification boundary

Show the verification result, residual-risk estimate, and release status. Say: “This verifier checks configured recognizers, exact detected-value leakage, and replacement consistency. PASSED is not proof of absolute anonymity.”

If status is `REVIEW_REQUIRED`, do not try to bypass it. Explain that only eligible review-only holds may be sent to a reviewer.

### 4:30–6:00 — Human review

In the requester profile, show that requester self-approval is unavailable when separation of duties is required and that the download is not offered before approval.

Switch to the separate Privacy Officer / Organization Admin profile and open **Enterprise Workspace → Reviews**. Review the safe metadata and policy hold codes, then approve or reject. If rejecting, provide a synthetic reason.

Switch back to the requester and refresh job status. Explain that approval releases protected output only; it does not authorize restoration.

### 6:00–7:00 — Protected output and audit

If the backend reports `COMPLETED`, verification `PASSED`, and release `READY`, click **Download protected document**. Explain that the server independently checks authorization and release state. Protected downloads are UTF-8 `.txt`; original PDF/DOCX formatting is not recreated.

Open **Audit Logs**, verify the displayed chain, and show the review decision event. Mention that the chain is locally stored and has no independent external anchor.

### 7:00–8:00 — Close with evidence

Open **System Status** or the readiness report. Point out the true local executor mode and any unavailable broker, backup, or signed checkpoint states. Close with:

> “The demo is validated for an isolated local scope. Live PostgreSQL, durable worker recovery, production HTTPS/key management, external anchoring, and independent security assessment remain outside this evidence.”

## Recovery rules

- If upload or processing fails, record the error and stop at that step; do not claim success or use a cloud fallback.
- If verification fails or the policy has a hard hold, keep output blocked. Do not edit the database or call an internal API to force release.
- If reviewer login or approval fails, skip the approval step and show the blocked state.
- If the native download event is not visible, distinguish the UI's download-start message from a confirmed file-save.
- Do not use real identity, payment, health, credential, or customer data.

This script is a runbook, not evidence that every step was re-executed in this preparation pass. See [FINAL_HACKATHON_READINESS_REPORT.md](./FINAL_HACKATHON_READINESS_REPORT.md) for prior browser evidence and current limitations.
