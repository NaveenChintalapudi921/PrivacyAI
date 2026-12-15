# Phase 5 Deployment Notes

Phase 5 requires no infrastructure additions or dependency installation. Continue using the existing Phase 4 Windows setup and environment configuration. Docker, Redis/Valkey, Celery, Gemini, and cloud storage are not required for these features.

## Local development

Backend, from the project root:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Frontend, in a second PowerShell window:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
npm run dev -- --host 127.0.0.1
```

The frontend command requires the already-declared Node.js/npm toolchain. It was not available in the validation environment, so current Phase 5 browser and production-build behavior remains unverified.

## Privacy and configuration

- Keep document processing in `LOCAL_ONLY` unless a separately reviewed, explicitly consented sanitized-processing path is used.
- Do not configure cloud fallback for local provider failures.
- Keep `AI_CUSTOM_RECOGNIZERS` server-side and administrator-controlled. Never accept arbitrary regex patterns from a frontend request.
- Keep existing database, encryption, cookie, CSRF, storage, and CORS settings intact; do not copy credentials into frontend environment files.
- The copilot endpoints are deterministic and do not require model-provider credentials.

## Release status

No schema migration is required by the Phase 5 changes. Before a release, complete the outstanding frontend tests/build, browser workflow, and isolated PostgreSQL validation listed in `PHASE_5_TEST_REPORT.md` and `PHASE_5_LIMITATIONS.md`. Do not describe the current state as production ready.
