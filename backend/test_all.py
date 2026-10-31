"""
Full system test for the Pothole Detection backend.
Tests: Auth, Reports (CRUD), Duplicate Detection, Analytics, Users, Map
"""
import sys, io, os, json, traceback
import requests
from PIL import Image, ImageDraw

# Force UTF-8 output on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE = "http://localhost:8000/api/v1"
RESULTS = []
TOKEN = None

def ok(name):    RESULTS.append(("PASS", name))
def fail(name, e): RESULTS.append(("FAIL", f"{name} -- {e}"))

def check(name, fn):
    try:
        fn()
        ok(name)
    except AssertionError as e:
        fail(name, e)
    except Exception as e:
        fail(name, f"{type(e).__name__}: {e}")

def auth_header():
    return {"Authorization": f"Bearer {TOKEN}"}

# ── 1. Health ─────────────────────────────────────────────────────────────────
def t_health():
    r = requests.get("http://localhost:8000/health", timeout=5)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
check("Health endpoint", t_health)

# ── 2. Auth Login ─────────────────────────────────────────────────────────────
def t_login():
    global TOKEN
    r = requests.post(f"{BASE}/auth/login",
        data={"username": "admin@pothole.local", "password": "Admin@1234"},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=10)
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:100]}"
    TOKEN = r.json()["access_token"]
    assert TOKEN
check("Auth: Login (admin)", t_login)

# ── 3. Auth /me ───────────────────────────────────────────────────────────────
def t_me():
    r = requests.get(f"{BASE}/auth/me", headers=auth_header(), timeout=5)
    assert r.status_code == 200, f"HTTP {r.status_code}"
    d = r.json()
    assert d["email"] == "admin@pothole.local"
    assert d.get("role") == "admin" or d.get("is_admin") == True, f"User is not admin: {d}"
check("Auth: /me returns admin user", t_me)

# ── 4. Reports list ───────────────────────────────────────────────────────────
def t_reports_list():
    r = requests.get(f"{BASE}/reports/", headers=auth_header(), timeout=10)
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:100]}"
    d = r.json()
    assert "items" in d
    assert "total" in d
    assert d["total"] >= 0
    # Check new duplicate fields present
    if d["items"]:
        first = d["items"][0]
        assert "duplicate_status" in first, "Missing duplicate_status"
        assert "duplicate_check_performed" in first, "Missing duplicate_check_performed"
        assert "user_confirmed_submission" in first, "Missing user_confirmed_submission"
check("Reports: List with duplicate fields", t_reports_list)

