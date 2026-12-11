"""
Phase 9 tests: Worker specialization (POTHOLE / WASTE), GPS location tracking,
Haversine nearby ranking, backend assignment/reassignment enforcement,
concurrency workload safety, and Groq worker specialization context.
"""
from __future__ import annotations

import io
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PIL import Image

from conftest import TestingSession
from app.config import Settings
from app.models.pothole_report import PotholeReport, ReportStatus
from app.models.worker import AvailabilityStatus, Worker
from app.models.worker_assignment import AssignmentStatus, WorkerAssignment
from app.services import chatbot_service, worker_service
from app.utils.security import create_access_token, hash_password


def _make_jpeg(color=(80, 90, 100)) -> bytes:
    img = Image.new("RGB", (240, 180), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _create_report(client, auth_headers, *, ctype="POTHOLE", lat=18.5204, lng=73.8567) -> str:
    if ctype == "POTHOLE":
        resp = client.post(
            "/api/v1/reports/",
            files={"image": ("p.jpg", _make_jpeg(), "image/jpeg")},
            data={
                "latitude": str(lat),
                "longitude": str(lng),
                "address": "FC Road Ward 9",
                "confidence": "0.86",
                "bbox_x": "0.2",
                "bbox_y": "0.2",
                "bbox_width": "0.3",
                "bbox_height": "0.3",
                "image_width": "240",
                "image_height": "180",
                "detected_at": datetime.now(timezone.utc).isoformat(),
                "complaint_type": "POTHOLE",
            },
        )
    else:
        resp = client.post(
            "/api/v1/reports/",
            files={"image": ("w.jpg", _make_jpeg((40, 140, 40)), "image/jpeg")},
            data={
                "latitude": str(lat),
                "longitude": str(lng),
                "address": "Market Yard Ward 9",
                "complaint_type": "WASTE",
                "waste_category": "Hazardous",
                "waste_confidence": "0.90",
                "waste_probabilities": json.dumps({
                    "Hazardous": 0.90,
                    "Non-Recyclable": 0.04,
                    "Organic": 0.03,
                    "Recyclable": 0.03,
                }),
                "waste_manual_override": "false",
            },
        )
    assert resp.status_code == 201, resp.text
    rid = resp.json()["id"]
    v = client.put(f"/api/v1/reports/{rid}/status", json={"status": "verified"}, headers=auth_headers)
    assert v.status_code == 200, v.text
    return rid


def _create_and_login_worker(
    client,
    auth_headers,
    *,
    worker_type: str = "POTHOLE",
    lat: float | None = None,
    lng: float | None = None,
    max_workload: int = 5,
):
    code = f"WRK-P9-{worker_type[0]}-{uuid.uuid4().hex[:5].upper()}"
    resp = client.post(
        "/api/v1/workers/",
        json={
            "worker_id": code,
            "full_name": f"{worker_type} Worker {code[-4:]}",
            "mobile": "9876543210",
            "email": f"{code.lower()}@test.com",
            "password": "Worker@123",
            "area": "Pune Central",
            "worker_type": worker_type,
            "max_workload": max_workload,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    w = resp.json()

    login = client.post(
        "/api/v1/auth/worker-login",
        data={"username": code, "password": "Worker@123"},
    )
    assert login.status_code == 200, login.text
    w_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    if lat is not None and lng is not None:
        loc = client.post(
            "/api/v1/workers/location",
            json={"latitude": lat, "longitude": lng, "accuracy_m": 12.0},
            headers=w_headers,
        )
        assert loc.status_code == 200, loc.text

    return w, w_headers


class TestHaversineAndMigration:
    def test_haversine_known_coordinates(self):
        assert worker_service.haversine_km(18.5204, 73.8567, 18.5204, 73.8567) == pytest.approx(0.0, abs=1e-6)
        # Pune to Mumbai (~118-121 km straight-line)
        pune_mumbai = worker_service.haversine_km(18.5204, 73.8567, 19.0760, 72.8777)
        assert 115.0 < pune_mumbai < 125.0
        # ~2.00 km north along same longitude
        two_km = worker_service.haversine_km(18.5204, 73.8567, 18.5384, 73.8567)
        assert 1.95 <= two_km <= 2.05

    def test_unclassified_existing_worker_excluded_and_preserved(self, client, auth_headers):
        db = TestingSession()
        wid = uuid.uuid4()
        code = f"WRK-LEGACY-{uuid.uuid4().hex[:5]}"
        try:
            db.add(
                Worker(
                    id=wid,
                    worker_id=code,
                    full_name="Mixed Legacy Worker",
                    mobile="9111222333",
                    email=f"{code.lower()}@test.com",
                    password_hash=hash_password("Pass@123"),
                    area="Old Ward",
                    worker_type=None,
                    latitude=18.5204,
                    longitude=73.8567,
                    location_updated_at=datetime.now(timezone.utc),
                    is_active=True,
                )
            )
            db.commit()
        finally:
            db.close()

        rid = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.5204, lng=73.8567)
        nearby = client.get(f"/api/v1/workers/nearby/{rid}", headers=auth_headers).json()
        assert all(w["id"] != str(wid) for w in nearby["workers"])

        bad_assign = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid, "worker_id": str(wid)},
            headers=auth_headers,
        )
        assert bad_assign.status_code == 400
        assert "Unclassified" in bad_assign.json()["detail"]


