# Phase 6 — Windows Development and Deployment Notes

## Validated local topology

- React/Vite frontend on `http://127.0.0.1:5174/`.
- Django/Daphne API on `http://127.0.0.1:8000/`.
- Synthetic browser validation used the existing project code, `config.test_settings`, isolated SQLite, and temporary private media.
- Local document execution used the existing `ThreadPoolExecutor`.
- Docker, Docker Desktop, Redis/Valkey, Celery infrastructure, WSL, Memurai, and new packages were not installed or required.

The test settings use disposable SQLite and are not a persistent deployment database. Do not point a synthetic demo at Supabase or another live database. For a persistent local setup, first configure the existing Django settings to a dedicated non-production database and private media root. Never copy secrets into frontend configuration.

## Start the backend

In PowerShell:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

This uses the project's configured Django settings and database. Confirm that those settings point to a dedicated local/non-production database before registering demo users or uploading documents. Do not run migration commands against a live database as part of a demo.

## Start the frontend

In a second PowerShell window:

```powershell
$nodeDir = 'C:\Users\nchintalapudi\.copilot\node-portable\node-v24.11.1-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
npm.cmd run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

Use the already-present Node/npm installation and `node_modules`; no package installation is needed for the documented commands. The frontend is served at `http://127.0.0.1:5174/`.

## Worker and infrastructure

There is no broker/worker startup command for this validated laptop setup. Keep the existing local `ThreadPoolExecutor` path. Celery is opt-in in the repository configuration, but live broker execution was not validated and no broker was configured or installed. Do not set `CELERY_BROKER_URL` to a placeholder or unreachable service: explicit broker configuration must not be treated as local fallback.

The existing Docker deployment files remain optional for other environments; Phase 6 local validation does not require Docker.

## Checks

From `backend`:

```powershell
.\venv\Scripts\python.exe -m pytest --ds=config.test_settings
.\venv\Scripts\python.exe manage.py check --settings=config.test_settings
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.test_settings
.\venv\Scripts\python.exe -m pip check
```

From `frontend`, with the portable Node directory added to `PATH`:

```powershell
npm.cmd run test -- --run
npm.cmd run type-check
npm.cmd run build
```

For evidence and limits of these checks, see [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md).
