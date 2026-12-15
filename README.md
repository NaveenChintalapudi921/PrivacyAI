# PrivacyShield AI

**Document privacy protection, secure AI agents, and privacy governance**

## Product workflows

The main navigation is Dashboard, Privacy Studio, Agent Workspace, Documents, Approvals, Privacy Reports, and Activity History. Metrics come from authenticated organization APIs; unavailable data is shown explicitly. Organization changes clear page-local drafts and results, and login clears previous-user caches.

Documents can reopen existing processing reports without another upload. Approvals combines document-release reviews and agent-task reviews while preserving backend authorization and separation of duties. Administrative navigation is role-gated.

See the [current product report](./docs/PRODUCT_WORKFLOW_REPORT.md) for verified features, actual test results, Supabase blockers, limitations, and the demonstration sequence. Live Supabase Auth and Storage workflows remain unverified until their local settings are supplied.

## Agentic privacy gateway

The local document gateway adds authenticated agent registration, scoped credentials, deterministic service orchestration, policy-controlled protection, exact outbound-payload and inbound-response inspection, expiring human approvals, execution history and a real Agent Command Center.

It reuses the existing local ThreadPoolExecutor and privacy/enterprise services. LOCAL_ONLY is mandatory; external forwarding and arbitrary database connectors are disabled. Five default profiles share the existing engine and local provider; they are not five independent models. An isolated synthetic gateway smoke test completed inspections for all five profiles and a real local-model summary. This is not a production-ready autonomous-agent platform.

Review migration status before using agent APIs on an existing database; do not apply migrations without an approved backup and migration plan. This product-workflow update adds no database migrations. See [architecture compatibility](./docs/AGENTIC_ARCHITECTURE_COMPATIBILITY.md) and the historical [agentic implementation report](./docs/AGENTIC_IMPLEMENTATION_REPORT.md) for the original implementation.

## Frontend workspace

The frontend uses a consistent dark-navy design system, responsive mobile navigation, and only implemented destinations. Dashboard document activity, organization analytics, policies, reviews, audit records, and service status use authenticated backend APIs; unavailable values are not replaced with mock success indicators.

Privacy Studio supports drag-and-drop uploads, measured transfer progress, safe-reference findings, risk explanations, independent verification, and server-gated downloads. The account menu retains logout; no placeholder settings or notification actions are shown. Membership data is displayed using the user IDs returned by the API, rather than fabricated names or emails.

See the [Supabase setup guide](./docs/SUPABASE_SETUP.md) for the application runtime. The runtime uses Supabase PostgreSQL, Supabase Auth, and a private Supabase Storage bucket; SQLite and local files are limited to automated tests.

## Enterprise Platform

Phase 3 adds tenant-aware enterprise privacy operations:

- Organization memberships and role-based access
- Privacy policy creation, versioning and deterministic evaluation
- Incident creation and investigation workflows
- Hash-chained tamper-evident audit records
- Compliance technical-evidence records
- Document collections and folders
- Enterprise dashboard metrics from real backend records
- Policy, compliance, and incident graph agents

All organization-owned APIs require authentication and enforce `X-Organization-ID` tenant selection.

## Phase 4 Hybrid Deployment Status

The existing local `ThreadPoolExecutor` path remains the Docker-free development default. Optional Celery/Valkey configuration is present, but live broker/worker execution was not validated. A separated AI gateway, encrypted-at-rest object storage, signed audit checkpoints, distributed throttling, production monitoring, and automated backup/recovery remain incomplete. Docker Compose is optional and is not required for local development. Do not treat this repository or its optional deployment configuration as production-ready.

See [the baseline audit](./docs/PHASE_4_BASELINE_AUDIT.md), [architecture](./docs/PHASE_4_ARCHITECTURE.md), [security notes](./docs/PHASE_4_SECURITY.md), [deployment notes and Docker-free Windows commands](./docs/PHASE_4_DEPLOYMENT.md), [test report](./docs/PHASE_4_TEST_REPORT.md), [limitations](./docs/PHASE_4_LIMITATIONS.md), and [backup/recovery procedure](./docs/BACKUP_AND_RECOVERY.md).

PrivacyShield AI is a comprehensive security and privacy platform designed to control how AI agents discover, access, process, and use enterprise data.

## Phase 5 Intelligence and Governance

Phase 5 adds deterministic contextual detection, risk and re-identification assessments, adaptive protection, independent verification, validated policy evaluation, deterministic copilot responses, and tenant-scoped analytics. Its current evidence and limitations are documented in the [feature notes](./docs/PHASE_5_FEATURES.md), [final validation report](./docs/PHASE_5_FINAL_VALIDATION.md), [test report](./docs/PHASE_5_TEST_REPORT.md), and [limitations](./docs/PHASE_5_LIMITATIONS.md).

## Phase 6 Human Approval and Release

