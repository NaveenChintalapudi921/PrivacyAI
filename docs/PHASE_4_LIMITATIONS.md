# Phase 4 Limitations and Gap Matrix

| Requirement | Status | Evidence / remaining work |
|---|---|---|
| Existing Phase 1–3 preservation | PARTIAL | Full backend regression suite (66 tests) and frontend suite (12 tests) pass. Browser workflows and live infrastructure paths remain partly unverified. |
| Authentication, refresh, logout, and CSRF | PASS | Backend tests verify cookie-only refresh, rotation/revocation, missing-CSRF rejection, valid refresh/logout, and clearing refresh plus CSRF cookies. Browser registration/login/logout returned 201/200/200; refresh was not JavaScript-visible. |
| Tenant/object isolation | PARTIAL | Browser owner-file download returned 404 for another user; forged organization-header dashboard/audit requests returned 400. Cross-tenant incident tests pass. Not every tenant-sensitive endpoint has been exhaustively audited. |
| Synthetic document processing and protected downloads | PARTIAL (local workflow) | Browser TXT/PDF/DOCX uploads produced reports with 3 detections and risk 48; TXT and a final DOCX snapshot explicitly showed verification PASSED, while PDF/some DOCX status parsing was incomplete. Owner download endpoint returned 200. Backend tests verify owner-only access and unverified-download denial; browser unverified-denial and native download-event checks remain outstanding. Protected output is text, not original PDF/DOCX formatting. |
| Existing audit-chain integrity | PARTIAL | Tamper-detection test passes; signed checkpoints, independent anchoring, and verification history are absent. |
| Docker-free Windows API/frontend development | PASS | Django and Vite ran directly on loopback; health, database-health, frontend, and Vite proxy smoke responses were HTTP 200. Browser confirmed unauthenticated protected-route redirection. |
| Local single-machine Docker layout | PARTIAL | Compose remains optional and configured for deployment elsewhere; no Docker command was run. |
| Separated local worker and secure AI gateway | NOT IMPLEMENTED | No signed request protocol, replay protection, or remote worker authorization. |
| ThreadPoolExecutor local fallback | PASS | Broker URL is unset; the full backend suite exercises the local job path. Configuring Celery does not silently fall back when broker dispatch fails. |
| Persistent Celery/Valkey jobs | BLOCKED | Celery 5.7.0 and dispatch/lease/recovery code are tested; no broker is configured or available locally. User selected the existing ThreadPoolExecutor; live broker/worker validation is deferred unless that choice changes. |
| Private storage abstraction / S3 adapter | NOT IMPLEMENTED | Filesystem remains the only backend; no application-level at-rest encryption. |
| Organization-scoped key derivation / key audit | NOT IMPLEMENTED | Fernet environment-key rotation compatibility remains; no KMS/HSM or organization scope. |
| Signed audit checkpoints and verification history | NOT IMPLEMENTED | Existing hash chain only; no independent signature/anchor. |
| Distributed throttling | BLOCKED | No Redis; current throttling remains process/database-local where implemented. |
| Operational health dashboard | PARTIAL | Authenticated endpoint and UI report live database, broker, worker, LOCAL_ONLY Ollama, filesystem, and member-scoped audit-chain status. Backup and signed checkpoints report unavailable; production metrics and monitoring are not implemented. |
| Automated encrypted backup and isolated recovery | NOT IMPLEMENTED | Procedure documented; no automation or executed restore test. |
| Frontend tests/type-check/build | PASS | 12 Vitest tests passed; TypeScript check and Vite production build passed using portable Node.js v24.11.1. Build emits a >500 kB chunk-size warning. |
| Browser workflow | PARTIAL | Registration/login/logout, organization/policy/incident creation, TXT/PDF/DOCX processing, verified download, audit filtering/export, second-user denial, and organization-header rejection were exercised. Invitation acceptance, browser unverified-denial, and exhaustive role/tenant paths remain untested. |
| Production readiness | NOT IMPLEMENTED | HTTPS ingress, durable worker, encrypted storage/backups, monitoring, distributed throttling, and security verification remain required. |

The existing optional Valkey/Celery deployment configuration remains in the repository. Runtime validation does not require Docker, but it does require an approved broker choice; none is currently available on this Windows machine. MinIO/S3, monitoring, and key-service integration remain unimplemented.
