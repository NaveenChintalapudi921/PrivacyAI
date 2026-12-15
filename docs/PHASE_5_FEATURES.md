# Phase 5 Feature Notes

| Capability | Current behavior | Boundaries |
|---|---|---|
| Contextual detection | Combines local Presidio results, deterministic patterns, optional custom recognizers, categories, confidence classes, and overlap resolution. Credit-card-shaped values are filtered using Luhn validation. | English recognizers and configured patterns are not a complete detector; false positives and false negatives remain possible. |
| Entity relationships | Adds typed links between detected entities with confidence, evidence labels, and an `inferred` indicator. | Co-occurrence and proximity are signals, not proof of identity, ownership, or causation. |
| Explainable risk | Returns a 0-100 score, risk band, component scores, and contributor explanations. | Deterministic heuristic, not a calibrated actuarial or regulatory score. |
| Re-identification assessment | Reports risk signals and combinations of quasi-identifiers. | Does not calculate population uniqueness and is not a formal anonymity guarantee. |
| Adaptive protection | Applies policy-selected redaction, masking, pseudonymization, generalization, or tokenization; overlapping spans are resolved before replacement. Repeated values reuse the same replacement within a document. | Credentials, government IDs, payment cards, bank/tax identifiers, patient IDs, and medical-record IDs are mandatorily fully redacted. |
| Independent verification | Re-scans protected output, checks exact detected-value leakage and replacement consistency, and records residual-risk evidence. | Only configured recognizers and exact-value checks are evaluated; passing does not prove that all identifying information is absent. |
| Policy intelligence | Validates known rule keys and value types, reports conflicts, applies active rules in the job pipeline, and offers a non-persistent simulation endpoint. | This is a fixed policy schema, not a general-purpose policy language. |
| Privacy copilot | Gives deterministic explanations using safe report fields or aggregate organization metrics. Response explicitly identifies `DETERMINISTIC` mode and provider `none`. | It is not an LLM assistant and does not interpret arbitrary documents or provide legal advice. |
| Enterprise analytics | Returns tenant-scoped aggregates with date, risk, processing, verification, and category filters and CSV export. | Aggregates depend on successfully persisted reports and do not provide raw finding values. |

## Safety and privacy behavior

- `LOCAL_ONLY` remains the default processing mode. No automatic cloud provider fallback was added.
- The copilot endpoints do not invoke external AI providers and do not receive document text.
- Findings use safe references; relationship evidence contains labels rather than excerpts.
- A protected download is presented only after the job is completed, verification passes, and no review-required policy state is present.
- Existing authorization, membership, storage, and mapping-encryption paths remain in place.

## Configuration

`AI_CUSTOM_RECOGNIZERS` is an optional Django setting for administrator-controlled local recognizers. Each entry has a bounded entity name, regex, category, and confidence. Treat recognizer configuration as trusted server-side configuration; do not accept arbitrary user-supplied regex patterns.

No new environment variables or packages are required for these capabilities.
