"""Publica Dashboard v2 remote multi-platform client (Threads, Instagram & Facebook)."""

from __future__ import annotations

from typing import Any
import httpx

from ..config import Settings, validate_public_https_url

VALID_PLATFORMS = frozenset({"threads", "instagram", "facebook", "tiktok", "kwai"})
VALID_FILTER_PLATFORMS = frozenset({"all", "threads", "instagram", "facebook", "tiktok", "kwai"})
CAROUSEL_MAX_BY_PLATFORM: dict[str, int] = {
    "instagram": 10,
    "facebook": 10,
    "tiktok": 10,
    "threads": 20,
}


def _validate_carousel_urls(
    image_urls: list[str] | None,
    *,
    platforms: list[str],
    require_min: bool,
) -> list[str]:
    clean: list[str] = []
    for raw in image_urls or []:
        u = str(raw or "").strip()
        if not u:
            continue
        clean.append(validate_public_https_url(u))
    if require_min and len(clean) < 2:
        raise ValueError("Posts com media_type='CAROUSEL' exigem pelo menos 2 URLs HTTPS em image_urls.")
    if clean:
        max_cap = min(CAROUSEL_MAX_BY_PLATFORM.get(p, 10) for p in platforms) if platforms else 10
        if len(clean) > max_cap:
            raise ValueError(
                f"Carrossel suporta no máximo {max_cap} imagens para {', '.join(platforms)} (recebido: {len(clean)})."
            )
    return clean


class PublicaIntegrationError(RuntimeError):
    """Raised when Publica Dashboard configuration is missing or a request fails."""


def normalize_platform(platform: str | None, *, allow_all: bool = False) -> str:
    """Normalize and validate Publica target network name."""
    val = (platform or ("all" if allow_all else "threads")).strip().lower()
    allowed = VALID_FILTER_PLATFORMS if allow_all else VALID_PLATFORMS
    if val not in allowed:
        opts = ", ".join(sorted(allowed))
        raise ValueError(f"Plataforma inválida para Publica: '{platform}'. Use uma de: {opts}.")
    return val