class TestSpecializationAndLocationSecurity:
    def test_worker_cannot_modify_own_specialization_or_other_location(self, client, auth_headers):
        w1, w1_h = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.5204, lng=73.8567)
        w2, w2_h = _create_and_login_worker(client, auth_headers, worker_type="WASTE", lat=18.5210, lng=73.8570)

        # Worker cannot hit admin update endpoint to change specialization
        r_spec = client.put(
            f"/api/v1/workers/{w1['id']}",
            json={"worker_type": "WASTE"},
            headers=w1_h,
        )
        assert r_spec.status_code in (401, 403)

        # Extra worker_id in location payload is rejected (extra="forbid")
        r_spoof = client.post(
            "/api/v1/workers/location",
            json={"latitude": 19.0, "longitude": 72.8, "worker_id": w2["id"]},
            headers=w1_h,
        )
        assert r_spoof.status_code == 422

        # Citizen cannot post to worker GPS endpoint
        c_tok = create_access_token({"sub": str(uuid.uuid4()), "role": "user"})
        r_cit = client.post(
            "/api/v1/workers/location",
            json={"latitude": 18.52, "longitude": 73.85},
            headers={"Authorization": f"Bearer {c_tok}"},
        )
        assert r_cit.status_code in (401, 403)

        # Worker 2 coordinates unchanged
        w2_after = client.get(f"/api/v1/workers/{w2['id']}", headers=auth_headers).json()
        assert w2_after["latitude"] == pytest.approx(18.5210, abs=1e-4)

    def test_location_coordinate_validation_and_logout_stops_eligibility(self, client, auth_headers):
        w1, w1_h = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.5204, lng=73.8567)

        assert client.post("/api/v1/workers/location", json={"latitude": 0.0, "longitude": 0.0}, headers=w1_h).status_code == 422
        assert client.post("/api/v1/workers/location", json={"latitude": 91.0, "longitude": 73.85}, headers=w1_h).status_code == 422
        assert client.post("/api/v1/workers/location", json={"latitude": 18.5, "longitude": 181.0}, headers=w1_h).status_code == 422

        rid = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.5204, lng=73.8567)
        # Logout marks worker offline -> excluded cleanly
        assert client.post("/api/v1/auth/worker-logout", headers=w1_h).status_code == 200
        nearby = client.get(f"/api/v1/workers/nearby/{rid}", headers=auth_headers).json()
        assert all(w["id"] != w1["id"] for w in nearby["workers"])


