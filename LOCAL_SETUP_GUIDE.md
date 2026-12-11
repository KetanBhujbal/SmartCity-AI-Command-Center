# Local Setup Guide (Windows 10/11) — SmartCity AI Command Center

This guide documents how to run the **SmartCity AI Command Center** (Pothole & Waste Detection, Groq AI Assistant, and Specialization/GPS Worker Dispatch) locally on Windows.

- **Backend**: FastAPI + SQLAlchemy + PostgreSQL (`http://localhost:8000`)
- **Admin Dashboard**: React + Vite (`http://localhost:5173`)
- **Android App**: Java 17 single APK (`SmartCity`, package `com.pothole.detector`, Citizen & Worker roles in `android/`)
- **AI Modules**: On-device YOLOv8 LiteRT pothole model (`android/app/src/main/assets/pothole_yolov8.tflite`) + Backend MobileNetV2 waste classifier (`ai/model/waste_model.h5`) + Groq LLM Assistant (`POST /api/v1/chatbot/chat`)

> Do **not** use `android_scaffold/` — it is an unused Kotlin/Compose starter template.

---

## 1. Software Requirements

| Software | Verified / Required Version | Notes |
|---|---|---|
| **Python** | `3.12.4` | Used by `backend/.venv` and `ai/` |
| **PostgreSQL** | `19.0` (15+ supported) | Running as Windows service `postgresql-x64-19` on port `5432` |
| **Node.js & npm** | **`v22.23.5` / `npm 10.9.9`** (`>=20.19.0` or `>=22.12.0`) | Installed at `C:\Program Files\nodejs\`. If an older `C:\node-v20.11.1-win-x64` is earlier on `PATH`, remove it from Windows `PATH` (or use `run_local.ps1`, which prepends `C:\Program Files\nodejs`). Use `npm.cmd` in PowerShell if `.ps1` script execution is restricted. |
| **Android Studio** | SDK 34 / 35 (`C:\Users\Ketan\AppData\Local\Android\Sdk`) | Provides `platforms/android-34`, `platform-tools/adb.exe`, emulator, and bundled JBR (`JDK 21.0.4`) |
| **Java (for Gradle)** | JDK 17 or 21 | Gradle 8.4 uses Android Studio's JBR (`C:\Program Files\Android\Android Studio\jbr`) rather than JDK 24 |

---

## 2. PostgreSQL Installation & Database Creation

### Option A — Native PostgreSQL on Windows
1. Download and install **PostgreSQL 15 or 16** from https://www.postgresql.org/download/windows/ (keep default port `5432`, include pgAdmin / Command Line Tools).
2. Open **SQL Shell (psql)** or **pgAdmin Query Tool** as `postgres` and create the project role and database matching `backend/.env`:
   ```sql
   CREATE USER pothole_user WITH PASSWORD 'pothole_dev_pass';
   CREATE DATABASE pothole_db OWNER pothole_user;
   GRANT ALL PRIVILEGES ON DATABASE pothole_db TO pothole_user;
   ```
3. Verify connectivity:
   ```powershell
   psql -h localhost -U pothole_user -d pothole_db -c "SELECT 1;"
   ```

### Option B — Docker Desktop (Alternative)
If Docker Desktop is installed, start PostgreSQL using `backend/docker-compose.yml`:
```powershell
cd c:\EDI\project\backend
docker compose up -d postgres
```

> **Note:** On backend startup, `app/main.py` automatically creates all SQLAlchemy tables and runs all idempotent schema migrations (`migrate_presence`, `run_duplicate_migration`, `migrate_two_view`, `migrate_multi_photo`, `migrate_fcm`, `migrate_waste`, `migrate_worker_specialization_gps`) plus seeds the default admin user.

---

## 3. Backend Environment Setup

1. Ensure `backend/.venv` exists with Python 3.12 (already recreated for this PC). If you ever need to recreate it:
   ```powershell
   cd c:\EDI\project\backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m pip install ultralytics>=8.3.0 opencv-python-headless>=4.9.0 pytest pytest-asyncio
   ```
   > `ultralytics` and `opencv-python-headless` are required because `backend/app/services/yolo_inference.py` imports `ai/pothole_detector` (`PotholeDetector`) for server-side TFLite inference.

2. Review `backend/.env` (already present; copy from `backend/.env.example` if missing):
   - `DATABASE_URL=postgresql://pothole_user:pothole_dev_pass@localhost:5432/pothole_db`
   - `SECRET_KEY` (change before any production deployment)
   - `ADMIN_EMAIL` / `ADMIN_PASSWORD` (default local seed: `admin@pothole.local` / `Admin@1234`)
   - Firebase FCM variables (`FIREBASE_SERVICE_ACCOUNT_PATH`, `FIREBASE_PROJECT_ID`): if the service-account JSON file is not present on this PC yet, notifications are still saved to PostgreSQL with `push_status="skipped"` and delivered over `/ws/notifications`.
   - Groq Chatbot variables (`GROQ_API_KEY`, `GROQ_MODEL`): add your Groq API key in `backend/.env` (never commit `.env` or hardcode keys in Android/Admin).
   - Waste classifier (`WASTE_MODEL_PATH`, `WASTE_CONFIDENCE_THRESHOLD=0.60`) and Top 10 nearby worker matching (`NEARBY_WORKERS_LIMIT=10`, `WORKER_LOCATION_MAX_AGE_SECONDS=120`; `GET /api/v1/workers/nearby/{report_id}` returns up to 10 nearest eligible online/available workers matching complaint type without a radius filter).

