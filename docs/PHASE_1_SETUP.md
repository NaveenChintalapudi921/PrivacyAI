# PrivacyShield AI - Phase 1 Setup Instructions

> Historical Phase 1 setup snapshot. Do not follow its package-install, database, Docker, port, or rollback commands for the current Windows demo. Use [FINAL_SETUP_GUIDE.md](./FINAL_SETUP_GUIDE.md), which runs against temporary SQLite/private media. No seeded administrator credentials exist.

## Prerequisites

- Node.js 18+ and npm
- Python 3.11+
- PostgreSQL 13+
- Docker & Docker Compose (optional)
- Git

## Installation & Setup

### 1. Clone & Initialize Repository

```bash
cd "C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI"
```

### 2. Backend Setup

#### Create Python Virtual Environment
```bash
cd backend
python -m venv venv
venv\Scripts\activate  # On Windows
# or
source venv/bin/activate  # On macOS/Linux
```

#### Install Dependencies
```bash
pip install -r requirements.txt
```

#### Create Environment File
```bash
copy .env.example .env
# Edit .env with your configuration:
# - SECRET_KEY (use a private local development value; never commit it)
# - DB_NAME, DB_USER, DB_PASSWORD (must match postgres setup)
# - DEBUG=True (for development)
```

#### Database Setup

**Prerequisites:**
- PostgreSQL must be running
- Create database: `privacyshield_ai`
- Create user: `postgres`
- Password: set a private value for a dedicated non-production local database

**Create Database:**
```bash
# Using psql (PostgreSQL CLI)
psql -U postgres
postgres=# CREATE DATABASE privacyshield_ai;
postgres=# \q
```

#### Run Migrations
```bash
python manage.py migrate
```

#### Create Superuser (Administrator)
```bash
python manage.py createsuperuser
# Enter unique synthetic credentials interactively; there is no default admin account.
```

#### Verify Backend
```bash
python manage.py runserver
# Access: http://localhost:8000/api/v1/health/
# Should return: {"status": "healthy", "service": "PrivacyShield AI API", "version": "1.0.0"}
```

### 3. Frontend Setup

#### Install Dependencies
```bash
cd frontend
npm install
```

#### Create Environment File
```bash
copy .env.example .env
# Edit .env:
# VITE_API_BASE_URL=http://localhost:8000/api/v1
```

#### Verify Frontend
```bash
npm run dev
# Access: http://localhost:5173
# You should see the login page
```

### 4. Test Login

The Phase 1 default-account example has been removed. For current local testing, use the isolated setup guide and register a synthetic user through the application.

## Running Tests

### Backend Tests
```bash
cd backend
pytest tests/test_api.py -v
```

### Frontend Tests
```bash
cd frontend
npm run test
```

## Docker Development

### Prerequisites
- Docker Desktop installed
- .env file created in project root with:
  ```
  DEBUG=False
  SECRET_KEY=your-secret-key-here
  DB_NAME=privacyshield_ai
  DB_USER=postgres
  DB_PASSWORD=<private non-production value>
  CORS_ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000
  ```

### Start Services
```bash
docker-compose up --build
```

Services will be available at:
- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- API Docs: http://localhost:8000/api/docs/
- PostgreSQL: localhost:5432

### Create Admin User in Docker
```bash
docker-compose exec backend python manage.py createsuperuser
```

### View Logs
```bash
docker-compose logs -f backend
docker-compose logs -f frontend
docker-compose logs -f postgres
```

### Stop Services
```bash
docker-compose down
# Keep data:
docker-compose down  # postgres_data volume persists

# Do not remove database volumes or run destructive cleanup commands.
```

## Development Workflow

### Backend Development
```bash
cd backend
source venv/bin/activate
python manage.py runserver
```

Changes to Python files auto-reload.

### Frontend Development
```bash
cd frontend
npm run dev
```

Changes to React files trigger hot module replacement.

### Database Migrations
```bash
# After modifying models:
cd backend
python manage.py makemigrations
python manage.py migrate

# Do not roll back migrations on an existing or live database.
```

### TypeScript Type Checking
```bash
cd frontend
npm run type-check
```

### Linting
```bash
# Backend
cd backend
pip install flake8
flake8 .

# Frontend
cd frontend
npm run lint
```

## Common Issues

### Database Connection Error
```
Error: could not connect to server
```
**Solution:**
1. Verify PostgreSQL is running: `pg_isready -h localhost`
2. Check DB credentials in .env
3. Restart PostgreSQL service

### Port Already in Use
```
Error: Address already in use
```
**Solution:**
```bash
# Find process using port
netstat -tulpn | grep :8000  # Linux/Mac
netstat -ano | findstr :8000  # Windows

# Kill process
kill -9 <PID>  # Linux/Mac
taskkill /PID <PID> /F  # Windows
```

### Module Not Found
```
ModuleNotFoundError: No module named 'django'
```
**Solution:**
```bash
cd backend
source venv/bin/activate
pip install -r requirements.txt
```

### CORS Errors
```
Access to XMLHttpRequest has been blocked by CORS policy
```
**Solution:**
1. Verify CORS_ALLOWED_ORIGINS in settings.py
2. Ensure frontend URL matches CORS config
3. Check backend is running

## Project Commands Reference

### Backend
```bash
# Run development server
python manage.py runserver

# Create migrations
python manage.py makemigrations

# Apply migrations
python manage.py migrate

# Create admin user
python manage.py createsuperuser

# Access Django shell
python manage.py shell

# Run tests
pytest tests/ -v
```

### Frontend
```bash
# Development server
npm run dev

# Production build
npm run build

# Preview production build
npm run preview

# Run tests
npm run test

# Run tests with coverage
npm run test:coverage

# Type checking
npm run type-check

# Linting
npm run lint
```

### Docker
```bash
# Build and start services
docker-compose up --build

# Start services (without rebuild)
docker-compose up

# Stop services
docker-compose down

# Do not remove database volumes or run destructive cleanup commands.

# View logs
docker-compose logs -f

# Run command in container
docker-compose exec backend python manage.py migrate

# Access database
docker-compose exec postgres psql -U postgres -d privacyshield_ai
```

## API Documentation

### Swagger/OpenAPI
When backend is running:
- http://localhost:8000/api/docs/
- http://localhost:8000/api/schema/

### Manual API Testing with curl
```bash
# Health check
curl http://localhost:8000/api/v1/health/

# Login
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email": "demo.user@example.test", "password": "<your-password>"}'

# Get current user (replace TOKEN)
curl http://localhost:8000/api/v1/auth/me/ \
  -H "Authorization: Bearer TOKEN"

# System info
curl http://localhost:8000/api/v1/system/info/

# Database health
curl http://localhost:8000/api/v1/health/database/
```

## Next Steps

1. Explore the dashboard at http://localhost:5173
2. Review API documentation at http://localhost:8000/api/docs/
3. Check system status page for health monitoring
4. Read ARCHITECTURE.md for design decisions
5. Review code structure for Phase 2 integration points
