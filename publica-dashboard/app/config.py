"""Configuration and datetime utilities for Bear Pixel Publisher."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from zoneinfo import ZoneInfo

BRT_TZ = ZoneInfo("America/Sao_Paulo")


@dataclass(frozen=True)
class Settings:
    """Runtime application settings loaded from environment variables."""

    data_dir: Path
    db_path: Path
    tokens_path: Path
    admin_password_hash: str
    session_secret: str
    api_key: str
    worker_interval_sec: int
    token_refresh_threshold_days: int
    cookie_secure: bool
    cloudinary_cloud_name: str
    cloudinary_upload_preset: str
    default_username: str
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    evolution_api_url: str = ""
    evolution_api_key: str = ""
    evolution_instance: str = "default"
    whatsapp_notify_number: str = ""
    public_base_url: str = "https://publica.example.com"
    default_max_retries: int = 3
    retry_backoff_seconds: tuple[int, ...] = (120, 600, 1800)
    buffer_access_token: str = ""
    buffer_org_id: str = ""
    buffer_tiktok_channel_id: str = ""
    kwai_username: str = "bearpixelbr"


def _parse_backoff(raw: str | None) -> tuple[int, ...]:
    if not raw:
        return (120, 600, 1800)
    vals: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            vals.append(max(5, int(part)))
        except ValueError:
            pass
    return tuple(vals) if vals else (120, 600, 1800)


def get_settings() -> Settings:
    """Build current Settings from environment variables."""
    data_dir = Path(os.environ.get("DATA_DIR", "/data")).expanduser()
    return Settings(
        data_dir=data_dir,
        db_path=data_dir / "publisher.db",
        tokens_path=data_dir / "meta_tokens.json",
        admin_password_hash=os.environ.get("ADMIN_PASSWORD_HASH", "").strip(),
        session_secret=os.environ.get("SESSION_SECRET", "").strip(),
        api_key=os.environ.get("API_KEY", "").strip(),
        worker_interval_sec=max(10, int(os.environ.get("WORKER_INTERVAL_SEC", "60"))),
        token_refresh_threshold_days=max(1, int(os.environ.get("TOKEN_REFRESH_THRESHOLD_DAYS", "15"))),
        cookie_secure=os.environ.get("COOKIE_SECURE", "true").strip().lower() not in {"0", "false", "no"},
        cloudinary_cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip(),
        cloudinary_upload_preset=os.environ.get("CLOUDINARY_UPLOAD_PRESET", "").strip(),
        default_username=os.environ.get("THREADS_DEFAULT_USERNAME", "bearpixelbr").strip(),
        cloudinary_api_key=os.environ.get("CLOUDINARY_API_KEY", "").strip(),
        cloudinary_api_secret=os.environ.get("CLOUDINARY_API_SECRET", "").strip(),
        evolution_api_url=os.environ.get("EVOLUTION_API_URL", "").strip().rstrip("/"),
        evolution_api_key=os.environ.get("EVOLUTION_API_KEY", "").strip(),
        evolution_instance=os.environ.get("EVOLUTION_INSTANCE", "default").strip() or "default",
        whatsapp_notify_number=os.environ.get("WHATSAPP_NOTIFY_NUMBER", "").strip(),
        public_base_url=os.environ.get("PUBLIC_BASE_URL", "https://publica.example.com").strip().rstrip("/"),
        default_max_retries=max(0, int(os.environ.get("DEFAULT_MAX_RETRIES", "3"))),
        retry_backoff_seconds=_parse_backoff(os.environ.get("RETRY_BACKOFF_SECONDS")),
        buffer_access_token=os.environ.get("BUFFER_ACCESS_TOKEN", "").strip(),
        buffer_org_id=os.environ.get("BUFFER_ORG_ID", "").strip(),
        buffer_tiktok_channel_id=os.environ.get("BUFFER_TIKTOK_CHANNEL_ID", "").strip(),
        kwai_username=os.environ.get("KWAI_USERNAME", "bearpixelbr").strip().lstrip("@") or "bearpixelbr",
    )


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ."""
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_to_utc_iso(raw: str | None) -> str | None:
    """Normalize ISO-8601 (UTC/offset), 'YYYY-MM-DD HH:MM BRT', or naive BRT string into UTC ISO."""
    if raw is None:
        return None
    val = str(raw).strip()
    if not val:
        return None

    if val.upper().endswith(" BRT"):
        core = val[:-4].strip()
        dt = datetime.strptime(core, "%Y-%m-%d %H:%M").replace(tzinfo=BRT_TZ)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    iso_val = val.replace("Z", "+00:00")
    dt = datetime.fromisoformat(iso_val)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BRT_TZ)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_iso_to_brt_label(utc_iso: str | None) -> str | None:
    """Format a UTC ISO string as DD/MM/YYYY HH:MM BRT."""
    if not utc_iso:
        return None
    dt = datetime.fromisoformat(utc_iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BRT_TZ).strftime("%d/%m/%Y %H:%M BRT")


def utc_iso_to_epoch(utc_iso: str | None) -> int | None:
    """Convert UTC ISO timestamp to integer Unix epoch seconds."""
    if not utc_iso:
        return None
    dt = datetime.fromisoformat(utc_iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def default_due_tomorrow_brt_utc() -> str:
    """Return tomorrow at 19:00 BRT converted to UTC ISO."""
    now_brt = datetime.now(BRT_TZ)
    target = (now_brt + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
