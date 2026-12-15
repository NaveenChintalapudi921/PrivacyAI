# PrivacyShield AI — Hackathon Presentation Outline

**Format:** 15-slide presentation outline with speaker cues. Claims are limited to the implementation and test evidence cited in the [readiness report](./FINAL_HACKATHON_READINESS_REPORT.md). No production-readiness claim is made.

## Slide 1 — PrivacyShield AI

**On slide**
- Local-first privacy controls for sensitive documents
- Detect → assess → protect → verify → review → release
- Hackathon demo: synthetic data, isolated local environment

**Visual:** One clean pipeline line across six labeled stages.

**Speaker notes:** Introduce the product as a demonstrable privacy workflow, not a certified anonymity system. The application preserves a human decision point for selected policy holds.

**Demo cue:** None.

## Slide 2 — The problem

**On slide**
- Sensitive values enter document workflows in mixed formats.
- Detection alone does not establish that an output is safe to share.
- Organizations need traceable rules, verification evidence, and accountable release.

**Visual:** Source document flowing toward a blocked/released decision gate.

**Speaker notes:** Frame the challenge as the complete control path, not only entity recognition.

**Demo cue:** Show one synthetic document from `demo/`.

## Slide 3 — Product objective and guardrails

**On slide**
- Work against private original files.
- Keep the demonstrated processing mode `LOCAL_ONLY`.
- Do not release unverified output.
- Do not let a reviewer override hard policy blocks.

**Visual:** Four guardrail cards around the pipeline.

**Speaker notes:** Be explicit that the detector is bounded and the risk score is heuristic. The goal is controlled processing with visible evidence.

**Demo cue:** Point out the Privacy Studio notice before upload.

## Slide 4 — End-to-end user journey

**On slide**
1. Register/sign in.
2. Create/select organization.
3. Upload synthetic source.
4. Inspect findings and risk.
5. Protect and independently verify.
6. Require reviewer approval if policy holds.
7. Release the protected output and inspect audit history.

**Visual:** Numbered journey with requester and reviewer swimlanes.

**Speaker notes:** The approval queue is for eligible review-only holds. Failed verification and hard violations stay blocked.

**Demo cue:** Requester and reviewer use separate accounts/browser profiles.

## Slide 5 — As-built architecture

**On slide**
- React + TypeScript SPA
- Django REST API and tenant-aware enterprise services
- Relational database + private filesystem
- Local `ThreadPoolExecutor` for the validated demo
- Optional broker/provider integration is not presented as live-validated

**Visual:** Use [FINAL_SYSTEM_ARCHITECTURE.md](./FINAL_SYSTEM_ARCHITECTURE.md) Mermaid diagram.

**Speaker notes:** The local demo uses isolated SQLite. PostgreSQL support exists in configuration, but this pass did not touch or validate live Supabase data.

**Demo cue:** No screen action.

## Slide 6 — Detection and context

**On slide**
- Deterministic local recognizers plus Presidio when available
- Confidence, category, source, offsets, and safe references
- Relationship signals with evidence labels and inferred flags

**Visual:** Synthetic sentence with value spans converted to safe placeholders; do not show a real person's data.

**Speaker notes:** Explain that relationships use sentence/name/paragraph heuristics and are not proof. Some identifiers, including generic customer IDs, are not covered by default recognizers.

**Demo cue:** Inspect the report's finding types and safe references.

## Slide 7 — Explainable risk and protection

**On slide**
- Risk: sensitivity × confidence + bounded repetition/linkability/quasi-identifier terms
- Policy-selected redaction, masking, pseudonymization, generalization, or labelled tokens
- Mandatory full redaction for configured high-sensitivity identifier classes

**Visual:** Stacked risk contributor bar and before/after synthetic text.

**Speaker notes:** Scores are deterministic heuristics and uncalibrated. The `tokenize` action creates a placeholder, not a cryptographic token.

**Demo cue:** Show risk contributors and protection methods.

