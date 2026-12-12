#!/usr/bin/env python3
"""Buffer API (GraphQL) client and TikTok batch publisher for Bear Pixel BR."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
from typing import Any, Optional
import urllib.error
import urllib.request
import uuid

BUFFER_GRAPHQL_ENDPOINT = "https://api.buffer.com"
SECRETS_DIR = Path(__file__).resolve().parent / ".secrets"
BUFFER_SECRETS_FILE = SECRETS_DIR / "buffer.json"
REPO_ROOT = Path(__file__).resolve().parent.parent
ROOT_ENV_FILE = REPO_ROOT / ".env"

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_POMF_BYTES = 1024 * 1024 * 1024
MAX_QUAX_BYTES = 256 * 1024 * 1024
DEFAULT_BRT_TIMES = ["19:00", "18:30", "19:00", "18:30", "19:00"]
WEEKLY5_DAY_OFFSETS = [0, 1, 2, 3, 5]
WEEKLY5_BRT_TIMES = ["19:00", "19:00", "16:00", "18:00", "19:00"]
CATBOX_API_URL = "https://catbox.moe/user/api.php"
LITTERBOX_API_URL = "https://litterbox.catbox.moe/resources/internals/api.php"
POMF_API_URL = "https://pomf.lain.la/upload.php"
QUAX_API_URL = "https://qu.ax/upload.php"
CLOUDINARY_UPLOAD_TEMPLATE = "https://api.cloudinary.com/v1_1/{cloud_name}/video/upload"
UPLOAD_HOST_CHOICES = ["auto", "pomf", "quax", "cloudinary", "catbox", "litterbox"]
SUPPORTED_SERVICES = ("tiktok", "instagram", "facebook")


def load_buffer_config() -> dict[str, Any]:
    """Load Buffer credentials from secrets file, environment, or .env."""
    config: dict[str, Any] = {}
    if BUFFER_SECRETS_FILE.exists():
        try:
            with open(BUFFER_SECRETS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    config = loaded
        except Exception:
            pass

    if not config.get("access_token"):
        token = os.environ.get("BUFFER_ACCESS_TOKEN")
        if token:
            config["access_token"] = token
            config["organization_id"] = os.environ.get("BUFFER_ORG_ID")

    if not config.get("access_token") and ROOT_ENV_FILE.exists():
        try:
            with open(ROOT_ENV_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("BUFFER_ACCESS_TOKEN="):
                        config["access_token"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    elif line.startswith("BUFFER_ORG_ID="):
                        config["organization_id"] = line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass

    if not config.get("access_token"):
        raise RuntimeError("Buffer access token not found in .secrets/buffer.json or .env")

    return config


def execute_graphql(query: str, variables: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Execute a GraphQL query/mutation against Buffer API."""
    config = load_buffer_config()
    payload: dict[str, Any] = {"query": query}
    if variables is not None:
        payload["variables"] = variables

    req = urllib.request.Request(
        BUFFER_GRAPHQL_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config['access_token']}",
            "Content-Type": "application/json",
            "User-Agent": "BearPixelBR-Toolkit/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if "errors" in data and not data.get("data"):
                raise RuntimeError(f"Buffer GraphQL error: {json.dumps(data['errors'], indent=2)}")
            return data
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Buffer API HTTP Error {e.code}: {err_body}") from e


def get_account_summary() -> dict[str, Any]:
    """Get connected Buffer account and organizations."""
    query = """
    query {
      account {
        id
        email
        organizations {
          id
          name
        }
      }
    }
    """
    res = execute_graphql(query)
    return res.get("data", {}).get("account", {})


def _resolve_org_id(config: Optional[dict[str, Any]] = None) -> str:
    cfg = config if config is not None else load_buffer_config()
    org_id = cfg.get("organization_id")
    if org_id:
        return str(org_id)
    acc = get_account_summary()
    orgs = acc.get("organizations", [])
    if not orgs:
        raise RuntimeError("No organizations found in Buffer account.")
    return str(orgs[0]["id"])


def list_channels() -> list[dict[str, Any]]:
    """List all connected channels for the primary organization."""
    org_id = _resolve_org_id()
    query = """
    query GetChannels($input: ChannelsInput!) {
      channels(input: $input) {
        id
        name
        service
        serviceId
      }
    }
    """
    res = execute_graphql(query, {"input": {"organizationId": org_id}})
    return res.get("data", {}).get("channels", [])


