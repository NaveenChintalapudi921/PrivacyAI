# Phase 5 Limitations and Open Validation

## Detection and risk

- Detection is limited to the configured English recognizers, local Presidio output, and administrator-configured patterns. It is not exhaustive and can miss or misclassify sensitive content.
- Relationship edges are based on co-occurrence, name references, or paragraph proximity. Inferred links are uncertain and should not be treated as verified identity relationships.
- Risk and re-identification scores are transparent heuristics but have not been calibrated against an external benchmark or validated for a compliance decision.
- Verification only checks configured patterns, exact original-value leakage, and replacement consistency. A passing result is not proof of anonymization or absence of identifying context.

## Copilot and policy

- The copilot is intentionally deterministic. It does not call an LLM, provide open-ended reasoning, or give legal advice.
- Policy simulation evaluates a supplied validated snapshot and is non-persistent. It does not replace a human approval or formal policy review.
- Policy merging and action priority are application rules, not a general policy language.
- A critical-risk recommendation is advisory unless an enforcing policy is configured. `require_human_review` now holds output in review-required state, but an explicit approval/release workflow is not available.

## Infrastructure and data

- No new infrastructure or external AI provider was introduced. Existing local Ollama and ThreadPoolExecutor behavior remain the execution path.
- No migrations or dependency changes were made.
- These checks did not validate broker persistence, distributed execution, production object storage, key rotation, backups, or deployment behavior.
- Audit-chain modification and ordering checks pass, but without a separately stored signed checkpoint or external anchor, tail deletion cannot be detected from the remaining local chain alone.

## Previously unvalidated items (historical)

1. Run Vitest, TypeScript, and the production build in an environment with the project's Node.js runtime available.
2. Exercise authenticated upload, processing, policy gating, verification, protected download, report, audit, and analytics workflows in a browser using synthetic data and a confirmed isolated backend database.
3. Validate PostgreSQL integration against a newly confirmed isolated test database. Do not force-drop an existing database.
4. Validate tenant denial, download authorization, and the release gate against the deployed authentication and storage configuration.
5. Add signed/independent audit anchoring if tail-deletion detection is required.
6. Calibrate risk and re-identification outputs against a documented, representative synthetic benchmark before using them to drive operational decisions.

Historical status at that time: **IMPLEMENTED — VALIDATION INCOMPLETE**. This was superseded by the follow-up below.

## Latest validation follow-up

Frontend tests (13), TypeScript, production build, the 86-test backend suite, and essential synthetic authenticated browser workflows now pass. See [the latest final-validation report](./PHASE_5_FINAL_VALIDATION.md).

Remaining limitations:

- PostgreSQL/Supabase integration was not exercised; validation used isolated SQLite only.
- Browser restoration was not tested because the isolated environment had no mapping-encryption key. The application correctly fails closed and reports restoration unavailable; the backend regression passes.
- Cross-user document/download denial and tenant isolation were verified through backend tests, not by attempting a second user's download in the browser.
- Production HTTPS/Secure-cookie behavior was not tested. Access tokens remain in localStorage and retain XSS exposure risk.
- Risk and re-identification scores remain uncalibrated heuristics. This validation is not a production-readiness claim.
