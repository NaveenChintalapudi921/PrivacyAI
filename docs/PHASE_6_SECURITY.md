# Phase 6 — Security Notes

## Enforced controls

- Review APIs require the existing authenticated user and resolve the selected organization through active membership. Only active Organization Admins and Privacy Officers may read or decide review requests.
- The requester cannot approve their own request when separation of duties is configured. The policy requirement is snapshotted for the request so later policy edits do not silently change its decision rule.
- Review decisions are terminal, transaction-protected, and audited. Rejection requires a reason. Replayed decisions and hard policy holds fail closed.
- A request is eligible only when privacy verification passed and its policy holds are on the review-only allowlist. Failed verification, policy conflicts, blocked entities, disallowed modes, excessive residual risk, and unknown violations cannot be approved.
- Protected downloads independently check authenticated ownership, organization/job consistency, completion, verification, policy holds, and approval state. Reversible mapping restoration remains blocked for review-held documents, even after release approval.
- Reviewer responses contain metadata and counts, not source content, detected values, reversible mappings, storage paths, or public document URLs.
- Audit events contain decision metadata and are appended to the existing hash-chained organization audit record.
- Local document processing remains `LOCAL_ONLY`; Phase 6 does not add an external AI provider fallback or send raw documents to a cloud provider.
- The invitation acceptance form is available to signed-in users who have no organization. The API still binds acceptance to the invitee email and one-time token; the UI change does not broaden authorization.

## Validation evidence

The full backend suite passed **95 tests** using `config.test_settings`. It includes review release, rejection, separation of duties, hard-hold, cross-user download, tenant isolation, and audit checks. Three focused review/release tests also passed independently. The authenticated browser run verified that the requester could not approve, a different Privacy Officer could approve, and the audit chain displayed the approval event.

See [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md) for exact commands, test counts, and browser limitations.

## Limitations

- Validation used an isolated temporary SQLite environment and synthetic records; PostgreSQL/Supabase permissions, migrations, and operational behavior were not validated against a live database.
- No live Redis/Celery worker, separated gateway, external audit anchor, or production key-management service was deployed or tested.
- Browser testing covered synthetic TXT input only. The protected-download API returned HTTP 200 and bytes in the browser run, but the automation harness did not report a native browser download event for the Blob-based anchor.
- This workflow is not a legal certification, proof of anonymity, or production security assessment. See [PHASE_6_LIMITATIONS.md](./PHASE_6_LIMITATIONS.md).
