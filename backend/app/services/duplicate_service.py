"""
Duplicate detection for pothole reports.

A match is a POSSIBLE DUPLICATE when any of these hold:
  1. Near-identical photo (similarity >= 92%) — GPS may be noisy or missing
  2. Same area + similar photo (distance <= 80 m AND similarity >= 70%)
  3. Nearby + very similar (distance <= 200 m AND similarity >= 85%)

Hashes:
  Stored as "phash|dhash" (16 hex chars each). Legacy single pHash values
  still compare correctly.
"""
import io
import math
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

# Phone GPS is often 10–50 m off; 20 m was too strict and skipped real dupes.
NEAR_DISTANCE_M = 80.0
FAR_DISTANCE_M = 200.0
NEAR_SIMILARITY_PCT = 70.0
FAR_SIMILARITY_PCT = 85.0
# Lowered from 92 → 80: phone JPEG compression reduces pHash similarity by ~10–15%,
# so identical photos taken from the same spot often score 80–88% after re-encode.
EXACT_SIMILARITY_PCT = 80.0

# ~0.005° latitude ≈ 555 m — pre-filter before Haversine
LAT_LNG_DELTA = 0.005
RECENT_FALLBACK_LIMIT = 250

# Treat coordinates within this delta of 0,0 as "no GPS" (Null Island)
_NULL_ISLAND_DELTA = 0.01


@dataclass
class DuplicateMatch:
    """Result when a possible duplicate is found."""
    possible_duplicate: bool
    existing_report_id: Optional[UUID]
    existing_report_status: Optional[str]
    existing_image_url: Optional[str]
    similarity: float
    distance_meters: float


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    R = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _open_rgb(image_bytes: bytes):
    from PIL import Image
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img.thumbnail((512, 512))
    return img


def compute_phash(image_bytes: bytes) -> Optional[str]:
    """
    Perceptual + difference hash, joined with '|'.
    Dual hashes survive JPEG recompression better than pHash alone.
    """
    try:
        import imagehash
        img = _open_rgb(image_bytes)
        ph = str(imagehash.phash(img, hash_size=8))
        dh = str(imagehash.dhash(img, hash_size=8))
        return f"{ph}|{dh}"
    except ImportError:
        log.warning("imagehash not installed — duplicate check disabled")
        return None
    except Exception as exc:
        log.warning("Hash computation failed: %s", exc)
        return None


def _pair_similarity(hex1: str, hex2: str) -> float:
    try:
        import imagehash
        h1 = imagehash.hex_to_hash(hex1)
        h2 = imagehash.hex_to_hash(hex2)
        hamming = int(h1 - h2)
        total = max(1, len(h1.hash.flatten()))
        return float(max(0.0, (1.0 - hamming / total) * 100.0))
    except Exception:
        return 0.0


def phash_similarity(hash1: str, hash2: str) -> float:
    """Similarity 0–100. Uses max of pHash / dHash when both are stored."""
    if not hash1 or not hash2:
        return 0.0
    parts1 = [p for p in str(hash1).split("|") if p]
    parts2 = [p for p in str(hash2).split("|") if p]
    scores = [_pair_similarity(parts1[0], parts2[0])]
    if len(parts1) > 1 and len(parts2) > 1:
        scores.append(_pair_similarity(parts1[1], parts2[1]))
    return max(scores)


def is_duplicate_match(similarity: float, distance_meters: float) -> bool:
    """Shared match rule used by search and tests."""
    if similarity >= EXACT_SIMILARITY_PCT:
        return True
    if distance_meters <= NEAR_DISTANCE_M and similarity >= NEAR_SIMILARITY_PCT:
        return True
    if distance_meters <= FAR_DISTANCE_M and similarity >= FAR_SIMILARITY_PCT:
        return True
    return False


def _resolve_image_path(image_url: Optional[str]) -> Optional[Path]:
    if not image_url:
        return None
    from app.config import get_settings
    name = Path(str(image_url).split("?")[0]).name
    if not name:
        return None
    settings = get_settings()
    roots = [
        Path(settings.upload_dir),
        Path("uploads"),
        Path(__file__).resolve().parents[2] / "uploads",
    ]
    for root in roots:
        path = root / name
        if path.is_file():
            return path
    return None


def hash_for_report(report) -> Optional[str]:
    """Return stored hash, or compute it from the file on disk (and cache on the ORM object)."""
    if report.image_hash:
        return report.image_hash
    path = _resolve_image_path(getattr(report, "image_url", None))
    if path is None:
        return None
    try:
        computed = compute_phash(path.read_bytes())
    except Exception as exc:
        log.warning("Could not hash stored image %s: %s", path, exc)
        return None
    if computed:
        report.image_hash = computed
        log.info("Backfilled image_hash for report %s", str(report.id)[:8])
    return computed


