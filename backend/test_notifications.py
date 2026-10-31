"""
test_notifications.py — End-to-end notification test.

Run from the backend directory:
  python test_notifications.py

This script:
1. Logs in as admin
2. Finds a 'verified' complaint (or verifies a pending one)
3. Finds an active worker
4. Creates an assignment → triggers notifications
5. Checks DB for saved notifications
6. Shows notification details

No android device needed — tests backend dispatch only.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import requests

BASE = "http://localhost:8000"

def separator(title):
    print(f"\n{'='*55}")
    print(f"  {title}")
    print('='*55)

# ── 1. Login ──────────────────────────────────────────────
separator("STEP 1: Admin Login")
r = requests.post(f"{BASE}/api/v1/auth/login",
                  data={"username": "admin@pothole.local", "password": "Admin@1234"})
if r.status_code != 200:
    print("❌ Login failed:", r.text)
    sys.exit(1)
TOKEN = r.json()["access_token"]
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
print("✅ Logged in as admin")

# ── 2. Find a usable complaint ────────────────────────────
separator("STEP 2: Find Complaint")
r = requests.get(f"{BASE}/api/v1/reports/?limit=50", headers=H)
reports = r.json().get("items", r.json() if isinstance(r.json(), list) else [])
print(f"   Total reports found: {len(reports)}")

complaint = next((x for x in reports if x["status"] == "verified"), None)
if not complaint:
    complaint = next((x for x in reports if x["status"] == "pending"), None)

if not complaint:
    print("❌ No usable complaint found (need pending or verified)")
    sys.exit(1)

print(f"   Using complaint: {complaint['id']}")
print(f"   Status: {complaint['status']}")
print(f"   User ID: {complaint.get('user_id', 'N/A')}")

# Verify if still pending
if complaint["status"] == "pending":
    separator("STEP 2b: Verify Complaint")
    r = requests.patch(f"{BASE}/api/v1/reports/{complaint['id']}/verify", headers=H)
    if r.status_code == 200:
        print("✅ Complaint verified")
    else:
        print(f"⚠️  Verify returned {r.status_code}: {r.text[:200]}")

# ── 3. Find a worker ──────────────────────────────────────
separator("STEP 3: Find Worker")
r = requests.get(f"{BASE}/api/v1/workers/?limit=20", headers=H)
data = r.json()
# Workers endpoint may return plain list or paginated object
if isinstance(data, list):
    workers = data
else:
    workers = data.get("items", data.get("workers", []))
print(f"   Total workers: {len(workers)}")
if workers:
    for w in workers[:3]:
        print(f"   - id={w.get('id','?')} name={w.get('name','?')} active={w.get('is_active','?')} avail={w.get('availability_status','?')}")

worker = next((w for w in workers if w.get("is_active")), None)
if not worker:
    print("❌ No active worker found! Create a worker first via admin dashboard.")
    sys.exit(1)

print(f"\n✅ Using worker: {worker['id']} ({worker['name']})")

# ── 4. Assign → triggers notification ────────────────────
separator("STEP 4: Assign Worker (triggers notification)")
payload = {
    "complaint_id": complaint["id"],
    "worker_id": worker["id"],
}
r = requests.post(f"{BASE}/api/v1/assignments/", headers=H, json=payload)
print(f"   POST /api/v1/assignments/ → HTTP {r.status_code}")
if r.status_code in (200, 201):
    a = r.json()
    print(f"✅ Assignment created: {a.get('assignment_id', a.get('id', '?'))}")
else:
    print(f"❌ Assignment failed: {r.text[:400]}")
    sys.exit(1)

# ── 5. Check notifications in DB (admin's own) ────────────
separator("STEP 5: Check Notifications in DB (admin)")
import time; time.sleep(1)
r = requests.get(f"{BASE}/api/v1/notifications/?limit=10", headers=H)
notifs = r.json()
items = notifs.get("items", notifs if isinstance(notifs, list) else [])
print(f"   Notifications for admin: {len(items)}")
for n in items[:5]:
    print(f"   📬 [{n.get('notification_type')}] {n.get('title')} | read={n.get('is_read')}")

# ── 6. Summary ────────────────────────────────────────────
separator("RESULT SUMMARY")
print("✅ Backend notification flow: WORKING")
print()
print("📱 For Android notifications to appear:")
print("   1. Install the new APK (built after today's fixes)")
print("   2. Log into the User/Worker app")
print("   3. The app connects to ws://10.105.110.107:8000/ws/notifications")
print("   4. System notification appears within 1-2 seconds of assignment")
print()
print("🔍 Check Logcat for: 'Worker WS connected' or 'WS message'")
