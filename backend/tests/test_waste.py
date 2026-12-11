"""
Phase 1 tests for Waste Classification & Multi-Domain Complaint Support.

Covers:
  - Waste Keras model loading and exact 4-class order
  - RGB, grayscale (L), and RGBA image preprocessing and prediction
  - Invalid MIME type, empty file, and corrupted image error handling
  - Low-confidence prediction flagging
  - Waste complaint submission & validation on POST /api/v1/reports/
  - Filtering by complaint_type and waste_category on list & map endpoints
  - Pothole analytics isolation (waste complaints never counted as potholes)
  - Cross-type duplicate isolation (pothole <-> waste never cross-match)
  - Worker assignment compatibility for waste complaints
  - Existing pothole complaint submission backward compatibility
"""
import io
import json
import uuid

import pytest
from PIL import Image

from app.config import get_settings
from app.services import waste_inference


def _make_img(mode: str = "RGB", fmt: str = "PNG", size=(240, 180), color=(40, 140, 60)) -> bytes:
    img = Image.new(mode, size, color=color if mode != "L" else 128)
    buf = io.BytesIO()
    if fmt == "JPEG" and mode != "RGB":
        img = img.convert("RGB")
    img.save(buf, format=fmt)
    return buf.getvalue()


class TestWasteModelAndPredict:
    def test_model_loads_with_exact_four_classes(self):
        loaded = waste_inference.load_waste_model()
        assert loaded is True
        info = waste_inference.get_waste_model_info()
        assert info["loaded"] is True
        assert info["classes"] == [
            "Hazardous",
            "Non-Recyclable",
            "Organic",
            "Recyclable",
        ]
        assert info["input_size"] == [224, 224]

    @pytest.mark.parametrize("mode,fmt,mime", [
        ("RGB", "JPEG", "image/jpeg"),
        ("RGBA", "PNG", "image/png"),
        ("L", "PNG", "image/png"),
    ])
    def test_predict_rgb_rgba_grayscale(self, client, mode, fmt, mime):
        img_bytes = _make_img(mode=mode, fmt=fmt, size=(320, 240))
        resp = client.post(
            "/api/v1/waste/predict",
            files={"image": (f"sample.{fmt.lower()}", img_bytes, mime)},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["predicted_class"] in waste_inference.WASTE_CLASSES
        assert set(body["probabilities"].keys()) == set(waste_inference.WASTE_CLASSES)
        assert 0.0 <= body["confidence"] <= 1.0
        assert abs(sum(body["probabilities"].values()) - 1.0) < 0.01
        assert body["image_width"] == 320
        assert body["image_height"] == 240
        assert isinstance(body["low_confidence"], bool)

    def test_predict_corrupted_image_returns_422(self, client):
        resp = client.post(
            "/api/v1/waste/predict",
            files={"image": ("broken.jpg", b"not-a-real-jpeg-image", "image/jpeg")},
        )
        assert resp.status_code == 422

    def test_predict_empty_image_returns_422(self, client):
        resp = client.post(
            "/api/v1/waste/predict",
            files={"image": ("empty.jpg", b"", "image/jpeg")},
        )
        assert resp.status_code == 422

    def test_predict_invalid_mime_returns_415(self, client):
        resp = client.post(
            "/api/v1/waste/predict",
            files={"image": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
        )
        assert resp.status_code == 415

    def test_low_confidence_flag_triggered_below_threshold(self, client, monkeypatch):
        settings = get_settings()
        monkeypatch.setattr(settings, "waste_confidence_threshold", 0.999999)
        img_bytes = _make_img(mode="RGB", fmt="JPEG", color=(128, 128, 128))
        resp = client.post(
            "/api/v1/waste/predict",
            files={"image": ("uncertain.jpg", img_bytes, "image/jpeg")},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["confidence"] < 0.999999
        assert body["low_confidence"] is True
        assert body["confidence_threshold"] == pytest.approx(0.999999)


class TestWasteComplaintsAndIsolation:
    def _submit_waste(self, client, category: str = "Hazardous", overrides: dict = None, img: bytes = None):
        image_bytes = img or _make_img(mode="RGB", fmt="JPEG", color=(20, 80, 180))
        probs = json.dumps({
            "Hazardous": 0.91 if category == "Hazardous" else 0.03,
            "Non-Recyclable": 0.91 if category == "Non-Recyclable" else 0.03,
            "Organic": 0.91 if category == "Organic" else 0.03,
            "Recyclable": 0.91 if category == "Recyclable" else 0.03,
        })
        data = {
            "latitude": "12.9352",
            "longitude": "77.6245",
            "address": "Waste Collection Zone A",
            "complaint_type": "WASTE",
            "waste_category": category,
            "waste_confidence": "0.91",
            "waste_probabilities": probs,
            "waste_manual_override": "false",
            **(overrides or {}),
        }
        return client.post(
            "/api/v1/reports/",
            files={"image": ("waste.jpg", image_bytes, "image/jpeg")},
            data=data,
        )

    def test_create_waste_report_and_filter(self, client):
        resp = self._submit_waste(
            client,
            category="Organic",
            overrides={"waste_manual_override": "true", "waste_confidence": "0.42"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["complaint_type"] == "WASTE"
        assert body["waste_category"] == "Organic"
        assert body["waste_confidence"] == pytest.approx(0.42)
        assert body["waste_manual_override"] is True
        assert body["severity"] == "low"
        assert body["priority"] == "low"

        # Filter list by complaint_type & waste_category
        list_waste = client.get("/api/v1/reports/?complaint_type=WASTE&waste_category=Organic")
        assert list_waste.status_code == 200
        ids = [item["id"] for item in list_waste.json()["items"]]
        assert body["id"] in ids
        for item in list_waste.json()["items"]:
            assert item["complaint_type"] == "WASTE"
            assert item["waste_category"] == "Organic"

        # Map endpoint supports complaint_type & waste_category filtering
        map_waste = client.get("/api/v1/reports/map?complaint_type=WASTE")
        assert map_waste.status_code == 200
        assert any(m["id"] == body["id"] and m["complaint_type"] == "WASTE" for m in map_waste.json())

    def test_invalid_waste_category_returns_422(self, client):
        resp = self._submit_waste(client, category="E-Waste-Invalid")
        assert resp.status_code == 422

    def test_pothole_analytics_exclude_waste_complaints(self, client, auth_headers):
        before = client.get("/api/v1/analytics/summary", headers=auth_headers).json()
        before_recent = client.get("/api/v1/analytics/recent?limit=50", headers=auth_headers).json()

        created = self._submit_waste(client, category="Hazardous")
        assert created.status_code == 201
        waste_id = created.json()["id"]

        after = client.get("/api/v1/analytics/summary", headers=auth_headers).json()
        # Main pothole counters must NOT increase when a WASTE complaint is created
        assert after["total"] == before["total"]
        assert after["by_severity"]["high"] == before["by_severity"]["high"]
        # Additive waste summary MUST reflect the new waste complaint
        assert after["by_complaint_type"]["WASTE"] == before["by_complaint_type"]["WASTE"] + 1
        assert after["waste"]["total"] == before["waste"]["total"] + 1
        assert after["waste"]["by_category"]["Hazardous"] == before["waste"]["by_category"]["Hazardous"] + 1

        # Default /analytics/recent (POTHOLE scope) must not contain the waste ID
        after_recent = client.get("/api/v1/analytics/recent?limit=50", headers=auth_headers).json()
        assert all(r["id"] != waste_id for r in after_recent)
        assert len(after_recent) == len(before_recent) or all(r["complaint_type"] == "POTHOLE" for r in after_recent)

        # Explicit WASTE scope DOES return it
        waste_recent = client.get("/api/v1/analytics/recent?limit=50&complaint_type=WASTE", headers=auth_headers).json()
        assert any(r["id"] == waste_id and r["waste_category"] == "Hazardous" for r in waste_recent)

    def test_cross_type_duplicate_detection_is_isolated(self, client):
        shared_img = _make_img(mode="RGB", fmt="JPEG", size=(300, 300), color=(90, 200, 110))
        lat, lng = "13.0123", "77.5511"

        # Submit a WASTE complaint at (lat, lng) with shared_img
        waste_resp = client.post(
            "/api/v1/reports/",
            files={"image": ("waste_shared.jpg", shared_img, "image/jpeg")},
            data={
                "latitude": lat,
                "longitude": lng,
                "complaint_type": "WASTE",
                "waste_category": "Recyclable",
                "waste_confidence": "0.88",
            },
        )
        assert waste_resp.status_code == 201, waste_resp.text
        waste_id = waste_resp.json()["id"]

        # Same image & location checked as POTHOLE must NOT match the WASTE report
        dup_as_pothole = client.post(
            "/api/v1/reports/check-duplicate",
            files={"image": ("pothole_same.jpg", shared_img, "image/jpeg")},
            data={"latitude": lat, "longitude": lng, "complaint_type": "POTHOLE"},
        )
        assert dup_as_pothole.status_code == 200
        if dup_as_pothole.json()["possible_duplicate"]:
            assert dup_as_pothole.json()["existing_report_id"] != waste_id

        # Same image & location checked as WASTE DOES match the WASTE report
        dup_as_waste = client.post(
            "/api/v1/reports/check-duplicate",
            files={"image": ("waste_same.jpg", shared_img, "image/jpeg")},
            data={"latitude": lat, "longitude": lng, "complaint_type": "WASTE"},
        )
        assert dup_as_waste.status_code == 200
        assert dup_as_waste.json()["possible_duplicate"] is True
        assert dup_as_waste.json()["existing_report_id"] == waste_id

    def test_worker_assignment_on_waste_complaint(self, client, auth_headers):
        # 1. Create and verify a WASTE complaint
        created = self._submit_waste(client, category="Non-Recyclable")
        assert created.status_code == 201
        report_id = created.json()["id"]
        assert created.json()["severity"] == "medium"

        v = client.put(
            f"/api/v1/reports/{report_id}/status",
            json={"status": "verified"},
            headers=auth_headers,
        )
        assert v.status_code == 200

        # 2. Create a specialized WASTE worker, log in to update GPS at report location, & assign
        worker_code = f"WRK-W-{uuid.uuid4().hex[:6]}"
        w_resp = client.post(
            "/api/v1/workers/",
            json={
                "worker_id": worker_code,
                "full_name": "Waste Crew Worker",
                "mobile": "9998887776",
                "email": f"{worker_code.lower()}@test.com",
                "password": "Worker@1234",
                "area": "Zone A",
                "worker_type": "WASTE",
            },
            headers=auth_headers,
        )
        assert w_resp.status_code == 201, w_resp.text
        worker_uuid = w_resp.json()["id"]

        login_resp = client.post(
            "/api/v1/auth/worker-login",
            data={"username": worker_code, "password": "Worker@1234"},
        )
        assert login_resp.status_code == 200, login_resp.text
        worker_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        loc_resp = client.post(
            "/api/v1/workers/location",
            json={"latitude": 12.9352, "longitude": 77.6245, "accuracy_m": 10.0},
            headers=worker_headers,
        )
        assert loc_resp.status_code == 200, loc_resp.text

        assign_resp = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": report_id, "worker_id": worker_uuid},
            headers=auth_headers,
        )
        assert assign_resp.status_code in (200, 201), assign_resp.text
        assignment_id = assign_resp.json()["assignment_id"]

        # 3. Confirm waste metadata in /assignments/my & detail
        my_resp = client.get("/api/v1/assignments/my", headers=worker_headers)
        assert my_resp.status_code == 200
        match = [a for a in my_resp.json() if a["complaint_id"] == report_id]
        assert len(match) == 1
        assert match[0]["report"]["complaint_type"] == "WASTE"
        assert match[0]["report"]["waste_category"] == "Non-Recyclable"

        detail_resp = client.get(f"/api/v1/assignments/{assignment_id}/detail", headers=worker_headers)
        assert detail_resp.status_code == 200
        assert detail_resp.json()["report"]["complaint_type"] == "WASTE"
        assert detail_resp.json()["report"]["waste_category"] == "Non-Recyclable"
        assert "Waste Category: Non-Recyclable" in detail_resp.json()["report"]["measurement_summary"]

    def test_pothole_missing_bbox_still_rejected(self, client):
        resp = client.post(
            "/api/v1/reports/",
            files={"image": ("pothole.jpg", _make_img(fmt="JPEG"), "image/jpeg")},
            data={
                "latitude": "12.9716",
                "longitude": "77.5946",
                "complaint_type": "POTHOLE",
            },
        )
        assert resp.status_code == 422
