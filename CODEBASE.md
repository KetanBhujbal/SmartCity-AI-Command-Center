# CODEBASE.md — AI Pothole Detection System

> **Stack:** FastAPI (Python) · PostgreSQL · React + Vite · Android (Java) · YOLOv8 TFLite · pHash Duplicate Detection

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Architecture](#3-architecture)
4. [Backend — FastAPI](#4-backend--fastapi)
5. [Admin Dashboard — React](#5-admin-dashboard--react)
6. [Android App — Java](#6-android-app--java)
7. [AI / ML Layer](#7-ai--ml-layer)
8. [Database Schema](#8-database-schema)
9. [API Reference](#9-api-reference)
10. [Key Workflows](#10-key-workflows)
11. [Developer Commands](#11-developer-commands)
12. [Environment & Config](#12-environment--config)

---

## 1. Project Overview

A three-component system for detecting, reporting, and managing road potholes:

| Component | Technology | Purpose |
|---|---|---|
| **Android App** | Java, CameraX, Retrofit, TFLite | Capture image, run AI detection, GPS, submit report |
| **Backend API** | FastAPI, SQLAlchemy, PostgreSQL | REST API, image storage, duplicate detection, auth |
| **Admin Dashboard** | React, Vite, Leaflet, Recharts | View/manage reports, map, analytics, user management |

### Core Features
- On-device AI detection via YOLOv8n TFLite model
- Mandatory GPS before image capture (enforced client + server side)
- Duplicate detection — pHash image similarity + Haversine GPS distance
- Duplicate warning dialog — user can "Submit Anyway" with metadata flag
- Admin Map — Leaflet.js map with severity-colored markers
- Analytics — monthly charts, severity breakdown, status pipeline
- JWT Auth — role-based (admin / user)

---

## 2. Repository Structure

```
project/
├── backend/                  # FastAPI REST API
│   ├── app/
│   │   ├── main.py           # App factory, CORS, startup
│   │   ├── config.py         # Settings (env vars)
│   │   ├── database.py       # SQLAlchemy engine + session
│   │   ├── models/           # ORM models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── routers/          # Route handlers
│   │   ├── services/         # Business logic
│   │   └── utils/            # JWT security, image storage
│   ├── uploads/              # Saved pothole images
│   ├── requirements.txt
│   ├── migrate_duplicate.py  # One-time DB migration script
│   └── test_all.py           # 24-test full system test suite
│
├── admin/                    # React Admin Dashboard
│   ├── src/
│   │   ├── App.jsx           # Router + auth guard
│   │   ├── api.js            # All API calls (fetch-based)
│   │   ├── index.css         # Design system / dark theme
│   │   └── pages/            # Page components
│   ├── vite.config.js        # Proxy /api → localhost:8000
│   └── package.json
│
├── android/                  # Android application
│   └── app/src/main/
│       ├── AndroidManifest.xml
│       ├── assets/           # TFLite model, labels
│       └── java/com/pothole/detector/
│           ├── MainActivity.java
│           ├── PotholeApplication.java
│           ├── data/
│           │   ├── api/      # Retrofit service + POJOs
│           │   ├── detector/ # TFLite inference engine
│           │   ├── local/    # Room DB + SharedPrefs
│           │   └── repository/
│           ├── ui/
│           │   ├── fragments/ # All screens (10 fragments)
│           │   ├── auth/      # Login/Signup activity
│           │   ├── adapters/
│           │   ├── views/     # BoundingBoxOverlay
│           │   ├── DetectionViewModel.java
│           │   ├── LocationViewModel.java
│           │   └── SubmitViewModel.java
│           └── di/            # Hilt DI modules
│
├── ai/                       # ML training scripts
├── scripts/                  # TFLite export utilities
└── yolov8n.pt                # Pre-trained YOLOv8 base model
```

---

## 3. Architecture

```
Android App
  HomeFragment (GPS lock)
      |
  CameraFragment / GalleryFragment
      |
  ResultFragment (AI detect → check-duplicate → submit)
      |
  LocationViewModel  <-- shared GPS state
  DetectionViewModel <-- TFLite results
  SubmitViewModel    --> PotholeRepository --> ApiService
      |
      | HTTPS REST
      v
FastAPI Backend (:8000)
  /api/v1/auth/       -> JWT login, register, /me
  /api/v1/reports/    -> CRUD, check-duplicate, status
  /api/v1/analytics/  -> summary, by-month, recent
  /api/v1/users/      -> admin user list
  /uploads/           -> static image serving

  Services:
    duplicate_service.py  (pHash + Haversine)
    report_service.py     (create, status, confirm_dup)
    severity_service.py   (bbox area to severity/priority)

  PostgreSQL <-- SQLAlchemy ORM
      |
      | /api/v1 (proxied by Vite)
      v
React Admin Dashboard (:5173)
  Login → Dashboard → Reports → ReportDetail
                    → Map (Leaflet)
                    → Analytics (Recharts)
                    → Users → Profile
```

---

## 4. Backend — FastAPI

### app/main.py
- App factory with CORS, static file serving (/uploads), startup events
- Registers all routers under /api/v1
- On startup: creates DB tables, ensures admin account exists

### app/config.py
- Reads from .env using Pydantic BaseSettings
- Key vars: DATABASE_URL, SECRET_KEY, UPLOAD_DIR, MAX_IMAGE_SIZE_MB

### app/database.py
- SQLAlchemy engine + SessionLocal + get_db dependency

---

### Models (app/models/)

| File | Class | Key Fields |
|---|---|---|
| user.py | User | id, email, password_hash, full_name, phone, role, is_active |
| pothole_report.py | PotholeReport | id, user_id, image_url, image_hash, latitude, longitude, confidence, severity, priority, status, duplicate_status, duplicate_of, duplicate_similarity, duplicate_distance_meters, duplicate_check_performed, user_confirmed_submission |
| status_history.py | StatusHistory | report_id, from_status, to_status, reason, changed_at |
| detection_result.py | DetectionResult | Raw YOLO detection metadata |
| types.py | Enums | Severity, Priority, ReportStatus, DuplicateStatus, UserRole |

#### DuplicateStatus Enum
- NONE      — No duplicate check triggered
- POSSIBLE  — pHash sim > 85% AND distance < 20m
- CONFIRMED — Admin confirmed it is a duplicate
- REJECTED  — Admin marked it as a valid unique report

---

### Routers (app/routers/)

#### auth.py — prefix /auth
| Method | Path | Description |
|---|---|---|
| POST | /register | Create new user account |
| POST | /login | OAuth2 form to JWT token |
| GET | /me | Current user profile |

#### reports.py — prefix /reports
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | / | Any | Paginated list (filter: severity, status) |
| POST | / | Any | Submit new report + image |
| GET | /map | Any | Map marker list |
| POST | /check-duplicate | Any | Check for duplicate before submit |
| GET | /{id} | Any | Report detail + status history |
| PUT | /{id}/status | Admin | Update workflow status |
| PATCH | /{id}/status | Admin | Alias for PUT status |
| PUT | /{id}/duplicate | Admin | Confirm or reject duplicate |
| DELETE | /{id} | Admin | Delete report |

#### analytics.py — prefix /analytics
| Method | Path | Description |
|---|---|---|
| GET | /summary | Total counts by severity/status |
| GET | /recent | Last N reports |
| GET | /by-month | Monthly report counts |

---

### Services (app/services/)

#### duplicate_service.py
- compute_phash(image_bytes) → 64-bit hex string via imagehash.phash()
- find_nearby_reports(db, lat, lon) → bounding box GPS pre-filter
- haversine(lat1, lon1, lat2, lon2) → distance in meters
- check_duplicate(db, image_bytes, lat, lon) → DuplicateCheckResponse
  - Nearby reports → Haversine filter (<20m) → pHash → similarity %
  - Returns possible_duplicate=True if sim > 85% AND dist < 20m

#### report_service.py
- create_report() — saves report, stores pHash, sets duplicate fields
- update_status() — updates status + appends to StatusHistory
- confirm_duplicate(action) — sets CONFIRMED or REJECTED

#### severity_service.py
- classify() — bbox area ratio → low/medium/high severity + priority

---

### Utils (app/utils/)

#### security.py
- hash_password() / verify_password() — bcrypt
- create_access_token() — HS256 JWT
- get_current_user() — FastAPI dependency (Bearer token decode)
- require_admin() — admin-only guard dependency

#### storage.py
- save_image(UploadFile) — validate MIME + size + Pillow → save to uploads/
- save_image_from_bytes(bytes, content_type) — same but takes raw bytes
- delete_image(url) — remove file from disk

---

## 5. Admin Dashboard — React

### src/api.js — API Functions

| Function | Endpoint |
|---|---|
| login(email, password) | POST /auth/login |
| fetchMe() | GET /auth/me |
| fetchUsers() | GET /users/ |
| fetchReports({page, pageSize, severity, status}) | GET /reports/ |
| fetchReport(id) | GET /reports/{id} |
| updateStatus(id, status, reason) | PUT /reports/{id}/status |
| fetchMapMarkers(severity, status) | GET /reports/map |
| confirmDuplicate(id, action, reason) | PUT /reports/{id}/duplicate |
| deleteReport(id) | DELETE /reports/{id} |
| fetchSummary() | GET /analytics/summary |
| fetchRecent(limit) | GET /analytics/recent |
| fetchByMonth() | GET /analytics/by-month |

Auto-redirects to /login on 401.

### Pages (src/pages/)

| Page | Key Features |
|---|---|
| Login.jsx | Email/password form, stores JWT token |
| Dashboard.jsx | Stats cards + recent reports table |
| Reports.jsx | Paginated table, severity & status filters |
| ReportDetail.jsx | Image, reporter info, duplicate banner, status update, GPS map link, status history |
| MapPage.jsx | Leaflet map with severity-colored markers |
| Analytics.jsx | Recharts bar/pie charts for monthly trends and severity |
| Users.jsx | User table with role badges |
| Profile.jsx | Admin profile, change password |

### ReportDetail.jsx — Duplicate Banner
When duplicate_status != NONE, shows a colored banner:
- POSSIBLE (amber) — similarity %, distance, existing report ID + admin action buttons
- CONFIRMED (red) — flagged as duplicate by admin
- REJECTED (green) — cleared as valid unique report

Admin buttons: "Mark as Valid Report" / "Confirm Duplicate"

---

## 6. Android App — Java

### Entry Points

| Class | Role |
|---|---|
| PotholeApplication.java | Hilt @HiltAndroidApp entry point |
| AuthActivity.java | Launcher activity (login/signup nav graph) |
| MainActivity.java | Post-login nav host, android:exported=false |

### Data Layer (data/)

#### data/api/
| File | Purpose |
|---|---|
| ApiConfig.java | OkHttpClient + Retrofit builder |
| ApiService.java | Retrofit interface — all GET/POST/PUT/Multipart calls |
| DynamicUrlInterceptor.java | Swaps base URL at runtime from SettingsFragment |
| NetworkResult.java | Loading / Success / Error wrapper |
| DuplicateCheckResponse.java | POJO: possible_duplicate, similarity, distance_meters, existing_report_id |
| ReportResponse.java | POJO: full report fields |
| ReportDetailResponse.java | POJO: report + status_history list |
| UserProfile.java | POJO: /auth/me response |

#### data/detector/
| File | Purpose |
|---|---|
| TFLiteDetector.java | Loads YOLOv8n .tflite, runs inference, returns List<BoundingBox> |
| BoundingBox.java | x, y, w, h, confidence, classIndex, clsName |

#### data/local/
| File | Purpose |
|---|---|
| AppDatabase.java | Room database with DetectionDao |
| DetectionEntity.java | Local detection history row |
| DetectionDao.java | Room DAO queries |
| AuthPrefs.java | SharedPreferences — stores JWT token, server URL |

#### data/repository/
| File | Purpose |
|---|---|
| PotholeRepository.java | Bridges ViewModels to API/DB. Methods: checkDuplicate(), submitReport(), fetchHistory(), fetchMapData() |

### UI Layer (ui/)

#### ViewModels
| Class | Responsibility |
|---|---|
| LocationViewModel.java | Activity-scoped GPS state. FusedLocationProviderClient. Exposes LocationData LiveData. Shared via activityViewModels(). |
| DetectionViewModel.java | Holds List<BoundingBox> from TFLite. Shared between ResultFragment and DetailsFragment. |
| SubmitViewModel.java | Orchestrates checkDuplicate() → submitReport() flow. Exposes duplicateState and submitState LiveData. |

#### Fragments
| Fragment | Screen | Key Behavior |
|---|---|---|
| HomeFragment | Home | GPS-first: disables Camera & Gallery buttons until LocationViewModel has a fix |
| CameraFragment | Camera | CameraX preview + capture |
| GalleryFragment | Gallery | Image picker |
| ResultFragment | AI Result | Shows detected image + bounding boxes. On Submit: check-duplicate → warning dialog → submit with user_confirmed_submission flag |
| DetailsFragment | Report Detail | Detailed view of submitted report |
| MapFragment | Map | Pothole locations from backend |
| LocationFragment | GPS | Shows live GPS coordinates and accuracy |
| HistoryFragment | History | Local Room DB list of past submissions |
| SettingsFragment | Settings | Change backend server URL |

---

## 7. AI / ML Layer

### Model
- YOLOv8n (nano) — single class: pothole
- Exported to TFLite (float32)
- File: android/app/src/main/assets/pothole_yolov8n.tflite
- Labels: android/app/src/main/assets/labels.txt

### Inference Flow
```
Camera/Gallery bitmap
  → TFLiteDetector.detect(bitmap)
  → resize to 640x640, normalize [0,1]
  → run TFLite inference
  → parse output [x_center, y_center, w, h, confidence]
  → NMS (Non-Maximum Suppression)
  → List<BoundingBox>
  → DetectionViewModel.setResults(boxes)
  → ResultFragment → BoundingBoxOverlay.draw(boxes)
```

### Severity Classification
```
area_ratio = bbox_w * bbox_h
area_ratio < 0.05  → LOW
area_ratio < 0.15  → MEDIUM
else               → HIGH
```

### Duplicate Detection
```
Step 1: GPS pre-filter (bounding box ±0.001° ~ 111m)
Step 2: Haversine exact distance filter (< 20m)
Step 3: pHash similarity = (64 - hamming_dist) / 64 * 100
Step 4: if similarity > 85% AND dist < 20m → possible_duplicate = True
```

---

## 8. Database Schema

### users
```sql
id            UUID PRIMARY KEY
email         VARCHAR UNIQUE NOT NULL
password_hash VARCHAR NOT NULL
full_name     VARCHAR
phone         VARCHAR
role          ENUM('user','admin') DEFAULT 'user'
is_active     BOOLEAN DEFAULT TRUE
created_at    TIMESTAMP
```

### pothole_reports
```sql
id                         UUID PRIMARY KEY
user_id                    UUID FK → users.id (nullable)
image_url                  VARCHAR
image_hash                 VARCHAR(64)
latitude, longitude        FLOAT
address                    VARCHAR
confidence                 FLOAT
bbox_x, bbox_y, bbox_width, bbox_height  FLOAT
image_width, image_height  INTEGER
pothole_area_ratio         FLOAT
severity                   ENUM('low','medium','high')
priority                   ENUM('low','medium','high')
status                     ENUM('pending','verified','assigned','in_progress','resolved')
notes                      TEXT
detected_at, created_at, updated_at   TIMESTAMP
-- Duplicate columns:
duplicate_status           ENUM('NONE','POSSIBLE','CONFIRMED','REJECTED') DEFAULT 'NONE'
duplicate_of               UUID (nullable)
duplicate_similarity       FLOAT
duplicate_distance_meters  FLOAT
duplicate_check_performed  BOOLEAN DEFAULT FALSE
user_confirmed_submission  BOOLEAN DEFAULT FALSE
```

### status_history
```sql
id          UUID PRIMARY KEY
report_id   UUID FK → pothole_reports.id
from_status VARCHAR
to_status   VARCHAR
reason      TEXT
changed_at  TIMESTAMP
changed_by  UUID FK → users.id
```

---

## 9. API Reference

### Base URL
```
http://<server>:8000/api/v1
```

### Authentication
```
Authorization: Bearer <jwt_token>
```

### Submit Report — POST /reports/
```
Content-Type: multipart/form-data
Fields: image (file), latitude, longitude, confidence,
        bbox_x, bbox_y, bbox_width, bbox_height,
        image_width, image_height, detected_at,
        model_version, inference_time_ms,
        user_confirmed_submission (bool)
Response 201: { id, severity, priority, status, duplicate_status, image_url, ... }
```

### Check Duplicate — POST /reports/check-duplicate
```
Content-Type: multipart/form-data
Fields: image (file), latitude, longitude
Response 200: {
  possible_duplicate: bool,
  similarity: float (0-100),
  distance_meters: float,
  existing_report_id: uuid | null,
  existing_report_status: string | null,
  existing_image_url: string | null
}
```

### Admin: Duplicate Action — PUT /reports/{id}/duplicate
```json
{ "action": "confirm" | "reject", "reason": "string" }
Response 200: { "duplicate_status": "CONFIRMED" | "REJECTED", ... }
```

---

## 10. Key Workflows

### GPS-First Reporting
```
HomeFragment → request GPS permission
    → FusedLocationProvider.getCurrentLocation()
    → LocationViewModel.locationData.postValue(lat, lon)
    → enable Camera/Gallery buttons
    → user picks image
    → ResultFragment: TFLite detect
    → user taps Submit
    → POST /reports/check-duplicate
    → [no dup] → POST /reports/ directly
    → [dup found] → AlertDialog (similarity%, distance, existing ID)
                 → Cancel or Submit Anyway (user_confirmed_submission=true)
```

### Admin Duplicate Review
```
ReportDetail → duplicate_status = POSSIBLE → amber banner
    → "Mark as Valid" → PUT /duplicate { action: reject } → REJECTED (green)
    → "Confirm Dup"  → PUT /duplicate { action: confirm } → CONFIRMED (red)
```

### Status Workflow
```
pending → verified → assigned → in_progress → resolved
(each transition logged in status_history with reason)
```

---

## 11. Developer Commands

### Backend
```powershell
cd "c:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\project\backend"

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
python migrate_duplicate.py   # run once on existing DB
python test_all.py            # run 24-test suite

# Free port 8000 if blocked
netstat -ano | findstr ":8000"
taskkill /PID <PID> /F
```

### Admin Dashboard
```powershell
cd "c:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\project\admin"
npm install
npm run dev
```

### Android ADB
```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"

& $adb install -r "app\build\outputs\apk\debug\app-debug.apk"
& $adb shell am start -n "com.pothole.detector/.ui.auth.AuthActivity"
& $adb shell monkey -p com.pothole.detector -c android.intent.category.LAUNCHER 1
& $adb logcat -s "PotholeApp" "RetrofitClient" "SubmitViewModel" "HomeFragment" "ResultFragment"
& $adb shell pm clear com.pothole.detector
& $adb shell am force-stop com.pothole.detector
```

### URLs
| Service | URL |
|---|---|
| Admin Dashboard | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger Docs | http://localhost:8000/docs |
| Health Check | http://localhost:8000/health |
| Android (emulator) | http://10.0.2.2:8000/api/v1/ |
| Android (device LAN) | http://192.168.x.x:8000/api/v1/ |

---

## 12. Environment & Config

### backend/.env
```
DATABASE_URL=postgresql://user:password@localhost:5432/pothole_db
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=10080
UPLOAD_DIR=uploads
MAX_IMAGE_SIZE_MB=10
ADMIN_EMAIL=admin@pothole.local
ADMIN_PASSWORD=Admin@1234
ADMIN_FULL_NAME=System Admin
DEBUG=true
```

### android/local.properties
```
sdk.dir=C\:\\Users\\ASUS\\AppData\\Local\\Android\\Sdk
MAPS_API_KEY=your_google_maps_key
BASE_URL=http://10.0.2.2:8000/api/v1/
```

### admin/vite.config.js
```js
// Proxies /api → http://localhost:8000
server: { proxy: { '/api': 'http://localhost:8000' } }
```

---

### Dependencies

#### Backend
```
fastapi, uvicorn[standard]
sqlalchemy, psycopg2-binary
pydantic[email]
python-jose[cryptography]
passlib[bcrypt]
python-multipart, aiofiles
Pillow, imagehash==4.3.2
python-dotenv
```

#### Android
```
retrofit2 + okhttp3
hilt-android
room
camerax
play-services-location
tensorflow-lite
```

#### Admin
```
react, react-router-dom v6
vite
leaflet, react-leaflet
recharts
```

---

*Generated: 2026-08-22 | AI Pothole Detection System v1.0.1*

---

## 13. Changelog

### v1.0.1 (2026-08-22)
- **Fixed:** Back button on Result/Detect/Camera/Gallery screens now correctly returns to Home
- **Enhanced:** Home screen UI - improved card styling, rounded corners, better spacing
- **Enhanced:** Detect screen - circular progress indicator with card background
- **Fixed:** ResultFragment missing BoundingBox import (compile error)
- **Fixed:** Back button now clears DetectionViewModel session to prevent stale auto-forward
- **Fixed:** Duplicate detection — `SubmitViewModel.checkDuplicate()` no longer gets permanently blocked by a stale LOADING state; `ResultFragment` retry now resets the duplicate-check state too
- **Verified:** Backend duplicate detection tests all pass (3/3)
- **Auto-migration:** Duplicate columns apply automatically on backend startup via `app/services/migration_service.py` — no manual `migrate_duplicate.py` needed
- **Files changed:** MainActivity.java, ResultFragment.java, SubmitViewModel.java, fragment_home.xml, fragment_detect.xml, backend/app/main.py
