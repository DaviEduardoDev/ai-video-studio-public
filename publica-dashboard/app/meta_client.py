"""Unified Meta Graph API & Threads Graph API client for Threads, Instagram, and Facebook."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any
import httpx

THREADS_GRAPH_BASE = "https://graph.threads.net"
THREADS_API_VERSION = "v1.0"
FACEBOOK_GRAPH_BASE = "https://graph.facebook.com"
DEFAULT_GRAPH_VERSION = "v22.0"

TRANSIENT_META_CODES = frozenset({1, 2, 4, 17, 32, 341, 613})


class MetaApiError(RuntimeError):
    """Structured Meta/Threads API exception with transient-retry classification."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: int | None = None,
        error_subcode: int | None = None,
        transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.error_subcode = error_subcode
        self.transient = transient


def _classify_transient(status_code: int | None, error_payload: dict[str, Any] | None) -> bool:
    if status_code is not None and (status_code == 429 or status_code >= 500):
        return True
    if error_payload:
        if bool(error_payload.get("is_transient")):
            return True
        code = error_payload.get("code")
        if isinstance(code, int) and code in TRANSIENT_META_CODES:
            return True
    return False


def load_tokens(tokens_path: Path) -> dict[str, Any]:
    """Read Meta/Threads/IG/FB credentials from tokens JSON with env fallback."""
    cfg: dict[str, Any] = {}
    if tokens_path.is_file():
        try:
            loaded = json.loads(tokens_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg = loaded
        except Exception:
            pass

    if not cfg.get("threads_access_token") and os.environ.get("META_THREADS_ACCESS_TOKEN"):
        cfg["threads_access_token"] = os.environ["META_THREADS_ACCESS_TOKEN"].strip()
    if not cfg.get("threads_user_id") and os.environ.get("META_THREADS_USER_ID"):
        cfg["threads_user_id"] = os.environ["META_THREADS_USER_ID"].strip()
    if not cfg.get("threads_username") and os.environ.get("THREADS_DEFAULT_USERNAME"):
        cfg["threads_username"] = os.environ["THREADS_DEFAULT_USERNAME"].strip()

    if not cfg.get("fb_page_access_token") and os.environ.get("META_FB_PAGE_ACCESS_TOKEN"):
        cfg["fb_page_access_token"] = os.environ["META_FB_PAGE_ACCESS_TOKEN"].strip()
    if not cfg.get("fb_page_id") and os.environ.get("META_FB_PAGE_ID"):
        cfg["fb_page_id"] = os.environ["META_FB_PAGE_ID"].strip()
    if not cfg.get("ig_user_id") and os.environ.get("META_IG_USER_ID"):
        cfg["ig_user_id"] = os.environ["META_IG_USER_ID"].strip()

    return cfg


def save_tokens(tokens_path: Path, cfg: dict[str, Any]) -> None:
    """Persist credentials JSON atomically with owner-only permissions (0600)."""
    tokens_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = tokens_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, tokens_path)
    try:
        os.chmod(tokens_path, 0o600)
    except OSError:
        pass


def _meta_request(
    base_url: str,
    version: str,
    endpoint: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    access_token: str | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 40.0,
) -> dict[str, Any]:
    """Execute HTTP request against Graph/Threads API with transient error classification."""
    if endpoint.startswith("http://") or endpoint.startswith("https://"):
        url = endpoint
    else:
        clean_ep = endpoint.lstrip("/")
        url = f"{base_url.rstrip('/')}/{version}/{clean_ep}"

    q_params: dict[str, str] = {}
    if access_token and not headers:
        q_params["access_token"] = access_token
    elif access_token and "Authorization" not in (headers or {}):
        q_params["access_token"] = access_token

    if params:
        for k, v in params.items():
            if v is not None:
                q_params[k] = str(v)

    post_data = None
    if data is not None and method.upper() in ("POST", "PUT", "DELETE"):
        post_data = {k: str(v) for k, v in data.items() if v is not None}

    req_headers = {"User-Agent": "BearPixelPublisher/2.0", "Accept": "application/json"}
    if headers:
        req_headers.update(headers)

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(
                method.upper(),
                url,
                params=q_params or None,
                data=post_data,
                headers=req_headers,
            )
    except httpx.HTTPError as exc:
        raise MetaApiError(f"Erro de rede na API Meta: {exc}", transient=True) from exc

    if resp.status_code >= 400:
        msg = f"HTTP {resp.status_code}: {resp.text[:400]}"
        err_code: int | None = None
        err_subcode: int | None = None
        err_obj: dict[str, Any] | None = None
        try:
            payload = resp.json()
            if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                err_obj = payload["error"]
                msg = err_obj.get("error_user_msg") or err_obj.get("message") or msg
                if isinstance(err_obj.get("code"), int):
                    err_code = err_obj["code"]
                if isinstance(err_obj.get("error_subcode"), int):
                    err_subcode = err_obj["error_subcode"]
        except Exception:
            pass
        transient = _classify_transient(resp.status_code, err_obj)
        raise MetaApiError(
            msg,
            status_code=resp.status_code,
            error_code=err_code,
            error_subcode=err_subcode,
            transient=transient,
        )

    if not resp.content:
        return {}
    try:
        return resp.json()
    except Exception:
        return {"raw": resp.text[:400]}