---

## 4. Backend Startup Commands

**PowerShell:**
```powershell
cd c:\EDI\project\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**CMD:**
```cmd
cd /d c:\EDI\project\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify in your browser:
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health` (returns `"status": "ok"`, `"database": "ok"`)

---

## 5. Admin Website Startup Commands

1. Ensure `node -v` resolves to `v22.23.5` (`C:\Program Files\nodejs\`) and not an older `node-v20.11.1-win-x64` folder on `PATH`.
2. `admin/.env` is configured with `VITE_API_URL=` (empty), so Vite's dev proxy (`admin/vite.config.js`) forwards `/api`, `/ws`, `/uploads`, `/docs`, and `/health` to `http://localhost:8000`.
3. Install dependencies (if needed) and start Vite:

   **PowerShell (`npm.cmd` avoids execution policy errors):**
   ```powershell
   $env:Path = "C:\Program Files\nodejs;" + $env:Path
   cd c:\EDI\project\admin
   npm.cmd run dev -- --port 5173
   ```

   **CMD:**
   ```cmd
   set PATH=C:\Program Files\nodejs;%PATH%
   cd /d c:\EDI\project\admin
   npm.cmd run dev -- --port 5173
   ```

4. Open `http://localhost:5173` and sign in with the seeded admin account from `backend/.env`.
5. Production lint & build check:
   ```powershell
   $env:Path = "C:\Program Files\nodejs;" + $env:Path
   cd c:\EDI\project\admin
   npm.cmd run lint
   npm.cmd run build
   ```

---

## 6. Android Studio Setup

1. Open the **`c:\EDI\project\android`** folder in Android Studio (do **not** open `android_scaffold`).
2. `android/local.properties` is configured for this machine's SDK:
   ```properties
   sdk.dir=C\:\\Users\\Ketan\\AppData\\Local\\Android\\Sdk
   MAPS_API_KEY=YOUR_MAPS_API_KEY_HERE
   ```
   *(The app map uses OpenStreetMap in a WebView, so `MAPS_API_KEY` is not required for maps to work.)*
3. In Android Studio, verify **Settings → Build, Execution, Deployment → Build Tools → Gradle → Gradle JDK** is set to **JetBrains Runtime 21** (`jbr-21`).
4. Build from PowerShell:
   ```powershell
   cd c:\EDI\project\android
   $env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
   .\gradlew.bat assembleDebug
   ```
   Output APK: `android\app\build\outputs\apk\debug\app-debug.apk`.
