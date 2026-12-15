# Agentic gateway architecture compatibility

## Existing implementation inspected

- Django apps: accounts, core, ai_engine, enterprise; JWT user authentication and membership-validated organization headers.
- `ai_engine` already owns private uploads (TXT/PDF/DOCX/CSV), local detection, contextual relationships, deterministic risk, policy-driven protection and independent verification. Reuse these services, not duplicate detectors or mapping storage.
- `enterprise` already owns organizations, memberships, privacy policies, document reviews and chained audit records. Reuse membership roles, policy evaluation/merge and audit storage.
- Document reviews are one-to-one with an existing document job. Gateway approvals concern a different resource (an agent execution) and must not silently approve document downloads or restoration. An execution-specific approval relation is necessary; reviewer roles and separation-of-duties semantics remain consistent.
- The local two-worker ThreadPoolExecutor is defined in `ai_engine.views`; share that executor rather than introduce a broker.
- Existing provider adapters are in `ai_engine.llm`. Active document processing and Copilot are deterministic; they do not call provider generation. A gateway adapter will own the new outbound path and enforce loopback-only Ollama, no redirects, bounded transport and independent inbound/outbound checks.
- Existing React routes and navy design primitives can support a real organization-scoped agent workspace without replacing authentication or the API client.

## Additive design

One new Django app, `privacy_gateway`, holds registered identities, agent policies, executions, structured service messages and execution approvals. Existing business models remain unchanged. Additive migrations are generated and validated against isolated SQLite only; applying them to a live database requires a separate deployment decision.

Identity requires both a valid user JWT and a high-entropy agent credential scoped to that user-owned agent and organization. Only its password hash is stored; the secret is shown once at creation/rotation. Ordinary execution cannot edit permissions, status or policies. Credentials are checked on submission and their hash fingerprint is checked again by the worker and before outbound forwarding.

Each execution references one user-owned, organization-scoped uploaded document. Supported operations are INSPECT and SUMMARIZE; field scope is explicitly `text`. No arbitrary SQL, database connectors, tool execution, arbitrary URLs or user-supplied system prompts are accepted. Database discovery is not claimed.

Eight coordinated trusted backend services use structured reference-only messages: orchestrator, access control, detection, risk, policy, protection, verification and audit. Their identities are fixed server-side, not supplied by an LLM. They are deterministic service agents, not unconstrained autonomous model loops.

The gateway defaults to DENY when authorization, policy or verification is unavailable. It rechecks current permissions/policies on resumed execution and immediately before forwarding/release. Approval cannot waive hard denials or failed verification. Approvals expire, require a different active authorized reviewer and are invalidated when the request/document/policy snapshot changes.

LOCAL_ONLY is the only enabled processing mode in this implementation. Gemini/external forwarding remains explicitly blocked, including when requested by an agent. This is safer than claiming externally approved transport without an approved egress configuration. Local model unavailability is a visible failure, never a cloud fallback.

## Execution and operational limits

Persist state/history in Django. Use atomic claims, idempotency keys bound to the full request, bounded queue admission, configurable maximum steps/text size/deadline and no automatic provider retries. Cancellation is cooperative; a running HTTP request cannot be interrupted, but its result must not be released after cancellation/deadline. Explicit retry is limited and never repeats an uncertain provider side effect.

Local threads are not durable workers. Recovery marks interrupted work failed; it must not replay outbound requests. No production-readiness or complete prompt-injection/PII detection guarantee is claimed.

## Validation plan

Use synthetic records, temporary private media and Django test SQLite. Test identity/revocation, permissions, tenant/owner scope, field restrictions, structured-message rejection, deterministic services, policy masking/denial/approval, expiry/separation, fail-closed paths, provider payload/response inspection, SSRF, timeout/cancellation/replay, and audit metadata. Mock provider transport in automated tests. Run existing backend/frontend regressions and report actual browser evidence separately from untested local inference.

## Result

The additive implementation and validation are recorded in the [implementation report](./AGENTIC_IMPLEMENTATION_REPORT.md): 149 backend tests, 34 frontend tests, TypeScript and build passed. Real browser document inspection and separate-reviewer approval/resume passed. Live local summarization failed safely with PROVIDER_UNAVAILABLE; external/database integrations remain explicitly unavailable. Response retention is enforced on API access; physical expiry cleanup requires the documented recovery command. Existing demo/live databases were not migrated during validation.