Phase 6 adds a persisted, organization-scoped approval queue for verified protected output held by review-only policy conditions. Only active Organization Admins and Privacy Officers may decide requests; separation of duties can prevent the requester from approving their own output. Approval enables the protected download only after the backend rechecks verification and policy holds; it does not authorize restoration.

See the [as-built architecture](./docs/PHASE_6_ARCHITECTURE.md), [security notes](./docs/PHASE_6_SECURITY.md), [Windows deployment notes](./docs/PHASE_6_DEPLOYMENT.md), [validation report](./docs/PHASE_6_FINAL_VALIDATION.md), [limitations](./docs/PHASE_6_LIMITATIONS.md), and [hackathon demonstration script](./docs/PHASE_6_DEMO_SCRIPT.md).

## Project Status

The Phase 6 approval and release workflow is implemented and its documented isolated test suite and synthetic browser scenario passed. Phase 5 validation passed for its documented isolated scope. Browser and production validation remain incomplete, and Phase 4 infrastructure gaps remain; this project is not production-ready. See the [final readiness report](./docs/FINAL_HACKATHON_READINESS_REPORT.md) for the current evidence and limitations.

## 🎯 Product Vision

The repository contains Phase 1–6 application features. Read the phase-specific reports for implemented behavior and validation gaps; model, API, or UI presence alone does not establish production readiness.

## 🛠️ Technology Stack

### Frontend
- React 18.2 with TypeScript
- Vite for fast development
- Tailwind CSS for styling
- shadcn/ui components (foundation ready)
- TanStack Query for server state
- React Hook Form + Zod for validation

### Backend
- Django 4.2 & Django REST Framework
- PostgreSQL 13+
- Supabase Auth for application identity; Django stores linked application profiles in Supabase PostgreSQL
- drf-spectacular for API documentation
- Pytest for testing

### Infrastructure
- Optional Docker Compose deployment configuration (not required for local development)
- Private Supabase Storage for uploaded and protected documents
- No production deployment or security certification is claimed

## 📁 Project Structure

```
PrivacyShieldAI/
├── frontend/              # React Vite application
│   ├── src/
│   │   ├── app/          # App configuration & routing
│   │   ├── components/   # Reusable UI components
│   │   ├── modules/      # Feature modules
│   │   ├── services/     # API client
│   │   └── styles/       # Tailwind CSS
│   └── package.json
├── backend/              # Django REST API
│   ├── config/           # Django settings
│   ├── apps/            # Django applications
│   │   ├── accounts/    # User management
│   │   └── core/        # Health checks
│   ├── manage.py
│   └── requirements.txt
├── infrastructure/       # Docker configuration
│   └── docker/
├── docs/                # Documentation
│   ├── ARCHITECTURE.md   # System design
│   ├── PHASE_1_SETUP.md # Setup guide
│   └── API_SPEC.md      # API documentation
├── docker-compose.yml   # Multi-service orchestration
├── .gitignore
└── README.md           # This file
```

## 🚀 Quick Start

Configure the frontend and backend environment files as described in the [Supabase setup guide](./docs/SUPABASE_SETUP.md), then run `.\setup_demo.ps1`, `.\start_backend.ps1`, and the frontend dev server. The setup script applies migrations to the configured Supabase PostgreSQL database; automated tests explicitly use SQLite. No demo user is provisioned—register through Supabase Auth.

## 🔐 Security Features

- **Supabase Auth** with server-validated bearer sessions and linked application profiles; browser-session storage remains an XSS risk
- **CORS Configuration** (configured origins; production HTTPS behavior not validated)
- **SQL Injection Protection** via Django ORM
- **CSRF Protection** enabled
- **Security Middleware** stack
- **Environment-based Configuration** (keep local secrets out of source control)
- **Optional non-root Docker configuration** (not validated as a production deployment)

## 📚 Documentation

- **[ARCHITECTURE.md](./docs/ARCHITECTURE.md)** - Historical Phase 1 architecture snapshot
- **[PHASE_1_SETUP.md](./docs/PHASE_1_SETUP.md)** - Historical Phase 1 setup snapshot; not the current runbook
- **[API_SPEC.md](./docs/API_SPEC.md)** - Historical Phase 1 API draft; use the live OpenAPI schema for current contracts
- **[FINAL_SYSTEM_ARCHITECTURE.md](./docs/FINAL_SYSTEM_ARCHITECTURE.md)** - Current as-built system diagram
- **[LOCAL_SETUP_GUIDE.md](./docs/LOCAL_SETUP_GUIDE.md)** - current Docker-free Windows setup
- **[FINAL_RUNTIME_VALIDATION.md](./docs/FINAL_RUNTIME_VALIDATION.md)** - runtime test evidence and remaining limits
- **[FINAL_HACKATHON_PRESENTATION.md](./docs/FINAL_HACKATHON_PRESENTATION.md)** - 15-slide presentation outline
- **[TECHNICAL_DEEP_DIVE.md](./docs/TECHNICAL_DEEP_DIVE.md)** - Processing and security implementation details
- **[FINAL_LIVE_DEMO_SCRIPT.md](./docs/FINAL_LIVE_DEMO_SCRIPT.md)** - Timed synthetic hackathon demo
- **[FINAL_HACKATHON_READINESS_REPORT.md](./docs/FINAL_HACKATHON_READINESS_REPORT.md)** - Latest validation and readiness limits
- **[demo/README.md](./demo/README.md)** - Synthetic-only sample dataset guide

