# Phase 6 — Human Approval and Release Architecture

## Status

Implemented as an additive change to the existing Django `enterprise` and `ai_engine` apps and React application. The original architecture review and implementation decisions are recorded in [PHASE_6_ARCHITECTURE_REVIEW.md](./PHASE_6_ARCHITECTURE_REVIEW.md); actual validation evidence is in [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md).

## Processing and approval flow

1. An authenticated user uploads a document through the existing private-storage API and starts the existing local processing path.
2. Processing records its job, findings, risk assessment, verification result, policy evaluation, and protected output in the existing models.
3. If verification passes and the only policy holds are reviewable, the service creates one organization-scoped `DocumentReview` request. Failed verification, policy conflicts, hard violations, and unknown hold codes remain non-approvable.
4. An active Organization Admin or Privacy Officer reviews safe metadata in the queue and either approves or rejects the request. Rejection requires a reason. When separation of duties is enabled, the requester cannot approve.
5. The backend records the terminal decision and an audit event. The download endpoint independently checks ownership, organization, job state, verification, policy holds, and review decision before returning protected bytes.
6. Approval releases only the protected output. It does not authorize restoring pseudonymized values.

## Data and API surface

- `DocumentReview` is a one-to-one extension of the existing AI job and belongs to the same organization. It stores requester, status, reviewer, decision time/reason, reviewable hold codes, and the separation-of-duties snapshot.
- `GET /api/v1/enterprise/reviews/` returns the active organization's eligible queue to authorized reviewers.
- `POST /api/v1/enterprise/reviews/{review_id}/decision/` accepts an explicit `APPROVED` or `REJECTED` decision and an optional reason (required for rejection).
- Requests use the existing authentication and membership-validated `X-Organization-ID` context. The API remains authoritative; the frontend only reflects its state.
- Queue serialization exposes job/document identifiers, risk and verification metadata, entity counts, and policy hold codes. It does not expose filenames, file paths, document content, detected values, mappings, or download URLs.
- The existing enterprise analytics response now distinguishes verified releases, pending approvals, failed jobs, and policy violations using organization-scoped stored records.

## Additive and preserved components

- Added migration: `backend/apps/enterprise/migrations/0003_document_review.py`. Existing migrations are retained; no live schema was changed during validation.
- The `ThreadPoolExecutor` local execution path and `LOCAL_ONLY` processing mode remain in use. Phase 6 adds no broker, worker service, cloud AI fallback, or dependency.
- PostgreSQL/Supabase support, user and organization records, existing AI agents, private document storage, audit chaining, and previous phase features remain in place.

## Frontend integration

- The Enterprise Workspace contains the reviewer queue, policy controls, audit history, and tenant analytics.
- Users with no organization can accept a valid invitation instead of being forced to create an unrelated organization.
- The processing screen distinguishes a pending hold from a verified released output. The review-queue link opens separately so the in-progress report remains available in its original tab.
- Role checks improve the UI, but all authorization and release decisions are repeated and enforced by backend endpoints.

## Trust boundaries

The browser is untrusted. It cannot grant organization membership, approve a hard policy violation, bypass failed verification, or determine whether a download is permitted. Organization membership and role checks, decision transitions, policy hold validation, verification state, and document ownership are enforced server-side. See [PHASE_6_SECURITY.md](./PHASE_6_SECURITY.md).
