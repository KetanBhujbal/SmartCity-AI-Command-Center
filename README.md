# AI-Based Road Pothole Detection System

## Project Structure

```
/project
├── backend/    ← Phase 1 (FastAPI + PostgreSQL)
├── ai/         ← Phase 2 (YOLO training + inference pipeline)
├── android/    ← Phase 3 (Kotlin + Jetpack Compose)
└── admin/      ← Phase 4 (React + Leaflet dashboard)
```

## Quick Start — Phase 1 (Backend)

### Prerequisites
- Docker Desktop
- Docker Compose

### Run

```bash
cd backend

# Copy env file
cp .env.example .env

# Start backend + postgres
docker compose up --build

# API available at:
#   http://localhost:8000
#   http://localhost:8000/docs   ← Swagger UI
#   http://localhost:8000/health
```

### Default Admin Credentials
```
Email:    admin@pothole.local
Password: Admin@1234
```

### API Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | /health | None | Health check |
| POST | /api/v1/auth/register | None | Register user |
| POST | /api/v1/auth/login | None | Login → JWT |
| GET | /api/v1/auth/me | Bearer | Current user |
| POST | /api/v1/reports/ | Optional | Submit pothole report |
| GET | /api/v1/reports/ | Admin | List all reports |
| GET | /api/v1/reports/map | None | Map markers |
| GET | /api/v1/reports/{id} | Admin | Report details |
| PATCH | /api/v1/reports/{id}/status | Admin | Update status |
| DELETE | /api/v1/reports/{id} | Admin | Delete report |
| GET | /api/v1/analytics/summary | Admin | Dashboard counts |
| GET | /api/v1/analytics/recent | Admin | Recent reports |
| GET | /api/v1/analytics/by-month | Admin | Monthly trends |
| GET | /api/v1/users/ | Admin | List users |

## Severity Calculation

```
area_ratio = bbox_width_norm × bbox_height_norm

area_ratio < 0.05  → LOW
area_ratio < 0.15  → MEDIUM
area_ratio ≥ 0.15  → HIGH
```

> Note: AI confidence ≠ pothole severity. Confidence = how certain the model is it saw a pothole. Severity = how physically large/bad the pothole is.

## Priority Calculation

```
score = (severity_numeric × 0.5) + (confidence × 0.3) + (area_ratio×100 × 0.2)

score < 1.5  → Low
score < 2.5  → Medium
score ≥ 2.5  → High
```

## Report Status Workflow

```
pending → verified → assigned → in_progress → resolved
```

## Admin dashboard

The operations console is a Vite + React app in `admin/`.

```bash
cd admin
npm install
npm run dev
```

The dev server proxies `/api`, `/ws`, `/uploads`, `/docs`, and `/health` to `http://localhost:8000`. Leave `VITE_API_URL` unset so the browser uses that same origin. Set `VITE_API_URL` only when the API is hosted on a different origin, for example `https://api.example.gov`. Do not put secrets in `VITE_` variables; they are visible in the built JavaScript.

Production build:

```bash
npm run build
```

Serve `admin/dist` behind HTTPS and proxy `/api` and `/ws` to FastAPI, or set `VITE_API_URL` at build time and allow that admin origin in `CORS_ORIGINS`.

## Android apps

Citizen and worker flows are one Android project. The API host is stored on the device and can be changed in Settings. The default is a development address in `ApiConfig.java`; point it at the deployed HTTPS API before a release build. Release builds must not rely on cleartext HTTP. Notification delivery needs a Firebase project, `google-services.json` for that project, and the backend Firebase service-account path configured outside git.

```bash
cd android
./gradlew :app:assembleDebug
```

## Production configuration

- Set `SECRET_KEY`, database URL, and admin password outside the defaults in `backend/.env`.
- Set `CORS_ORIGINS` to the real admin origin. `*` is only for local development.
- Keep the Firebase service account off the Android client and out of git.
- FCM delivers push messages. Notification history stays in PostgreSQL and is read through `/api/v1/notifications/`.