5. Or build + install + launch in one step (with emulator running or phone connected via USB):
   ```powershell
   cd c:\EDI\project\android
   .\deploy.ps1
   ```

---

## 7. Android Emulator Configuration

1. On hosts with limited RAM (~7–8 GB), use `Copy_of_Medium_Phone_API_35` with conservative memory instead of `Pixel_9_API_35`:
   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Copy_of_Medium_Phone_API_35 -memory 1792 -cores 2 -no-snapshot-save -gpu swiftshader_indirect
   ```
   > **Note:** Using `-memory 1792 -cores 2` prevents host memory exhaustion and `-gpu swiftshader_indirect` avoids `gfxstream` boot loops on API 35. (`Medium_Phone_API_35` should be wiped or avoided.)
2. `android/gradle.properties` supports selecting the default backend URL at build time without editing Java source code:
   - Emulator build (`http://10.0.2.2:8000/`):
     ```powershell
     .\gradlew.bat assembleDebug -PBACKEND_TARGET=emulator
     ```
   - Physical device build (`http://192.168.1.35:8000/` — current default):
     ```powershell
     .\gradlew.bat assembleDebug -PBACKEND_TARGET=physical
     ```
   Android emulators route `10.0.2.2` to your Windows host's `localhost` (`127.0.0.1`).
3. Ensure the FastAPI backend is running with `--host 0.0.0.0 --port 8000`.
4. Install and launch the app via `cd c:\EDI\project\android; .\deploy.ps1` (launches `AuthActivity`, which automatically checks `GET <BASE_URL>health`).

---

## 8. Physical Device Configuration

1. Connect your phone and PC to the **same Wi-Fi network** (or USB tethering).
2. Find your Windows PC's IPv4 LAN address:
   ```powershell
   ipconfig
   ```
   Look for the `IPv4 Address` under your active Wi-Fi adapter (e.g., `192.168.1.42`).
3. Ensure your Wi-Fi network is on the **Private** profile and allow incoming TCP port `8000` in **Windows Defender Firewall** (Administrator PowerShell):
   ```powershell
   Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private
   New-NetFirewallRule -DisplayName "Pothole FastAPI Backend 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```
4. Enable **Developer Options → USB Debugging** on your phone, connect via USB, and run:
   ```powershell
   cd c:\EDI\project\android
   .\deploy.ps1
   ```
5. The default `android/gradle.properties` points to `PHYSICAL_BASE_URL=http://192.168.1.35:8000/`. If your Windows Wi-Fi DHCP IPv4 changes (for example `192.168.1.42`), either:
   - Update it at runtime in the Android app (**Profile → Connection Settings**, or in the **Backend Not Reachable** dialog on launch) to `http://<CURRENT_WIFI_IP>:8000/`, **or**
   - Rebuild without editing Java code:
     ```powershell
     .\gradlew.bat assembleDebug -PPHYSICAL_BASE_URL=http://<CURRENT_WIFI_IP>:8000/
     ```
   (`network_security_config.xml` permits HTTP cleartext traffic for dev builds.)

---

## 9. Testing Instructions

### Backend Unit & Integration Tests (SQLite — works without PostgreSQL)
```powershell
cd c:\EDI\project\backend
.\.venv\Scripts\python.exe -m pytest tests/test_api.py -v
```

### Full Live API Suite (requires PostgreSQL + running backend on `:8000`)
```powershell
cd c:\EDI\project\backend
.\.venv\Scripts\python.exe test_all.py
```

### AI Package Unit Tests
```powershell
cd c:\EDI\project\ai
..\backend\.venv\Scripts\python.exe -m pytest tests/test_detector.py -v -m "not slow"
```

### Verify Server-Side AI Model Loading
```powershell
cd c:\EDI\project\backend
.\.venv\Scripts\python.exe -c "from app.services.yolo_inference import get_model_info; print(get_model_info())"
```
Expected: `available: True`, `is_placeholder: False`, pointing to `android\app\src\main\assets\pothole_yolov8.tflite`.

