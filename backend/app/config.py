"""
Application configuration — reads from environment variables / .env file.
All configurable thresholds for severity and priority are here.
"""
# pyrefly: ignore [missing-import]
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql://pothole_user:pothole_dev_pass@localhost:5432/pothole_db"

    # JWT
    secret_key: str = "change_this_in_production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080  # 7 days

    # Comma-separated browser origins, or * for local development.
    cors_origins: str = "*"

    # App
    app_env: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"
    app_name: str = "Pothole Detection API"
    app_version: str = "1.0.0"

    # Storage
    upload_dir: str = "uploads"
    max_image_size_mb: float = 10.0
    allowed_image_types: str = "image/jpeg,image/png,image/webp"

    # --- Severity thresholds (pothole_area_ratio = bbox_area / image_area) ---
    # ratio < low_threshold  → LOW
    # low ≤ ratio < medium   → MEDIUM
    # ratio ≥ medium         → HIGH
    severity_low_threshold: float = 0.05
    severity_medium_threshold: float = 0.15

    # --- Priority score weights ---
    priority_severity_weight: float = 0.5
    priority_confidence_weight: float = 0.3
    priority_area_weight: float = 0.2
    priority_low_threshold: float = 1.5
    priority_medium_threshold: float = 2.5

    # Admin seed account
    admin_email: str = "admin@pothole.local"
    admin_password: str = "Admin@1234"
    admin_name: str = "System Admin"

    # ── Worker system settings ─────────────────────────────────────────────────
    # Max active (non-resolved) assignments a worker can have before marked BUSY
    max_worker_jobs: int = 5
    # Whether workers must upload an after-repair image to complete a job
    require_after_image: bool = False

    # ── Presence / Heartbeat settings ─────────────────────────────────────────
    # Seconds without a heartbeat before a user/worker is marked OFFLINE
    presence_timeout_seconds: int = 60
    # Expected client heartbeat interval (documented — not enforced server-side)
    heartbeat_interval_seconds: int = 25

    # ── Two-view assessment weights (provisional — configurable) ───────────────
    # These are initial weights, NOT scientifically validated standards.
    # Combined visual severity: 50%, Surface area/deformation: 25%,
    # Side-view depth cues: 15%, Detection reliability: 10%
    assessment_severity_weight: float    = 0.50
    assessment_area_weight: float        = 0.25
    assessment_depth_weight: float       = 0.15
    assessment_reliability_weight: float = 0.10

    # Minimum confidence below which detections are flagged as low quality
    assessment_min_confidence: float = 0.30

    # Priority category thresholds (configurable; score 0–100)
    priority_score_low_max: float    = 29.0
    priority_score_medium_max: float = 59.0
    priority_score_high_max: float   = 79.0

    # FCM HTTP v1. Leave empty until a service-account JSON file is configured.
    # Do not put the private key in source control.
    firebase_project_id: str = ""
    firebase_service_account_path: str = ""
    firebase_service_account_json: str = ""

    # Duplicate detection: similarity threshold for cross-view comparison
    # When comparing a new top-view to an existing single-view image
    dual_dup_cross_view_threshold: float = 70.0

    # Waste classification model settings
    waste_model_path: str = ""
    waste_confidence_threshold: float = 0.60

    # SmartCity AI Assistant (Groq LLM)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 20.0
    chatbot_rate_limit_requests: int = 20
    chatbot_rate_limit_window_seconds: int = 60
    chatbot_max_message_chars: int = 1000
    chatbot_max_history_turns: int = 10
    chatbot_max_context_records: int = 15

    # Phase 9/11: Worker specialization & Top 10 GPS nearby assignment
    nearby_workers_limit: int = 10
    worker_location_max_age_seconds: int = 120
    worker_gps_update_interval_seconds: int = 30

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"   # ignore docker-compose-only vars like POSTGRES_DB


@lru_cache()
def get_settings() -> Settings:
    return Settings()
