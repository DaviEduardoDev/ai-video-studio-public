"""Runtime settings and SSRF-safe URL validation helpers."""

from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import os
from pathlib import Path
import socket
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    data_dir: Path
    public_base_url: str
    api_key: str
    read_only_mode: bool
    youtube_token_path: Path
    youtube_client_secret_path: Path
    buffer_access_token: str
    buffer_org_id: str
    buffer_tiktok_channel_id: str
    cloudinary_cloud_name: str
    cloudinary_upload_preset: str
    publica_url: str
    publica_api_key: str
    openrouter_api_key: str
    openrouter_model: str
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def get_settings() -> Settings:
    """Build immutable Settings from environment variables."""
    data_dir = Path(os.environ.get("DATA_DIR", "/data")).expanduser()
    yt_token_raw = os.environ.get("YOUTUBE_TOKEN_FILE", "").strip()
    yt_secret_raw = os.environ.get("YOUTUBE_CLIENT_SECRET_FILE", "").strip()

    return Settings(
        data_dir=data_dir,
        public_base_url=os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/"),
        api_key=os.environ.get("API_KEY", "").strip(),
        read_only_mode=_parse_bool(os.environ.get("READ_ONLY_MODE"), default=False),
        youtube_token_path=Path(yt_token_raw).expanduser() if yt_token_raw else (data_dir / "youtube_token.json"),
        youtube_client_secret_path=(
            Path(yt_secret_raw).expanduser() if yt_secret_raw else (data_dir / "client_secret.json")
        ),
        buffer_access_token=os.environ.get("BUFFER_ACCESS_TOKEN", "").strip(),
        buffer_org_id=os.environ.get("BUFFER_ORG_ID", "").strip(),
        buffer_tiktok_channel_id=os.environ.get("BUFFER_TIKTOK_CHANNEL_ID", "").strip(),
        cloudinary_cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip(),
        cloudinary_upload_preset=os.environ.get("CLOUDINARY_UPLOAD_PRESET", "").strip(),
        publica_url=os.environ.get("PUBLICA_URL", "").strip().rstrip("/"),
        publica_api_key=os.environ.get("PUBLICA_API_KEY", "").strip(),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()
        or "anthropic/claude-sonnet-4.5",
        cloudinary_api_key=os.environ.get("CLOUDINARY_API_KEY", "").strip(),
        cloudinary_api_secret=os.environ.get("CLOUDINARY_API_SECRET", "").strip(),
    )


def validate_public_https_url(raw_url: str, *, resolve_dns: bool = True) -> str:
    """Validate that a URL is HTTPS and resolves exclusively to globally routable IPs."""
    url = str(raw_url or "").strip()
    if not url:
        raise ValueError("URL não pode ser vazia.")

    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise ValueError("Apenas URLs HTTPS são permitidas.")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("URL inválida: hostname ausente.")

    blocked_hosts = {"localhost", "localhost.localdomain"}
    if host in blocked_hosts or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Hostname interno não permitido: {host}")

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if not ip_obj.is_global:
            raise ValueError(f"Endereço IP não público não permitido: {host}")
        return url

    if resolve_dns:
        port = parsed.port or 443
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(f"Não foi possível resolver o host {host}: {exc}") from exc
        if not infos:
            raise ValueError(f"Nenhum endereço IP retornado para {host}.")
        for info in infos:
            addr = info[4][0]
            resolved_ip = ipaddress.ip_address(addr)
            if not resolved_ip.is_global:
                raise ValueError(f"Host {host} resolve para IP não público ({addr}).")

    return url