def get_channel_id(service: str = "tiktok", config: Optional[dict[str, Any]] = None) -> str:
    """Resolve the connected Buffer channel ID for a supported service from config or API."""
    svc_norm = service.strip().lower()
    if svc_norm not in SUPPORTED_SERVICES:
        raise ValueError(f"Unsupported Buffer service '{service}'. Use one of: {', '.join(SUPPORTED_SERVICES)}.")

    cfg = config if config is not None else load_buffer_config()
    channels_cfg = cfg.get("channels")
    if isinstance(channels_cfg, dict):
        entry = channels_cfg.get(svc_norm)
        if isinstance(entry, dict) and entry.get("id"):
            return str(entry["id"])
        if isinstance(entry, str) and entry.strip():
            return entry.strip()
    elif isinstance(channels_cfg, list):
        for ch in channels_cfg:
            if isinstance(ch, dict) and str(ch.get("service", "")).lower() == svc_norm and ch.get("id"):
                return str(ch["id"])

    for ch in list_channels():
        if str(ch.get("service", "")).lower() == svc_norm and ch.get("id"):
            return str(ch["id"])
    raise RuntimeError(f"No {svc_norm} channel found in Buffer configuration or account.")


def get_tiktok_channel_id(config: Optional[dict[str, Any]] = None) -> str:
    """Resolve the connected TikTok Buffer channel ID from config or API."""
    return get_channel_id("tiktok", config=config)


def sanitize_caption_for_service(text: str, service: str) -> str:
    """Fix known caption typos and adapt TikTok-only hashtags for Instagram/Facebook Reels."""
    out = re.sub(r"#trilhasorora\b", "#trilhasonora", str(text or ""), flags=re.IGNORECASE)
    svc_norm = service.strip().lower()
    if svc_norm in {"instagram", "facebook"}:
        has_reelsgames = bool(re.search(r"#reelsgames\b", out, flags=re.IGNORECASE))

        def _replace_tk_tag(_match: re.Match[str]) -> str:
            nonlocal has_reelsgames
            if not has_reelsgames:
                has_reelsgames = True
                return "#reelsgames"
            return ""

        out = re.sub(r"#(?:gamesnotiktok|tiktokgames|fyp)\b", _replace_tk_tag, out, flags=re.IGNORECASE)

    return "\n".join(" ".join(line.split()) for line in out.split("\n"))


def get_channel_details(channel_id: str) -> dict[str, Any]:
    """Fetch channel details including timezone and configured posting schedule."""
    query = """
    query GetChannelDetails($id: ChannelId!) {
      channel(input: { id: $id }) {
        id
        name
        service
        timezone
        postingSchedule {
          day
          times
          paused
        }
      }
    }
    """
    res = execute_graphql(query, {"id": channel_id})
    return res.get("data", {}).get("channel") or {}


def list_posts(
    channel_id: Optional[str] = None,
    limit: int = 20,
    service: str = "tiktok",
) -> list[dict[str, Any]]:
    """List scheduled/queued posts for a Buffer channel."""
    cfg = load_buffer_config()
    org_id = _resolve_org_id(cfg)
    svc_norm = service.strip().lower()
    target_ch = channel_id or (
        get_tiktok_channel_id(cfg) if svc_norm == "tiktok" else get_channel_id(svc_norm, cfg)
    )
    query = """
    query ListChannelPosts($orgId: OrganizationId!, $chId: ChannelId!, $limit: Int) {
      posts(input: { organizationId: $orgId, filter: { channelIds: [$chId] } }, first: $limit) {
        edges {
          node {
            id
            status
            dueAt
            text
            assets {
              __typename
              ... on VideoAsset {
                source
                thumbnail
              }
            }
          }
        }
      }
    }
    """
    res = execute_graphql(query, {"orgId": org_id, "chId": target_ch, "limit": limit})
    edges = (res.get("data", {}).get("posts") or {}).get("edges") or []
    return [edge["node"] for edge in edges if isinstance(edge, dict) and edge.get("node")]


