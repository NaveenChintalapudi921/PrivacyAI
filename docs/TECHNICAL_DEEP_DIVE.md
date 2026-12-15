# PrivacyShield AI — Technical Deep Dive

## 1. Application shape

- **Frontend:** React 18, TypeScript, Vite, React Router, TanStack Query, Axios, React Hook Form/Zod, Tailwind, and Recharts.
- **Backend:** Django 4.2, Django REST Framework, SimpleJWT, organization-scoped enterprise APIs, LangGraph orchestration, and pytest.
- **Storage:** configured relational database plus private filesystem references for original and protected files. Test/demo runs use isolated SQLite and a temporary private-media root.
- **Job execution:** database-backed job status with the local in-process `ThreadPoolExecutor` when no broker is configured. The Celery dispatch path is opt-in and not live broker-validated.

## 2. Authentication and tenant context

The SPA persists its access token in `localStorage` and attaches it as a bearer token. Refresh is performed through the server-issued HttpOnly cookie with a CSRF header; refresh is not readable from browser JavaScript. This reduces refresh-token exposure but does not remove XSS risk from the access token. Production HTTPS and Secure-cookie behavior were not validated.

Organization selection is sent via `X-Organization-ID`. Backend views resolve it against the authenticated user's active membership and enforce object ownership/organization consistency. The header does not confer access on its own. The Phase 6 release endpoints additionally require an active Organization Admin or Privacy Officer; separation of duties can prevent the requester from approving their own review.

## 3. Document ingestion and extraction

`backend/apps/ai_engine/privacy.py` accepts `.txt`, `.pdf`, `.docx`, and `.csv`, checks upload size and declared MIME type, and checks PDF/DOCX file signatures. Uploads receive randomized filesystem names and a SHA-256 checksum. Extraction is text-only:

- PDF: text extracted from pages using `pypdf`.
- DOCX: paragraph text extracted using `python-docx`.
- TXT/CSV: UTF-8 decoding with replacement for invalid bytes.

The output is protected UTF-8 text (`.txt`); original PDF/DOCX formatting is not reconstructed. Browser evidence in the Phase 5 E2E report covers TXT/PDF/DOCX processing in its isolated run. The later Phase 6 browser run exercised TXT; native browser file-save confirmation remained incomplete.

## 4. Current processing graph

`backend/apps/ai_engine/privacy_graph.py` sequences validation, local detection, risk assessment, protection planning, protection, verification/retry, reporting, enterprise policy evaluation, compliance evidence, and incident analysis. Named agents are typed wrappers around services; their presence does not imply LLM generation.

### Detection

`services/detection.py` optionally runs local Microsoft Presidio analysis and also applies configured deterministic regular expressions. The deterministic set recognizes selected email, phone, payment-card-like (with Luhn validation), address, birth-date, government-ID, employee-ID, patient/medical ID, bank/tax identifier, credential, name, department, project, role, and username patterns. Custom recognizers are server-side configuration. Overlap resolution selects a non-overlapping set. Findings include offsets, confidence, a type/category, local recognizer source, explanation, and a safe placeholder reference.

This is not universal PII detection. Language, pattern coverage, document quality, false positives, and false negatives limit the result. A generic identifier such as `CUST-TEST-1001` is not guaranteed to match a default recognizer.

### Relationships and risk

Relationships are heuristic: same-sentence co-occurrence, explicit first-name reference, or a single detected person in the same paragraph can create person-to-attribute links. The latter is explicitly marked inferred and lower confidence. Such links are not proof of identity or causation.

Risk is a deterministic 0–100 weighted heuristic using sensitivity category and confidence, repeated entity types, relationship linkability, and quasi-identifier combinations. Bands are `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL`. The score is explainable but uncalibrated; it is not a regulatory score, statistical uniqueness measure, or legal assurance.

### Protection and verification

Policy-selected actions are:

- `full_redaction`
- `partial_mask`
- `pseudonymize`
- `generalize`
- `tokenize`

High-sensitivity identifiers (including credentials, government IDs, payment cards, bank/tax identifiers, patient IDs, and medical-record IDs) are forced to full redaction. Repeated values reuse replacements within a document. The current `tokenize` action emits a labelled placeholder such as `[EMAIL_TOKEN_001]`; it is not cryptographic or format-preserving tokenization.

The verifier independently re-runs configured local detection against protected text, checks for exact detected-value leakage, and checks replacement consistency. Failed verification or a blocking policy hold prevents release. A pass means configured checks passed; it is not proof that every identifying clue was removed.

## 5. Privacy boundary and model usage

The validated document workflow uses `LOCAL_ONLY`. Its graph calls local recognizers and deterministic service functions and does not call provider `generate_text`/`generate_structured`. Ollama and Gemini adapter classes exist, and selected non-local mode requests have consent/config/provider-health checks. An external inference pipeline was not demonstrated or validated here; the hackathon demo must remain in `LOCAL_ONLY`, with no cloud fallback.

The Privacy Copilot is also deterministic. It uses safe report fields or tenant aggregates and returns `mode: DETERMINISTIC`, `provider: none`; it is not a general LLM assistant. Its answers are not legal advice.

## 6. Reversible mappings and storage

The mapping service encrypts JSON mappings with Fernet using environment-supplied current/legacy keys. It supports trying configured prior keys for restoration. If key material is absent or invalid, restoration fails closed. The code does not establish organization-scoped key derivation, HSM/KMS integration, automated rotation operations, or encrypted filesystem storage. Never place keys in frontend configuration or logs.

Original and protected files are stored under the private filesystem root and returned only through authorized API paths. There is no S3-compatible adapter in the validated implementation, no public bucket, and no claim of storage-level encryption.

## 7. Policy, review, and audit

Policy rules are validated against a fixed schema and merged conservatively. Policies can restrict privacy mode, document type, role, risk, residual risk, entity categories/types, verification, and human review. Human review is not an override for failed verification or hard/unknown violations.

The Phase 6 `DocumentReview` is organization-scoped and one-to-one with the processing job. Its queue provides safe metadata and counts. Only active Organization Admins and Privacy Officers may decide. Decisions are terminal and audited; rejection requires a reason. Approval releases protected output only.

Audit records use a local hash chain over retained records. Existing tests verify modifications and broken links. No separately signed checkpoint or external anchor exists, so tail-deletion proof and independent audit continuity are not claimed.

## 8. Frontend pages

- **Dashboard:** now shows the backend operational-health response rather than Phase 1 placeholder counters.
- **System Status:** reports API, database, broker, worker mode, local AI-provider connectivity, private storage, backup status, and audit status. Unavailable is distinct from connected.
- **Privacy Studio:** uploads, starts/polls/cancels a job, displays findings and safe references, explains risk/protection/verification/policy, and guards protected downloads based on backend release state.
- **Enterprise Workspace:** organization selector, role-scoped membership/policy/invitation controls, review queue, filtered analytics, audit verification/export, incidents, and technical evidence.

## 9. Main known technical limits

1. Access-token localStorage XSS exposure.
2. No live PostgreSQL/Supabase, Celery/Redis, remote gateway, or production HTTPS validation in current evidence.
3. Process-local worker execution has no durable in-process recovery guarantee.
4. No PDF/DOCX output formatting reconstruction.
5. Recognizers and scores are heuristic and require domain evaluation.
6. No KMS/HSM organization keys, encrypted object storage, signed external audit anchor, or executed backup restore.
7. Browser evidence is synthetic and scope-limited; see the readiness report for what was observed and what was not.
