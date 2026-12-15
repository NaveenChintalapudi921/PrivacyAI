# PrivacyShield AI - API Specification

> Historical Phase 1 API draft. Examples below may not match the current cookie-based refresh and enterprise/AI APIs. Do not use any sample credentials; none are seeded. The running OpenAPI schema and [FINAL_SYSTEM_ARCHITECTURE.md](./FINAL_SYSTEM_ARCHITECTURE.md) are the current references.

## Base URL
```
http://localhost:8000/api/v1
```

## Authentication

All endpoints except `/auth/login/` and `/health/` require JWT authentication.

### Token Format
```
Authorization: Bearer <access_token>
```

### Token Lifecycle
- **Access Token**: 5 minutes lifetime
- **Refresh Token**: 24 hours lifetime
- Tokens are JWT format signed with HS256

## Endpoints

### Authentication Endpoints

#### Login
```http
POST /auth/login/
Content-Type: application/json

{
  "email": "demo.user@example.test",
  "password": "<your-password>"
}
```

**Success Response (200):**
```json
{
  "access": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "user": {
    "id": 1,
    "email": "demo.user@example.test",
    "username": "demo-user",
    "first_name": "",
    "last_name": "",
    "created_at": "2026-01-15T10:30:00Z",
    "updated_at": "2026-01-15T10:30:00Z"
  }
}
```

The current refresh token is returned in an HttpOnly cookie, not in this JSON response. This legacy example is not a complete current response schema.

**Error Response (401):**
```json
{
  "detail": "Invalid credentials"
}
```

#### Logout
```http
POST /auth/logout/
Authorization: Bearer <access_token>
```

**Success Response (200):**
```json
{
  "detail": "Successfully logged out"
}
```

#### Refresh Token
```http
POST /auth/token/refresh/
Content-Type: application/json

The current frontend sends the refresh cookie with credentials and includes the CSRF token. Refresh-token contents are not passed as a JSON field by the browser client.
```

**Success Response (200):**
```json
{
  "access": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."
}
```

#### Current User
```http
GET /auth/me/
Authorization: Bearer <access_token>
```

**Success Response (200):**
```json
{
  "id": 1,
  "email": "demo.user@example.test",
  "username": "demo-user",
  "first_name": "",
  "last_name": "",
  "created_at": "2026-01-15T10:30:00Z",
  "updated_at": "2026-01-15T10:30:00Z"
}
```

**Error Response (401):**
```json
{
  "detail": "Authentication credentials were not provided."
}
```

### Health Check Endpoints

#### API Health
```http
GET /health/
```

**Success Response (200):**
```json
{
  "status": "healthy",
  "service": "PrivacyShield AI API",
  "version": "1.0.0"
}
```

#### Database Health
```http
GET /health/database/
```

**Success Response (200):**
```json
{
  "status": "connected",
  "message": "Database connection successful"
}
```

**Error Response (503):**
```json
{
  "status": "disconnected",
  "message": "Database connection failed"
}
```

### System Endpoints

#### System Information
```http
GET /system/info/
```

**Success Response (200):**
```json
{
  "registered_agents": 0,
  "protected_datasets": 0,
  "blocked_requests": 0,
  "security_events": 0,
  "backend_status": "healthy",
  "database_status": "connected"
}
```

## Status Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 201 | Created |
| 400 | Bad Request (validation error) |
| 401 | Unauthorized (authentication required) |
| 403 | Forbidden (insufficient permissions) |
| 404 | Not Found |
| 500 | Internal Server Error |
| 503 | Service Unavailable |

## Error Response Format

All error responses follow this format:

```json
{
  "detail": "Error message"
}
```

or for validation errors:

```json
{
  "field_name": ["Error message for field"]
}
```

## Rate Limiting

Currently not implemented. Will be added in Phase 2.

## API Versioning

Current API version: **v1**

API endpoints are versioned via URL path: `/api/v1/`

Future versions will be accessible at: `/api/v2/`, `/api/v3/`, etc.

## CORS Policy

Allowed origins (configurable):
- http://127.0.0.1:5174
- http://localhost:3000
- http://127.0.0.1:5173

Allowed methods: GET, POST, PUT, DELETE, OPTIONS, PATCH

Allowed headers: Content-Type, Authorization

Credentials: Allowed

## Example Usage

### Complete Login Flow

```bash
# 1. Login and get tokens
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{
    "email": "demo.user@example.test",
    "password": "<your-password>"
  }'

# Response:
{
  "access": "<access-token>",
  "user": {...}
}

# 2. Use access token to get current user
curl http://localhost:8000/api/v1/auth/me/ \
  -H "Authorization: Bearer <access-token>"

# Response:
{
  "id": 1,
  "email": "demo.user@example.test",
  ...
}

# 3. When access token expires, use refresh token
curl -X POST http://localhost:8000/api/v1/auth/token/refresh/ \
  -H "Content-Type: application/json" \
  -d '{}' \
  -b <cookie-jar> \
  -H "X-CSRFToken: <csrf-token>"

# Response:
{
  "access": "new_access_token_here"
}

# 4. Logout
curl -X POST http://localhost:8000/api/v1/auth/logout/ \
  -H "Authorization: Bearer <access-token>"

# Response:
{
  "detail": "Successfully logged out"
}
```

## OpenAPI/Swagger Documentation

When running the development server, access the interactive API documentation:

- **Swagger UI**: http://localhost:8000/api/docs/
- **ReDoc**: http://localhost:8000/api/redoc/
- **OpenAPI JSON**: http://localhost:8000/api/schema/

## Future Endpoints (Phase 2+)

The following endpoints will be added in future phases:

### Agent Management
```
GET    /agents/
POST   /agents/
GET    /agents/{id}/
PUT    /agents/{id}/
DELETE /agents/{id}/
```

### Data Governance
```
GET    /data-sources/
POST   /data-sources/
GET    /data-sources/{id}/datasets/
```

### Privacy Engine
```
POST   /privacy/scan/
GET    /privacy/scan-results/
```

### Threat Detection
```
GET    /threats/
POST   /threats/report/
```