def create_post(
    channel_id: str,
    text: str,
    video_url: Optional[str] = None,
    image_url: Optional[str] = None,
    due_at: Optional[str] = None,
    mode: str = "addToQueue",
    save_to_draft: bool = False,
    thumbnail_url: Optional[str] = None,
    video_title: Optional[str] = None,
    tiktok_title: Optional[str] = None,
    is_ai_generated: Optional[bool] = None,
    service: Optional[str] = None,
    post_type: Optional[str] = None,
    should_share_to_feed: bool = True,
    first_comment: Optional[str] = None,
) -> dict[str, Any]:
    """Create or schedule a post on Buffer.

    Raises RuntimeError if Buffer rejects the post via an error union type.
    """
    assets: list[dict[str, Any]] = []
    if video_url:
        video_asset: dict[str, Any] = {"url": video_url}
        if thumbnail_url:
            video_asset["thumbnailUrl"] = thumbnail_url
        if video_title:
            video_asset["metadata"] = {"title": video_title}
        assets.append({"video": video_asset})
    elif image_url:
        assets.append({"image": {"url": image_url}})

    input_payload: dict[str, Any] = {
        "channelId": channel_id,
        "text": text,
        "mode": mode,
        "schedulingType": "automatic",
        "needsApproval": False,
        "assets": assets,
        "saveToDraft": save_to_draft,
    }
    if due_at:
        input_payload["dueAt"] = due_at
        input_payload["mode"] = "customScheduled"

    svc_norm = service.strip().lower() if service else None
    if svc_norm == "instagram":
        ig_meta: dict[str, Any] = {
            "type": post_type or ("reel" if video_url else "post"),
            "shouldShareToFeed": bool(should_share_to_feed),
        }
        if first_comment:
            ig_meta["firstComment"] = first_comment
        if is_ai_generated is not None:
            ig_meta["isAiGenerated"] = bool(is_ai_generated)
        input_payload["metadata"] = {"instagram": ig_meta}
    elif svc_norm == "facebook":
        fb_meta: dict[str, Any] = {
            "type": post_type or ("reel" if video_url else "post"),
        }
        if first_comment:
            fb_meta["firstComment"] = first_comment
        input_payload["metadata"] = {"facebook": fb_meta}
    elif tiktok_title is not None or is_ai_generated is not None:
        tk_meta: dict[str, Any] = {}
        if tiktok_title is not None:
            tk_meta["title"] = tiktok_title
        if is_ai_generated is not None:
            tk_meta["isAiGenerated"] = bool(is_ai_generated)
        input_payload["metadata"] = {"tiktok": tk_meta}

    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        __typename
        ... on PostActionSuccess {
          post {
            id
            status
            dueAt
          }
        }
        ... on InvalidInputError {
          message
        }
        ... on UnauthorizedError {
          message
        }
        ... on UnexpectedError {
          message
        }
        ... on LimitReachedError {
          message
        }
        ... on NotFoundError {
          message
        }
      }
    }
    """
    res = execute_graphql(mutation, {"input": input_payload})
    _check_post_action_result(res, "createPost")
    return res


def _check_post_action_result(res: dict[str, Any], op_name: str) -> dict[str, Any]:
    """Raise RuntimeError when a Buffer Post mutation returns an error union."""
    action = (res.get("data") or {}).get(op_name) or {}
    typename = action.get("__typename")
    if typename and typename != "PostActionSuccess":
        msg = action.get("message") or f"Buffer rejected post ({typename})"
        raise RuntimeError(f"Buffer {op_name} failed ({typename}): {msg}")
    return res


def edit_post(
    post_id: str,
    due_at: Optional[str] = None,
    mode: Optional[str] = None,
    video_url: Optional[str] = None,
    text: Optional[str] = None,
) -> dict[str, Any]:
    """Edit a Buffer post's schedule time, video URL, and/or caption in-place."""
    mutation = """
    mutation EditPost($input: EditPostInput!) {
      editPost(input: $input) {
        __typename
        ... on PostActionSuccess {
          post {
            id
            status
            dueAt
            assets {
              ... on VideoAsset {
                source
              }
            }
          }
        }
        ... on InvalidInputError {
          message
        }
        ... on UnauthorizedError {
          message
        }
        ... on UnexpectedError {
          message
        }
        ... on NotFoundError {
          message
        }
      }
    }
    """
    payload: dict[str, Any] = {"id": post_id}
    if due_at is not None:
        payload["dueAt"] = due_at
        payload["mode"] = mode or "customScheduled"
    elif mode is not None:
        payload["mode"] = mode
    if video_url is not None:
        payload["assets"] = [{"video": {"url": video_url}}]
    if text is not None:
        payload["text"] = text

    res = execute_graphql(mutation, {"input": payload})
    _check_post_action_result(res, "editPost")
    return res


def edit_post_video(post_id: str, video_url: str) -> dict[str, Any]:
    """Replace a Buffer post's video asset URL in-place without changing text or dueAt."""
    return edit_post(post_id=post_id, video_url=video_url)


