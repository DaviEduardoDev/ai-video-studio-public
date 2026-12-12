"""Cloudinary remote URL media upload client."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urlparse
import httpx

from ..config import Settings, validate_public_https_url

CLOUDINARY_UPLOAD_TEMPLATE = "https://api.cloudinary.com/v1_1/{cloud_name}/{resource_type}/upload"
CLOUDINARY_ADMIN_RESOURCES_TEMPLATE = "https://api.cloudinary.com/v1_1/{cloud_name}/resources/{resource_type}"
VALID_RESOURCE_TYPES = frozenset({"video", "image", "auto"})
VALID_LIST_RESOURCE_TYPES = frozenset({"all", "video", "image"})
_TRANSFORM_SEG_RE = re.compile(r"^(?:[a-z]{1,4}_[^/]+|[^/]*,[^/]*)$")
_VERSION_SEG_RE = re.compile(r"^v\d+$")


class CloudinaryIntegrationError(RuntimeError):
    """Raised when Cloudinary configuration is missing or an upload fails."""


def get_status(settings: Settings) -> dict[str, Any]:
    """Report Cloudinary configuration status without secrets."""
    enabled = bool(settings.cloudinary_cloud_name and settings.cloudinary_upload_preset)
    admin_configured = bool(
        settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret
    )
    return {
        "enabled": enabled,
        "admin_api_configured": admin_configured,
        "cloud_name": settings.cloudinary_cloud_name or None,
        "upload_preset": settings.cloudinary_upload_preset or None,
    }


def _parse_cloudinary_url(url: str, cloud_name: str) -> dict[str, str] | None:
    if not url or not cloud_name:
        return None
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() != "res.cloudinary.com":
        return None
    parts = [unquote(seg) for seg in parsed.path.split("/") if seg]
    if len(parts) < 4 or parts[0] != cloud_name:
        return None
    rtype = parts[1]
    if rtype not in {"video", "image"} or parts[2] != "upload":
        return None
    tail = parts[3:]
    ver_idx = next((i for i, seg in enumerate(tail) if _VERSION_SEG_RE.match(seg)), None)
    if ver_idx is not None:
        asset_parts = tail[ver_idx + 1 :]
    else:
        asset_parts = list(tail)
        while len(asset_parts) > 1 and _TRANSFORM_SEG_RE.match(asset_parts[0]):
            asset_parts.pop(0)
    if not asset_parts:
        return None
    joined = "/".join(asset_parts)
    if "." in asset_parts[-1]:
        joined = joined.rsplit(".", 1)[0]
    if not joined:
        return None
    return {"resource_type": rtype, "public_id": joined}


def list_assets(
    settings: Settings,
    *,
    resource_type: str = "all",
    prefix: str | None = None,
    q: str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    """List Cloudinary assets via Admin API if secrets are present, else indexed from Publica & Buffer."""
    if not settings.cloudinary_cloud_name:
        raise CloudinaryIntegrationError("CLOUDINARY_CLOUD_NAME precisa estar configurado.")

    rtype = (resource_type or "all").strip().lower()
    if rtype not in VALID_LIST_RESOURCE_TYPES:
        raise ValueError(f"resource_type inválido: {resource_type!r}. Use: all, video ou image.")

    clean_prefix = (prefix or "").strip()
    clean_q = (q or "").strip().lower()
    capped_limit = min(max(1, int(limit)), 100)
    target_types = ["image", "video"] if rtype == "all" else [rtype]

    if settings.cloudinary_api_key and settings.cloudinary_api_secret:
        collected: list[dict[str, Any]] = []
        auth = (settings.cloudinary_api_key, settings.cloudinary_api_secret)
        try:
            with httpx.Client(timeout=25.0) as client:
                for rt in target_types:
                    endpoint = CLOUDINARY_ADMIN_RESOURCES_TEMPLATE.format(
                        cloud_name=settings.cloudinary_cloud_name,
                        resource_type=rt,
                    )
                    params: dict[str, Any] = {"type": "upload", "max_results": min(max(capped_limit * 2, 30), 100)}
                    if clean_prefix:
                        params["prefix"] = clean_prefix
                    resp = client.get(endpoint, params=params, auth=auth)
                    if resp.status_code >= 400:
                        raise CloudinaryIntegrationError(
                            f"Cloudinary Admin HTTP {resp.status_code}: {resp.text[:300]}"
                        )
                    for item in (resp.json() or {}).get("resources") or []:
                        pid = str(item.get("public_id") or "")
                        sec_url = str(item.get("secure_url") or "")
                        if clean_q and clean_q not in pid.lower() and clean_q not in sec_url.lower():
                            continue
                        collected.append(
                            {
                                "public_id": pid,
                                "resource_type": str(item.get("resource_type") or rt),
                                "format": item.get("format"),
                                "bytes": item.get("bytes"),
                                "width": item.get("width"),
                                "height": item.get("height"),
                                "created_at": item.get("created_at"),
                                "secure_url": sec_url,
                            }
                        )
        except httpx.HTTPError as exc:
            raise CloudinaryIntegrationError(f"Erro de rede ao consultar Cloudinary Admin API: {exc}") from exc

        collected.sort(key=lambda a: str(a.get("created_at") or ""), reverse=True)
        sliced = collected[:capped_limit]
        return {
            "source": "cloudinary_admin_api",
            "admin_api_configured": True,
            "count": len(sliced),
            "assets": sliced,
        }

    # Indexed fallback using URLs stored in Publica Dashboard and Buffer
    from . import buffer as buffer_client
    from . import publica as publica_client

    by_url: dict[str, dict[str, Any]] = {}

    def _index_url(
        raw_url: str | None,
        *,
        cut_id: str | None = None,
        title: str | None = None,
        platform: str | None = None,
        seen_utc: str | None = None,
        role: str = "media",
    ) -> None:
        parsed = _parse_cloudinary_url(str(raw_url or ""), settings.cloudinary_cloud_name)
        if not parsed:
            return
        u = str(raw_url).strip()
        rec = by_url.setdefault(
            u,
            {
                "public_id": parsed["public_id"],
                "resource_type": parsed["resource_type"],
                "role": role,
                "secure_url": u,
                "cut_ids": [],
                "titles": [],
                "platforms": [],
                "last_seen_utc": "",
            },
        )
        if cut_id and cut_id not in rec["cut_ids"]:
            rec["cut_ids"].append(cut_id)
        if title and title not in rec["titles"]:
            rec["titles"].append(title)
        if platform and platform not in rec["platforms"]:
            rec["platforms"].append(platform)
        if seen_utc and str(seen_utc) > str(rec["last_seen_utc"]):
            rec["last_seen_utc"] = str(seen_utc)

    if settings.publica_url and settings.publica_api_key:
        try:
            pub_posts = (publica_client.list_posts(settings) or {}).get("posts") or []
            for p in pub_posts:
                seen = p.get("updated_at_utc") or p.get("due_at_utc") or p.get("created_at_utc")
                cid = p.get("cut_id")
                ttl = p.get("title")
                plat = p.get("platform")
                _index_url(p.get("video_url"), cut_id=cid, title=ttl, platform=plat, seen_utc=seen, role="video")
                _index_url(p.get("image_url"), cut_id=cid, title=ttl, platform=plat, seen_utc=seen, role="image")
                _index_url(p.get("cover_url"), cut_id=cid, title=ttl, platform=plat, seen_utc=seen, role="cover")
                for slide in p.get("image_urls") or []:
                    _index_url(slide, cut_id=cid, title=ttl, platform=plat, seen_utc=seen, role="carousel_slide")
        except Exception:
            pass

    if settings.buffer_access_token:
        try:
            buf_posts = (buffer_client.list_posts(settings, service="tiktok", limit=50) or {}).get("posts") or []
            for bp in buf_posts:
                seen = bp.get("dueAt") or ""
                txt_title = str(bp.get("text") or "").splitlines()[0][:80]
                for a in bp.get("assets") or []:
                    _index_url(a.get("source"), title=txt_title, platform="buffer_tiktok", seen_utc=seen, role="media")
                    _index_url(a.get("thumbnail"), title=txt_title, platform="buffer_tiktok", seen_utc=seen, role="thumbnail")
        except Exception:
            pass

    results: list[dict[str, Any]] = []
    for asset in by_url.values():
        if asset["resource_type"] not in target_types:
            continue
        if clean_prefix and not asset["public_id"].startswith(clean_prefix):
            continue
        if clean_q:
            hay = " ".join(
                [
                    asset["public_id"],
                    asset["secure_url"],
                    *asset["cut_ids"],
                    *asset["titles"],
                ]
            ).lower()
            if clean_q not in hay:
                continue
        results.append(asset)

    results.sort(key=lambda a: str(a.get("last_seen_utc") or ""), reverse=True)
    sliced = results[:capped_limit]
    return {
        "source": "indexed_from_posts",
        "admin_api_configured": False,
        "note": "Listagem indexada a partir das URLs em uso no Publica/Buffer. Adicione CLOUDINARY_API_KEY e CLOUDINARY_API_SECRET para listar também arquivos ainda não agendados.",
        "count": len(sliced),
        "assets": sliced,
    }


def upload_from_url(
    settings: Settings,
    *,
    source_url: str,
    resource_type: str = "video",
    folder: str | None = None,
    public_id: str | None = None,
) -> dict[str, Any]:
    """Upload a remote HTTPS media file to Cloudinary using an unsigned upload preset."""
    if not settings.cloudinary_cloud_name or not settings.cloudinary_upload_preset:
        raise CloudinaryIntegrationError(
            "CLOUDINARY_CLOUD_NAME e CLOUDINARY_UPLOAD_PRESET precisam estar configurados."
        )

    rtype = resource_type.strip().lower()
    if rtype not in VALID_RESOURCE_TYPES:
        raise ValueError(f"resource_type inválido: {resource_type!r}. Use: {sorted(VALID_RESOURCE_TYPES)}")

    safe_url = validate_public_https_url(source_url)
    endpoint = CLOUDINARY_UPLOAD_TEMPLATE.format(
        cloud_name=settings.cloudinary_cloud_name,
        resource_type=rtype,
    )
    form_data: dict[str, str] = {
        "file": safe_url,
        "upload_preset": settings.cloudinary_upload_preset,
    }
    if folder and folder.strip():
        form_data["folder"] = folder.strip()
    if public_id and public_id.strip():
        form_data["public_id"] = public_id.strip()

    try:
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(endpoint, data=form_data)
    except httpx.HTTPError as exc:
        raise CloudinaryIntegrationError(f"Erro de rede no upload Cloudinary: {exc}") from exc

    if resp.status_code >= 400:
        raise CloudinaryIntegrationError(f"Cloudinary HTTP {resp.status_code}: {resp.text[:400]}")

    data = resp.json()
    return {
        "secure_url": data.get("secure_url"),
        "public_id": data.get("public_id"),
        "resource_type": data.get("resource_type"),
        "format": data.get("format"),
        "bytes": data.get("bytes"),
        "duration": data.get("duration"),
        "width": data.get("width"),
        "height": data.get("height"),
    }
