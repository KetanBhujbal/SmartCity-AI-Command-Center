"""
Final notification test — finds a pending complaint, verifies it, assigns worker, checks DB.
"""
import requests, json, time

BASE = "http://localhost:8000"

r = requests.post(f"{BASE}/api/v1/auth/login",
                  data={"username": "admin@pothole.local", "password": "Admin@1234"})
TOKEN = r.json()["access_token"]
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
print("Logged in as admin")

WORKER_ID = "708a60e5-f679-430c-9e92-2f30c7bfb3ba"

# Get all reports
r = requests.get(f"{BASE}/api/v1/reports/?limit=100", headers=H)
data = r.json()
rpts = data if isinstance(data, list) else data.get("items", [])

# Find a pending complaint (not yet assigned)
pending = [x for x in rpts if x["status"] == "pending"]
verified = [x for x in rpts if x["status"] == "verified"]

print(f"Found {len(pending)} pending, {len(verified)} verified complaints")

complaint = verified[0] if verified else (pending[0] if pending else None)
if not complaint:
    print("No pending/verified complaints. Create a new report from the user app first.")
    exit(1)

CID = complaint["id"]
print(f"Using complaint: {CID} status={complaint['status']} user_id={complaint.get('user_id')}")

# Verify if pending
if complaint["status"] == "pending":
    r = requests.put(
        f"{BASE}/api/v1/reports/{CID}/status",
        headers=H,
        json={"status": "verified", "reason": "auto-verified for notification test"}
    )
    print(f"Verify: HTTP {r.status_code} -> {r.text[:200]}")

# Assign
print(f"\nAssigning worker {WORKER_ID}...")
payload = {"complaint_id": CID, "worker_id": WORKER_ID}
r = requests.post(f"{BASE}/api/v1/assignments/", headers=H, json=payload)
print(f"Assignment: HTTP {r.status_code}")
if r.status_code in (200, 201):
    print("Assignment response:", json.dumps(r.json()))
else:
    print("ERROR:", r.text[:400])
    exit(1)

# Wait a moment then check DB
time.sleep(2)
r = requests.get(f"{BASE}/api/v1/notifications/?limit=20", headers=H)
notifs = r.json()
items = notifs if isinstance(notifs, list) else notifs.get("items", notifs.get("notifications", []))
print(f"\nNotifications in DB: {len(items)}")
for n in items:
    ntype = n.get("notification_type", "?")
    title = n.get("title", "?")
    w_id  = n.get("recipient_worker_id", None)
    u_id  = n.get("recipient_user_id", None)
    target = f"worker={str(w_id)[:8]}..." if w_id else f"user={str(u_id)[:8]}..."
    print(f"  [{ntype}] '{title}' -> {target}")

# Also direct DB check
print("\n--- Direct DB check ---")
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from app.database import SessionLocal
from app.models.notification import Notification
db = SessionLocal()
total = db.query(Notification).count()
rows = db.query(Notification).order_by(Notification.created_at.desc()).limit(5).all()
print(f"Direct DB: {total} notifications")
for n in rows:
    print(f"  [{n.notification_type}] worker={n.recipient_worker_id} user={n.recipient_user_id}")
db.close()