def _load_cloudinary_env() -> tuple[Optional[str], Optional[str]]:
    """Read Cloudinary cloud name and unsigned upload preset from env or .env."""
    cloud_name = (os.environ.get("CLOUDINARY_CLOUD_NAME") or "").strip() or None
    preset = (os.environ.get("CLOUDINARY_UPLOAD_PRESET") or "").strip() or None
    if (not cloud_name or not preset) and ROOT_ENV_FILE.exists():
        try:
            with open(ROOT_ENV_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if not cloud_name and line.startswith("CLOUDINARY_CLOUD_NAME="):
                        cloud_name = line.split("=", 1)[1].strip().strip('"').strip("'") or None
                    elif not preset and line.startswith("CLOUDINARY_UPLOAD_PRESET="):
                        preset = line.split("=", 1)[1].strip().strip('"').strip("'") or None
        except Exception:
            pass
    return cloud_name, preset


def verify_video_url_readable(url: str, timeout: int = 15) -> dict[str, Any]:
    """Validate via HTTP HEAD that a video URL returns 2xx/3xx and Content-Length > 0."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BearPixelBR-Toolkit/1.0"},
        method="HEAD",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        if status >= 400:
            raise RuntimeError(f"Video URL '{url}' failed HEAD check: status={status}")
        raw_cl = resp.headers.get("Content-Length") if hasattr(resp, "headers") else None
        content_type = resp.headers.get("Content-Type", "") if hasattr(resp, "headers") else ""

    try:
        cl = int(str(raw_cl).strip()) if raw_cl is not None else 0
    except ValueError:
        cl = 0
    if cl <= 0:
        raise RuntimeError(f"Video URL '{url}' failed HEAD check: Content-Length={raw_cl or 0}")
    return {"url": url, "content_length": cl, "content_type": content_type}


def _build_multipart_body(
    fields: list[tuple[str, str]],
    file_field: str,
    file_path: Path,
) -> tuple[bytes, str]:
    boundary = f"----BearPixelBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    mime = mimetypes.guess_type(file_path.name)[0] or "video/mp4"
    file_bytes = file_path.read_bytes()
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + b"\r\n"
        + f"--{boundary}--\r\n".encode("utf-8")
    )
    return b"".join(parts), boundary


def _upload_to_single_host(
    path: Path,
    host_norm: str,
    litterbox_time: str = "72h",
    timeout: int = 180,
) -> str:
    size = path.stat().st_size
    max_map = {
        "catbox": MAX_UPLOAD_BYTES,
        "litterbox": MAX_UPLOAD_BYTES,
        "pomf": MAX_POMF_BYTES,
        "quax": MAX_QUAX_BYTES,
        "cloudinary": MAX_UPLOAD_BYTES,
    }
    max_allowed = max_map.get(host_norm)
    if max_allowed is None:
        raise ValueError(f"Unsupported upload host '{host_norm}'. Use one of: {', '.join(UPLOAD_HOST_CHOICES)}.")
    if size <= 0 or size > max_allowed:
        raise ValueError(
            f"Video file '{path.name}' size ({size} bytes) must be between 1 byte and {max_allowed} bytes."
        )

    fields: list[tuple[str, str]]
    if host_norm == "cloudinary":
        cloud_name, preset = _load_cloudinary_env()
        if not cloud_name or not preset:
            raise RuntimeError("CLOUDINARY_CLOUD_NAME and CLOUDINARY_UPLOAD_PRESET must be set for host='cloudinary'.")
        endpoint = CLOUDINARY_UPLOAD_TEMPLATE.format(cloud_name=cloud_name)
        fields = [("upload_preset", preset)]
        file_field = "file"
    elif host_norm == "pomf":
        endpoint = POMF_API_URL
        fields = []
        file_field = "files[]"
    elif host_norm == "quax":
        endpoint = QUAX_API_URL
        fields = [("expiry", "-1")]
        file_field = "files[]"
    elif host_norm == "catbox":
        endpoint = CATBOX_API_URL
        fields = [("reqtype", "fileupload")]
        file_field = "fileToUpload"
    else:  # litterbox
        endpoint = LITTERBOX_API_URL
        fields = [("reqtype", "fileupload"), ("time", litterbox_time)]
        file_field = "fileToUpload"

    body, boundary = _build_multipart_body(fields, file_field, path)
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
            "User-Agent": "BearPixelBR-Toolkit/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_text = resp.read().decode("utf-8", errors="ignore").strip()

    if host_norm == "cloudinary":
        data = json.loads(raw_text)
        url = str(data.get("secure_url") or data.get("url") or "").strip()
    elif host_norm in {"pomf", "quax"}:
        data = json.loads(raw_text)
        files = data.get("files") if isinstance(data, dict) else None
        if not data.get("success") or not files or not isinstance(files, list):
            raise RuntimeError(f"Unexpected JSON response from {host_norm}: {raw_text[:200]}")
        url = str(files[0].get("url") or "").strip().replace("\\/", "/")
    else:
        url = raw_text

    if not url.startswith("https://"):
        raise RuntimeError(f"Unexpected response from {host_norm} upload host: {raw_text[:200]}")
    return url


def upload_video_to_host(
    video_path: Path,
    host: str = "auto",
    litterbox_time: str = "72h",
    timeout: int = 180,
    verify_head: bool = True,
) -> str:
    """Upload a local video to a permanent public HTTPS host and verify HTTP HEAD readability."""
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")

    host_norm = host.strip().lower()
    if host_norm == "auto":
        cloud_name, preset = _load_cloudinary_env()
        candidates = ["cloudinary"] if (cloud_name and preset) else ["pomf", "quax"]
        errors: list[str] = []
        for cand in candidates:
            try:
                url = _upload_to_single_host(path, cand, litterbox_time=litterbox_time, timeout=timeout)
                if verify_head:
                    verify_video_url_readable(url)
                return url
            except Exception as exc:
                errors.append(f"{cand}: {exc}")
        raise RuntimeError(f"All permanent upload hosts failed for '{path.name}': {'; '.join(errors)}")

    url = _upload_to_single_host(path, host_norm, litterbox_time=litterbox_time, timeout=timeout)
    if verify_head:
        verify_video_url_readable(url)
    return url


def compute_episode_schedule(
    count: int,
    start_date: str,
    times_brt: Optional[list[str]] = None,
    step_days: int = 1,
    tz_offset_hours: int = -3,
    cadence: str = "daily",
) -> list[str]:
    """Compute ISO-8601 UTC schedule timestamps from BRT start date and cadence ('daily' or 'weekly5')."""
    if count <= 0:
        return []
    base_date = datetime.strptime(start_date.strip(), "%Y-%m-%d").date()
    local_tz = timezone(timedelta(hours=tz_offset_hours))
    custom_clocks = [t.strip() for t in (times_brt or []) if t.strip()]
    cadence_norm = cadence.strip().lower()
    if cadence_norm not in {"daily", "weekly5"}:
        raise ValueError(f"Unsupported cadence '{cadence}'. Use 'daily' or 'weekly5'.")

    timestamps: list[str] = []
    for idx in range(count):
        if cadence_norm == "weekly5":
            week = idx // len(WEEKLY5_DAY_OFFSETS)
            slot_idx = idx % len(WEEKLY5_DAY_OFFSETS)
            day_offset = week * 7 + WEEKLY5_DAY_OFFSETS[slot_idx]
            clock_str = custom_clocks[idx % len(custom_clocks)] if custom_clocks else WEEKLY5_BRT_TIMES[slot_idx]
        else:
            day_offset = idx * step_days
            clock_list = custom_clocks or DEFAULT_BRT_TIMES
            clock_str = clock_list[idx % len(clock_list)]

        hh, mm = (int(p) for p in clock_str.split(":", 1))
        day_date = base_date + timedelta(days=day_offset)
        local_dt = datetime(day_date.year, day_date.month, day_date.day, hh, mm, tzinfo=local_tz)
        timestamps.append(local_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return timestamps


def _resolve_video_path(raw_path: str, manifest_dir: Path) -> Path:
    cand = Path(raw_path)
    if cand.is_absolute() or cand.exists():
        return cand
    repo_cand = REPO_ROOT / cand
    if repo_cand.exists():
        return repo_cand
    rel_cand = manifest_dir / cand
    if rel_cand.exists():
        return rel_cand
    return repo_cand


def _normalize_text(text: str) -> str:
    return " ".join(str(text or "").split()).strip().lower()


def schedule_episode_cuts(
    manifest_path: Path,
    channel_id: Optional[str] = None,
    mode: str = "customScheduled",
    start_date: Optional[str] = None,
    times_brt: Optional[list[str]] = None,
    step_days: int = 1,
    cadence: str = "weekly5",
    host: str = "auto",
    save_to_draft: bool = False,
    dry_run: bool = False,
    allow_duplicates: bool = False,
    service: str = "tiktok",
    should_share_to_feed: bool = True,
    shared_video_urls: Optional[dict[str, str]] = None,
) -> list[dict[str, Any]]:
    """Upload and schedule all episode vertical cuts to Buffer for a target social service."""
    m_path = Path(manifest_path)
    payload = json.loads(m_path.read_text(encoding="utf-8"))
    cuts = payload.get("cuts") if isinstance(payload, dict) else payload
    if not isinstance(cuts, list) or not cuts:
        raise ValueError(f"Manifest '{m_path}' does not contain any vertical cuts.")

    svc_norm = service.strip().lower()
    if svc_norm not in SUPPORTED_SERVICES:
        raise ValueError(f"Unsupported Buffer service '{service}'. Use one of: {', '.join(SUPPORTED_SERVICES)}.")

    resolved_ch_id = channel_id or (
        get_tiktok_channel_id() if svc_norm == "tiktok" else get_channel_id(svc_norm)
    )

    existing_texts: set[str] = set()
    if not allow_duplicates:
        for post in list_posts(channel_id=resolved_ch_id, limit=50, service=svc_norm):
            norm = _normalize_text(post.get("text", ""))
            if norm:
                existing_texts.add(norm)

    computed_due_ats: list[Optional[str]] = [cut.get("due_at") for cut in cuts]
    if mode == "customScheduled":
        if any(due is None for due in computed_due_ats):
            if not start_date:
                raise ValueError("--start-date (YYYY-MM-DD) is required when mode=customScheduled and cuts lack due_at.")
            fallback_times = compute_episode_schedule(
                len(cuts),
                start_date=start_date,
                times_brt=times_brt,
                step_days=step_days,
                cadence=cadence,
            )
            computed_due_ats = [d or fallback_times[idx] for idx, d in enumerate(computed_due_ats)]

    results: list[dict[str, Any]] = []
    for idx, cut in enumerate(cuts):
        cut_id = str(cut.get("id") or f"cut_{idx + 1:02d}")
        raw_caption = str(cut.get("caption") or cut.get("hook_title") or "").strip()
        if not raw_caption:
            raise ValueError(f"Cut '{cut_id}' is missing caption/hook_title.")

        caption = (
            sanitize_caption_for_service(raw_caption, svc_norm)
            if svc_norm in {"instagram", "facebook"}
            else raw_caption
        )

        due_at = computed_due_ats[idx] if mode == "customScheduled" else None
        effective_mode = "customScheduled" if due_at else mode

        if not allow_duplicates and _normalize_text(caption) in existing_texts:
            results.append(
                {
                    "id": cut_id,
                    "service": svc_norm,
                    "compositionId": cut.get("compositionId"),
                    "slot_type": cut.get("slot_type"),
                    "status": "skipped_duplicate",
                    "due_at": due_at,
                    "caption": caption,
                }
            )
            continue

        existing_url = cut.get("video_url")
        resolved_video: Optional[Path] = None
        if not existing_url:
            raw_v = cut.get("video_file")
            if not raw_v:
                raise ValueError(f"Cut '{cut_id}' has neither video_url nor video_file.")
            resolved_video = _resolve_video_path(str(raw_v), m_path.parent)
            if not resolved_video.is_file():
                raise FileNotFoundError(f"Video file for cut '{cut_id}' not found: {resolved_video}")

        if dry_run:
            results.append(
                {
                    "id": cut_id,
                    "service": svc_norm,
                    "compositionId": cut.get("compositionId"),
                    "slot_type": cut.get("slot_type"),
                    "status": "dry_run",
                    "channel_id": resolved_ch_id,
                    "mode": effective_mode,
                    "due_at": due_at,
                    "host": host if not existing_url else "external_url",
                    "video_file": str(resolved_video) if resolved_video else None,
                    "video_url": existing_url,
                    "caption": caption,
                    "first_comment": cut.get("first_comment"),
                }
            )
            continue

        if existing_url:
            video_url = str(existing_url)
        else:
            cache_key = str(resolved_video.resolve()) if resolved_video else cut_id
            if shared_video_urls is not None and cache_key in shared_video_urls:
                video_url = shared_video_urls[cache_key]
            else:
                video_url = upload_video_to_host(resolved_video, host=host)
                if shared_video_urls is not None:
                    shared_video_urls[cache_key] = video_url

        res = create_post(
            channel_id=resolved_ch_id,
            text=caption,
            video_url=video_url,
            due_at=due_at,
            mode=effective_mode,
            save_to_draft=save_to_draft,
            tiktok_title=cut.get("hook_title") if svc_norm == "tiktok" else None,
            service=svc_norm,
            should_share_to_feed=should_share_to_feed,
            first_comment=cut.get("first_comment"),
        )
        post_obj = ((res.get("data") or {}).get("createPost") or {}).get("post") or {}
        existing_texts.add(_normalize_text(caption))
        results.append(
            {
                "id": cut_id,
                "service": svc_norm,
                "compositionId": cut.get("compositionId"),
                "slot_type": cut.get("slot_type"),
                "status": post_obj.get("status", "scheduled"),
                "post_id": post_obj.get("id"),
                "due_at": post_obj.get("dueAt") or due_at,
                "video_url": video_url,
            }
        )
    return results


def _has_expiring_litterbox_asset(post: dict[str, Any]) -> bool:
    for asset in post.get("assets") or []:
        src = str(asset.get("source") or "")
        if "litter.catbox.moe" in src:
            return True
    return False


def _cmd_status(as_json: bool = False) -> int:
    acc = get_account_summary()
    channels = list_channels()
    channel_details: dict[str, Any] = {}
    tiktok_details: dict[str, Any] = {}
    for ch in channels:
        ch_id = ch.get("id")
        if not ch_id:
            continue
        det = get_channel_details(ch_id)
        channel_details[str(ch_id)] = det
        if str(ch.get("service", "")).lower() == "tiktok" and not tiktok_details:
            tiktok_details = det

    payload = {
        "account": {"id": acc.get("id"), "email": acc.get("email"), "organizations": acc.get("organizations", [])},
        "channels": channels,
        "channel_details": channel_details,
        "tiktok_details": tiktok_details,
    }
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(f"✅ Buffer Account: {acc.get('email')} (ID: {acc.get('id')})")
    print(f"📡 Connected Channels ({len(channels)}):")
    for ch in channels:
        print(f"  - [{str(ch.get('service', '')).upper()}] {ch.get('name')} (ID: {ch.get('id')})")
    for ch in channels:
        det = channel_details.get(str(ch.get("id"))) or {}
        if det.get("postingSchedule"):
            slots = [
                f"{s['day']}:{','.join(s.get('times') or []) or 'off'}"
                for s in det["postingSchedule"]
                if not s.get("paused")
            ]
            svc_label = str(ch.get("service", "")).upper()
            print(f"🗓️  {svc_label} Queue ({det.get('timezone')}): {' | '.join(slots)}")
    return 0


def _cmd_posts(
    channel_id: Optional[str],
    limit: int,
    service: str = "tiktok",
    as_json: bool = False,
) -> int:
    posts = list_posts(channel_id=channel_id, limit=limit, service=service)
    if as_json:
        print(json.dumps(posts, indent=2, ensure_ascii=False))
        return 0

    print(f"📋 Scheduled/Queued Buffer Posts [{service}] ({len(posts)}):")
    for p in posts:
        warn = " ⚠️ litter.catbox.moe (expira em 72h)" if _has_expiring_litterbox_asset(p) else ""
        preview = " ".join(str(p.get("text") or "").split())[:72]
        print(f"  - [{p.get('status')}] {p.get('dueAt')} | {p.get('id')} | {preview}...{warn}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buffer GraphQL CLI & Multi-Platform Publisher for Bear Pixel BR")
    parser.add_argument("--list-channels", action="store_true", help="List connected social channels")
    parser.add_argument("--status", action="store_true", help="Check Buffer connection status")
    parser.add_argument("--json", action="store_true", help="Output JSON")

    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser("status", help="Show Buffer account, channels, and posting schedules")
    p_status.add_argument("--json", action="store_true")

    p_posts = sub.add_parser("posts", help="List scheduled/queued posts on a Buffer channel")
    p_posts.add_argument("--service", default="tiktok", choices=SUPPORTED_SERVICES)
    p_posts.add_argument("--channel-id")
    p_posts.add_argument("--limit", type=int, default=20)
    p_posts.add_argument("--json", action="store_true")

    p_pub = sub.add_parser("publish", help="Upload (if local) and publish/schedule a single vertical video")
    src = p_pub.add_mutually_exclusive_group(required=True)
    src.add_argument("--video-file", type=Path)
    src.add_argument("--video-url")
    p_pub.add_argument("--caption", required=True)
    p_pub.add_argument("--title", help="Optional TikTok/video title")
    p_pub.add_argument("--service", default="tiktok", choices=SUPPORTED_SERVICES)
    p_pub.add_argument("--first-comment", help="Optional first comment (Instagram/Facebook Reels)")
    p_pub.add_argument("--no-share-to-feed", action="store_true", help="Do not share Instagram Reel to main feed")
    p_pub.add_argument("--due-at", help="UTC ISO8601 timestamp (e.g. 2026-12-10T22:00:00Z)")
    p_pub.add_argument("--mode", default="addToQueue", choices=["addToQueue", "customScheduled", "shareNext", "shareNow"])
    p_pub.add_argument("--host", default="auto", choices=UPLOAD_HOST_CHOICES)
    p_pub.add_argument("--channel-id")
    p_pub.add_argument("--draft", action="store_true")
    p_pub.add_argument("--dry-run", action="store_true")
    p_pub.add_argument("--json", action="store_true")

    p_ep = sub.add_parser("schedule-episode", help="Schedule episode vertical cuts across TikTok/Instagram/Facebook")
    p_ep.add_argument("--manifest", type=Path, required=True)
    p_ep.add_argument("--services", default="tiktok", help="Comma-separated services: tiktok,instagram,facebook")
    p_ep.add_argument("--channel-id")
    p_ep.add_argument("--mode", default="customScheduled", choices=["customScheduled", "addToQueue"])
    p_ep.add_argument("--start-date", help="First cut date in BRT (YYYY-MM-DD)")
    p_ep.add_argument("--times", help="Comma-separated BRT HH:MM schedule times")
    p_ep.add_argument("--step-days", type=int, default=1)
    p_ep.add_argument("--cadence", default="weekly5", choices=["weekly5", "daily"], help="weekly5 (Qui/Sex/Sáb/Dom/Ter) ou daily")
    p_ep.add_argument("--host", default="auto", choices=UPLOAD_HOST_CHOICES)
    p_ep.add_argument("--no-share-to-feed", action="store_true", help="Do not share Instagram Reels to main feed")
    p_ep.add_argument("--draft", action="store_true")
    p_ep.add_argument("--allow-duplicates", action="store_true")
    p_ep.add_argument("--dry-run", action="store_true")
    p_ep.add_argument("--json", action="store_true")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json", False))

    if args.command == "posts":
        return _cmd_posts(channel_id=args.channel_id, limit=args.limit, service=args.service, as_json=as_json)

    if args.command == "publish":
        svc_norm = args.service.strip().lower()
        ch_id = args.channel_id or (get_tiktok_channel_id() if svc_norm == "tiktok" else get_channel_id(svc_norm))
        due_at = args.due_at
        mode = "customScheduled" if due_at else args.mode
        caption = sanitize_caption_for_service(args.caption, svc_norm) if svc_norm in {"instagram", "facebook"} else args.caption
        if args.video_file and not args.video_file.is_file():
            raise FileNotFoundError(f"Video file not found: {args.video_file}")
        if args.dry_run:
            out = {
                "status": "dry_run",
                "service": svc_norm,
                "channel_id": ch_id,
                "mode": mode,
                "due_at": due_at,
                "save_to_draft": args.draft,
                "host": args.host if args.video_file else "external_url",
                "video_file": str(args.video_file) if args.video_file else None,
                "video_url": args.video_url,
                "caption": caption,
                "first_comment": args.first_comment,
                "should_share_to_feed": not args.no_share_to_feed,
            }
            print(json.dumps(out, indent=2, ensure_ascii=False) if as_json else f"🧪 [DRY-RUN] {out}")
            return 0
        url = args.video_url or upload_video_to_host(args.video_file, host=args.host)
        res = create_post(
            channel_id=ch_id,
            text=caption,
            video_url=url,
            due_at=due_at,
            mode=mode,
            save_to_draft=args.draft,
            tiktok_title=args.title if svc_norm == "tiktok" else None,
            service=svc_norm,
            should_share_to_feed=not args.no_share_to_feed,
            first_comment=args.first_comment,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False) if as_json else f"✅ Post criado no Buffer: {res}")
        return 0

    if args.command == "schedule-episode":
        times_list = [t.strip() for t in args.times.split(",")] if args.times else None
        services = [s.strip().lower() for s in args.services.split(",") if s.strip()]
        if not services:
            raise ValueError("--services cannot be empty.")
        for svc in services:
            if svc not in SUPPORTED_SERVICES:
                raise ValueError(f"Unsupported Buffer service '{svc}'. Use one of: {', '.join(SUPPORTED_SERVICES)}.")
        if len(services) > 1 and args.channel_id:
            raise ValueError("--channel-id cannot be combined with multiple --services.")

        shared_video_urls: dict[str, str] = {}
        all_results: list[dict[str, Any]] = []
        for svc in services:
            svc_results = schedule_episode_cuts(
                manifest_path=args.manifest,
                channel_id=args.channel_id,
                mode=args.mode,
                start_date=args.start_date,
                times_brt=times_list,
                step_days=args.step_days,
                cadence=args.cadence,
                host=args.host,
                save_to_draft=args.draft,
                dry_run=args.dry_run,
                allow_duplicates=args.allow_duplicates,
                service=svc,
                should_share_to_feed=not args.no_share_to_feed,
                shared_video_urls=shared_video_urls,
            )
            all_results.extend(svc_results)

        if as_json:
            print(json.dumps(all_results, indent=2, ensure_ascii=False))
        else:
            for item in all_results:
                print(
                    f"  - [{item.get('service')}] {item['id']} ({item.get('slot_type')}): "
                    f"{item['status']} | due={item.get('due_at')}"
                )
        return 0

    if args.command == "status" or args.status or args.list_channels or args.command is None:
        return _cmd_status(as_json=as_json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
