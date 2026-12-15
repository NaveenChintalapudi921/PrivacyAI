# Phase 4 Architecture

## Target topology

```text
Browser
  | HTTPS in production; same-origin /api routing
  v
React static frontend (unprivileged Nginx container)
  | private Compose network
  v
Django API ---- PostgreSQL (existing Supabase or private local PostgreSQL)
  |                 |
  |                 +-- durable job status, tenants, audit metadata
  |
  +-- private document storage (existing filesystem; host volume in local Compose)
  +-- local AI worker/gateway (existing local-only processing; gateway remains future)
        |-- Ollama bound to loopback/private network; never public
        +-- Valkey broker + Celery worker and scheduler (configured; runtime unverified)

Separate operational services: monitoring and encrypted backup destinations
(not currently configured)
```

## Supported deployment shapes

### Single-machine demonstration

The Compose file is intended as a local demonstration: frontend and API are bound to loopback, PostgreSQL stays on the internal Compose network, the API serves the browser through same-origin `/api/` proxying, and private media is persisted from `backend/private_media`. Run only with explicit local environment configuration. This setup is not production-ready or encrypted-at-rest.

### Separated application and local worker

The Django host must not assume a cloud host can reach a developer machine's `localhost`. A separated worker requires a private network/VPN or mutually authenticated gateway, short-lived signed requests, job/organization authorization, replay protection, request-size/time limits, and redacted logs. This gateway is **not implemented**. Do not expose Ollama directly; bind it to loopback/private interfaces and firewall it.

## Current versus target

| Capability | Current state |
|---|---|
| React + Django + PostgreSQL | Existing; container routing hardening is included in Compose. |
| Persistent job records | PostgreSQL job status plus optional Celery dispatch, late acknowledgements, active worker lease checks, and periodic stale-job recovery are implemented. They remain unverified against a running broker/worker. |
| Valkey/Celery | Celery 5.7.0 and Redis Python client are dependencies; Compose config includes a private AOF-backed Valkey service, worker, and scheduler. Runtime was not verified because Docker is unavailable. Without `CELERY_BROKER_URL`, the existing executor remains the local fallback. |
| Local AI | Existing provider abstraction defaults to Ollama/LOCAL_ONLY in code; Ollama is unavailable in this environment. |
| Private storage | Local filesystem only. Compose now preserves the existing private-media directory; encryption at rest and adapter abstraction are not implemented. |
| Encryption key rotation | Existing Fernet current/previous-key fallback; organization scoping and key-version metadata are not implemented. |
| Audit verification | Existing chain verification; signed checkpoints, independent anchor, exportable checkpoints, and verification history are not implemented. |
| Monitoring | An authenticated operational endpoint reports database, Redis-compatible broker, Celery worker, local Ollama, private filesystem, and audit-chain status. Backup and signed-checkpoint state is explicitly unavailable; metrics, request-correlation health, and production monitoring are not implemented. |
| Backup/recovery | Operational procedure documented in `BACKUP_AND_RECOVERY.md`; backup automation and isolated restore evidence are not implemented. |

No external provider fallback should be enabled for LOCAL_ONLY. A worker/gateway must preserve that invariant and must fail closed on provider or key errors.
