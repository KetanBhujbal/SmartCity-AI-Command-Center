# 🚀 How to Run the Full Pothole Detection Project

Run these commands in **3 separate terminals** (PowerShell).

---

## Terminal 1 — Backend (FastAPI + PostgreSQL)

```powershell
cd "C:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\project\backend"
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

✅ Open `http://localhost:8000/docs` to verify.

✅ **Duplicate-detection migration runs automatically on startup** — no need to run `migrate_duplicate.py` manually anymore.

Push notifications use Firebase Cloud Messaging HTTP v1. Setup is in `FIREBASE_SETUP.md`. Until that file is configured, notifications are still saved in PostgreSQL and shown in the apps and admin dashboard.

> If you get a database error, make sure PostgreSQL is running and a DB named `pothole_db` exists, then copy `.env.example` → `.env` and set `DATABASE_URL`.

---

## Terminal 2 — Admin Dashboard (React)

```powershell
cd "C:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\Project\admin"
npm install
npm run dev
```

✅ Open `http://localhost:5173` and login with:
- Email: `admin@pothole.local`
- Password: `Admin@1234`

---

## Terminal 3 — Android App

### ⚡ One-command build + install + launch (recommended)
```powershell
cd "C:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\project\android"
.\deploy.ps1
```

### Manual steps (if you prefer)

**Step 1 — Build APK:**
```powershell
cd "C:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\project\android"
.\gradlew.bat assembleDebug
```

**Step 2 — Set adb path (required every new terminal session):**
```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
```

**Step 3 — Install + Launch:**
```powershell
& $adb install -r "C:\AndroidBuilds\pothole\app\outputs\apk\debug\app-debug.apk"
& $adb shell am start -n "com.pothole.detector/.ui.auth.AuthActivity"
```

> ⚠️ **Note:** Use `& $adb` (not `adb`) — adb is NOT in PATH.  
> ⚠️ **Note:** Use `;` not `&&` in PowerShell to chain commands.  
> ⚠️ **Note:** Set `$adb = ...` again if you open a new terminal window.

### (Optional) Set backend URL in the app
Open the app → **Settings** (bottom nav) → set:
- Emulator: `http://10.0.2.2:8000/`
- Real phone (same Wi-Fi): `http://<YOUR_PC_LAN_IP>:8000/`

---

## 🧪 Quick Tests

```powershell
# Backend duplicate-detection tests (should print 3 passed)
cd "C:\Users\ASUS\OneDrive\Documents\VIT\Third Year\AI\Project\backend"
python -m pytest tests/test_api.py::TestDuplicateDetection -v

# Full 24-test suite
python test_all.py
```

```powershell
# Watch Android logs (set $adb first — see Step 2 above)
& $adb logcat -s "PotholeApp" "PotholeRepository" "SubmitViewModel" "ResultFragment"
```

---

## 👷 Worker Management System

### User Roles
| Role | Login | App / Interface |
|------|-------|-----------------|
| **User** | Email + Password | Android App (MainActivity) |
| **Worker** | Worker ID or Email + Password | Android App (WorkerActivity) |
| **Admin** | Email + Password | Web Admin Dashboard |

### How Workers Are Created
1. Admin logs in → Admin Dashboard → **Workers** (sidebar)
2. Click **+ Add Worker** → fill name, email, area, password
3. Worker ID is auto-generated (e.g. `WRK-001`)

> Workers have **no public sign-up**. Only admins can create worker accounts.

### Worker Login (Android)
- Open the Android app → login screen
- Enter **Worker ID** (e.g. `WRK-001`) or **email** + password
- App automatically routes to the **Worker Dashboard** (separate from user screens)

### Assigning a Pothole to a Worker (Admin Dashboard)
1. Go to **Reports** → click any complaint
2. Set status to **Verified** first (required before assigning)
3. Scroll to **👷 Worker Assignment** panel → click **Find Nearby Workers**
4. Workers are listed sorted by GPS distance from the pothole
5. Click **Assign** next to the chosen worker

### Worker Repair Workflow (Android App)
```
ASSIGNED  →  [Worker taps ▶ Start Work]  →  IN_PROGRESS
    ↓
IN_PROGRESS  →  [Worker taps ✔ Complete + optional photo]  →  COMPLETED_BY_WORKER
    ↓
COMPLETED_BY_WORKER  →  [Admin: Approve → RESOLVED | Reject → back to IN_PROGRESS]
```

### Backend API Endpoints (New)
```
POST   /api/v1/auth/worker-login          # Worker login
GET    /api/v1/auth/worker-me             # Worker profile
GET    /api/v1/workers/                   # List workers (admin)
POST   /api/v1/workers/                   # Create worker (admin)
PUT    /api/v1/workers/{id}               # Update worker (admin)
GET    /api/v1/workers/nearby/{report_id} # Find nearby workers by GPS
POST   /api/v1/assignments/               # Assign worker to complaint (admin)
PATCH  /api/v1/assignments/reassign/{id}  # Reassign worker (admin)
GET    /api/v1/assignments/my             # Worker's own assignments
PATCH  /api/v1/assignments/{id}/start     # Worker starts repair
POST   /api/v1/assignments/{id}/complete  # Worker marks completed
POST   /api/v1/assignments/{id}/approve   # Admin approves → RESOLVED
POST   /api/v1/assignments/{id}/reject    # Admin rejects → rework needed
```
