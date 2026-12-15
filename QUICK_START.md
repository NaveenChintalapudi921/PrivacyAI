# PrivacyShield AI Quick Start

This project is developed directly on Windows; Docker is not required. Use only a dedicated non-production database for interactive demonstrations. The demo guide below starts Django with an isolated SQLite database and private media directory under `%TEMP%`.

## Start the isolated demo

Follow [docs/LOCAL_SETUP_GUIDE.md](./docs/LOCAL_SETUP_GUIDE.md) for the exact commands to:

1. Check ports 8000 and 5175 without stopping unrelated processes.
2. Start the Django API on `http://127.0.0.1:8000/` with temporary SQLite and local `ThreadPoolExecutor` processing.
3. Start the React frontend on `http://127.0.0.1:5175/` using the already-present portable Node runtime.
4. Verify the health endpoints and run the test suites.

No default admin account exists. Register a synthetic demo user through the application.

## Current evidence

See [docs/FINAL_HACKATHON_READINESS_REPORT.md](./docs/FINAL_HACKATHON_READINESS_REPORT.md) for current automated results and what has and has not been browser-verified. Docker, Redis/Valkey, Celery infrastructure, dependencies, and live database access are not required for this local demo.