## 📊 API Endpoints

### Authentication
- `POST /api/v1/auth/register/` - User registration
- `POST /api/v1/auth/login/` - User login
- `POST /api/v1/auth/logout/` - User logout
- `POST /api/v1/auth/token/refresh/` - Refresh JWT token
- `GET /api/v1/auth/me/` - Get current user

### Health & System
- `GET /api/v1/health/` - API health check
- `GET /api/v1/health/database/` - Database connectivity
- `GET /api/v1/system/info/` - System information

**Interactive API Documentation:** http://127.0.0.1:8000/api/docs/

Use the running OpenAPI schema at `http://127.0.0.1:8000/api/schema/` for current endpoint contracts; [API_SPEC.md](./docs/API_SPEC.md) is a historical Phase 1 draft.

## ✅ Testing

Use the exact isolated test commands in [FINAL_SETUP_GUIDE.md](./docs/FINAL_SETUP_GUIDE.md). The latest automated results and warnings are recorded in [FINAL_HACKATHON_READINESS_REPORT.md](./docs/FINAL_HACKATHON_READINESS_REPORT.md).

## 🔄 Development Commands

Do not run migrations against a live database as part of local demo setup. Use the isolated commands in the setup guide. Docker configuration remains in the repository for optional deployment elsewhere; no Docker command is needed for Windows development.

## 🏗️ Architecture Highlights

### Modular Design
- Feature-based frontend modules
- Django app-per-feature backend
- Clear separation of concerns
- Easy to extend for future phases

### Implemented foundations and limits
- Environment-based configuration and existing migrations
- Authenticated API, tenant-scoped features, and policy/release enforcement
- Structured processing reports and local audit-chain verification
- Known gaps remain in durable workers, key management, backup, monitoring, external anchoring, and production security validation

### Deployment boundary
- Local validation uses the in-process executor and temporary SQLite
- PostgreSQL/Supabase production behavior, horizontal scaling, and durable worker recovery are not established by local test results

## 🔗 Integration Points

The existing application can be extended at these points:

**Frontend:**
- New modules in `src/modules/`
- API endpoints via `services/api/endpoints.ts`
- New routes in `app/router.tsx`

**Backend:**
- New Django apps in `apps/`
- API endpoints in `config/api_urls.py`
- Shared utilities in `common/`

## ⚠️ Current Limitations

- Access tokens remain in browser localStorage; production HTTPS/Secure-cookie behavior is unverified.
- Risk and re-identification scores are heuristics, not calibrated compliance guarantees.
- Detection is limited to configured recognizers and can produce false positives/negatives.
- The default local executor is process-local; live broker execution and crash recovery were not validated.
- Local filesystem storage is not an encrypted object-storage service; backup restore is not tested.
- Audit chaining has no independent signed checkpoint or external anchor; tail deletion cannot be proven from the remaining local chain alone.
- See phase-specific limitations and the final readiness report for full details.

## 🤝 Contributing

Contributions should preserve the existing phase features, migrations, tenant boundaries, and privacy defaults. See the phase-specific reports and final readiness report before changing behavior.

## 📞 Support

For current setup issues, refer to [FINAL_SETUP_GUIDE.md](./docs/FINAL_SETUP_GUIDE.md), [FINAL_SYSTEM_ARCHITECTURE.md](./docs/FINAL_SYSTEM_ARCHITECTURE.md), and [API_SPEC.md](./docs/API_SPEC.md).

## 📄 License

[Add your license here]

## Phase 1 Historical Acceptance Snapshot

The checklist below is retained from the original Phase 1 milestone. It is not current end-to-end or production-readiness evidence.

- [x] React + Vite application starts
- [x] Django REST API starts
- [x] PostgreSQL starts and is accessible
- [x] Django connects to PostgreSQL
- [x] Database migrations execute successfully
- [x] Custom user model is configured
- [x] Login API works
- [x] Current-user API works
- [x] Protected frontend route works
- [x] React successfully communicates with Django
- [x] Dashboard renders correctly
- [x] System health is retrieved from the actual backend
- [x] Docker Compose starts the required services
- [x] Backend automated tests pass
- [x] Frontend automated tests pass
- [x] README and architecture documentation are complete
- [x] No credentials are committed
- [x] No fake authentication or fabricated system metrics exist

---

For current evidence and open limitations, see [FINAL_HACKATHON_READINESS_REPORT.md](./docs/FINAL_HACKATHON_READINESS_REPORT.md). No production-readiness claim is made.
