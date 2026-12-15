# Phase 6 Architecture Review

## Review status

Baseline inspection completed before Phase 6 implementation. This review records the existing architecture and the integration decisions for Phase 6; it is not evidence that the planned changes have been implemented or tested.

## Existing architecture

- The project is an existing Django REST Framework application with `ai_engine` and `enterprise` apps, a React/TypeScript frontend, PostgreSQL/Supabase support, and existing migrations.
- AI processing uses the existing local `ThreadPoolExecutor` when no Celery broker is configured. The current Phase 6 scope does not require adding a broker or infrastructure.
- `AIProcessingJob` belongs to a user and optional organization. `ProtectedDocument` is linked one-to-one to its job; `PrivacyAnalysis` stores verification and release metadata.
- Processing marks a job `REVIEW_REQUIRED` when verification fails or policy evaluation requires review. The download API currently requires a completed job and passed verification.
- Enterprise tenancy and roles are resolved from active organization memberships. Organization Admin and Privacy Officer roles are already treated as administrative roles.
- Policy evaluation supports mandatory review and high-risk/low-confidence review holds, as well as hard blockers such as failed verification, blocked entity types, disallowed privacy modes, and residual-risk limits.
- Enterprise analytics already return tenant-scoped document, risk, verification, policy, incident, and trend data. The enterprise workspace is the existing frontend surface for these functions.
- Enterprise audit events are hash chained. The existing audit helper accepts an acting user and organization.
- The main `/dashboard` is a system-health overview. The organization-scoped operational analytics are displayed in the Enterprise Workspace dashboard tab.

## Gaps to address

1. There is no persisted approval request, reviewer identity, decision time, or rejection reason.
2. No API exposes a reviewer-only organization queue or records a release decision.
3. A `REVIEW_REQUIRED` result cannot be explicitly approved, while the report UI also treats every policy violation as an unconditional release block.
4. There is no policy rule to require a reviewer other than the requester.
5. Organization analytics do not distinguish pending approvals, verified released output, and failed jobs as separate metrics.
6. Approval and rejection are not represented in the existing audit chain.

## Phase 6 design decisions

### Persisted review request

Add an additive `DocumentReview` model in the existing `enterprise` app with a unique one-to-one relation to an AI job, organization, requester, terminal decision state, reviewer, decision timestamp, optional decision reason, policy hold codes, and a snapshot of the separation-of-duties requirement. Create an additive migration depending on the current enterprise and AI-engine migration heads; do not alter existing migration history or records.

Only verified outputs held solely by an explicitly reviewable policy condition may enter the queue. The initial allowlist is:

- `HUMAN_REVIEW_REQUIRED`
- `HIGH_RISK_REQUIRES_REVIEW`
- `LOW_CONFIDENCE_FINDING_REQUIRES_REVIEW`

Failed verification, policy conflicts, blocked entities/categories, disallowed processing modes or document types, excessive residual risk, and unknown violation codes remain hard blockers. Approval must never override them. Outputs that fail verification do not create an approval request.

### Authorization and state transitions

- Only active Organization Admins and Privacy Officers may list or decide queued requests.
- All list/detail/decision queries are scoped to the organization selected through the existing membership-validated organization resolver.
- Standard users, inactive members, and nonmembers cannot list or decide requests.
- A configured `require_separation_of_duties` policy rule is merged restrictively and snapshotted at processing time; when true, the requester cannot approve their own request.
- The only valid decision transition is `PENDING -> APPROVED` or `PENDING -> REJECTED`. Rejection requires a reason. Replayed or conflicting decisions return a conflict and do not overwrite the first decision.
- Decision writes use a database transaction and row lock/conditional state transition, then append an audit event containing identifiers and decision metadata only.
- Queue data contains safe processing metadata and entity counts/categories, never raw document text, detected values, mappings, tokens, or file URLs.

### Release gate

The API remains the authority for protected downloads. Approval is accepted only after rechecking passed verification and the allowlisted hold codes. A successful decision moves the job to its releasable completed state and records a human approval in the report; policy evaluation evidence remains unchanged. Downloads remain denied for pending/rejected requests, failed verification, any hard/unknown policy violation, missing files, or unauthorized users/organizations.

### Frontend and analytics

- Add a real reviewer queue to the existing Enterprise Workspace, visible/actionable only for authorized roles.
- Show pending-review, verified-protection, and failed-job counts from tenant-scoped backend data.
- Keep review decisions explicit, show loading/error/success states, and require a rejection reason.
- Update the processing report to distinguish a policy hold from an approved release without implying that the underlying policy evaluation was compliant.

## Security and preservation constraints

- Keep the existing ThreadPoolExecutor path and `LOCAL_ONLY` default unchanged.
- Do not add services, packages, secrets, or cloud AI fallbacks.
- Do not expose original documents or raw sensitive values in the reviewer interface.
- Preserve existing authentication, tenant isolation, migrations, data, and download authorization.
- Validate using the existing project test setup and isolated SQLite only; do not connect to or modify live PostgreSQL/Supabase.

## Validation criteria

The implementation is considered validated only after tests demonstrate:

1. Eligible verified review holds create exactly one pending request.
2. Failed verification and every hard/unknown policy violation cannot be approved or downloaded.
3. Only authorized active organization roles can list or decide requests; cross-tenant access is denied.
4. Separation-of-duties blocks requester self-approval when configured.
5. Approval/rejection decisions are terminal, concurrent/replayed decisions cannot overwrite them, rejection requires a reason, and audit records identify the actor.
6. A permitted approval enables the verified protected download; pending and rejected requests remain blocked.
7. Dashboard counts come from the selected organization’s stored data.
8. Backend/frontend tests, Django checks, migration consistency, TypeScript, and production build complete with recorded results.

## Implementation and validation addendum

The Phase 6 workflow described above has been implemented. `DocumentReview` and its additive migration now persist eligible review requests, terminal reviewer decisions, separation-of-duties requirements, and decision metadata. Reviewer queue/decision APIs, server-side release gates, audit events, frontend review and policy controls, and tenant-scoped approval metrics are present. The no-organization invitation flow and the processing-to-review link were also corrected during browser validation.

Validation evidence: **95 backend tests passed**, **19 frontend tests passed**, TypeScript, Django checks, migration consistency, `pip check`, and production build passed. An authenticated synthetic browser run exercised registration, organization/policy setup, invitation acceptance, local TXT processing, separated review, audit visibility, and protected-download API delivery. The approved output download and restoration block are covered by a focused backend test. Full details and explicit blockers are in [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md) and [PHASE_6_LIMITATIONS.md](./PHASE_6_LIMITATIONS.md).

This remains validation-limited, not production-ready: the live PostgreSQL/Supabase database was not used, the browser harness did not confirm a native file-save event, and PDF/DOCX browser workflows, a live broker/worker, and an independent security review remain unverified.
