# PrivacyShield AI - Phase 1 Architecture

> Historical Phase 1 architecture snapshot. It does not describe the complete current Phase 1-6 system. See [FINAL_SYSTEM_ARCHITECTURE.md](./FINAL_SYSTEM_ARCHITECTURE.md) for the as-built architecture and current boundaries.

## Project Vision

PrivacyShield AI is an intelligent security and privacy platform designed to control how AI agents discover, access, process, and use enterprise data. This document describes the Phase 1 engineering foundation.

## System Architecture

### High-Level Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     React Frontend (Vite)                    │
│  - Security Dashboard                                       │
│  - System Status Monitoring                                 │
│  - User Authentication                                      │
└──────────────────────┬──────────────────────────────────────┘
                       │ HTTP/REST
                       │ Axios Client
                       ▼
┌─────────────────────────────────────────────────────────────┐
│              Django REST Framework Backend                   │
│  - Authentication & Token Management                        │
│  - Health Check Endpoints                                   │
│  - System Information API                                   │
│  - CORS Configuration                                       │
└──────────────────────┬──────────────────────────────────────┘
                       │ SQL
                       │ Django ORM
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   PostgreSQL Database                        │
│  - User Accounts                                            │
│  - Session Management                                       │
│  - Application State                                        │
└─────────────────────────────────────────────────────────────┘
```

## Frontend Architecture

### Technology Stack
- **React** 18.2 - UI framework
- **Vite** - Build tool and dev server
- **TypeScript** - Type safety
- **Tailwind CSS** - Styling
- **React Router** - Client-side routing
- **TanStack Query** - Server state management
- **Axios** - HTTP client
- **React Hook Form + Zod** - Form validation

### Directory Structure
```
frontend/
├── src/
│   ├── app/
│   │   ├── App.tsx          # Main layout component
│   │   ├── providers.tsx    # Context providers
│   │   └── router.tsx       # Route definitions
│   ├── components/
│   │   ├── ui/              # Reusable UI components
│   │   ├── layout/          # Layout components
│   │   └── shared/          # Shared components
│   ├── modules/
│   │   ├── authentication/  # Login module
│   │   ├── dashboard/       # Dashboard module
│   │   └── system-status/   # System status module
│   ├── services/
│   │   └── api/             # API client & endpoints
│   ├── hooks/               # Custom React hooks
│   ├── types/               # TypeScript types
│   ├── utils/               # Utility functions
│   ├── styles/              # Global styles
│   └── main.tsx             # Entry point
├── package.json
├── vite.config.ts
├── tsconfig.json
└── tailwind.config.js
```

### Key Components

#### ProtectedRoute
Wraps routes that require authentication. Redirects unauthenticated users to login.

#### AppHeader & AppSidebar
Main layout components providing navigation and user menu.

#### MetricCard, StatusBadge
Reusable dashboard components for displaying system metrics and status.

## Backend Architecture

### Technology Stack
- **Django** 4.2 - Web framework
- **Django REST Framework** - REST API
- **PostgreSQL** - Database
- **SimpleJWT** - Token-based authentication
- **django-cors-headers** - CORS handling
- **drf-spectacular** - API documentation

### Directory Structure
```
backend/
├── config/
│   ├── settings.py         # Django settings
│   ├── urls.py            # Main URL router
│   ├── api_urls.py        # API URLs
│   ├── wsgi.py            # WSGI entry
│   └── asgi.py            # ASGI entry
├── apps/
│   ├── accounts/          # User authentication
│   │   ├── models.py      # CustomUser model
│   │   ├── views.py       # Auth endpoints
│   │   └── serializers.py # DRF serializers
│   └── core/              # Health checks
│       ├── views.py       # Health endpoints
│       └── urls.py        # Health routes
├── common/
│   ├── permissions/       # Custom permissions
│   ├── exceptions/        # Custom exceptions
│   └── responses/         # Response formatters
├── manage.py
├── requirements.txt
└── pytest.ini
```

### API Endpoints (Phase 1)

#### Authentication
- **POST** `/api/v1/auth/login/` - User login
- **POST** `/api/v1/auth/logout/` - User logout
- **POST** `/api/v1/auth/refresh/` - Refresh JWT token
- **GET** `/api/v1/auth/me/` - Get current user

#### Health Checks
- **GET** `/api/v1/health/` - API health status
- **GET** `/api/v1/health/database/` - Database connectivity
- **GET** `/api/v1/system/info/` - System information

## Authentication Flow

### Login Process
```
1. User enters credentials (email, password)
2. Frontend validates form data with Zod
3. Frontend POST to /api/v1/auth/login/
4. Backend authenticates user against CustomUser model
5. Backend returns JWT tokens (access & refresh)
6. Frontend stores access token securely
7. Frontend redirects to dashboard
```

### Protected Routes
```
1. User accesses protected route
2. ProtectedRoute component checks localStorage for token
3. If no token, redirect to login
4. If token exists, verify with /api/v1/auth/me/
5. If valid, render protected component
6. If invalid (401), redirect to login
```

## Database Schema (Phase 1)

### CustomUser Model
```
- id: BigAutoField (Primary Key)
- email: EmailField (Unique)
- username: CharField
- first_name: CharField
- last_name: CharField
- password: CharField (hashed)
- is_active: BooleanField
- is_staff: BooleanField
- is_superuser: BooleanField
- created_at: DateTimeField (auto_now_add)
- updated_at: DateTimeField (auto_now)
```

## Docker Architecture

### Services

#### PostgreSQL
- Image: postgres:15-alpine
- Port: 5432
- Volume: postgres_data
- Health Check: pg_isready

#### Django Backend
- Dockerfile: Dockerfile.backend
- Port: 8000
- Runs migrations on startup
- Creates superuser if needed
- Gunicorn with 2 workers

#### React Frontend
- Dockerfile: Dockerfile.frontend
- Port: 5173
- Builds with Vite
- Production server via preview

### Volume Mounts
- PostgreSQL data persists to named volume
- Backend and frontend source code mounted for development

## Security Considerations

### CORS Configuration
- Restricted to development origins (configurable)
- Credentials included in requests
- No wildcard origins in production

### Authentication
- JWT tokens with 5-minute lifetime
- Refresh tokens with 24-hour lifetime
- HttpOnly cookies recommended for refresh tokens
- Never expose tokens in localStorage (Phase 2)

### Database
- Parameterized queries via Django ORM
- No hardcoded credentials
- Environment variable configuration

### Django Settings
- DEBUG disabled in production
- CSRF protection enabled
- Security middleware stack
- SSL redirect in production
- X-Frame-Options header
- CSP headers

## Future Architecture Compatibility

### Phase 2: Agent Governance
- New app: `apps.governance`
- New models for agent identity and policies
- Role-based access control

### Phase 3: Data Intelligence
- New app: `apps.data_intelligence`
- Data discovery and cataloging
- Privacy assessment

### Phase 4-9: Modular Expansion
Each phase adds new Django apps without restructuring the core:
- Modular app approach
- Shared utilities in `common/`
- API versioning via URL structure
- Microservices when needed

## Deployment Considerations

### Local Development
- `docker-compose up --build`
- Services accessible at standard ports
- Database data persists

### Production
- Separate secrets management
- SSL/TLS termination via Nginx
- PostgreSQL managed database
- Frontend static hosting (CDN)
- API behind load balancer
- Environment-specific settings

## Testing Strategy

### Backend Tests
- Pytest + pytest-django
- API endpoint coverage
- Authentication & authorization
- Database health checks
- Error handling

### Frontend Tests
- Vitest + React Testing Library
- Component testing
- Route protection
- API integration

### E2E Tests
- Playwright (future phase)
- Complete user workflows
- Cross-browser testing