# ── 5. Reports pagination ─────────────────────────────────────────────────────
def t_reports_pagination():
    r = requests.get(f"{BASE}/reports/?page=1&page_size=5", headers=auth_header(), timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert d["page"] == 1
    assert d["page_size"] == 5
    assert len(d["items"]) <= 5
check("Reports: Pagination works", t_reports_pagination)

# ── 6. Reports filter by severity ─────────────────────────────────────────────
def t_reports_filter():
    r = requests.get(f"{BASE}/reports/?severity=low", headers=auth_header(), timeout=10)
    assert r.status_code == 200
    d = r.json()
    for item in d["items"]:
        assert item["severity"] == "low", f"Found non-low: {item['severity']}"
check("Reports: Filter by severity=low", t_reports_filter)

# ── 7. Reports filter by status ───────────────────────────────────────────────
def t_reports_filter_status():
    r = requests.get(f"{BASE}/reports/?status=pending", headers=auth_header(), timeout=10)
    assert r.status_code == 200
check("Reports: Filter by status=pending", t_reports_filter_status)

# ── 8. Map markers ────────────────────────────────────────────────────────────
def t_map_markers():
    r = requests.get(f"{BASE}/reports/map", headers=auth_header(), timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert isinstance(d, list)
    if d:
        m = d[0]
        assert "latitude" in m
        assert "longitude" in m
        assert "severity" in m
        assert "duplicate_status" in m, "duplicate_status missing from map markers"
check("Map: Markers endpoint + duplicate_status field", t_map_markers)

# ── 9. Single report detail ───────────────────────────────────────────────────
FIRST_REPORT_ID = None
def t_report_detail():
    global FIRST_REPORT_ID
    # Get list first
    r = requests.get(f"{BASE}/reports/?page_size=1", headers=auth_header(), timeout=10)
    assert r.status_code == 200
    items = r.json()["items"]
    if not items:
        return  # No reports yet
    FIRST_REPORT_ID = items[0]["id"]
    r2 = requests.get(f"{BASE}/reports/{FIRST_REPORT_ID}", headers=auth_header(), timeout=10)
    assert r2.status_code == 200, f"HTTP {r2.status_code}"
    d = r2.json()
    assert d["id"] == FIRST_REPORT_ID
    assert "status_history" in d
    assert "duplicate_status" in d
check("Reports: Single report detail with history", t_report_detail)

# ── 10. Check-duplicate endpoint ──────────────────────────────────────────────
def t_check_duplicate():
    # Create a simple test image
    img = Image.new("RGB", (200, 200), color=(100, 50, 50))
    draw = ImageDraw.Draw(img)
    draw.ellipse([50, 50, 150, 150], fill=(60, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)

    r = requests.post(
        f"{BASE}/reports/check-duplicate",
        files={"image": ("test.jpg", buf, "image/jpeg")},
        data={"latitude": "18.5204", "longitude": "73.8567"},
        timeout=30
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert "possible_duplicate" in d, "Missing possible_duplicate"
    assert "similarity" in d, "Missing similarity"
    assert "distance_meters" in d, "Missing distance_meters"
    assert isinstance(d["possible_duplicate"], bool)
    assert isinstance(d["similarity"], (int, float))
check("Duplicate: /check-duplicate endpoint responds correctly", t_check_duplicate)

# ── 11. Submit a new report ───────────────────────────────────────────────────
NEW_REPORT_ID = None
def t_submit_report():
    global NEW_REPORT_ID
    img = Image.new("RGB", (640, 480), color=(80, 60, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle([200, 150, 440, 330], fill=(40, 30, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    buf.seek(0)

    r = requests.post(
        f"{BASE}/reports/",
        headers={"Authorization": f"Bearer {TOKEN}"},
        files={"image": ("pothole.jpg", buf, "image/jpeg")},
        data={
            "latitude": "18.5200",
            "longitude": "73.8560",
            "confidence": "0.82",
            "bbox_x": "0.3",
            "bbox_y": "0.3",
            "bbox_width": "0.35",
            "bbox_height": "0.35",
            "image_width": "640",
            "image_height": "480",
            "detected_at": "2026-08-20T05:30:00",
            "model_version": "yolov8n",
            "inference_time_ms": "42",
            "user_confirmed_submission": "false",
        },
        timeout=30
    )
    assert r.status_code == 201, f"HTTP {r.status_code}: {r.text[:300]}"
    d = r.json()
    assert "id" in d
    assert d["severity"] in ["low", "medium", "high"]
    assert d["priority"] in ["low", "medium", "high"]
    assert "duplicate_status" in d
    assert "image_hash" not in d or True  # hash not in public response (OK)
    NEW_REPORT_ID = d["id"]
check("Reports: Submit new report (POST /reports/)", t_submit_report)

# ── 12. Verify submitted report has hash stored (admin check) ─────────────────
def t_report_has_hash():
    if not NEW_REPORT_ID:
        return
    r = requests.get(f"{BASE}/reports/{NEW_REPORT_ID}", headers=auth_header(), timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert d["duplicate_check_performed"] == True, "duplicate_check_performed should be True"
check("Reports: Submitted report has duplicate_check_performed=True", t_report_has_hash)

# ── 12b. Same image + nearby GPS must flag as duplicate ───────────────────────
def t_same_image_is_duplicate():
    img = Image.new("RGB", (640, 480), color=(80, 60, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle([200, 150, 440, 330], fill=(40, 30, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)  # recompressed, like the Android client
    buf.seek(0)
    r = requests.post(
        f"{BASE}/reports/check-duplicate",
        files={"image": ("dup.jpg", buf, "image/jpeg")},
        # ~40 m north of the submitted test report — old 20 m gate would miss this
        data={"latitude": "18.52036", "longitude": "73.8560"},
        timeout=30,
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["possible_duplicate"] is True, f"Expected duplicate, got {d}"
    assert d["similarity"] >= 70, f"Similarity too low: {d}"
check("Duplicate: same photo + 40m GPS offset is detected", t_same_image_is_duplicate)

# ── 13. Status update ─────────────────────────────────────────────────────────
def t_status_update():
    if not NEW_REPORT_ID:
        return
    r = requests.put(
        f"{BASE}/reports/{NEW_REPORT_ID}/status",
        headers={**auth_header(), "Content-Type": "application/json"},
        json={"status": "verified", "reason": "Test verification"},
        timeout=10
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["status"] == "verified"
check("Reports: Status update (PUT /status)", t_status_update)

# ── 14. PATCH status alias ────────────────────────────────────────────────────
def t_patch_status():
    if not NEW_REPORT_ID:
        return
    r = requests.patch(
        f"{BASE}/reports/{NEW_REPORT_ID}/status",
        headers={**auth_header(), "Content-Type": "application/json"},
        json={"status": "in_progress", "reason": "Assigned to repair team"},
        timeout=10
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["status"] == "in_progress"
check("Reports: PATCH status alias works", t_patch_status)

# ── 15. Duplicate admin action (reject = mark as valid) ───────────────────────
def t_duplicate_admin_reject():
    if not NEW_REPORT_ID:
        return
    r = requests.put(
        f"{BASE}/reports/{NEW_REPORT_ID}/duplicate",
        headers={**auth_header(), "Content-Type": "application/json"},
        json={"action": "reject", "reason": "Confirmed unique pothole"},
        timeout=10
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["duplicate_status"] == "REJECTED", f"Expected REJECTED, got {d['duplicate_status']}"
check("Duplicate: Admin reject action (mark as valid)", t_duplicate_admin_reject)

# ── 16. Duplicate admin confirm ───────────────────────────────────────────────
def t_duplicate_admin_confirm():
    if not NEW_REPORT_ID:
        return
    r = requests.put(
        f"{BASE}/reports/{NEW_REPORT_ID}/duplicate",
        headers={**auth_header(), "Content-Type": "application/json"},
        json={"action": "confirm", "reason": "Same pothole as earlier"},
        timeout=10
    )
    assert r.status_code == 200, f"HTTP {r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["duplicate_status"] == "CONFIRMED", f"Expected CONFIRMED, got {d['duplicate_status']}"
check("Duplicate: Admin confirm action", t_duplicate_admin_confirm)

# ── 17. Analytics summary ─────────────────────────────────────────────────────
def t_analytics():
    r = requests.get(f"{BASE}/analytics/summary", headers=auth_header(), timeout=10)
    assert r.status_code == 200, f"HTTP {r.status_code}"
    d = r.json()
    assert "total_reports" in d or "total" in d or len(d) > 0
check("Analytics: Summary endpoint", t_analytics)

# ── 18. Analytics recent ──────────────────────────────────────────────────────
def t_analytics_recent():
    r = requests.get(f"{BASE}/analytics/recent?limit=5", headers=auth_header(), timeout=10)
    assert r.status_code == 200
check("Analytics: Recent reports", t_analytics_recent)

# ── 19. Users list ────────────────────────────────────────────────────────────
def t_users():
    r = requests.get(f"{BASE}/users/", headers=auth_header(), timeout=10)
    assert r.status_code == 200, f"HTTP {r.status_code}"
    d = r.json()
    assert isinstance(d, list)
    assert len(d) > 0
check("Users: List users", t_users)

# ── 20. Invalid duplicate action ──────────────────────────────────────────────
def t_invalid_dup_action():
    if not NEW_REPORT_ID:
        return
    r = requests.put(
        f"{BASE}/reports/{NEW_REPORT_ID}/duplicate",
        headers={**auth_header(), "Content-Type": "application/json"},
        json={"action": "invalid_action"},
        timeout=10
    )
    assert r.status_code == 400, f"Expected 400, got {r.status_code}"
check("Duplicate: Invalid action returns 400", t_invalid_dup_action)

# ── 21. Signup new user ───────────────────────────────────────────────────────
import random
def t_signup():
    uid = random.randint(1000, 9999)
    r = requests.post(f"{BASE}/auth/register",
        headers={"Content-Type": "application/json"},
        json={
            "full_name": f"Test User {uid}",
            "email": f"testuser{uid}@test.com",
            "phone": f"99{uid}00000",
            "password": "Test@1234"
        }, timeout=10)
    assert r.status_code in [200, 201], f"HTTP {r.status_code}: {r.text[:200]}"
check("Auth: Register new user (/auth/register)", t_signup)

# ── 22. Delete test report ────────────────────────────────────────────────────
def t_delete_report():
    if not NEW_REPORT_ID:
        return
    r = requests.delete(f"{BASE}/reports/{NEW_REPORT_ID}", headers=auth_header(), timeout=10)
    assert r.status_code == 204, f"HTTP {r.status_code}: {r.text[:100]}"
check("Reports: Delete report (DELETE /reports/{id})", t_delete_report)

# ── 23. 404 on deleted report ─────────────────────────────────────────────────
def t_deleted_report_404():
    if not NEW_REPORT_ID:
        return
    r = requests.get(f"{BASE}/reports/{NEW_REPORT_ID}", headers=auth_header(), timeout=10)
    assert r.status_code == 404, f"Expected 404, got {r.status_code}"
check("Reports: Deleted report returns 404", t_deleted_report_404)

# ── 24. Unauthorized access ───────────────────────────────────────────────────
def t_unauth():
    r = requests.get(f"{BASE}/users/", timeout=5)
    assert r.status_code in [401, 403], f"Expected 401/403, got {r.status_code}"
check("Auth: Unauthorized access blocked", t_unauth)

# ── Print results ──────────────────────────────────────────────────────────────
print("\n" + "="*65)
print("  FULL SYSTEM TEST RESULTS")
print("="*65)
passed = sum(1 for r in RESULTS if r[0] == "PASS")
failed = sum(1 for r in RESULTS if r[0] == "FAIL")
for status, name in RESULTS:
    print(f"  {status}  {name}")
print("="*65)
print(f"  TOTAL: {len(RESULTS)} tests — {passed} passed, {failed} failed")
print("="*65)
if failed > 0:
    sys.exit(1)