## Slide 8 — Verification before release

**On slide**
- Re-scan protected text with configured recognizers.
- Check exact original-value leakage.
- Check expected replacements.
- Keep download blocked when verification or policy requires it.

**Visual:** Verification gate with `PASSED` and `REVIEW_REQUIRED` branches.

**Speaker notes:** A pass means configured checks pass; it is not a mathematical or legal anonymity guarantee.

**Demo cue:** Show the verifier summary and release state.

## Slide 9 — Human review and separation of duties

**On slide**
- Organization Admin / Privacy Officer review roles
- Optional requester/reviewer separation
- Terminal, audited approve/reject decisions
- Approval releases protected output only

**Visual:** Requester lane → pending queue → separate reviewer lane → release gate.

**Speaker notes:** Failed verification and hard/unknown violations cannot be approved. Restoring reversible mappings is not granted by approval.

**Demo cue:** Show requester blocked from self-approval, then separate reviewer approval.

## Slide 10 — Tenant governance

**On slide**
- Active organization membership and RBAC
- Organization-selected API context
- Policies, incidents, invitations, analytics, and audit history
- Server checks remain authoritative

**Visual:** Two organization containers with isolated records and roles.

**Speaker notes:** `X-Organization-ID` selects a context; it cannot grant membership. Backend tests cover object/tenant boundaries.

**Demo cue:** Select organization and show role-scoped workspace.

## Slide 11 — Auditability and operational state

**On slide**
- Hash-chained audit records and verification status
- Backend-derived service health; unavailable is not healthy
- Optional broker, backup, signed checkpoint, and external anchor can report unavailable

**Visual:** Audit link chain plus status tiles with connected/unavailable examples.

**Speaker notes:** The local chain can detect changes/broken retained links but has no external anchor; tail deletion cannot be proven from the retained chain alone.

**Demo cue:** Show audit verification and system health.

## Slide 12 — Privacy and model-use boundary

**On slide**
- Demo uses `LOCAL_ONLY`.
- Core document graph is deterministic and local; no cloud fallback.
- Privacy Copilot is deterministic and uses safe report/aggregate fields.
- Ollama/Gemini adapters are not the core document-inference path.

**Visual:** Solid local data path; optional providers shown separately with dashed, inactive boundary.

**Speaker notes:** Do not imply that Ollama or Gemini generated the demo's findings. External inference was not validated.

**Demo cue:** Show Copilot `DETERMINISTIC` mode / provider `none`.

## Slide 13 — Validation evidence

**On slide**
- Current backend run: 95 passed.
- Current frontend run: 20 passed across 6 files.
- TypeScript, production build, Django check, migration consistency, and `pip check`: passed.
- Current build emits a large-chunk advisory.

**Visual:** Test/check matrix with pass and warning column.

**Speaker notes:** These are isolated local checks. The browser evidence is from prior documented runs; no browser scenario was repeated in this preparation pass.

**Demo cue:** No terminal run during the timed demo unless requested.

## Slide 14 — Honest limits and next work

**On slide**
- Access token in `localStorage`; XSS risk remains.
- No live PostgreSQL/Supabase or broker validation in this pass.
- No production HTTPS/key-management/backup recovery proof.
- Heuristic detection/risk and no independent audit anchor.
- No independent security assessment.

**Visual:** Three columns: privacy, operations, assurance.

**Speaker notes:** Acknowledge limitations directly. Hackathon readiness is not production readiness.

**Demo cue:** Point to the readiness report for evidence boundaries.

## Slide 15 — Closing

**On slide**
- A visible, testable privacy workflow from upload to governed release
- Synthetic demo, local execution, backend-enforced controls
- Next: calibrated domain evaluation, durable workers, production key/storage/backup and security review

**Visual:** Return to six-stage pipeline with human review gate.

**Speaker notes:** Conclude on the end-to-end control model and the importance of explicit evidence and honest boundaries.

**Demo cue:** Leave the verified audit and release status visible.