### Admin Lint & Build
```powershell
cd c:\EDI\project\admin
npm run lint
npm run build
```

---

## 10. Common Errors & Solutions

| Error | Cause | Fix |
|---|---|---|
| `connection to server at "localhost" (::1), port 5432 failed` | PostgreSQL is not installed or service is stopped | Install PostgreSQL 15+, start the PostgreSQL service, create `pothole_user` & `pothole_db` |
| `SyntaxError: The requested module 'node:util' does not provide an export named 'styleText'` | Node.js is older than `20.19.0` (e.g. `20.11.1`) while Vite is `8.2.1` | Install Node.js `22 LTS` (or `20.19+`) |
| `npm.ps1 cannot be loaded because running scripts is disabled` | Windows PowerShell execution policy blocks `.ps1` wrappers | Use `npm.cmd` instead of `npm` (or run `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser`) |
| Emulator stuck booting / `system_server` crash loop | `gfxstream` GPU incompatibility or full AVD `/data` partition | Use `Pixel_9_API_35` with `-gpu swiftshader_indirect` |
| `schema "np" does not exist` on duplicate report insert | NumPy 2.x `np.float64` passed to `psycopg2` | Fixed in `backend/app/services/duplicate_service.py` by casting similarity/distance to Python `float` |
| `Could not find or load main class` / Gradle JVM errors with JDK 24 | System `JAVA_HOME` points to `jdk-24`, which is newer than Gradle 8.4 supports | Set `$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"` (already automated in `android\deploy.ps1`) |
| `YOLO model unavailable` in backend logs | Missing `ultralytics` in `.venv` | Install `ultralytics>=8.3.0` and `opencv-python-headless>=4.9.0` in `backend\.venv` |
| `FCM is not configured` / `push_status = skipped` | Service-account JSON file missing or `FIREBASE_SERVICE_ACCOUNT_PATH` unset | Place service-account JSON outside repo (e.g. `C:\secrets\smartcity-firebase-adminsdk.json`) and set `backend/.env` |
| Android emulator/device cannot connect to backend | Wrong URL or backend bound only to `127.0.0.1` | Start uvicorn with `--host 0.0.0.0 --port 8000`; use `http://10.0.2.2:8000/` on emulator or `http://<LAN_IP>:8000/` on phone |

---

## 11. Firebase Cloud Messaging (SmartCity) Setup & Testing

Push notifications use **FCM HTTP v1** (`backend/app/services/fcm_v1.py`) with PostgreSQL storing notification history (`notifications`) and device tokens (`device_tokens`). Firebase Auth, Firestore, and Firebase Storage are **not** used.

1. **Android client config**: Place your Firebase `google-services.json` (package `com.pothole.detector`, project `smartcity-b012d`) at `android/app/google-services.json` (gitignored). Rebuild via `.\gradlew.bat assembleDebug` or `.\deploy.ps1`.
2. **Backend service account**: Save your Firebase Admin SDK private key JSON **outside** the repository at `C:\secrets\smartcity-firebase-adminsdk.json`, confirm **Firebase Cloud Messaging API** is enabled in Google Cloud Console, and set in `backend/.env` (gitignored):
   ```env
   FIREBASE_PROJECT_ID=smartcity-b012d
   FIREBASE_SERVICE_ACCOUNT_PATH=C:\secrets\smartcity-firebase-adminsdk.json
   ```
3. **Restart the backend** so `get_settings()` reloads `.env`.
4. **Verify push delivery**:
   - Sign in on the Android app (User or Worker) and allow notification permissions on Android 13+.
   - Confirm `D PotholeFCM: Token registered with backend: HTTP 201` in `adb logcat -s PotholeFCM:*` and a row in PostgreSQL `device_tokens`.
   - Trigger a report/status/assignment event and verify `notifications.push_status = 'accepted'` in PostgreSQL and the notification appears on the Android device.