class TestNearbyMatchingAndEnforcement:
    def test_specialization_distance_sorting_and_freshness_top10(self, client, auth_headers):
        # Distinct reference cluster (18.7204, 73.9567) isolated from other test cases
        rid_pothole = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.7204, lng=73.9567)
        rid_waste = _create_report(client, auth_headers, ctype="WASTE", lat=18.7204, lng=73.9567)

        # POTHOLE near (~1 km)
        p_near, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.7294, lng=73.9567)
        # POTHOLE mid (~3.5 km)
        p_mid, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.7519, lng=73.9567)
        # POTHOLE ~7 km
        p_far, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.7834, lng=73.9567)
        # POTHOLE beyond 10 km (~15 km) - included when < 10 eligible workers exist
        p_over10, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.8554, lng=73.9567)
        # POTHOLE no GPS coordinates
        p_nogps, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=None, lng=None)
        # POTHOLE stale GPS (> 120s old)
        p_stale, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.7205, lng=73.9568)
        db = TestingSession()
        try:
            st_row = db.query(Worker).filter(Worker.id == uuid.UUID(p_stale["id"])).first()
            st_row.location_updated_at = datetime.now(timezone.utc) - timedelta(seconds=300)
            db.commit()
        finally:
            db.close()

        # WASTE near (~0.5 km)
        w_near, _ = _create_and_login_worker(client, auth_headers, worker_type="WASTE", lat=18.7249, lng=73.9567)

        # Top 10 nearby for POTHOLE (no radius cutoff): returns all 4 eligible POTHOLE workers sorted asc
        res = client.get(f"/api/v1/workers/nearby/{rid_pothole}", headers=auth_headers)
        assert res.status_code == 200
        body = res.json()
        assert body["complaint_type"] == "POTHOLE"
        assert body["max_workers"] == 10
        assert body["total_eligible"] >= 4
        ids = [w["id"] for w in body["workers"]]
        ranks = [w["rank"] for w in body["workers"]]
        assert ranks == list(range(1, len(body["workers"]) + 1))
        assert ids[:4] == [p_near["id"], p_mid["id"], p_far["id"], p_over10["id"]]
        assert p_over10["id"] in ids
        assert p_nogps["id"] not in ids
        assert p_stale["id"] not in ids
        assert w_near["id"] not in ids

        # WASTE complaint lists ONLY WASTE worker
        res_w = client.get(f"/api/v1/workers/nearby/{rid_waste}", headers=auth_headers).json()
        w_ids = [w["id"] for w in res_w["workers"]]
        assert w_near["id"] in w_ids
        assert p_near["id"] not in w_ids

        # Direct API assignment to incompatible worker rejected
        assert client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_pothole, "worker_id": w_near["id"]},
            headers=auth_headers,
        ).status_code == 400

        # Direct API assignment to stale-location worker rejected
        assert client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_pothole, "worker_id": p_stale["id"]},
            headers=auth_headers,
        ).status_code == 400

        # Valid assignment without radius succeeds -> reassign to incompatible worker rejected -> reassign to p_mid succeeds
        ok_a = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_pothole, "worker_id": p_near["id"]},
            headers=auth_headers,
        )
        assert ok_a.status_code == 201, ok_a.text
        asg_id = ok_a.json()["assignment_id"]

        # Specialization change while p_near has active POTHOLE assignment rejected
        assert client.put(
            f"/api/v1/workers/{p_near['id']}",
            json={"worker_type": "WASTE"},
            headers=auth_headers,
        ).status_code == 409

        # Reassignment to WASTE worker rejected while p_near keeps its active assignment intact
        assert client.post(
            f"/api/v1/assignments/reassign/{rid_pothole}",
            json={"new_worker_id": w_near["id"]},
            headers=auth_headers,
        ).status_code == 400

        # Reassignment without radius to eligible p_mid succeeds cleanly
        ok_r = client.post(
            f"/api/v1/assignments/reassign/{rid_pothole}",
            json={"new_worker_id": p_mid["id"], "reason": "Closer backup"},
            headers=auth_headers,
        )
        assert ok_r.status_code == 200, ok_r.text
        new_asg_id = ok_r.json()["assignment_id"]
        assert new_asg_id != asg_id

    def test_top10_cap_workload_tiebreak_and_outside_top10_rejection(self, client, auth_headers):
        # Clean all existing POTHOLE workers' GPS or use a remote coordinate cluster (28.5000, 77.5000)
        # where only this test's workers are nearest; assign existing test workers to clean cluster far away.
        # Better: check distance against (28.5000, 77.5000) — all prior test workers are >1000 km away,
        # so creating 12 workers near (28.5000, 77.5000) guarantees these 12 are the closest 12!
        base_lat, base_lng = 28.5000, 77.5000
        rid_top = _create_report(client, auth_headers, ctype="POTHOLE", lat=base_lat, lng=base_lng)
        rid_busy = _create_report(client, auth_headers, ctype="POTHOLE", lat=28.5010, lng=77.5010)

        # Two equal-distance workers (~0.55 km); w_busy gets 1 active job so w_free must sort ahead
        w_free, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=28.5050, lng=base_lng)
        w_busy, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=28.5050, lng=base_lng)
        res_busy = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_busy, "worker_id": w_busy["id"]},
            headers=auth_headers,
        )
        assert res_busy.status_code == 201, res_busy.text
        # Keep w_busy marked available for a 2nd concurrent job (< max_workload=5) to test workload tie-break
        db = TestingSession()
        try:
            db.query(Worker).filter(Worker.id == uuid.UUID(w_busy["id"])).update(
                {"availability_status": AvailabilityStatus.available}
            )
            db.commit()
        finally:
            db.close()

        # Eight more close workers (~1.1 km to ~5.0 km) -> 10 total close workers
        for i in range(1, 9):
            _create_and_login_worker(
                client, auth_headers, worker_type="POTHOLE", lat=base_lat + 0.01 * i, lng=base_lng
            )

        # Two workers ranked 11th and 12th (~12 km and ~15 km away from base, still far closer than 18.x cluster)
        w_11, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=base_lat + 0.11, lng=base_lng)
        w_12, _ = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=base_lat + 0.14, lng=base_lng)

        res = client.get(f"/api/v1/workers/nearby/{rid_top}", headers=auth_headers)
        assert res.status_code == 200
        body = res.json()
        assert body["max_workers"] == 10
        assert body["total_eligible"] >= 12
        returned = body["workers"]
        assert len(returned) == 10
        assert [w["rank"] for w in returned] == list(range(1, 11))
        # Monotonic sort by (distance_km asc, active_jobs asc)
        for prev, curr in zip(returned, returned[1:]):
            assert (prev["distance_km"], prev["active_jobs"]) <= (curr["distance_km"], curr["active_jobs"])
        # Equal-distance tie-breaker: w_free (0 active) before w_busy (1 active)
        returned_ids = [w["id"] for w in returned]
        assert returned_ids.index(w_free["id"]) < returned_ids.index(w_busy["id"])
        # 11th and 12th workers must NOT be in Top 10
        assert w_11["id"] not in returned_ids
        assert w_12["id"] not in returned_ids

        # Direct API assignment of 11th worker (eligible overall, outside Top 10) rejected with 400
        rej_11 = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_top, "worker_id": w_11["id"]},
            headers=auth_headers,
        )
        assert rej_11.status_code == 400
        assert "top 10" in rej_11.json()["detail"].lower()

        # Assign rank #1 succeeds, then reassigning to rank #12 rejected with 400
        ok_top1 = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid_top, "worker_id": w_free["id"]},
            headers=auth_headers,
        )
        assert ok_top1.status_code == 201, ok_top1.text
        rej_12 = client.post(
            f"/api/v1/assignments/reassign/{rid_top}",
            json={"new_worker_id": w_12["id"]},
            headers=auth_headers,
        )
        assert rej_12.status_code == 400
        assert "top 10" in rej_12.json()["detail"].lower()

    def test_no_eligible_worker_clear_message(self, client, auth_headers):
        # Empty/unmatched specialization when no online eligible worker exists: mark existing WASTE workers offline first
        db = TestingSession()
        try:
            db.query(Worker).filter(Worker.worker_type == "WASTE").update({"presence_status": "offline"})
            db.commit()
        finally:
            db.close()

        rid = _create_report(client, auth_headers, ctype="WASTE", lat=-15.123, lng=60.456)
        res = client.get(f"/api/v1/workers/nearby/{rid}", headers=auth_headers)
        assert res.status_code == 200
        body = res.json()
        assert body["total_eligible"] == 0
        assert body["workers"] == []
        assert "radius" not in body["message"].lower()
        assert "1 km" not in body["message"].lower()
        assert "no eligible waste workers" in body["message"].lower()

    def test_existing_active_assignment_completable_even_after_logout_or_move(self, client, auth_headers):
        rid = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.5204, lng=73.8567)
        p_w, p_h = _create_and_login_worker(client, auth_headers, worker_type="POTHOLE", lat=18.5204, lng=73.8567)
        asg = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": rid, "worker_id": p_w["id"]},
            headers=auth_headers,
        )
        assert asg.status_code == 201
        asg_id = asg.json()["assignment_id"]

        # Worker moves 50 km away and logs out / logs back in elsewhere
        assert client.post(
            "/api/v1/workers/location",
            json={"latitude": 19.0, "longitude": 73.8567},
            headers=p_h,
        ).status_code == 200

        # Worker can STILL start and complete their existing assignment
        assert client.patch(f"/api/v1/assignments/{asg_id}/start", headers=p_h).status_code == 200
        comp = client.post(
            f"/api/v1/assignments/{asg_id}/complete",
            headers=p_h,
            files={"after_image": ("done.jpg", _make_jpeg((40, 180, 40)), "image/jpeg")},
            data={"completion_notes": "Done despite relocating"},
        )
        assert comp.status_code == 200
        assert client.patch(f"/api/v1/assignments/{asg_id}/approve", headers=auth_headers).status_code == 200

    def test_workload_limit_enforced_across_back_to_back_assignments(self, client, auth_headers):
        r1 = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.5204, lng=73.8567)
        r2 = _create_report(client, auth_headers, ctype="POTHOLE", lat=18.5205, lng=73.8568)
        w1, _ = _create_and_login_worker(
            client, auth_headers, worker_type="POTHOLE", lat=18.5204, lng=73.8567, max_workload=1
        )

        first = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": r1, "worker_id": w1["id"]},
            headers=auth_headers,
        )
        second = client.post(
            "/api/v1/assignments/",
            json={"complaint_id": r2, "worker_id": w1["id"]},
            headers=auth_headers,
        )
        assert first.status_code == 201, first.text
        assert second.status_code in (400, 409)
        assert "not available" in second.json()["detail"].lower()


