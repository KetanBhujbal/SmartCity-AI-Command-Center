"""
Firebase Cloud Messaging HTTP v1 sender.

This module only talks to Google from the backend. Android never sees the
service-account private key or the OAuth access token.

An HTTP 200 from FCM means Google accepted the message for delivery. It is
not proof that the device displayed it. Confirmed device delivery needs a
separate product such as BigQuery export, which is not enabled here.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

import httpx
from jose import jwt

log = logging.getLogger(__name__)

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_cached_token: Optional[str] = None
_cached_until: float = 0.0


def load_service_account() -> Optional[dict]:
    """Read the service account from a file path or a JSON env value."""
    from app.config import get_settings
    settings = get_settings()
    raw = (getattr(settings, "firebase_service_account_json", None) or "").strip()
    path = (getattr(settings, "firebase_service_account_path", None) or "").strip()
    if raw:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            log.warning("FIREBASE_SERVICE_ACCOUNT_JSON is not valid JSON")
            return None
    elif path:
        file_path = Path(path)
        if not file_path.is_file():
            log.warning("FCM service account file was not found")
            return None
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("FCM service account file could not be read")
            return None
    else:
        return None
    if not data.get("client_email") or not data.get("private_key") or not data.get("project_id"):
        log.warning("FCM service account is missing client_email, private_key, or project_id")
        return None
    return data


def project_id(account: dict) -> str:
    from app.config import get_settings
    configured = (getattr(get_settings(), "firebase_project_id", None) or "").strip()
    return configured or account["project_id"]


def _access_token(account: dict) -> str:
    global _cached_token, _cached_until
    now = time.time()
    if _cached_token and now < _cached_until:
        return _cached_token
    issued = int(now)
    assertion = jwt.encode(
        {
            "iss": account["client_email"],
            "scope": _SCOPE,
            "aud": _TOKEN_URL,
            "iat": issued,
            "exp": issued + 3600,
        },
        account["private_key"],
        algorithm="RS256",
    )
    response = httpx.post(
        _TOKEN_URL,
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
        timeout=10.0,
    )
    response.raise_for_status()
    payload = response.json()
    token = payload.get("access_token")
    if not token:
        raise RuntimeError("OAuth token response did not include an access token")
    _cached_token = token
    _cached_until = now + max(60, int(payload.get("expires_in", 3600)) - 300)
    return token


def classify_error(status_code: int, body: str) -> str:
    """Return invalid_token, temporary, or rejected. Never include the token."""
    text = (body or "").upper()
    if "UNREGISTERED" in text or "NOT_FOUND" in text or status_code == 404:
        return "invalid_token"
    if "INVALID_ARGUMENT" in text and "TOKEN" in text:
        return "invalid_token"
    if status_code in (429, 500, 502, 503, 504):
        return "temporary"
    return "rejected"


def send_to_token(
    account: dict,
    device_token: str,
    title: str,
    body: str,
    data: dict,
) -> dict:
    """
    Send one message. Returns a result dict:
      accepted: bool
      message_name: str | None   # FCM acceptance id, not a delivery receipt
      error_class: str | None
      status_code: int
    """
    access = _access_token(account)
    url = f"https://fcm.googleapis.com/v1/projects/{project_id(account)}/messages:send"
    payload = {
        "message": {
            "token": device_token,
            "notification": {"title": title, "body": body},
            "data": {key: "" if value is None else str(value) for key, value in data.items()},
            "android": {"priority": "HIGH"},
        }
    }
    response = httpx.post(
        url,
        json=payload,
        headers={"Authorization": f"Bearer {access}"},
        timeout=10.0,
    )
    if response.status_code == 200:
        name = (response.json() or {}).get("name")
        return {
            "accepted": True,
            "message_name": name,
            "error_class": None,
            "status_code": 200,
        }
    error_class = classify_error(response.status_code, response.text[:300])
    log.warning(
        "FCM did not accept a message (HTTP %s, %s)",
        response.status_code,
        error_class,
    )
    return {
        "accepted": False,
        "message_name": None,
        "error_class": error_class,
        "status_code": response.status_code,
    }
