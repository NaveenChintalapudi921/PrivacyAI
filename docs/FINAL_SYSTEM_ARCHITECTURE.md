# PrivacyShield AI — Current System Architecture

## Scope and status

This is an as-built view of the existing Phase 1–6 application, not a proposed replacement architecture. It reflects the code inspected for the final hackathon preparation pass. Optional broker/provider integration is separated from the validated local path. No production deployment or production readiness is claimed.

## Component view

```mermaid
flowchart LR
    Browser["Browser: React + TypeScript + Vite"]
    API["Django 4.2 + DRF API"]
    Auth["JWT access auth<br/>HttpOnly refresh cookie + CSRF"]
    Tenant["Organization membership + RBAC"]
    DB[("Configured relational DB<br/>SQLite for isolated tests/demo<br/>PostgreSQL supported by config")]
    Upload["Upload validation + private filesystem"]
    Executor["Local ThreadPoolExecutor"]
    Graph["LangGraph orchestration"]
    Detect["Local detection<br/>Presidio when available + deterministic regex"]
    Relationship["Heuristic entity relationships"]
    Risk["Deterministic risk and exposure heuristics"]
    Protect["Policy-selected substitutions"]
    Verify["Independent local rescan and leakage checks"]
    Review["Organization reviewer queue<br/>Admin / Privacy Officer"]
    Audit["Organization hash-chained audit records"]
    Mapping["Fernet-encrypted reversible mapping<br/>environment key(s)"]
    Output["Private protected UTF-8 text output"]
    Broker["Optional Redis-compatible broker + Celery<br/>not live-validated"]
    Provider["Optional Ollama / Gemini provider adapters<br/>not used by core LOCAL_ONLY graph"]

    Browser -->|"HTTPS in production; local HTTP for demo"| API
    API --> Auth
    API --> Tenant
    Auth --> DB
    Tenant --> DB
    API --> Upload
    Upload --> DB
    Upload --> Executor
    Executor --> Graph
    Graph --> Detect --> Relationship --> Risk --> Protect --> Verify
    Graph --> DB
    Verify -->|"verified + releasable"| Output
    Verify -->|"review-only hold"| Review
    Review --> DB
    Review --> Audit
    API -->|"authorized request"| Output
    Protect --> Mapping
    Mapping --> DB
    API --> Audit
    Executor -. "opt-in configuration; broker execution not verified" .-> Broker
    API -. "adapter/health/consent boundary; not core inference path" .-> Provider
```

## Request and data flow

1. The React SPA calls the Django API. The current Axios client attaches a bearer access token from browser `localStorage`; refresh uses an HttpOnly cookie and a CSRF header. Production HTTPS/Secure-cookie behavior is not established by the local test results.
2. Authenticated API views resolve the selected organization from active memberships. `X-Organization-ID` selects a tenant context; the header alone does not grant membership or ownership.
3. Upload validation accepts TXT, PDF, DOCX, and CSV by extension, MIME type, size, and selected file signature checks. Original files are saved under a private filesystem root using a randomized key; the database stores a checksum and file reference.
4. With no broker URL configured, job submission uses the existing in-process `ThreadPoolExecutor`. The persistent job row tracks status and stages, but the executor itself is not a durable queue and does not provide a process-crash guarantee.
5. Text extraction feeds the LangGraph orchestration. The core path uses local detection, relationship and risk services, policy-selected protection, verification, report generation, and policy evaluation. It does not call `generate_text` on an LLM provider in `process_job`.
6. Reversible mapping data, when available, is Fernet-encrypted using environment-supplied key material. Missing/invalid mapping encryption fails closed for restoration; it does not prevent the protected output from being processed.
7. Release is authorized by the backend. A completed job must pass verification and policy release checks. Eligible review-only holds go to an organization-scoped queue; failed verification, hard policy violations, and unknown holds cannot be approved. A reviewer approval releases protected output only, not reversible restoration.
8. Audit events are linked by hashes in local database storage. Verification can detect broken links or modified retained records. There is no independent signed checkpoint or external anchor in the validated system.

## AI and provider boundary

- `LOCAL_ONLY` is the documented and demonstrated processing mode. It skips provider health checks when a job is started and runs the local deterministic graph.
- Detection combines deterministic local regex recognizers and local Presidio analysis if available. If Presidio is unavailable, the deterministic recognizers remain active.
- Ollama and Gemini provider adapter classes exist. The current core document-processing graph does not invoke their text-generation methods. The operational health endpoint may check local Ollama availability; that is a loopback health request, not document inference.
- `SANITIZED_CLOUD` configuration and consent checks exist, but an external inference workflow was not part of this validated run. Do not select or present cloud processing as a verified capability. No automatic cloud fallback is part of the demo.
- The Privacy Copilot is deterministic and reports `provider: none`; it summarizes safe report/aggregate fields rather than sending raw document content to a model.

## Deployment modes

| Mode | Current status |
|---|---|
| Single-machine Windows development | **Validated in documented scope**: Django and Vite run directly; local jobs use `ThreadPoolExecutor`; isolated demo can use temporary SQLite and private media. |
| PostgreSQL/Supabase-backed operation | **Supported by project configuration, not validated against live data in this preparation.** |
| Separated app and remote local-worker deployment | **Not implemented/validated**: no authenticated local AI gateway protocol, signed request/replay defense, or remote worker ownership exchange was demonstrated. |
| Celery + Redis/Valkey | **Optional configuration only**: no broker/worker was installed or live-executed in this environment. |
| Optional Docker deployment | Compose configuration remains in the repository; it is not needed for Windows development and was not used for this validation. |

## Trust boundaries and honest limits

- The browser is not authoritative for roles, tenant selection, approval, or release.
- Local filesystem storage is private by application routing but is not an encrypted object-storage service.
- The mapping cipher is Fernet with environment-based key rotation support, not organization-derived KMS/HSM key management.
- Detection and re-identification estimates are recognizer-bounded and heuristic; passing verification is not proof of anonymity.
- Local hash chaining is not an independent external audit anchor.
- For the evidence behind these statements, see [FINAL_HACKATHON_READINESS_REPORT.md](./FINAL_HACKATHON_READINESS_REPORT.md), [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md), and [PHASE_6_LIMITATIONS.md](./PHASE_6_LIMITATIONS.md).
