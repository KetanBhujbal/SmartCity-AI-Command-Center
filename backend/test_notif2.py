import requests, json, time

BASE = "http://localhost:8000"

r = requests.post(f"{BASE}/api/v1/auth/login",
                  data={"username": "admin@pothole.local", "password": "Admin@1234"})
TOKEN = r.json()["access_token"]
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
print("Logged in as admin")

COMPLAINT_ID = "5c8a9e14-5ed0-4e1b-9110-4c2085a9c6d6"
WORKER_ID    = "708a60e5-f679-430c-9e92-2f30c7bfb3ba"

# Check current status
r = requests.get(f"{BASE}/api/v1/reports/{COMPLAINT_ID}", headers=H)
status = r.json().get("status", "unknown")
print(f"Complaint status: {status}")

# Reassign if already assigned, otherwise assign fresh
if status == "assigned":
    print("Already assigned -> trying reassign endpoint...")
    payload = {"new_worker_id": WORKER_ID, "reason": "notification test"}
    r = requests.patch(f"{BASE}/api/v1/assignments/reassign/{COMPLAINT_ID}", headers=H, json=payload)
    print(f"Reassign: HTTP {r.status_code} -> {r.text[:300]}")
elif status in ("verified", "pending"):
    print("Assigning worker...")
    payload = {"complaint_id": COMPLAINT_ID, "worker_id": WORKER_ID}
    r = requests.post(f"{BASE}/api/v1/assignments/", headers=H, json=payload)
    print(f"Assign: HTTP {r.status_code} -> {r.text[:300]}")
else:
    print(f"Status '{status}' - finding another verified complaint...")
    r2 = requests.get(f"{BASE}/api/v1/reports/?limit=50&status=verified", headers=H)
    items = r2.json()
    rpts = items if isinstance(items, list) else items.get("items", [])
    c = next((x for x in rpts if x["status"] == "verified"), None)
    if c:
        COMPLAINT_ID = c["id"]
        print(f"Using complaint: {COMPLAINT_ID}")
        payload = {"complaint_id": COMPLAINT_ID, "worker_id": WORKER_ID}
        r = requests.post(f"{BASE}/api/v1/assignments/", headers=H, json=payload)
        print(f"Assign: HTTP {r.status_code} -> {r.text[:300]}")
    else:
        print("No verified complaints! Please verify a complaint from admin dashboard first.")

# Check notifications
time.sleep(1)
r = requests.get(f"{BASE}/api/v1/notifications/?limit=10", headers=H)
notifs = r.json()
items = notifs if isinstance(notifs, list) else notifs.get("items", notifs.get("notifications", []))
print(f"\n--- Notifications in DB ({len(items)} shown) ---")
for n in items[:8]:
    ntype = n.get("notification_type", "?")
    title = n.get("title", "?")
    read  = n.get("is_read", "?")
    w_id  = n.get("recipient_worker_id", None)
    u_id  = n.get("recipient_user_id", None)
    target = f"worker={w_id}" if w_id else f"user={u_id}"
    print(f"  [{ntype}] '{title}' | read={read} | {target}")

print("\n--- Backend notification dispatch: DONE ---")
print("If Android app is running with new APK -> notification should appear on device")