def _is_null_island(lat: float, lon: float) -> bool:
    """True when coordinates are missing / default (0, 0 ± delta)."""
    return abs(lat) < _NULL_ISLAND_DELTA and abs(lon) < _NULL_ISLAND_DELTA


def find_candidate_reports(
    db: Session,
    lat: float,
    lon: float,
    complaint_type: str = "POTHOLE",
) -> list:
    """
    Nearby GPS pre-filter plus recent reports (covers GPS drift / missing hashes),
    strictly scoped to the same complaint_type ('POTHOLE' or 'WASTE').
    When lat/lon are near (0, 0) — i.e. GPS was unavailable — skip the GPS filter
    entirely and rely only on the recent-fallback list so image-hash alone decides.
    """
    from app.models.pothole_report import PotholeReport

    normalized_type = (complaint_type or "POTHOLE").strip().upper()
    nearby = []
    if not _is_null_island(lat, lon):
        nearby = (
            db.query(PotholeReport)
            .filter(
                PotholeReport.complaint_type == normalized_type,
                PotholeReport.latitude.between(lat - LAT_LNG_DELTA, lat + LAT_LNG_DELTA),
                PotholeReport.longitude.between(lon - LAT_LNG_DELTA, lon + LAT_LNG_DELTA),
            )
            .order_by(PotholeReport.created_at.desc())
            .limit(80)
            .all()
        )
    recent = (
        db.query(PotholeReport)
        .filter(PotholeReport.complaint_type == normalized_type)
        .order_by(PotholeReport.created_at.desc())
        .limit(RECENT_FALLBACK_LIMIT)
        .all()
    )
    seen = set()
    merged = []
    for row in nearby + recent:
        if row.id in seen:
            continue
        seen.add(row.id)
        merged.append(row)
    return merged


def check_duplicate(
    db: Session,
    image_bytes: bytes,
    lat: float,
    lon: float,
    complaint_type: str = "POTHOLE",
) -> DuplicateMatch:
    from app.models.pothole_report import PotholeReport

    no_dup = DuplicateMatch(
        possible_duplicate=False,
        existing_report_id=None,
        existing_report_status=None,
        existing_image_url=None,
        similarity=0.0,
        distance_meters=0.0,
    )

    new_hash = compute_phash(image_bytes)
    if new_hash is None:
        log.warning("check_duplicate: could not hash image; skipping")
        return no_dup

    candidates: list[PotholeReport] = find_candidate_reports(db, lat, lon, complaint_type=complaint_type)
    if not candidates:
        log.info("check_duplicate: no candidate reports in database")
        return no_dup

    best_match: Optional[DuplicateMatch] = None
    best_score = -1.0
    hashed = 0

    for report in candidates:
        stored_hash = hash_for_report(report)
        if not stored_hash:
            continue
        hashed += 1

        # When either side has no GPS fix, distance is irrelevant — use 0 so
        # only similarity decides. This handles submissions from phones on mobile
        # data where GPS wasn't available at report time.
        if _is_null_island(lat, lon) or _is_null_island(
                report.latitude or 0.0, report.longitude or 0.0
        ):
            dist = 0.0
        else:
            dist = haversine_distance(lat, lon, report.latitude, report.longitude)
        sim = phash_similarity(new_hash, stored_hash)
        log.info(
            "dup candidate %s dist=%.1fm sim=%.1f%%",
            str(report.id)[:8], dist, sim,
        )

        if not is_duplicate_match(sim, dist):
            continue

        # Prefer higher similarity; break ties with closer GPS
        score = sim * 1000 - dist
        if score > best_score:
            best_score = score
            best_match = DuplicateMatch(
                possible_duplicate=True,
                existing_report_id=report.id,
                existing_report_status=report.status.value if report.status else None,
                existing_image_url=report.image_url,
                similarity=float(round(sim, 1)),
                distance_meters=float(round(dist, 1)),
            )

    try:
        db.flush()
    except Exception:
        pass

    if best_match:
        log.info(
            "possible duplicate of %s (sim=%.1f%% dist=%.1fm)",
            str(best_match.existing_report_id)[:8],
            best_match.similarity,
            best_match.distance_meters,
        )
    else:
        log.info("check_duplicate: no match (%d hashed candidates)", hashed)

    return best_match if best_match else no_dup
