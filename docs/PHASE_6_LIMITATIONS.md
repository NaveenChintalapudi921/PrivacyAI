# Phase 6 — Limitations and Open Validation

## Infrastructure and operations

- The validated local execution mode is the existing in-process `ThreadPoolExecutor`. No Redis/Valkey broker or Celery worker was installed or live-tested. Jobs remain persisted in the configured database, but a worker-process crash/recovery guarantee was not established by this validation.
- The browser server used disposable SQLite and temporary private media. PostgreSQL/Supabase connectivity, migration application, concurrency, backups, and production storage were not tested.
- Docker configuration remains optional and was not used. No separated local AI gateway or remote worker was deployed.

## Browser and release coverage

- Only synthetic TXT documents were uploaded in the browser. PDF and DOCX parsing/output were not verified in this run.
- A `text/plain` protected-download API response (HTTP 200, 97 bytes) and the UI success state were observed. The browser automation did not emit a native download event for the Blob-to-anchor flow, so file-save behavior is not claimed as browser-verified.
- A second reviewer approved a verified policy-held output in the browser, and the audit chain showed the decision. The exact post-approval download and restoration denial were verified by the backend regression test, not by the browser.
- Cross-user download and tenant isolation are covered by backend tests, not by a separate authenticated browser attacker scenario.
- The review link's new-tab attributes are covered by a frontend test; opening and coordinating two real browser profiles was not validated.
- No production external AI provider call, network-egress capture, or enterprise identity provider was tested. The observed upload used `LOCAL_ONLY` and the report identified local deterministic processing.

## Product and production readiness

- The review API and download gate are server-enforced, but the platform has not undergone an independent security assessment, penetration test, or production readiness review.
- The audit chain is locally stored; no independent external anchoring was demonstrated.
- Existing React Router and chart test warnings and the Vite large-chunk advisory remain.
- Phase 4 broker, gateway, key-management, monitoring, and recovery limitations, and the Phase 5 items still marked incomplete by their reports, remain unchanged.

Do not represent these limits as implemented or tested. Resolve them with separately approved infrastructure and isolated staging data before any production claim.