def _request(
    settings: Settings,
    path: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    if not settings.publica_url or not settings.publica_api_key:
        raise PublicaIntegrationError("PUBLICA_URL e PUBLICA_API_KEY precisam estar configurados.")

    endpoint = f"{settings.publica_url}{path}"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(
                method.upper(),
                endpoint,
                params=params,
                json=payload,
                headers={
                    "X-API-Key": settings.publica_api_key,
                    "Accept": "application/json",
                    "User-Agent": "BearPixelIntegrations/2.0",
                },
            )
    except httpx.HTTPError as exc:
        raise PublicaIntegrationError(f"Erro de rede ao acessar Publica Dashboard: {exc}") from exc

    if 400 <= resp.status_code < 500 and resp.status_code not in (401, 403):
        detail = resp.text[:400]
        try:
            err_json = resp.json()
            if isinstance(err_json, dict) and err_json.get("detail"):
                detail = str(err_json["detail"])
        except Exception:
            pass
        if resp.status_code == 404:
            raise KeyError(detail)
        raise ValueError(detail)

    if resp.status_code >= 400:
        raise PublicaIntegrationError(f"Publica HTTP {resp.status_code}: {resp.text[:400]}")

    return resp.json() if resp.content else {}


def get_status(settings: Settings) -> dict[str, Any]:
    """Fetch Threads/IG/FB account health, worker heartbeat, WhatsApp status, and queue counts."""
    return _request(settings, "/api/status")


def list_posts(
    settings: Settings,
    *,
    status_filter: str | None = None,
    platform: str | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    """List scheduled/published/paused/failed posts from Publica Dashboard."""
    params: dict[str, Any] = {}
    if status_filter:
        params["status"] = status_filter.strip()
    if platform:
        params["platform"] = normalize_platform(platform, allow_all=True)
    if q:
        params["q"] = q.strip()
    return _request(settings, "/api/posts", params=params or None)


def create_post(
    settings: Settings,
    *,
    title: str,
    caption: str,
    platform: str = "threads",
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    cover_url: str | None = None,
    share_to_feed: bool = True,
    due_at_utc: str | None = None,
    cut_id: str | None = None,
    status: str = "scheduled",
) -> dict[str, Any]:
    """Schedule or enqueue a single-platform post in Publica Dashboard (threads, instagram, facebook, tiktok, or kwai)."""
    plat = normalize_platform(platform, allow_all=False)
    mtype = media_type.strip().upper()
    if plat == "kwai" and mtype != "VIDEO":
        raise ValueError("Kwai suporta apenas postagem de vídeo (media_type='VIDEO').")
    if mtype == "TEXT" and plat in ("instagram", "tiktok"):
        raise ValueError(f"{plat.capitalize()} não suporta postagem apenas de texto; selecione VIDEO, IMAGE ou CAROUSEL.")
    payload: dict[str, Any] = {
        "platform": plat,
        "title": title.strip(),
        "caption": caption.strip(),
        "media_type": mtype,
        "share_to_feed": bool(share_to_feed),
        "status": status.strip().lower(),
    }
    if cut_id:
        payload["cut_id"] = cut_id.strip()
    if video_url:
        payload["video_url"] = validate_public_https_url(video_url)
    if image_url:
        payload["image_url"] = validate_public_https_url(image_url)
    if mtype == "CAROUSEL" or image_urls is not None:
        norm_urls = _validate_carousel_urls(
            image_urls,
            platforms=[plat],
            require_min=(mtype == "CAROUSEL"),
        )
        payload["image_urls"] = norm_urls
    if cover_url:
        payload["cover_url"] = validate_public_https_url(cover_url)
    if due_at_utc:
        payload["due_at_utc"] = due_at_utc.strip()
    return _request(settings, "/api/posts", method="POST", payload=payload)


def create_multi_posts(
    settings: Settings,
    *,
    title: str,
    targets: list[dict[str, Any]],
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    cover_url: str | None = None,
    share_to_feed: bool = True,
    cut_id: str | None = None,
    status: str = "scheduled",
) -> dict[str, Any]:
    """Atomically schedule a cut across multiple Meta networks (threads, instagram, facebook)."""
    if not targets:
        raise ValueError("Informe ao menos 1 rede em targets.")

    norm_targets: list[dict[str, Any]] = []
    for t in targets:
        t_plat = normalize_platform(str(t.get("platform") or ""), allow_all=False)
        t_cap = str(t.get("caption") or "").strip()
        if not t_cap:
            raise ValueError(f"Legenda obrigatória para a rede '{t_plat}'.")
        entry: dict[str, Any] = {"platform": t_plat, "caption": t_cap}
        if t.get("due_at_utc"):
            entry["due_at_utc"] = str(t["due_at_utc"]).strip()
        elif t.get("due_at_brt"):
            entry["due_at_brt"] = str(t["due_at_brt"]).strip()
        norm_targets.append(entry)

    mtype = media_type.strip().upper()
    if mtype != "VIDEO" and any(t["platform"] == "kwai" for t in norm_targets):
        raise ValueError("Kwai suporta apenas postagem de vídeo (media_type='VIDEO').")
    if mtype == "TEXT":
        bad = [t["platform"] for t in norm_targets if t["platform"] in ("instagram", "tiktok")]
        if bad:
            raise ValueError(f"media_type='TEXT' não é suportado para: {', '.join(bad)}.")
    payload: dict[str, Any] = {
        "title": title.strip(),
        "media_type": mtype,
        "share_to_feed": bool(share_to_feed),
        "status": status.strip().lower(),
        "targets": norm_targets,
    }
    if cut_id:
        payload["cut_id"] = cut_id.strip()
    if video_url:
        payload["video_url"] = validate_public_https_url(video_url)
    if image_url:
        payload["image_url"] = validate_public_https_url(image_url)
    if mtype == "CAROUSEL" or image_urls is not None:
        norm_urls = _validate_carousel_urls(
            image_urls,
            platforms=[t["platform"] for t in norm_targets],
            require_min=(mtype == "CAROUSEL"),
        )
        payload["image_urls"] = norm_urls
    if cover_url:
        payload["cover_url"] = validate_public_https_url(cover_url)
    return _request(settings, "/api/posts/multi", method="POST", payload=payload)


def update_post(
    settings: Settings,
    post_id: int,
    *,
    title: str | None = None,
    caption: str | None = None,
    media_type: str | None = None,
    due_at_utc: str | None = None,
    status: str | None = None,
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    cover_url: str | None = None,
    share_to_feed: bool | None = None,
) -> dict[str, Any]:
    """Update a queued post in Publica Dashboard."""
    payload: dict[str, Any] = {}
    if title is not None:
        payload["title"] = title.strip()
    if caption is not None:
        payload["caption"] = caption.strip()
    if media_type is not None:
        payload["media_type"] = media_type.strip().upper()
    if due_at_utc is not None:
        payload["due_at_utc"] = due_at_utc.strip()
    if status is not None:
        payload["status"] = status.strip().lower()
    if video_url is not None:
        payload["video_url"] = validate_public_https_url(video_url)
    if image_url is not None:
        payload["image_url"] = validate_public_https_url(image_url)
    if image_urls is not None:
        mtype_up = media_type.strip().upper() if media_type is not None else None
        payload["image_urls"] = _validate_carousel_urls(
            image_urls,
            platforms=["threads"],
            require_min=(mtype_up == "CAROUSEL"),
        )
    if cover_url is not None:
        payload["cover_url"] = validate_public_https_url(cover_url)
    if share_to_feed is not None:
        payload["share_to_feed"] = bool(share_to_feed)
    if not payload:
        raise ValueError("Informe ao menos um campo para atualizar o post no Publica.")
    return _request(settings, f"/api/posts/{post_id}", method="PATCH", payload=payload)


def publish_now(settings: Settings, post_id: int) -> dict[str, Any]:
    """Trigger immediate publishing (or manual reminder) of a queued post in Publica Dashboard."""
    return _request(settings, f"/api/posts/{post_id}/publish-now", method="POST", timeout=240.0)


def confirm_posted(
    settings: Settings,
    post_id: int,
    *,
    permalink: str | None = None,
) -> dict[str, Any]:
    """Confirm a manual-delivery post (e.g. Kwai) has been published and transition it to 'published'."""
    payload: dict[str, Any] = {}
    if permalink is not None and str(permalink).strip():
        payload["permalink"] = validate_public_https_url(str(permalink).strip())
    return _request(
        settings,
        f"/api/posts/{post_id}/confirm-posted",
        method="POST",
        payload=payload or None,
    )


def get_social_overview(
    settings: Settings,
    *,
    platform: str = "all",
    limit: int = 12,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch recent posts and engagement metrics across Threads, Instagram, and Facebook."""
    plat = normalize_platform(platform, allow_all=True)
    return _request(
        settings,
        "/api/social/overview",
        params={"platform": plat, "limit": min(max(1, limit), 25), "refresh": str(bool(refresh)).lower()},
        timeout=45.0,
    )


def list_social_comments(
    settings: Settings,
    *,
    platform: str,
    post_id: str,
    limit: int = 25,
) -> dict[str, Any]:
    """List comments/replies on a Threads, Instagram, or Facebook post via Publica."""
    plat = normalize_platform(platform, allow_all=False)
    if plat in ("kwai", "tiktok"):
        raise ValueError(f"Comentários do {plat.capitalize()} não possuem API oficial.")
    return _request(
        settings,
        "/api/social/comments",
        params={"platform": plat, "post_id": post_id.strip(), "limit": min(max(1, limit), 50)},
    )


def reply_social_comment(
    settings: Settings,
    *,
    platform: str,
    comment_id: str,
    message: str,
) -> dict[str, Any]:
    """Reply to a Threads, Instagram, or Facebook comment via Publica."""
    plat = normalize_platform(platform, allow_all=False)
    if plat in ("kwai", "tiktok"):
        raise ValueError(f"Comentários do {plat.capitalize()} não possuem API oficial.")
    return _request(
        settings,
        "/api/social/comments/reply",
        method="POST",
        payload={"platform": plat, "comment_id": comment_id.strip(), "message": message.strip()},
    )


def list_logs(settings: Settings, *, limit: int = 50) -> dict[str, Any]:
    """Fetch recent worker logs from Publica Dashboard."""
    return _request(settings, "/api/logs", params={"limit": min(max(1, limit), 200)})


def batch_upsert_posts(
    settings: Settings,
    *,
    items: list[dict[str, Any]],
    allow_import_published: bool = False,
    overwrite_scheduled: bool = False,
) -> dict[str, Any]:
    """Validate and upsert a batch of posts into Publica Dashboard via /api/posts/batch."""
    if not items:
        raise ValueError("Informe ao menos 1 item em items para sincronização em lote.")

    clean_items: list[dict[str, Any]] = []
    for raw in items:
        entry = dict(raw)
        plat = normalize_platform(str(entry.get("platform") or "threads"), allow_all=False)
        entry["platform"] = plat
        if entry.get("video_url"):
            entry["video_url"] = validate_public_https_url(str(entry["video_url"]))
        if entry.get("image_url"):
            entry["image_url"] = validate_public_https_url(str(entry["image_url"]))
        if entry.get("cover_url"):
            entry["cover_url"] = validate_public_https_url(str(entry["cover_url"]))
        if entry.get("image_urls") is not None:
            mtype = str(entry.get("media_type") or "").strip().upper()
            entry["image_urls"] = _validate_carousel_urls(
                entry["image_urls"],
                platforms=[plat],
                require_min=(mtype == "CAROUSEL"),
            )
        if plat == "kwai":
            raw_mtype = str(entry.get("media_type") or "").strip().upper()
            inferred_mtype = raw_mtype or ("VIDEO" if entry.get("video_url") else "OTHER")
            if inferred_mtype != "VIDEO":
                raise ValueError("Kwai suporta apenas postagem de vídeo (media_type='VIDEO').")
        clean_items.append(entry)

    return _request(
        settings,
        "/api/posts/batch",
        method="POST",
        payload={
            "items": clean_items,
            "allow_import_published": bool(allow_import_published),
            "overwrite_scheduled": bool(overwrite_scheduled),
        },
        timeout=45.0,
    )


def bulk_update_status(
    settings: Settings,
    *,
    target_status: str,
    post_ids: list[int] | None = None,
    platform: str | None = None,
    cut_id_prefix: str | None = None,
    current_status: str | None = None,
) -> dict[str, Any]:
    """Pause or resume multiple queued posts in Publica Dashboard."""
    tgt = str(target_status or "").strip().lower()
    if tgt not in ("scheduled", "paused"):
        raise ValueError(f"target_status inválido: '{target_status}'. Use 'scheduled' ou 'paused'.")

    payload: dict[str, Any] = {"target_status": tgt}
    if post_ids is not None:
        payload["post_ids"] = [int(pid) for pid in post_ids]
    if platform:
        payload["platform"] = normalize_platform(platform, allow_all=True)
    if cut_id_prefix and cut_id_prefix.strip():
        payload["cut_id_prefix"] = cut_id_prefix.strip()
    if current_status and current_status.strip():
        payload["current_status"] = current_status.strip().lower()
    return _request(settings, "/api/posts/bulk-status", method="POST", payload=payload)


def shift_schedule(
    settings: Settings,
    *,
    delta_hours: float,
    post_ids: list[int] | None = None,
    platform: str | None = None,
    cut_id_prefix: str | None = None,
    from_utc: str | None = None,
) -> dict[str, Any]:
    """Shift due_at_utc by delta_hours on matching queued posts in Publica Dashboard."""
    hours = float(delta_hours)
    if hours == 0 or hours < -8760 or hours > 8760:
        raise ValueError("delta_hours deve ser diferente de 0 e estar entre -8760 e +8760 horas.")

    payload: dict[str, Any] = {"delta_hours": hours}
    if post_ids is not None:
        payload["post_ids"] = [int(pid) for pid in post_ids]
    if platform:
        payload["platform"] = normalize_platform(platform, allow_all=True)
    if cut_id_prefix and cut_id_prefix.strip():
        payload["cut_id_prefix"] = cut_id_prefix.strip()
    if from_utc and from_utc.strip():
        payload["from_utc"] = from_utc.strip()
    return _request(settings, "/api/posts/shift-schedule", method="POST", payload=payload)
