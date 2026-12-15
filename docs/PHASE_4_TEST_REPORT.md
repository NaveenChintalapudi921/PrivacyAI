# Phase 4 Test Report

## Baseline results

| Check | Result |
|---|---|
| Backend pytest | **57 passed**, 44 warnings, 171.47 seconds. Test database teardown warned that two sessions were still connected. |
| Django system check | **PASS** — no issues. |
| Migration consistency | **PASS** — no changes detected. Existing migrations preserved. |
| Python dependency check | Baseline **PASS**; the approved Celery/Redis install exposed a `packaging` conflict. The dependency list was changed to explicit Celery and Redis pins and `packaging` restored; final check pending. |
| Frontend Vitest | Baseline **BLOCKED** — launcher existed, but Node was missing. Later validated with portable Node.js v24.11.1; see final verification. |
| TypeScript and production frontend build | Baseline **BLOCKED** — Node.js unavailable. Later validated with portable Node.js v24.11.1; see final verification. |
| Compose YAML/interpolation | **PASS** — `docker compose config --quiet` passed with temporary dummy values in a child process; no secrets or `.env` file were used. YAML/safety assertions also passed. |
| Docker build/runtime | **BLOCKED** — Docker CLI exists, but daemon did not return a server version. |
| Browser | **PARTIAL / NOT E2E** — login form rendered in the shared browser, but API requests reported `ERR_CONNECTION_REFUSED`; no workflow passed. |
| Celery task unit tests | **PASS** — focused queue/concurrency/cancellation suite: 7 passed. |
| Valkey runtime / actual Ollama inference / backup restore | **NOT TESTED**; no broker is configured; an Ollama process is present but no model inference was run; backup restore was not attempted. |

## Operational health addition

The authenticated `GET /api/v1/system/operational/` endpoint and system-status page report live database, broker, worker, local Ollama, storage, and per-member audit-chain states. Unconfigured broker/worker services, backup state, and signed checkpoints are reported as unavailable rather than healthy. LOCAL_ONLY probes Ollama explicitly and never selects Gemini. Authentication and unavailable-service API regression tests are included in the full backend results below. The frontend status-page regression test is included in the 9 passing frontend tests.

## Final verification after operational health changes

| Check | Result |
|---|---|
| Full backend pytest suite | **65 passed, 51 warnings** in 135.84 seconds, including the new CSRF/cookie-clear regression. |
| Django system check | **PASS** — no issues. |
| Migration consistency | **PASS** — no changes detected. No migrations created. |
| Python dependency check | **PASS** — no broken requirements. |
| Frontend Vitest | **PASS** — 9 tests across 4 files. |
| TypeScript check | **PASS** — `tsc --noEmit`. |
| Production frontend build | **PASS** — Vite build completed; it reports the existing >500 kB JavaScript chunk warning. |
| Direct Windows backend/frontend smoke | **PASS** — Django health and database health HTTP 200; Vite `/login` and proxied API health HTTP 200; Django bound to `127.0.0.1:8000`, Vite to `127.0.0.1:5174`. |
| Browser | **PARTIAL** — Playwright confirmed the login page renders and unauthenticated `/dashboard` redirects to `/login`; no authenticated workflow or download E2E was run. |
| Broker availability | **BLOCKED** — broker URL unset, no Redis/Valkey/Memurai service, WSL absent, and port 6379 closed. Celery dispatch/recovery runtime cannot be tested until an approved broker is available. |
| Docker runtime | **NOT TESTED** — no Docker command was run. A Docker CLI path was already present and left untouched. |

Frontend checks ran with the environment's portable Node.js v24.11.1. The separate Node.js LTS installation was canceled at its administrator prompt and was not retried.

The backend tests used `--reuse-db`; the configured test DB name was checked to be distinct from the configured live DB name. A read-only live database health probe returned HTTP 200. No database reset or migration was performed.

The user selected **keep the ThreadPoolExecutor local executor**. No broker installation or configuration was authorized; live Celery worker validation remains blocked by design.