def _threads_request(
    endpoint: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    access_token: str | None = None,
    timeout: float = 40.0,
) -> dict[str, Any]:
    return _meta_request(
        THREADS_GRAPH_BASE,
        THREADS_API_VERSION,
        endpoint,
        method=method,
        params=params,
        data=data,
        access_token=access_token,
        timeout=timeout,
    )


def _graph_request(
    cfg: dict[str, Any],
    endpoint: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    access_token: str | None = None,
    timeout: float = 40.0,
) -> dict[str, Any]:
    ver = str(cfg.get("graph_api_version") or DEFAULT_GRAPH_VERSION)
    tok = access_token or cfg.get("fb_page_access_token")
    return _meta_request(
        FACEBOOK_GRAPH_BASE,
        ver,
        endpoint,
        method=method,
        params=params,
        data=data,
        access_token=tok,
        timeout=timeout,
    )


def _compute_expiry_info(cfg: dict[str, Any]) -> tuple[int | None, str | None, float | None]:
    raw_exp = cfg.get("threads_token_expires_at")
    if not raw_exp:
        return None, None, None
    try:
        exp_epoch = int(raw_exp)
    except (TypeError, ValueError):
        return None, None, None
    exp_utc = datetime.fromtimestamp(exp_epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    days_left = round((exp_epoch - time.time()) / 86400.0, 1)
    return exp_epoch, exp_utc, days_left


def _normalize_fb_permalink(raw: str | None, fallback_id: str | None = None) -> str:
    if raw:
        s = raw.strip()
        if s.startswith("/"):
            return f"https://www.facebook.com{s}"
        if s.startswith("http"):
            return s
    if fallback_id:
        return f"https://www.facebook.com/reel/{fallback_id}/"
    return "https://www.facebook.com"


def normalize_ig_image_url(image_url: str | None) -> str | None:
    """Ensure Cloudinary image/cover URLs are delivered as JPEG (required by Instagram Content Publishing API)."""
    if not image_url:
        return None
    u = image_url.strip()
    if not u:
        return None
    if "res.cloudinary.com/" in u and "/image/upload/" in u:
        if "f_jpg" not in u:
            u = u.replace("/image/upload/", "/image/upload/f_jpg,q_auto/", 1)
        u = re.sub(r"\.(png|webp|gif)(\?.*)?$", r".jpg\2", u, flags=re.IGNORECASE)
    return u


normalize_ig_cover_url = normalize_ig_image_url


# ---------------------------------------------------------------------------
# Status Inspection Across All 3 Meta Networks
# ---------------------------------------------------------------------------


def get_threads_status(tokens_path: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspect current Threads account connection and token validity."""
    cfg = cfg or load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    th_user_id = cfg.get("threads_user_id", "me")
    exp_epoch, exp_utc, days_left = _compute_expiry_info(cfg)

    if not token:
        return {
            "connected": False,
            "user_id": th_user_id,
            "username": cfg.get("threads_username", "bearpixelbr"),
            "token_expires_at_epoch": exp_epoch,
            "token_expires_at_utc": exp_utc,
            "days_remaining": days_left,
            "error": "threads_access_token não configurado.",
        }

    try:
        data = _threads_request(
            f"{th_user_id}",
            params={"fields": "id,username,threads_profile_picture_url"},
            access_token=token,
            timeout=15.0,
        )
        return {
            "connected": True,
            "user_id": data.get("id") or th_user_id,
            "username": data.get("username") or cfg.get("threads_username", "bearpixelbr"),
            "profile_picture_url": data.get("threads_profile_picture_url"),
            "token_expires_at_epoch": exp_epoch,
            "token_expires_at_utc": exp_utc,
            "days_remaining": days_left,
            "error": None,
        }
    except Exception as exc:
        return {
            "connected": False,
            "user_id": th_user_id,
            "username": cfg.get("threads_username", "bearpixelbr"),
            "token_expires_at_epoch": exp_epoch,
            "token_expires_at_utc": exp_utc,
            "days_remaining": days_left,
            "error": str(exc),
        }


def get_instagram_status(tokens_path: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspect connected Instagram Business account."""
    cfg = cfg or load_tokens(tokens_path)
    token = cfg.get("fb_page_access_token")
    ig_user_id = cfg.get("ig_user_id")
    username = cfg.get("ig_username", "bearpixelbr")
    if not token or not ig_user_id:
        return {
            "connected": False,
            "user_id": ig_user_id,
            "username": username,
            "error": "fb_page_access_token ou ig_user_id não configurado.",
        }
    try:
        data = _graph_request(
            cfg,
            f"{ig_user_id}",
            params={"fields": "id,username,name,followers_count,media_count,profile_picture_url"},
            timeout=15.0,
        )
        return {
            "connected": True,
            "user_id": data.get("id") or ig_user_id,
            "username": data.get("username") or username,
            "name": data.get("name"),
            "followers_count": int(data.get("followers_count") or 0),
            "media_count": int(data.get("media_count") or 0),
            "profile_picture_url": data.get("profile_picture_url"),
            "error": None,
        }
    except Exception as exc:
        return {
            "connected": False,
            "user_id": ig_user_id,
            "username": username,
            "error": str(exc),
        }


def get_facebook_status(tokens_path: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspect connected Facebook Page."""
    cfg = cfg or load_tokens(tokens_path)
    token = cfg.get("fb_page_access_token")
    fb_page_id = cfg.get("fb_page_id")
    page_name = cfg.get("fb_page_name", "Bear Pixel")
    if not token or not fb_page_id:
        return {
            "connected": False,
            "page_id": fb_page_id,
            "name": page_name,
            "error": "fb_page_access_token ou fb_page_id não configurado.",
        }
    try:
        data = _graph_request(
            cfg,
            f"{fb_page_id}",
            params={"fields": "id,name,fan_count,followers_count,link"},
            timeout=15.0,
        )
        return {
            "connected": True,
            "page_id": data.get("id") or fb_page_id,
            "name": data.get("name") or page_name,
            "fan_count": int(data.get("fan_count") or 0),
            "followers_count": int(data.get("followers_count") or 0),
            "link": data.get("link") or f"https://www.facebook.com/{fb_page_id}",
            "error": None,
        }
    except Exception as exc:
        return {
            "connected": False,
            "page_id": fb_page_id,
            "name": page_name,
            "error": str(exc),
        }


def get_all_platform_status(tokens_path: Path) -> dict[str, dict[str, Any]]:
    """Return status dicts for threads, instagram, and facebook."""
    cfg = load_tokens(tokens_path)
    return {
        "threads": get_threads_status(tokens_path, cfg),
        "instagram": get_instagram_status(tokens_path, cfg),
        "facebook": get_facebook_status(tokens_path, cfg),
    }


def refresh_threads_token(tokens_path: Path) -> dict[str, Any]:
    """Exchange current long-lived Threads token for a fresh 60-day token and save atomically."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    if not token:
        raise MetaApiError("threads_access_token não encontrado para renovação.")

    res = _threads_request(
        "refresh_access_token",
        method="GET",
        params={"grant_type": "th_refresh_token", "access_token": token},
        timeout=25.0,
    )
    new_token = res.get("access_token")
    if not new_token:
        raise MetaApiError(f"Resposta sem access_token ao renovar: {res}")

    expires_in = int(res.get("expires_in", 5184000))
    new_exp = int(time.time() + expires_in)
    cfg["threads_access_token"] = new_token
    cfg["threads_token_expires_at"] = new_exp
    cfg["threads_token_refreshed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    save_tokens(tokens_path, cfg)

    return {
        "refreshed": True,
        "token_expires_at_epoch": new_exp,
        "token_expires_at_utc": datetime.fromtimestamp(new_exp, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days_remaining": round(expires_in / 86400.0, 1),
    }


# ---------------------------------------------------------------------------
# Publishing: Threads, Instagram, Facebook
# ---------------------------------------------------------------------------


def _poll_threads_container(token: str, creation_id: str, max_wait_seconds: int = 180) -> None:
    deadline = time.time() + max_wait_seconds
    while time.time() < deadline:
        chk = _threads_request(
            f"{creation_id}",
            params={"fields": "status,error_message"},
            access_token=token,
            timeout=20.0,
        )
        st = chk.get("status")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise MetaApiError(
                f"Erro no processamento de mídia pelo Threads: {chk.get('error_message') or chk}",
                transient=False,
            )
        if st == "EXPIRED":
            raise MetaApiError(
                f"Container {creation_id} expirou durante processamento no Threads.",
                transient=True,
            )
        time.sleep(5)
    raise MetaApiError(
        f"Timeout ({max_wait_seconds}s) aguardando processamento do container {creation_id} no Threads.",
        transient=True,
    )


def publish_threads_carousel(
    tokens_path: Path,
    *,
    text: str,
    image_urls: list[str],
    max_wait_seconds: int = 180,
    default_username: str = "bearpixelbr",
) -> dict[str, Any]:
    """Create carousel child items, parent CAROUSEL container, and publish to Threads (2-20 items)."""
    if len(image_urls) < 2 or len(image_urls) > 20:
        raise MetaApiError(
            f"Carrossel no Threads exige entre 2 e 20 imagens (recebido: {len(image_urls)}).",
            transient=False,
        )
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    if not token:
        raise MetaApiError("threads_access_token não configurado.")
    th_user_id = cfg.get("threads_user_id", "me")
    username = cfg.get("threads_username") or default_username

    child_ids: list[str] = []
    for idx, img_url in enumerate(image_urls, start=1):
        child = _threads_request(
            f"{th_user_id}/threads",
            method="POST",
            data={
                "media_type": "IMAGE",
                "image_url": img_url,
                "is_carousel_item": "true",
            },
            access_token=token,
            timeout=45.0,
        )
        child_id = str(child.get("id") or "").strip()
        if not child_id:
            raise MetaApiError(f"Falha ao criar item #{idx} do carrossel no Threads: {child}")
        _poll_threads_container(token, child_id, max_wait_seconds=60)
        child_ids.append(child_id)

    parent = _threads_request(
        f"{th_user_id}/threads",
        method="POST",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "text": text,
        },
        access_token=token,
        timeout=45.0,
    )
    parent_id = str(parent.get("id") or "").strip()
    if not parent_id:
        raise MetaApiError(f"Falha ao criar container CAROUSEL no Threads: {parent}")

    _poll_threads_container(token, parent_id, max_wait_seconds=max_wait_seconds)

    step2 = _threads_request(
        f"{th_user_id}/threads_publish",
        method="POST",
        data={"creation_id": parent_id},
        access_token=token,
        timeout=45.0,
    )
    remote_id = str(step2.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha em threads_publish do carrossel: {step2}")

    permalink = f"https://www.threads.com/@{username}/post/{remote_id}"
    try:
        meta = _threads_request(
            f"{remote_id}",
            params={"fields": "id,permalink"},
            access_token=token,
            timeout=15.0,
        )
        if meta.get("permalink"):
            permalink = str(meta["permalink"])
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_thread(
    tokens_path: Path,
    *,
    text: str,
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    max_wait_seconds: int = 180,
    default_username: str = "bearpixelbr",
) -> dict[str, Any]:
    """Create media container, wait for processing when needed, and publish to Threads."""
    mtype = media_type.upper()
    if mtype == "CAROUSEL":
        return publish_threads_carousel(
            tokens_path,
            text=text,
            image_urls=list(image_urls or []),
            max_wait_seconds=max_wait_seconds,
            default_username=default_username,
        )

    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    if not token:
        raise MetaApiError("threads_access_token não configurado.")
    th_user_id = cfg.get("threads_user_id", "me")
    username = cfg.get("threads_username") or default_username

    payload: dict[str, Any] = {"media_type": mtype, "text": text}
    if video_url:
        payload["media_type"] = "VIDEO"
        payload["video_url"] = video_url
    elif image_url:
        payload["media_type"] = "IMAGE"
        payload["image_url"] = image_url

    step1 = _threads_request(
        f"{th_user_id}/threads",
        method="POST",
        data=payload,
        access_token=token,
        timeout=45.0,
    )
    creation_id = str(step1.get("id") or "").strip()
    if not creation_id:
        raise MetaApiError(f"Falha ao criar container no Threads: {step1}")

    if payload["media_type"] == "VIDEO":
        _poll_threads_container(token, creation_id, max_wait_seconds=max_wait_seconds)

    step2 = _threads_request(
        f"{th_user_id}/threads_publish",
        method="POST",
        data={"creation_id": creation_id},
        access_token=token,
        timeout=45.0,
    )
    remote_id = str(step2.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha em threads_publish: {step2}")

    permalink = f"https://www.threads.com/@{username}/post/{remote_id}"
    try:
        meta = _threads_request(
            f"{remote_id}",
            params={"fields": "id,permalink"},
            access_token=token,
            timeout=15.0,
        )
        if meta.get("permalink"):
            permalink = str(meta["permalink"])
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _poll_ig_container(cfg: dict[str, Any], creation_id: str, max_wait_seconds: int) -> None:
    deadline = time.time() + max_wait_seconds
    while time.time() < deadline:
        chk = _graph_request(
            cfg,
            f"{creation_id}",
            params={"fields": "status_code,status"},
            timeout=20.0,
        )
        st = chk.get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise MetaApiError(
                f"Erro no processamento de mídia pelo Instagram ({st}): {chk.get('status') or chk}",
                transient=(st == "EXPIRED"),
            )
        time.sleep(5)
    raise MetaApiError(
        f"Timeout ({max_wait_seconds}s) aguardando processamento do container {creation_id} no Instagram.",
        transient=True,
    )


def publish_instagram_reel(
    tokens_path: Path,
    *,
    video_url: str,
    caption: str,
    cover_url: str | None = None,
    share_to_feed: bool = True,
    max_wait_seconds: int = 240,
) -> dict[str, Any]:
    """Publish an Instagram Reel via 3-step Container API with optional JPEG cover_url."""
    cfg = load_tokens(tokens_path)
    ig_user_id = cfg.get("ig_user_id")
    token = cfg.get("fb_page_access_token")
    if not token or not ig_user_id:
        raise MetaApiError("Instagram não configurado (ig_user_id / fb_page_access_token ausentes).")

    container_data: dict[str, Any] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true" if share_to_feed else "false",
    }
    norm_cover = normalize_ig_cover_url(cover_url)
    if norm_cover:
        container_data["cover_url"] = norm_cover

    step1 = _graph_request(
        cfg,
        f"{ig_user_id}/media",
        method="POST",
        data=container_data,
        timeout=45.0,
    )
    creation_id = str(step1.get("id") or "").strip()
    if not creation_id:
        raise MetaApiError(f"Falha ao criar container de Reel no Instagram: {step1}")

    _poll_ig_container(cfg, creation_id, max_wait_seconds=max_wait_seconds)

    step2 = _graph_request(
        cfg,
        f"{ig_user_id}/media_publish",
        method="POST",
        data={"creation_id": creation_id},
        timeout=45.0,
    )
    remote_id = str(step2.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha em media_publish do Instagram: {step2}")

    username = cfg.get("ig_username", "bearpixelbr")
    permalink = f"https://www.instagram.com/{username}/"
    try:
        meta = _graph_request(cfg, f"{remote_id}", params={"fields": "id,permalink"}, timeout=15.0)
        if meta.get("permalink"):
            permalink = str(meta["permalink"])
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_instagram_image(
    tokens_path: Path,
    *,
    image_url: str,
    caption: str,
    max_wait_seconds: int = 120,
) -> dict[str, Any]:
    """Publish a single Instagram Feed photo via Container API."""
    cfg = load_tokens(tokens_path)
    ig_user_id = cfg.get("ig_user_id")
    token = cfg.get("fb_page_access_token")
    if not token or not ig_user_id:
        raise MetaApiError("Instagram não configurado (ig_user_id / fb_page_access_token ausentes).")

    norm_img = normalize_ig_image_url(image_url) or image_url
    step1 = _graph_request(
        cfg,
        f"{ig_user_id}/media",
        method="POST",
        data={"image_url": norm_img, "caption": caption},
        timeout=45.0,
    )
    creation_id = str(step1.get("id") or "").strip()
    if not creation_id:
        raise MetaApiError(f"Falha ao criar container de imagem no Instagram: {step1}")

    _poll_ig_container(cfg, creation_id, max_wait_seconds=max_wait_seconds)

    step2 = _graph_request(
        cfg,
        f"{ig_user_id}/media_publish",
        method="POST",
        data={"creation_id": creation_id},
        timeout=45.0,
    )
    remote_id = str(step2.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha ao publicar imagem no Instagram: {step2}")

    username = cfg.get("ig_username", "bearpixelbr")
    permalink = f"https://www.instagram.com/{username}/"
    try:
        meta = _graph_request(cfg, f"{remote_id}", params={"fields": "id,permalink"}, timeout=15.0)
        if meta.get("permalink"):
            permalink = str(meta["permalink"])
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_instagram_carousel(
    tokens_path: Path,
    *,
    image_urls: list[str],
    caption: str,
    max_wait_seconds: int = 180,
) -> dict[str, Any]:
    """Publish an Instagram Feed image carousel via 3-step Container API (2-10 JPEG items)."""
    if len(image_urls) < 2 or len(image_urls) > 10:
        raise MetaApiError(
            f"Carrossel no Instagram exige entre 2 e 10 imagens (recebido: {len(image_urls)}).",
            transient=False,
        )
    cfg = load_tokens(tokens_path)
    ig_user_id = cfg.get("ig_user_id")
    token = cfg.get("fb_page_access_token")
    if not token or not ig_user_id:
        raise MetaApiError("Instagram não configurado (ig_user_id / fb_page_access_token ausentes).")

    child_ids: list[str] = []
    for idx, raw_url in enumerate(image_urls, start=1):
        norm_url = normalize_ig_image_url(raw_url) or raw_url
        child = _graph_request(
            cfg,
            f"{ig_user_id}/media",
            method="POST",
            data={"image_url": norm_url, "is_carousel_item": "true"},
            timeout=45.0,
        )
        child_id = str(child.get("id") or "").strip()
        if not child_id:
            raise MetaApiError(f"Falha ao criar item #{idx} do carrossel no Instagram: {child}")
        _poll_ig_container(cfg, child_id, max_wait_seconds=90)
        child_ids.append(child_id)

    parent = _graph_request(
        cfg,
        f"{ig_user_id}/media",
        method="POST",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": caption,
        },
        timeout=45.0,
    )
    parent_id = str(parent.get("id") or "").strip()
    if not parent_id:
        raise MetaApiError(f"Falha ao criar container CAROUSEL no Instagram: {parent}")

    _poll_ig_container(cfg, parent_id, max_wait_seconds=max_wait_seconds)

    step2 = _graph_request(
        cfg,
        f"{ig_user_id}/media_publish",
        method="POST",
        data={"creation_id": parent_id},
        timeout=45.0,
    )
    remote_id = str(step2.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha ao publicar carrossel no Instagram: {step2}")

    username = cfg.get("ig_username", "bearpixelbr")
    permalink = f"https://www.instagram.com/{username}/"
    try:
        meta = _graph_request(cfg, f"{remote_id}", params={"fields": "id,permalink"}, timeout=15.0)
        if meta.get("permalink"):
            permalink = str(meta["permalink"])
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_facebook_reel(
    tokens_path: Path,
    *,
    video_url: str,
    caption: str,
    max_wait_seconds: int = 180,
) -> dict[str, Any]:
    """Publish a Facebook Page Reel via 3-step resumable upload (start -> rupload file_url -> finish)."""
    cfg = load_tokens(tokens_path)
    fb_page_id = cfg.get("fb_page_id")
    token = cfg.get("fb_page_access_token")
    ver = str(cfg.get("graph_api_version") or DEFAULT_GRAPH_VERSION)
    if not token or not fb_page_id:
        raise MetaApiError("Facebook Page não configurado (fb_page_id / fb_page_access_token ausentes).")

    # Step 1: start upload session
    step1 = _graph_request(
        cfg,
        f"{fb_page_id}/video_reels",
        method="POST",
        data={"upload_phase": "start", "access_token": token},
        timeout=40.0,
    )
    video_id = str(step1.get("video_id") or "").strip()
    if not video_id:
        raise MetaApiError(f"Falha ao iniciar upload de Reel no Facebook: {step1}")
    upload_url = str(step1.get("upload_url") or f"https://rupload.facebook.com/video-upload/{ver}/{video_id}")

    # Step 2: transfer via rupload.facebook.com using file_url & Authorization: OAuth
    step2 = _meta_request(
        FACEBOOK_GRAPH_BASE,
        ver,
        upload_url,
        method="POST",
        headers={
            "Authorization": f"OAuth {token}",
            "file_url": video_url,
        },
        timeout=120.0,
    )
    if step2.get("success") is False:
        raise MetaApiError(f"Falha ao transferir vídeo para rupload.facebook.com: {step2}", transient=True)

    # Step 3: finish & publish
    step3 = _graph_request(
        cfg,
        f"{fb_page_id}/video_reels",
        method="POST",
        data={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": caption,
            "access_token": token,
        },
        timeout=60.0,
    )
    if step3.get("success") is False:
        raise MetaApiError(f"Falha ao finalizar Reel no Facebook: {step3}", transient=False)

    # Step 4: fetch permalink_url with brief polling
    permalink = f"https://www.facebook.com/reel/{video_id}/"
    deadline = min(time.time() + max_wait_seconds, time.time() + 18.0)
    while time.time() < deadline:
        try:
            meta = _graph_request(
                cfg,
                f"{video_id}",
                params={"fields": "id,permalink_url,status"},
                timeout=15.0,
            )
            if meta.get("permalink_url"):
                permalink = _normalize_fb_permalink(str(meta["permalink_url"]), fallback_id=video_id)
                break
            st_phase = ((meta.get("status") or {}).get("publishing_phase") or {}).get("status")
            if st_phase == "error":
                break
        except Exception:
            pass
        time.sleep(3)

    return {
        "id": video_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_facebook_post(
    tokens_path: Path,
    *,
    caption: str,
    image_url: str | None = None,
) -> dict[str, Any]:
    """Publish a photo or text post to Facebook Page feed."""
    cfg = load_tokens(tokens_path)
    fb_page_id = cfg.get("fb_page_id")
    token = cfg.get("fb_page_access_token")
    if not token or not fb_page_id:
        raise MetaApiError("Facebook Page não configurado (fb_page_id / fb_page_access_token ausentes).")

    if image_url:
        res = _graph_request(
            cfg,
            f"{fb_page_id}/photos",
            method="POST",
            data={"url": image_url, "message": caption, "access_token": token},
            timeout=45.0,
        )
        remote_id = str(res.get("post_id") or res.get("id") or "").strip()
    else:
        res = _graph_request(
            cfg,
            f"{fb_page_id}/feed",
            method="POST",
            data={"message": caption, "access_token": token},
            timeout=45.0,
        )
        remote_id = str(res.get("id") or "").strip()

    if not remote_id:
        raise MetaApiError(f"Falha ao publicar no Facebook Feed: {res}")

    permalink = f"https://www.facebook.com/{remote_id}"
    try:
        meta = _graph_request(cfg, f"{remote_id}", params={"fields": "id,permalink_url"}, timeout=15.0)
        if meta.get("permalink_url"):
            permalink = _normalize_fb_permalink(str(meta["permalink_url"]))
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_facebook_carousel(
    tokens_path: Path,
    *,
    image_urls: list[str],
    caption: str,
) -> dict[str, Any]:
    """Publish a multi-photo post to Facebook Page feed via unpublished photos + attached_media."""
    if len(image_urls) < 2 or len(image_urls) > 10:
        raise MetaApiError(
            f"Carrossel/multi-foto no Facebook exige entre 2 e 10 imagens (recebido: {len(image_urls)}).",
            transient=False,
        )
    cfg = load_tokens(tokens_path)
    fb_page_id = cfg.get("fb_page_id")
    token = cfg.get("fb_page_access_token")
    if not token or not fb_page_id:
        raise MetaApiError("Facebook Page não configurado (fb_page_id / fb_page_access_token ausentes).")

    photo_ids: list[str] = []
    for idx, img_url in enumerate(image_urls, start=1):
        res = _graph_request(
            cfg,
            f"{fb_page_id}/photos",
            method="POST",
            data={"url": img_url, "published": "false", "access_token": token},
            timeout=45.0,
        )
        photo_id = str(res.get("id") or "").strip()
        if not photo_id:
            raise MetaApiError(f"Falha ao enviar foto #{idx} não publicada no Facebook: {res}")
        photo_ids.append(photo_id)

    feed_data: dict[str, Any] = {"message": caption, "access_token": token}
    for idx, photo_id in enumerate(photo_ids):
        feed_data[f"attached_media[{idx}]"] = json.dumps({"media_fbid": photo_id})

    post_res = _graph_request(
        cfg,
        f"{fb_page_id}/feed",
        method="POST",
        data=feed_data,
        timeout=45.0,
    )
    remote_id = str(post_res.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Falha ao publicar carrossel no Facebook Feed: {post_res}")

    permalink = f"https://www.facebook.com/{remote_id}"
    try:
        meta = _graph_request(cfg, f"{remote_id}", params={"fields": "id,permalink_url"}, timeout=15.0)
        if meta.get("permalink_url"):
            permalink = _normalize_fb_permalink(str(meta["permalink_url"]))
    except Exception:
        pass

    return {
        "id": remote_id,
        "permalink": permalink,
        "published_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def publish_post_to_platform(
    tokens_path: Path,
    post: dict[str, Any],
    *,
    default_username: str = "bearpixelbr",
) -> dict[str, Any]:
    """Dispatch a DB post row to the right Meta/Threads publishing flow."""
    platform = str(post.get("platform") or "threads").strip().lower()
    mtype = str(post.get("media_type") or "VIDEO").upper()
    caption = str(post.get("caption") or "")
    video_url = post.get("video_url")
    image_url = post.get("image_url")
    image_urls = [str(u).strip() for u in (post.get("image_urls") or []) if str(u or "").strip()]
    cover_url = post.get("cover_url")
    share_to_feed = bool(post.get("share_to_feed", True))

    if platform == "threads":
        return publish_thread(
            tokens_path,
            text=caption,
            media_type=mtype,
            video_url=video_url,
            image_url=image_url,
            image_urls=image_urls or None,
            default_username=default_username,
        )

    if platform == "instagram":
        if mtype == "VIDEO" and video_url:
            return publish_instagram_reel(
                tokens_path,
                video_url=video_url,
                caption=caption,
                cover_url=cover_url,
                share_to_feed=share_to_feed,
            )
        if mtype == "IMAGE" and image_url:
            return publish_instagram_image(tokens_path, image_url=image_url, caption=caption)
        if mtype == "CAROUSEL" and image_urls:
            return publish_instagram_carousel(tokens_path, image_urls=image_urls, caption=caption)
        raise MetaApiError(
            "Instagram exige media_type=VIDEO, IMAGE ou CAROUSEL com URL válida.",
            transient=False,
        )

    if platform == "facebook":
        if mtype == "VIDEO" and video_url:
            return publish_facebook_reel(tokens_path, video_url=video_url, caption=caption)
        if mtype == "CAROUSEL" and image_urls:
            return publish_facebook_carousel(tokens_path, image_urls=image_urls, caption=caption)
        return publish_facebook_post(tokens_path, caption=caption, image_url=image_url if mtype == "IMAGE" else None)

    raise MetaApiError(f"Plataforma desconhecida: {platform}", transient=False)


# ---------------------------------------------------------------------------
# Insights, Recent Media & Comments Inbox
# ---------------------------------------------------------------------------


def list_threads(tokens_path: Path, limit: int = 12) -> list[dict[str, Any]]:
    """List recent Threads posts."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    th_user_id = cfg.get("threads_user_id", "me")
    if not token:
        return []
    res = _threads_request(
        f"{th_user_id}/threads",
        params={"fields": "id,text,timestamp,media_type,permalink,thumbnail_url", "limit": limit},
        access_token=token,
        timeout=20.0,
    )
    return list(res.get("data", []))


def get_thread_insights(tokens_path: Path, thread_id: str) -> dict[str, int]:
    """Fetch views/likes/replies/reposts/quotes for a single Thread."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    if not token:
        return {}
    res = _threads_request(
        f"{thread_id}/insights",
        params={"metric": "views,likes,replies,reposts,quotes"},
        access_token=token,
        timeout=15.0,
    )
    metrics: dict[str, int] = {}
    for item in res.get("data", []):
        name = item.get("name")
        vals = item.get("values") or []
        if name and vals:
            metrics[name] = int(vals[0].get("value") or 0)
    return metrics


def list_thread_replies(tokens_path: Path, thread_id: str, limit: int = 25) -> list[dict[str, Any]]:
    """List direct replies on a Thread post normalized for the Inbox UI."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    if not token:
        return []
    res = _threads_request(
        f"{thread_id}/replies",
        params={"fields": "id,text,username,timestamp,permalink,hide_status", "limit": limit},
        access_token=token,
        timeout=20.0,
    )
    out = []
    for item in res.get("data", []):
        out.append(
            {
                "id": item.get("id"),
                "author": item.get("username") or "usuário",
                "text": item.get("text") or "",
                "timestamp": item.get("timestamp"),
                "permalink": item.get("permalink"),
                "replies": [],
            }
        )
    return out


def reply_thread(tokens_path: Path, reply_to_id: str, message: str) -> dict[str, Any]:
    """Reply to a Threads post or reply (2-step container + publish)."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("threads_access_token")
    th_user_id = cfg.get("threads_user_id", "me")
    if not token:
        raise MetaApiError("threads_access_token não configurado.")
    step1 = _threads_request(
        f"{th_user_id}/threads",
        method="POST",
        data={"media_type": "TEXT", "text": message, "reply_to_id": reply_to_id},
        access_token=token,
        timeout=25.0,
    )
    creation_id = step1.get("id")
    if not creation_id:
        raise MetaApiError(f"Falha ao criar resposta no Threads: {step1}")
    step2 = _threads_request(
        f"{th_user_id}/threads_publish",
        method="POST",
        data={"creation_id": creation_id},
        access_token=token,
        timeout=25.0,
    )
    return {"id": str(step2.get("id") or ""), "platform": "threads"}


def list_instagram_media(tokens_path: Path, limit: int = 12) -> list[dict[str, Any]]:
    """List recent Instagram posts/reels."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("fb_page_access_token")
    ig_user_id = cfg.get("ig_user_id")
    if not token or not ig_user_id:
        return []
    res = _graph_request(
        cfg,
        f"{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,media_product_type,timestamp,permalink,thumbnail_url,media_url,like_count,comments_count",
            "limit": limit,
        },
        timeout=20.0,
    )
    return list(res.get("data", []))


def get_instagram_insights(tokens_path: Path, media_id: str) -> dict[str, int]:
    """Fetch v22+ Instagram media insights (using 'views', falling back safely)."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("fb_page_access_token")
    if not token:
        return {}
    try:
        res = _graph_request(
            cfg,
            f"{media_id}/insights",
            params={"metric": "views,reach,saved,shares,comments,likes"},
            timeout=15.0,
        )
    except MetaApiError as exc:
        if exc.error_code == 100:
            res = _graph_request(
                cfg,
                f"{media_id}/insights",
                params={"metric": "reach,saved,shares,comments,likes"},
                timeout=15.0,
            )
        else:
            raise
    metrics: dict[str, int] = {}
    for item in res.get("data", []):
        name = item.get("name")
        vals = item.get("values") or []
        if name and vals:
            metrics[name] = int(vals[0].get("value") or 0)
    return metrics


def list_instagram_comments(tokens_path: Path, media_id: str, limit: int = 25) -> list[dict[str, Any]]:
    """List comments and nested replies on an Instagram media item."""
    cfg = load_tokens(tokens_path)
    if not cfg.get("fb_page_access_token"):
        return []
    res = _graph_request(
        cfg,
        f"{media_id}/comments",
        params={
            "fields": "id,text,timestamp,username,like_count,replies{id,text,timestamp,username,like_count}",
            "limit": limit,
        },
        timeout=20.0,
    )
    out = []
    for item in res.get("data", []):
        nested = [
            {
                "id": r.get("id"),
                "author": r.get("username") or "usuário",
                "text": r.get("text") or "",
                "timestamp": r.get("timestamp"),
                "likes": int(r.get("like_count") or 0),
            }
            for r in (item.get("replies") or {}).get("data", [])
        ]
        out.append(
            {
                "id": item.get("id"),
                "author": item.get("username") or "usuário",
                "text": item.get("text") or "",
                "timestamp": item.get("timestamp"),
                "likes": int(item.get("like_count") or 0),
                "replies": nested,
            }
        )
    return out


def reply_instagram_comment(tokens_path: Path, comment_id: str, message: str) -> dict[str, Any]:
    """Reply to an Instagram comment."""
    cfg = load_tokens(tokens_path)
    if not cfg.get("fb_page_access_token"):
        raise MetaApiError("fb_page_access_token não configurado.")
    res = _graph_request(
        cfg,
        f"{comment_id}/replies",
        method="POST",
        data={"message": message},
        timeout=25.0,
    )
    return {"id": str(res.get("id") or ""), "platform": "instagram"}


def list_facebook_media(tokens_path: Path, limit: int = 12) -> list[dict[str, Any]]:
    """List recent Facebook Page Reels with views and normalized permalinks."""
    cfg = load_tokens(tokens_path)
    token = cfg.get("fb_page_access_token")
    fb_page_id = cfg.get("fb_page_id")
    if not token or not fb_page_id:
        return []
    res = _graph_request(
        cfg,
        f"{fb_page_id}/video_reels",
        params={"fields": "id,description,created_time,permalink_url,views", "limit": limit},
        timeout=20.0,
    )
    items = []
    for item in res.get("data", []):
        vid = str(item.get("id") or "")
        items.append(
            {
                "id": vid,
                "description": item.get("description") or "",
                "created_time": item.get("created_time"),
                "permalink": _normalize_fb_permalink(item.get("permalink_url"), fallback_id=vid),
                "views": int(item.get("views") or 0),
            }
        )
    return items


def get_facebook_video_counts(tokens_path: Path, video_id: str) -> dict[str, int]:
    """Best-effort fetch of likes and comments counts for a Facebook video/reel."""
    cfg = load_tokens(tokens_path)
    if not cfg.get("fb_page_access_token"):
        return {}
    try:
        res = _graph_request(
            cfg,
            f"{video_id}",
            params={"fields": "likes.summary(total_count),comments.summary(total_count)"},
            timeout=12.0,
        )
        return {
            "likes": int((res.get("likes") or {}).get("summary", {}).get("total_count") or 0),
            "comments": int((res.get("comments") or {}).get("summary", {}).get("total_count") or 0),
        }
    except Exception:
        return {}


def list_facebook_comments(tokens_path: Path, post_id: str, limit: int = 25) -> list[dict[str, Any]]:
    """List comments and nested replies on a Facebook post/reel."""
    cfg = load_tokens(tokens_path)
    if not cfg.get("fb_page_access_token"):
        return []
    res = _graph_request(
        cfg,
        f"{post_id}/comments",
        params={
            "fields": "id,message,from,created_time,like_count,comments{id,message,from,created_time,like_count}",
            "limit": limit,
        },
        timeout=20.0,
    )
    out = []
    for item in res.get("data", []):
        author = (item.get("from") or {}).get("name") or "usuário"
        nested = []
        for r in (item.get("comments") or {}).get("data", []):
            nested.append(
                {
                    "id": r.get("id"),
                    "author": (r.get("from") or {}).get("name") or "usuário",
                    "text": r.get("message") or "",
                    "timestamp": r.get("created_time"),
                    "likes": int(r.get("like_count") or 0),
                }
            )
        out.append(
            {
                "id": item.get("id"),
                "author": author,
                "text": item.get("message") or "",
                "timestamp": item.get("created_time"),
                "likes": int(item.get("like_count") or 0),
                "replies": nested,
            }
        )
    return out


def reply_facebook_comment(tokens_path: Path, comment_id: str, message: str) -> dict[str, Any]:
    """Reply to a Facebook comment as the Page."""
    cfg = load_tokens(tokens_path)
    if not cfg.get("fb_page_access_token"):
        raise MetaApiError("fb_page_access_token não configurado.")
    res = _graph_request(
        cfg,
        f"{comment_id}/comments",
        method="POST",
        data={"message": message},
        timeout=25.0,
    )
    return {"id": str(res.get("id") or ""), "platform": "facebook"}
