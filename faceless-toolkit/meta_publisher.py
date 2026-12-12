#!/usr/bin/env python3
"""Meta API client for Facebook Pages, Instagram Business, and Threads for Bear Pixel BR."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
SECRETS_DIR = TOOLKIT_DIR / ".secrets"
META_SECRETS_FILE = SECRETS_DIR / "meta.json"
ROOT_ENV_FILE = REPO_ROOT / ".env"

DEFAULT_GRAPH_VERSION = "v22.0"
FB_GRAPH_BASE = "https://graph.facebook.com"
THREADS_GRAPH_BASE = "https://graph.threads.net"


class MetaApiError(RuntimeError):
    """Raised when a Meta Graph API call fails."""

    def __init__(self, message: str, code: Optional[int] = None, subcode: Optional[int] = None, error_data: Optional[dict] = None) -> None:
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.error_data = error_data or {}


def load_meta_config() -> dict[str, Any]:
    """Load Meta credentials from secrets file or environment."""
    config: dict[str, Any] = {}
    if META_SECRETS_FILE.exists():
        try:
            with open(META_SECRETS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    config = loaded
        except Exception:
            pass

    # Environment variable fallbacks
    env_mappings = {
        "app_id": "META_APP_ID",
        "app_secret": "META_APP_SECRET",
        "user_access_token": "META_USER_ACCESS_TOKEN",
        "fb_page_id": "META_FB_PAGE_ID",
        "fb_page_access_token": "META_FB_PAGE_ACCESS_TOKEN",
        "ig_user_id": "META_IG_USER_ID",
        "threads_app_id": "META_THREADS_APP_ID",
        "threads_app_secret": "META_THREADS_APP_SECRET",
        "threads_user_id": "META_THREADS_USER_ID",
        "threads_access_token": "META_THREADS_ACCESS_TOKEN",
    }
    for key, env_var in env_mappings.items():
        if not config.get(key) and os.environ.get(env_var):
            config[key] = os.environ[env_var]

    config.setdefault("graph_api_version", DEFAULT_GRAPH_VERSION)
    return config


def save_meta_config(config: dict[str, Any]) -> None:
    """Save updated Meta credentials to the secrets file securely."""
    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    with open(META_SECRETS_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    try:
        os.chmod(META_SECRETS_FILE, 0o600)
    except Exception:
        pass


def meta_request(
    endpoint: str,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    data: Optional[dict[str, Any]] = None,
    access_token: Optional[str] = None,
    base_url: str = FB_GRAPH_BASE,
    version: Optional[str] = DEFAULT_GRAPH_VERSION,
    timeout: int = 40,
) -> dict[str, Any]:
    """Execute a request against Meta Graph API or Threads Graph API."""
    clean_endpoint = endpoint.strip("/")
    ver_prefix = f"/{version}" if version else ""
    url = f"{base_url}{ver_prefix}/{clean_endpoint}"

    query_params: dict[str, str] = {}
    if access_token:
        query_params["access_token"] = access_token
    if params:
        for k, v in params.items():
            if v is not None:
                query_params[k] = str(v)

    if query_params:
        separator = "&" if "?" in url else "?"
        url = f"{url}{separator}{urllib.parse.urlencode(query_params)}"

    encoded_data = None
    headers = {
        "User-Agent": "BearPixelMetaClient/1.0",
        "Accept": "application/json",
    }

    if data is not None and method.upper() in ("POST", "PUT", "DELETE"):
        post_items = {}
        for k, v in data.items():
            if v is not None:
                post_items[k] = v
        encoded_data = urllib.parse.urlencode(post_items).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=encoded_data, headers=headers, method=method.upper())

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_body = resp.read().decode("utf-8")
            return json.loads(raw_body) if raw_body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        error_msg = f"HTTP {exc.code}: {body}"
        code = None
        subcode = None
        payload = {}
        try:
            payload = json.loads(body)
            if "error" in payload:
                err = payload["error"]
                error_msg = err.get("message", error_msg)
                code = err.get("code")
                subcode = err.get("error_subcode")
        except Exception:
            pass
        raise MetaApiError(error_msg, code=code, subcode=subcode, error_data=payload) from exc
    except Exception as exc:
        raise MetaApiError(f"Request failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Account Status & Token Inspection
# ---------------------------------------------------------------------------


def get_account_status(config: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Retrieve connected account details across Facebook, Instagram, and Threads."""
    cfg = config or load_meta_config()
    status: dict[str, Any] = {
        "facebook": None,
        "instagram": None,
        "threads": None,
        "tokens": {},
    }

    # 1. Facebook Page
    fb_token = cfg.get("fb_page_access_token")
    fb_page_id = cfg.get("fb_page_id")
    if fb_token and fb_page_id:
        try:
            fb_data = meta_request(
                fb_page_id,
                params={"fields": "id,name,fan_count,followers_count,link,about"},
                access_token=fb_token,
                version=cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION),
            )
            status["facebook"] = {
                "id": fb_data.get("id"),
                "name": fb_data.get("name"),
                "fan_count": fb_data.get("fan_count", 0),
                "followers_count": fb_data.get("followers_count", 0),
                "link": fb_data.get("link"),
                "status": "connected",
            }
        except Exception as exc:
            status["facebook"] = {"status": "error", "error": str(exc), "id": fb_page_id}

    # 2. Instagram Business
    ig_user_id = cfg.get("ig_user_id")
    if fb_token and ig_user_id:
        try:
            ig_data = meta_request(
                ig_user_id,
                params={"fields": "id,username,name,followers_count,follows_count,media_count,profile_picture_url"},
                access_token=fb_token,
                version=cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION),
            )
            status["instagram"] = {
                "id": ig_data.get("id"),
                "username": ig_data.get("username"),
                "name": ig_data.get("name"),
                "followers_count": ig_data.get("followers_count", 0),
                "media_count": ig_data.get("media_count", 0),
                "status": "connected",
            }
        except Exception as exc:
            status["instagram"] = {"status": "error", "error": str(exc), "id": ig_user_id}

    # 3. Threads
    th_token = cfg.get("threads_access_token")
    th_user_id = cfg.get("threads_user_id", "me")
    if th_token:
        try:
            th_data = meta_request(
                th_user_id,
                params={"fields": "id,username,threads_profile_picture_url,threads_biography"},
                access_token=th_token,
                base_url=THREADS_GRAPH_BASE,
                version="v1.0",
            )
            expires_at = cfg.get("threads_token_expires_at")
            expires_str = None
            if expires_at:
                expires_str = datetime.fromtimestamp(expires_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

            status["threads"] = {
                "id": th_data.get("id"),
                "username": th_data.get("username"),
                "token_expires_at": expires_str,
                "status": "connected",
            }
        except Exception as exc:
            status["threads"] = {"status": "error", "error": str(exc), "id": th_user_id}

    return status


def refresh_threads_token(config: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Refresh the long-lived Threads access token (extends validity for another 60 days)."""
    cfg = config or load_meta_config()
    token = cfg.get("threads_access_token")
    if not token:
        raise MetaApiError("threads_access_token not found in configuration.")

    data = meta_request(
        "refresh_access_token",
        method="GET",
        params={
            "grant_type": "th_refresh_token",
            "access_token": token,
        },
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    new_token = data.get("access_token")
    expires_in = data.get("expires_in", 5184000)  # default 60 days
    if new_token:
        cfg["threads_access_token"] = new_token
        cfg["threads_token_expires_at"] = int(time.time() + expires_in)
        save_meta_config(cfg)
    return data


# ---------------------------------------------------------------------------
# Facebook Page Interactions
# ---------------------------------------------------------------------------


def list_facebook_posts(limit: int = 10, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List recent posts published on the Facebook Page with comment count and likes."""
    cfg = config or load_meta_config()
    page_id = cfg["fb_page_id"]
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    res = meta_request(
        f"{page_id}/feed",
        params={
            "fields": "id,message,created_time,shares,permalink_url,likes.summary(true),comments.summary(true)",
            "limit": limit,
        },
        access_token=token,
        version=ver,
    )
    items = []
    for item in res.get("data", []):
        likes_cnt = item.get("likes", {}).get("summary", {}).get("total_count", 0)
        comments_cnt = item.get("comments", {}).get("summary", {}).get("total_count", 0)
        items.append({
            "id": item.get("id"),
            "message": item.get("message", ""),
            "created_time": item.get("created_time"),
            "permalink": item.get("permalink_url"),
            "likes_count": likes_cnt,
            "comments_count": comments_cnt,
        })
    return items


def list_facebook_comments(post_id: str, limit: int = 25, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List top-level comments and replies for a Facebook post."""
    cfg = config or load_meta_config()
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    res = meta_request(
        f"{post_id}/comments",
        params={
            "fields": "id,message,from,created_time,like_count,comments{id,message,from,created_time,like_count}",
            "limit": limit,
        },
        access_token=token,
        version=ver,
    )
    return res.get("data", [])


def reply_facebook_comment(comment_id: str, message: str, config: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Reply to a Facebook comment as the Page."""
    cfg = config or load_meta_config()
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    return meta_request(
        f"{comment_id}/comments",
        method="POST",
        data={"message": message},
        access_token=token,
        version=ver,
    )


def publish_facebook_post(
    message: str,
    link: Optional[str] = None,
    scheduled_publish_time: Optional[int] = None,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Publish or schedule a text/link post on Facebook Page."""
    cfg = config or load_meta_config()
    page_id = cfg["fb_page_id"]
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    data: dict[str, Any] = {"message": message}
    if link:
        data["link"] = link
    if scheduled_publish_time:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(scheduled_publish_time)

    return meta_request(
        f"{page_id}/feed",
        method="POST",
        data=data,
        access_token=token,
        version=ver,
    )


# ---------------------------------------------------------------------------
# Instagram Business Interactions
# ---------------------------------------------------------------------------


def list_instagram_media(limit: int = 10, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List recent media (posts/reels) on Instagram."""
    cfg = config or load_meta_config()
    ig_user_id = cfg["ig_user_id"]
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    res = meta_request(
        f"{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
            "limit": limit,
        },
        access_token=token,
        version=ver,
    )
    return res.get("data", [])


def list_instagram_comments(media_id: str, limit: int = 25, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List comments and nested replies on an Instagram media post."""
    cfg = config or load_meta_config()
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    res = meta_request(
        f"{media_id}/comments",
        params={
            "fields": "id,text,timestamp,username,like_count,replies{id,text,timestamp,username,like_count}",
            "limit": limit,
        },
        access_token=token,
        version=ver,
    )
    return res.get("data", [])


def reply_instagram_comment(comment_id: str, message: str, config: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Reply to an Instagram comment."""
    cfg = config or load_meta_config()
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    return meta_request(
        f"{comment_id}/replies",
        method="POST",
        data={"message": message},
        access_token=token,
        version=ver,
    )


def publish_instagram_reel(
    video_url: str,
    caption: str,
    cover_url: Optional[str] = None,
    share_to_feed: bool = True,
    max_wait_seconds: int = 180,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Publish an Instagram Reel via 2-step Container API."""
    cfg = config or load_meta_config()
    ig_user_id = cfg["ig_user_id"]
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    # Step 1: Create Container
    container_params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true" if share_to_feed else "false",
    }
    if cover_url:
        container_params["cover_url"] = cover_url
    step1 = meta_request(
        f"{ig_user_id}/media",
        method="POST",
        data=container_params,
        access_token=token,
        version=ver,
    )
    creation_id = step1.get("id")
    if not creation_id:
        raise MetaApiError(f"Failed to create IG Reel container: {step1}")

    # Wait for processing
    start_time = time.time()
    while time.time() - start_time < max_wait_seconds:
        status_check = meta_request(
            creation_id,
            params={"fields": "status_code,status"},
            access_token=token,
            version=ver,
        )
        status_code = status_check.get("status_code")
        if status_code == "FINISHED":
            break
        if status_code == "ERROR":
            raise MetaApiError(f"IG container processing error: {status_check.get('status')}")
        time.sleep(5)
    else:
        raise MetaApiError(f"Timed out waiting for IG container {creation_id} to finish processing.")

    # Step 2: Publish Container
    step2 = meta_request(
        f"{ig_user_id}/media_publish",
        method="POST",
        data={"creation_id": creation_id},
        access_token=token,
        version=ver,
    )
    return step2


def get_instagram_insights(media_id: str, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Retrieve performance metrics (views, reach, saved, shares) for an IG post or reel."""
    cfg = config or load_meta_config()
    token = cfg["fb_page_access_token"]
    ver = cfg.get("graph_api_version", DEFAULT_GRAPH_VERSION)

    metrics = "views,reach,saved,shares,comments,likes"
    try:
        res = meta_request(
            f"{media_id}/insights",
            params={"metric": metrics},
            access_token=token,
            version=ver,
        )
        return res.get("data", [])
    except MetaApiError as exc:
        # Fallback to general metrics if views is unsupported (e.g. static photo)
        if exc.code == 100:
            res = meta_request(
                f"{media_id}/insights",
                params={"metric": "reach,saved,shares,comments,likes"},
                access_token=token,
                version=ver,
            )
            return res.get("data", [])
        raise


# ---------------------------------------------------------------------------
# Threads Interactions
# ---------------------------------------------------------------------------


def list_threads(limit: int = 10, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List recent posts published on Threads."""
    cfg = config or load_meta_config()
    th_user_id = cfg.get("threads_user_id", "me")
    token = cfg["threads_access_token"]

    res = meta_request(
        f"{th_user_id}/threads",
        params={
            "fields": "id,text,timestamp,media_type,permalink,shortcode,is_quote_post",
            "limit": limit,
        },
        access_token=token,
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    return res.get("data", [])


def list_thread_replies(thread_id: str, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """List replies/conversation for a specific thread."""
    cfg = config or load_meta_config()
    token = cfg["threads_access_token"]

    res = meta_request(
        f"{thread_id}/conversation",
        params={"fields": "id,text,timestamp,username,permalink"},
        access_token=token,
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    return res.get("data", [])


def publish_thread(
    text: str,
    media_type: str = "TEXT",
    image_url: Optional[str] = None,
    video_url: Optional[str] = None,
    reply_to_id: Optional[str] = None,
    max_wait_seconds: int = 120,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Create and publish a thread (or reply to an existing thread)."""
    cfg = config or load_meta_config()
    th_user_id = cfg.get("threads_user_id", "me")
    token = cfg["threads_access_token"]

    # Step 1: Create Container
    data: dict[str, Any] = {
        "media_type": media_type.upper(),
        "text": text,
    }
    if image_url:
        data["image_url"] = image_url
        data["media_type"] = "IMAGE"
    if video_url:
        data["video_url"] = video_url
        data["media_type"] = "VIDEO"
    if reply_to_id:
        data["reply_to_id"] = reply_to_id

    step1 = meta_request(
        f"{th_user_id}/threads",
        method="POST",
        data=data,
        access_token=token,
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    creation_id = step1.get("id")
    if not creation_id:
        raise MetaApiError(f"Failed to create Threads container: {step1}")

    # If media is video, wait for processing
    if media_type.upper() == "VIDEO" or video_url:
        start_time = time.time()
        while time.time() - start_time < max_wait_seconds:
            status_check = meta_request(
                creation_id,
                params={"fields": "status,error_message"},
                access_token=token,
                base_url=THREADS_GRAPH_BASE,
                version="v1.0",
            )
            status_code = status_check.get("status")
            if status_code == "FINISHED":
                break
            if status_code == "ERROR":
                raise MetaApiError(f"Threads video error: {status_check.get('error_message')}")
            time.sleep(5)

    # Step 2: Publish Container
    step2 = meta_request(
        f"{th_user_id}/threads_publish",
        method="POST",
        data={"creation_id": creation_id},
        access_token=token,
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    return step2


def reply_thread(thread_id: str, text: str, config: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Post a reply to a thread or conversation."""
    return publish_thread(text=text, media_type="TEXT", reply_to_id=thread_id, config=config)


def get_thread_insights(thread_id: str, config: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Retrieve metrics (views, likes, replies, reposts, quotes) for a thread post."""
    cfg = config or load_meta_config()
    token = cfg["threads_access_token"]

    res = meta_request(
        f"{thread_id}/insights",
        params={"metric": "views,likes,replies,reposts,quotes"},
        access_token=token,
        base_url=THREADS_GRAPH_BASE,
        version="v1.0",
    )
    return res.get("data", [])