The full backend suite covers login/refresh/logout, cross-tenant incident and cross-user document isolation, synthetic upload/processing, owner-only and verification-gated downloads, restoration audit, hash-chain tamper detection, duplicate/cancellation/recovery behavior, broker-failure handling, and operational status. CSRF coverage now verifies missing-token rejection, successful refresh/logout with a valid token, refresh-cookie blacklisting, and deletion of both auth and CSRF cookies.

## Changes made after baseline

After baseline, Celery 5.7.0 and Redis Python client were installed with approval. The first extras install upgraded `packaging` incompatibly with LangChain; the manifest now lists Celery and Redis separately, and `packaging==24.2` was restored. Celery/Valkey code, tests, and Compose services are being validated. Compose could not be built or started because the Docker daemon is unavailable. No migrations were created.

## User-visible workflow validation

The following checks were run after the latest UI and authorization changes:

| Check | Result |
|---|---|
| Full backend suite | **66 passed, 52 warnings** in 132.38 seconds. Includes policy/incident role-denial regression coverage. |
| Full frontend suite | **12 passed across 5 files**. Includes local-only claims, verified-download gating and output filename, role-aware controls, and responsive navigation. |
| TypeScript and production frontend build | **PASS** — TypeScript build/check and Vite production build completed. Vite still reports the existing >500 kB chunk warning. |
| Django check / migrations / dependencies | **PASS** — no system-check issues, no model changes detected, and `pip check` reports no broken requirements. No migration was created. |
| Registration / login / logout | **PASS in browser** — registration returned 201, login 200, logout 200. A second synthetic account also registered, logged out, and logged in successfully. |
| Refresh-token JavaScript visibility | **PASS in browser** — `refresh_token` was absent from `document.cookie`; the HttpOnly cookie value was never read or printed. |
| Organization / policy / incident | **PASS in browser** — organization and local-only policy created; policy evaluation returned the expected high-risk violation; synthetic incident creation succeeded. |
| TXT / PDF / DOCX processing | **PARTIAL in browser** — all three synthetic uploads produced reports showing 3 detections and risk 48, with a verified-download control. The captured TXT and final DOCX snapshots explicitly showed `COMPLETED` / `PASSED`; status parsing for PDF and some DOCX snapshots was incomplete, so those statuses are not independently claimed here. The output is UTF-8 text, not a reconstruction of PDF/DOCX formatting. |
| Protected download | **PARTIAL in browser** — owner download endpoint returned HTTP 200 with `text/plain`; the native browser download event/filename was not captured. The frontend test verifies the UI filename `protected-document.txt`; backend tests cover verification gating. |
| Audit history | **PASS in browser** — chain reported Verified; event-type filtering displayed the incident event; CSV export returned HTTP 200 and `text/csv`. |
| Cross-user and organization-header denial | **PASS in browser** — a second user’s request to download the owner’s document returned 404; organization dashboard and audit requests using an unapproved organization header returned 400; the second user saw zero organizations and zero owned documents. |
| Unverified-download denial | **PASS in backend tests** — `test_unverified_download_is_blocked` and `test_failed_verification_blocks_download` passed. This denial was not separately exercised in the browser. |
| Browser invitation acceptance and assigned-role workflow | **PARTIAL** — an invitation was created in the browser, but its acceptance workflow was not completed. Role denial is covered by backend tests and the read-only UI is covered by frontend tests. |

Browser sessions used the existing pytest test database, selected by a process-local `DB_NAME` override. The live database, `.env`, migrations, and persistent infrastructure configuration were not modified. No service or dependency was installed. An unrelated process occupied port 5173, so browser validation used port 5174 and temporary process-only CORS/CSRF origin values.

The full backend run reports existing warnings for the absent `staticfiles` directory and spaCy's Click deprecation. Frontend tests report existing React Router future-flag warnings.

## Remaining validation

Live Celery/Redis execution remains blocked by the user's Docker-free, no-infrastructure-install constraint; ThreadPoolExecutor remains the selected local path. Invitation acceptance, browser denial of an intentionally unverified document, exhaustive endpoint-by-endpoint tenant testing, separated AI gateway, production storage integrity, backup restore, and signed audit-checkpoint testing remain outstanding. The application is not claimed to be production-ready.
