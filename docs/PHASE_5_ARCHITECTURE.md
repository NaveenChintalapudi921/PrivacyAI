# Phase 5 Architecture

## Scope

Phase 5 extends the existing Django, React, PostgreSQL, and local AI pipeline. It does not replace the Phase 1-4 authentication, tenant model, document storage, processing queue, or audit system. This implementation adds deterministic privacy intelligence and tenant-scoped governance without adding a database migration or dependency.

## Processing path

1. The existing document job extracts text and keeps its existing privacy mode and ownership checks.
2. `apps.ai_engine.services.detection` combines configured deterministic recognizers, local Presidio analysis when available, and optional administrator-configured regex recognizers. Finding output contains safe references, offsets, confidence, category, method, and a protection recommendation, not the matched value.
3. `services.relationships` links findings using same-sentence evidence, explicit name references, or co-location in a paragraph with one detected person. Co-location-only links are marked inferred and use lower confidence. The evidence describes the relationship basis; it does not include document excerpts.
4. `services.risk` and `services.reidentification` produce bounded deterministic scores and explainable contributors. Re-identification is a heuristic signal, not an anonymity or population-level guarantee.
5. `services.policy` validates organization rules and merges active rules restrictively for processing. `services.protection` applies rule-selected transformation while retaining mandatory full redaction for credentials and high-impact identifier classes.
6. `services.verification` independently scans the protected output, checks for exact detected-value leakage and missing replacements, then reports residual risk. Failed verification or policy violations mark output for review and keep the frontend release action gated.
7. Safe report metadata is persisted through the existing JSON report field; no schema migration is required. The existing encrypted mapping/restoration mechanism is retained.

## Governance and analytics

- `POST /api/v1/enterprise/policies/<id>/simulate/` evaluates a validated synthetic snapshot without persisting an evaluation.
- Existing policy evaluation remains a distinct audited, persistent operation.
- `GET /api/v1/enterprise/analytics/` and `?export=csv` derive summaries from the selected organization. Query filters cover date range, risk, verification, processing status, and entity category.
- `POST /api/v1/enterprise/copilot/` summarizes aggregate analytics only.
- `POST /api/v1/ai/jobs/<id>/copilot/` answers from a safe processing report.
- Both copilot routes are deterministic and report `provider: none`; they do not call Ollama, Gemini, or another model.

Organization selection continues to use the existing membership-validated organization resolution. Analytics and exports query records through that organization; raw report findings and document text are not returned.

## Frontend

The existing AI processing page displays findings, confidence, risk contributors, verification, policy/release status, and the deterministic report copilot. The enterprise workspace consumes real analytics responses for charts, filters, CSV export, policy simulation, and the organization copilot. Chart values are not hardcoded.

## Runtime and data

- Local inference remains the existing local pipeline; no cloud fallback was introduced.
- The existing ThreadPoolExecutor path and optional broker configuration were not changed.
- No dependencies, infrastructure services, migrations, or database records were added or reset.
- Browser behavior and the current frontend production bundle still require validation; see `PHASE_5_TEST_REPORT.md`.