class TestPhase9ChatbotWorkerContext:
    def test_worker_chatbot_includes_specialization_and_hides_gps(self, client, auth_headers, monkeypatch):
        w1, w1_h = _create_and_login_worker(client, auth_headers, worker_type="WASTE", lat=18.520412, lng=73.856743)
        capture = {"calls": []}
        monkeypatch.setattr(
            chatbot_service,
            "get_settings",
            lambda: Settings(groq_api_key="gsk_test_key", groq_model="openai/gpt-oss-120b"),
        )
        monkeypatch.setattr(
            chatbot_service,
            "_get_groq_client",
            lambda cfg: SimpleNamespace(
                chat=SimpleNamespace(
                    completions=SimpleNamespace(
                        create=lambda **kw: (
                            capture["calls"].append(kw),
                            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Waste Crew summary"))]),
                        )[1]
                    )
                )
            ),
        )

        res = client.post(
            "/api/v1/chatbot/chat",
            headers=w1_h,
            json={"message": "What is my specialization?", "conversation_history": []},
        )
        assert res.status_code == 200
        sys_prompt = capture["calls"][0]["messages"][0]["content"]
        assert "WASTE (Waste Worker / Waste Management)" in sys_prompt
        assert "18.520412" not in sys_prompt
        assert "73.856743" not in sys_prompt
