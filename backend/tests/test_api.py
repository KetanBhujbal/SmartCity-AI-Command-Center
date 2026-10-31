"""
End-to-end API tests for all Phase 2 endpoints.

Tests:
  - Health check
  - Auth: register / login / me
  - POST   /api/reports/     — submit report with image
  - GET    /api/reports/     — list reports (paginated)
  - GET    /api/reports/{id} — get single report
  - PUT    /api/reports/{id}/status — update status (admin)
  - PATCH  /api/reports/{id}/status — same, alias
  - DELETE /api/reports/{id}  — delete (admin)
  - Validation errors: bad lat/lng, bad confidence, oversized file
  - Map markers endpoint

All tests run with SQLite (no PostgreSQL needed).
"""
import io
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# conftest.py provides: client, auth_headers, admin_token fixtures


# ── System ─────────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "version" in body
        print(f"    Health: {body}")

    def test_root_returns_name(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "Pothole" in resp.json().get("name", "")


# ── Auth ───────────────────────────────────────────────────────────────────────

class TestAuth:
    def test_register_new_user(self, client):
        unique = f"user_{uuid.uuid4().hex[:8]}@test.com"
        resp = client.post(
            "/api/auth/register",
            json={"email": unique, "password": "Test@1234", "full_name": "Test User"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["email"] == unique
        assert body["role"] == "user"
        print(f"    Registered: {unique}")

    def test_register_duplicate_email_returns_409(self, client):
        email = "dup_test@test.com"
        client.post("/api/auth/register", json={"email": email, "password": "pw123456", "full_name": "D"})
        resp = client.post("/api/auth/register", json={"email": email, "password": "pw123456", "full_name": "D"})
        assert resp.status_code == 409

    def test_admin_login_success(self, client):
        resp = client.post(
            "/api/auth/login",
            data={"username": "admin@pothole.local", "password": "Admin@1234"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"
        print(f"    Login OK. Token: {body['access_token'][:20]}...")

    def test_wrong_password_returns_401(self, client):
        resp = client.post(
            "/api/auth/login",
            data={"username": "admin@pothole.local", "password": "WRONGPASS"},
        )
        assert resp.status_code == 401

    def test_me_returns_admin_profile(self, client, auth_headers):
        resp = client.get("/api/auth/me", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["email"] == "admin@pothole.local"
        assert body["role"] == "admin"


# ── Helper: create a minimal valid JPEG in memory ─────────────────────────────

def _make_jpeg(width: int = 100, height: int = 100) -> bytes:
    """Create a minimal valid JPEG image in memory."""
    from PIL import Image
    img = Image.new("RGB", (width, height), color=(128, 64, 32))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _submit_report(client, overrides: dict = None) -> dict:
    """Submit a valid pothole report, returning the response JSON."""
    img_bytes = _make_jpeg(640, 480)
    files = {"image": ("pothole.jpg", img_bytes, "image/jpeg")}
    data = {
        "latitude": "12.9716",
        "longitude": "77.5946",
        "confidence": "0.87",
        "bbox_x": "0.30",
        "bbox_y": "0.40",
        "bbox_width": "0.20",
        "bbox_height": "0.15",
        "image_width": "640",
        "image_height": "480",
        "detected_at": "2026-08-13T15:00:00",
        "model_version": "yolov8n",
        "inference_time_ms": "45.3",
        **(overrides or {}),
    }
    resp = client.post("/api/reports/", files=files, data=data)
    return resp


# ── POST /api/reports/ ────────────────────────────────────────────────────────

class TestSubmitReport:
    def test_submit_valid_report_returns_201(self, client):
        resp = _submit_report(client)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert "id" in body
        assert body["confidence"] == 0.87
        assert body["latitude"] == 12.9716
        assert body["status"] == "pending"
        assert body["image_url"].startswith("/uploads/")
        # Verify severity was calculated (area = 0.2*0.15 = 0.03 < 0.05 → LOW)
        assert body["severity"] == "low"
        print(f"    Created report: {body['id']}, severity={body['severity']}, priority={body['priority']}")

    def test_severity_medium(self, client):
        """Bbox area 0.25*0.35=0.0875 → MEDIUM (between 0.05 and 0.15)"""
        resp = _submit_report(client, {"bbox_width": "0.25", "bbox_height": "0.35"})
        assert resp.status_code == 201, resp.text
        assert resp.json()["severity"] == "medium"

    def test_severity_high(self, client):
        """Bbox area 0.5*0.5=0.25 → HIGH (≥ 0.15)"""
        resp = _submit_report(client, {"bbox_width": "0.50", "bbox_height": "0.50"})
        assert resp.status_code == 201, resp.text
        assert resp.json()["severity"] == "high"

    def test_confidence_different_from_severity(self, client):
        """
        High confidence (0.99) + tiny bbox → still LOW severity.
        This validates the AI confidence != severity invariant.
        """
        resp = _submit_report(client, {
            "confidence": "0.99",
            "bbox_width": "0.03",
            "bbox_height": "0.03",
        })
        assert resp.status_code == 201
        body = resp.json()
        assert body["severity"] == "low", "Tiny pothole must be LOW severity even with high confidence"
        print(f"    Invariant check: conf=0.99, area=0.0009 → severity={body['severity']}")

    def test_invalid_latitude_returns_422(self, client):
        resp = _submit_report(client, {"latitude": "999"})
        assert resp.status_code == 422

    def test_invalid_confidence_too_high_returns_422(self, client):
        resp = _submit_report(client, {"confidence": "1.5"})
        assert resp.status_code == 422

    def test_missing_image_returns_422(self, client):
        resp = client.post("/api/reports/", data={
            "latitude": "12.0", "longitude": "77.0", "confidence": "0.8",
            "bbox_x": "0.1", "bbox_y": "0.1", "bbox_width": "0.2", "bbox_height": "0.2",
            "image_width": "640", "image_height": "480", "detected_at": "2026-01-01T00:00:00",
        })
        assert resp.status_code == 422

    def test_wrong_image_type_returns_415(self, client):
        files = {"image": ("doc.pdf", b"%PDF-1.4", "application/pdf")}
        data = {
            "latitude": "12.9716", "longitude": "77.5946", "confidence": "0.8",
            "bbox_x": "0.1", "bbox_y": "0.1", "bbox_width": "0.2", "bbox_height": "0.2",
            "image_width": "640", "image_height": "480", "detected_at": "2026-01-01T00:00:00",
        }
        resp = client.post("/api/reports/", files=files, data=data)
        assert resp.status_code == 415

    def test_with_optional_address(self, client):
        resp = _submit_report(client, {"address": "MG Road, Bengaluru, Karnataka"})
        assert resp.status_code == 201
        assert resp.json()["address"] == "MG Road, Bengaluru, Karnataka"


# ── GET /api/reports/ ─────────────────────────────────────────────────────────

class TestListReports:
    def test_list_returns_200(self, client):
        resp = client.get("/api/reports/")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert "total" in body
        assert "items" in body
        assert "page" in body
        assert "pages" in body
        assert isinstance(body["items"], list)
        print(f"    List reports: total={body['total']}, pages={body['pages']}")

    def test_filter_by_severity(self, client):
        resp = client.get("/api/reports/?severity=low")
        assert resp.status_code == 200
        for item in resp.json()["items"]:
            assert item["severity"] == "low"

    def test_filter_by_invalid_severity_returns_422(self, client):
        resp = client.get("/api/reports/?severity=extreme")
        assert resp.status_code == 422

    def test_pagination(self, client):
        resp = client.get("/api/reports/?page=1&page_size=2")
        assert resp.status_code == 200
        body = resp.json()
        assert body["page_size"] == 2
        assert len(body["items"]) <= 2


# ── GET /api/reports/{id} ─────────────────────────────────────────────────────

class TestGetReport:
    def test_get_existing_report(self, client):
        # Create a report first
        create_resp = _submit_report(client)
        assert create_resp.status_code == 201
        report_id = create_resp.json()["id"]

        # Fetch it
        resp = client.get(f"/api/reports/{report_id}")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["id"] == report_id
        assert "status_history" in body
        print(f"    GET /api/reports/{report_id}: OK (history={len(body['status_history'])} entries)")

    def test_get_nonexistent_returns_404(self, client):
        fake_id = str(uuid.uuid4())
        resp = client.get(f"/api/reports/{fake_id}")
        assert resp.status_code == 404

    def test_get_invalid_uuid_returns_422(self, client):
        resp = client.get("/api/reports/not-a-uuid")
        assert resp.status_code == 422


# ── PUT /api/reports/{id}/status ─────────────────────────────────────────────

class TestUpdateStatus:
    def _create_report(self, client) -> str:
        resp = _submit_report(client)
        assert resp.status_code == 201
        return resp.json()["id"]

    def test_put_status_update_to_verified(self, client, auth_headers):
        report_id = self._create_report(client)
        resp = client.put(
            f"/api/reports/{report_id}/status",
            json={"status": "verified", "reason": "Confirmed in the field"},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "verified"
        print(f"    PUT status → verified: OK (id={report_id})")

    def test_patch_status_update_to_assigned(self, client, auth_headers):
        report_id = self._create_report(client)
        resp = client.patch(
            f"/api/reports/{report_id}/status",
            json={"status": "assigned"},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "assigned"

    def test_status_history_is_appended(self, client, auth_headers):
        report_id = self._create_report(client)
        # Make two status changes
        client.put(f"/api/reports/{report_id}/status", json={"status": "verified"}, headers=auth_headers)
        client.put(f"/api/reports/{report_id}/status", json={"status": "assigned"}, headers=auth_headers)

        detail = client.get(f"/api/reports/{report_id}").json()
        history = detail["status_history"]
        assert len(history) >= 2
        statuses = [h["to_status"] for h in history]
        assert "verified" in statuses
        assert "assigned" in statuses
        print(f"    History: {statuses}")

    def test_put_status_without_auth_returns_401(self, client):
        report_id = self._create_report(client)
        resp = client.put(
            f"/api/reports/{report_id}/status",
            json={"status": "verified"},
        )
        assert resp.status_code == 401

    def test_put_invalid_status_returns_422(self, client, auth_headers):
        report_id = self._create_report(client)
        resp = client.put(
            f"/api/reports/{report_id}/status",
            json={"status": "flying_car"},
            headers=auth_headers,
        )
        assert resp.status_code == 422

    def test_put_nonexistent_report_returns_404(self, client, auth_headers):
        resp = client.put(
            f"/api/reports/{uuid.uuid4()}/status",
            json={"status": "verified"},
            headers=auth_headers,
        )
        assert resp.status_code == 404


# ── DELETE /api/reports/{id} ─────────────────────────────────────────────────

class TestDeleteReport:
    def test_delete_existing_report(self, client, auth_headers):
        # Create
        create_resp = _submit_report(client)
        assert create_resp.status_code == 201
        report_id = create_resp.json()["id"]

        # Delete
        del_resp = client.delete(f"/api/reports/{report_id}", headers=auth_headers)
        assert del_resp.status_code == 204, del_resp.text

        # Confirm 404 after delete
        get_resp = client.get(f"/api/reports/{report_id}")
        assert get_resp.status_code == 404
        print(f"    DELETE {report_id}: 204 → GET 404 confirmed")

    def test_delete_nonexistent_returns_404(self, client, auth_headers):
        resp = client.delete(f"/api/reports/{uuid.uuid4()}", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_without_auth_returns_401(self, client):
        create_resp = _submit_report(client)
        report_id = create_resp.json()["id"]
        resp = client.delete(f"/api/reports/{report_id}")
        assert resp.status_code == 401


# ── GET /api/reports/map ──────────────────────────────────────────────────────

class TestMapMarkers:
    def test_map_returns_list(self, client):
        resp = client.get("/api/reports/map")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        print(f"    Map markers: {len(resp.json())} markers")

    def test_map_filter_by_severity(self, client):
        resp = client.get("/api/reports/map?severity=low")
        assert resp.status_code == 200
        for m in resp.json():
            assert m["severity"] == "low"

    def test_map_marker_has_required_fields(self, client):
        # Create one report so we have data
        _submit_report(client)
        resp = client.get("/api/reports/map")
        assert resp.status_code == 200
        if resp.json():
            marker = resp.json()[0]
            required = {"id", "latitude", "longitude", "severity", "priority", "confidence", "status"}
            assert required.issubset(marker.keys()), f"Missing fields: {required - marker.keys()}"


# ── Analytics ─────────────────────────────────────────────────────────────────

class TestAnalytics:
    def test_summary_returns_counts(self, client, auth_headers):
        resp = client.get("/api/analytics/summary", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert "total" in body
        assert "by_severity" in body
        assert "by_status" in body
        assert "by_priority" in body
        print(f"    Analytics summary: total={body['total']}, {body['by_severity']}")

    def test_recent_returns_list(self, client, auth_headers):
        resp = client.get("/api/analytics/recent?limit=5", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


# ── Duplicate detection ───────────────────────────────────────────────────────

class TestDuplicateDetection:
    def test_check_duplicate_endpoint_shape(self, client):
        files = {"image": ("pothole.jpg", _make_jpeg(), "image/jpeg")}
        resp = client.post(
            "/api/v1/reports/check-duplicate",
            files=files,
            data={"latitude": "12.9716", "longitude": "77.5946"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert "possible_duplicate" in body
        assert "similarity" in body
        assert "distance_meters" in body

    def test_same_image_nearby_is_duplicate(self, client):
        img = _make_jpeg(640, 480)
        files = {"image": ("pothole.jpg", img, "image/jpeg")}
        data = {
            "latitude": "12.9716",
            "longitude": "77.5946",
            "confidence": "0.87",
            "bbox_x": "0.30",
            "bbox_y": "0.40",
            "bbox_width": "0.20",
            "bbox_height": "0.15",
            "image_width": "640",
            "image_height": "480",
            "detected_at": "2026-08-13T15:00:00",
        }
        created = client.post("/api/v1/reports/", files=files, data=data)
        assert created.status_code == 201, created.text
        first_id = created.json()["id"]

        files2 = {"image": ("pothole2.jpg", img, "image/jpeg")}
        check = client.post(
            "/api/v1/reports/check-duplicate",
            files=files2,
            data={"latitude": "12.9719", "longitude": "77.5946"},  # ~33 m north
        )
        assert check.status_code == 200, check.text
        body = check.json()
        assert body["possible_duplicate"] is True, body
        assert body["existing_report_id"] == first_id
        assert body["similarity"] >= 70

    def test_admin_duplicate_actions(self, client, auth_headers):
        created = _submit_report(client)
        report_id = created.json()["id"]
        reject = client.put(
            f"/api/v1/reports/{report_id}/duplicate",
            json={"action": "reject", "reason": "unique"},
            headers=auth_headers,
        )
        assert reject.status_code == 200, reject.text
        assert reject.json()["duplicate_status"] == "REJECTED"

        confirm = client.put(
            f"/api/v1/reports/{report_id}/duplicate",
            json={"action": "confirm"},
            headers=auth_headers,
        )
        assert confirm.status_code == 200
        assert confirm.json()["duplicate_status"] == "CONFIRMED"

        bad = client.put(
            f"/api/v1/reports/{report_id}/duplicate",
            json={"action": "nope"},
            headers=auth_headers,
        )
        assert bad.status_code == 400


class TestUsersAndV1Prefix:
    def test_users_list_requires_admin(self, client):
        resp = client.get("/api/v1/users/")
        assert resp.status_code in (401, 403)

    def test_users_list_ok(self, client, auth_headers):
        resp = client.get("/api/v1/users/", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        assert any(u["email"] == "admin@pothole.local" for u in resp.json())

    def test_by_month(self, client, auth_headers):
        resp = client.get("/api/v1/analytics/by-month", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

