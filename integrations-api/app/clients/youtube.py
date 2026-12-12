"""YouTube Data v3, Analytics v2, and Reporting v1 client for Bear Pixel."""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import date, timedelta
import io
import json
import os
from pathlib import Path
import threading
from typing import Any
from urllib.parse import urlparse

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
import google_auth_httplib2
import httplib2
import httpx
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..config import Settings, validate_public_https_url

YOUTUBE_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)
REACH_REPORT_TYPES: tuple[str, ...] = (
    "channel_reach_basic_a1",
    "channel_reach_combined_a1",
)
VALID_PRIVACY_STATES = frozenset({"private", "unlisted", "public"})
MAX_TAG_BUDGET_CHARS = 500
MAX_THUMB_BYTES = 50 * 1024 * 1024
WRITABLE_STATUS_FIELDS = (
    "privacyStatus",
    "publishAt",
    "license",
    "embeddable",
    "publicStatsViewable",
    "selfDeclaredMadeForKids",
    "containsSyntheticMedia",
)
_TOKEN_LOCK = threading.Lock()


class YouTubeIntegrationError(RuntimeError):
    """Base error raised for YouTube integration failures."""


class YouTubeAuthError(YouTubeIntegrationError):
    """Raised when OAuth credentials are missing, expired, or revoked."""


@dataclass(frozen=True)
class YouTubeServices:
    """Authenticated Google API clients for YouTube."""

    data: Resource
    analytics: Resource
    reporting: Resource
    credentials: Credentials


def _save_token_atomic(token_path: Path, raw_json: str) -> None:
    token_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = token_path.with_suffix(".json.tmp")
    tmp_path.write_text(raw_json, encoding="utf-8")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, token_path)
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass


def save_token_payload(settings: Settings, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and atomically store a YouTube OAuth authorized_user JSON payload."""
    required = {"refresh_token", "client_id", "client_secret", "token_uri"}
    missing = sorted(k for k in required if not str(payload.get(k) or "").strip())
    if missing:
        raise ValueError(f"Payload de token inválido. Campos obrigatórios ausentes: {missing}")

    with _TOKEN_LOCK:
        _save_token_atomic(settings.youtube_token_path, json.dumps(payload, indent=2, ensure_ascii=False))
    return get_token_status(settings)


def get_token_status(settings: Settings) -> dict[str, Any]:
    """Inspect local YouTube OAuth token status without leaking secret values."""
    token_path = settings.youtube_token_path
    if not token_path.is_file():
        return {
            "configured": False,
            "valid": False,
            "expired": None,
            "has_refresh_token": False,
            "expiry_utc": None,
            "scopes": [],
            "error": f"Token não encontrado em {token_path}.",
        }

    try:
        raw = json.loads(token_path.read_text(encoding="utf-8"))
        creds = Credentials.from_authorized_user_info(raw, list(YOUTUBE_SCOPES))
        expiry_utc = creds.expiry.strftime("%Y-%m-%dT%H:%M:%SZ") if creds.expiry else None
        return {
            "configured": True,
            "valid": bool(creds.valid),
            "expired": bool(creds.expired),
            "has_refresh_token": bool(creds.refresh_token),
            "expiry_utc": expiry_utc,
            "scopes": list(creds.scopes or []),
            "error": None,
        }
    except Exception as exc:
        return {
            "configured": False,
            "valid": False,
            "expired": None,
            "has_refresh_token": False,
            "expiry_utc": None,
            "scopes": [],
            "error": str(exc),
        }


def _retrying_requests_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.3,
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


def _retrying_authorized_session(creds: Credentials) -> AuthorizedSession:
    session = AuthorizedSession(creds)
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.3,
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


def load_credentials(settings: Settings) -> Credentials:
    """Load and transparently refresh YouTube OAuth credentials under a thread lock."""
    token_path = settings.youtube_token_path
    with _TOKEN_LOCK:
        if not token_path.is_file():
            raise YouTubeAuthError(
                f"Arquivo youtube_token.json não encontrado em {token_path}. "
                "Sincronize o token via sync_secrets.py ou POST /api/youtube/token."
            )
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), list(YOUTUBE_SCOPES))
        except Exception as exc:
            raise YouTubeAuthError(f"Token do YouTube inválido: {exc}") from exc

        if creds.valid:
            return creds

        if creds.expired and creds.refresh_token:
            try:
                with _retrying_requests_session() as sess:
                    creds.refresh(Request(session=sess))
                _save_token_atomic(token_path, creds.to_json())
                return creds
            except RefreshError as exc:
                raise YouTubeAuthError(
                    "Refresh token do YouTube expirado ou revogado (invalid_grant). "
                    "Execute `youtube_cli.py auth` localmente e envie o novo token para POST /api/youtube/token."
                ) from exc
            except Exception as exc:
                raise YouTubeIntegrationError(
                    f"Erro de conexão ao renovar token do YouTube: {exc}"
                ) from exc

        raise YouTubeAuthError("Credenciais do YouTube inválidas e sem refresh_token disponível.")


def build_youtube_services(settings: Settings) -> YouTubeServices:
    """Build authenticated YouTube Data, Analytics, and Reporting clients."""
    creds = load_credentials(settings)
    return YouTubeServices(
        data=build(
            "youtube",
            "v3",
            http=google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=45)),
            cache_discovery=False,
        ),
        analytics=build(
            "youtubeAnalytics",
            "v2",
            http=google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=45)),
            cache_discovery=False,
        ),
        reporting=build(
            "youtubereporting",
            "v1",
            http=google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=45)),
            cache_discovery=False,
        ),
        credentials=creds,
    )


def _rows_to_dicts(response: dict[str, Any]) -> list[dict[str, Any]]:
    headers = [col["name"] for col in response.get("columnHeaders", [])]
    rows = response.get("rows", []) or []
    return [dict(zip(headers, row)) for row in rows]


def default_date_range(days: int = 28) -> tuple[str, str]:
    """Return (start_date, end_date) ISO strings covering the last `days` days."""
    end = date.today()
    start = end - timedelta(days=max(1, days))
    return start.isoformat(), end.isoformat()


def parse_tags(raw_tags: str | list[str] | None) -> list[str]:
    """Normalize, deduplicate case-insensitively, and enforce YouTube's 500-char tag budget."""
    if not raw_tags:
        return []
    candidates = raw_tags.split(",") if isinstance(raw_tags, str) else list(raw_tags)

    cleaned: list[str] = []
    seen_lower: set[str] = set()
    used_chars = 0
    for item in candidates:
        tag = str(item).strip()
        if not tag or tag.lower() in seen_lower:
            continue
        added_len = len(tag) + (1 if cleaned else 0)
        if used_chars + added_len > MAX_TAG_BUDGET_CHARS:
            break
        seen_lower.add(tag.lower())
        cleaned.append(tag)
        used_chars += added_len
    return cleaned


def _get_channel_and_uploads_playlist(youtube_data: Resource) -> tuple[dict[str, Any], str]:
    items = (
        youtube_data.channels()
        .list(part="id,snippet,contentDetails,statistics", mine=True)
        .execute()
        .get("items", [])
    )
    if not items:
        raise YouTubeIntegrationError("Nenhum canal do YouTube encontrado para a conta autenticada.")
    ch = items[0]
    stats = ch.get("statistics", {})
    channel = {
        "channel_id": ch["id"],
        "title": ch["snippet"]["title"],
        "custom_url": ch["snippet"].get("customUrl"),
        "subscribers": int(stats.get("subscriberCount", 0)),
        "views": int(stats.get("viewCount", 0)),
        "videos": int(stats.get("videoCount", 0)),
    }
    uploads_playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    return channel, uploads_playlist


def list_videos(services: YouTubeServices, max_results: int = 20, include_description: bool = False) -> dict[str, Any]:
    """List recent uploads from the authenticated YouTube channel."""
    channel, uploads_playlist = _get_channel_and_uploads_playlist(services.data)
    pl_items = (
        services.data.playlistItems()
        .list(part="contentDetails", playlistId=uploads_playlist, maxResults=min(max(1, max_results), 50))
        .execute()
        .get("items", [])
    )
    video_ids = [it["contentDetails"]["videoId"] for it in pl_items]
    videos: list[dict[str, Any]] = []
    if video_ids:
        raw_videos = (
            services.data.videos()
            .list(part="snippet,status,statistics,contentDetails", id=",".join(video_ids))
            .execute()
            .get("items", [])
        )
        for v in raw_videos:
            snip = v.get("snippet", {})
            st = v.get("status", {})
            stats = v.get("statistics", {})
            cd = v.get("contentDetails", {})
            entry: dict[str, Any] = {
                "video_id": v["id"],
                "url": f"https://www.youtube.com/watch?v={v['id']}",
                "title": snip.get("title"),
                "published_at": snip.get("publishedAt"),
                "privacy": st.get("privacyStatus"),
                "publish_at": st.get("publishAt"),
                "duration": cd.get("duration"),
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0)),
                "tags_count": len(snip.get("tags") or []),
            }
            if include_description:
                entry["description"] = snip.get("description", "")
                entry["tags"] = snip.get("tags") or []
            videos.append(entry)

    return {"channel": channel, "videos": videos}


def list_playlists(services: YouTubeServices, max_results: int = 25) -> list[dict[str, Any]]:
    """List playlists owned by the authenticated YouTube channel."""
    items = (
        services.data.playlists()
        .list(part="snippet,contentDetails,status", mine=True, maxResults=min(max(1, max_results), 50))
        .execute()
        .get("items", [])
    )
    return [
        {
            "playlist_id": p["id"],
            "title": p["snippet"]["title"],
            "item_count": p["contentDetails"]["itemCount"],
            "privacy": p["status"]["privacyStatus"],
        }
        for p in items
    ]


def get_channel_status(services: YouTubeServices, settings: Settings, limit: int = 15) -> dict[str, Any]:
    """Return full YouTube status: token health, channel summary, recent videos, playlists, reporting jobs."""
    data = list_videos(services, max_results=limit, include_description=False)
    playlists = list_playlists(services, max_results=25)
    jobs = services.reporting.jobs().list().execute().get("jobs", [])
    return {
        "token": get_token_status(settings),
        "channel": data["channel"],
        "recent_videos": data["videos"],
        "playlists": playlists,
        "reporting_jobs": [{"id": j["id"], "report_type": j["reportTypeId"]} for j in jobs],
    }


def get_video(services: YouTubeServices, video_id: str) -> dict[str, Any]:
    """Fetch complete snippet, status, statistics, and contentDetails for a single video."""
    items = (
        services.data.videos()
        .list(part="id,snippet,status,statistics,contentDetails", id=video_id.strip())
        .execute()
        .get("items", [])
    )
    if not items:
        raise KeyError(f"Vídeo {video_id!r} não encontrado.")
    v = items[0]
    snip = v.get("snippet", {})
    st = v.get("status", {})
    stats = v.get("statistics", {})
    cd = v.get("contentDetails", {})
    return {
        "video_id": v["id"],
        "url": f"https://www.youtube.com/watch?v={v['id']}",
        "title": snip.get("title"),
        "description": snip.get("description", ""),
        "tags": snip.get("tags") or [],
        "category_id": snip.get("categoryId"),
        "default_language": snip.get("defaultLanguage"),
        "published_at": snip.get("publishedAt"),
        "privacy": st.get("privacyStatus"),
        "publish_at": st.get("publishAt"),
        "made_for_kids": st.get("selfDeclaredMadeForKids"),
        "duration": cd.get("duration"),
        "views": int(stats.get("viewCount", 0)),
        "likes": int(stats.get("likeCount", 0)),
        "comments": int(stats.get("commentCount", 0)),
    }


def add_to_playlist(services: YouTubeServices, video_id: str, playlist_id: str) -> dict[str, Any]:
    """Insert an existing video into a YouTube playlist."""
    res = (
        services.data.playlistItems()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id.strip(),
                    "resourceId": {"kind": "youtube#video", "videoId": video_id.strip()},
                }
            },
        )
        .execute()
    )
    return {
        "playlist_item_id": res.get("id"),
        "playlist_id": playlist_id.strip(),
        "video_id": video_id.strip(),
    }


def update_video_metadata(
    services: YouTubeServices,
    video_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    tags: str | list[str] | None = None,
    privacy_status: str | None = None,
    category_id: str | None = None,
    publish_at: str | None = None,
    playlist_id: str | None = None,
) -> dict[str, Any]:
    """Safely update video metadata/schedule without deleting or clobbering existing fields."""
    clean_id = video_id.strip()
    if not any(
        x is not None for x in (title, description, tags, privacy_status, category_id, publish_at, playlist_id)
    ):
        raise ValueError("Nenhum campo informado para atualização.")

    out: dict[str, Any] = {}
    if any(x is not None for x in (title, description, tags, privacy_status, category_id, publish_at)):
        items = (
            services.data.videos()
            .list(part="snippet,status", id=clean_id)
            .execute()
            .get("items", [])
        )
        if not items:
            raise KeyError(f"Vídeo {clean_id!r} não encontrado.")

        current = items[0]
        snippet = dict(current.get("snippet", {}))
        status_cur = dict(current.get("status", {}))

        has_snippet_updates = any(x is not None for x in (title, description, tags, category_id))
        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ValueError("Título não pode ser vazio.")
            if len(clean_title) > 100:
                raise ValueError(f"Título excede 100 caracteres ({len(clean_title)}).")
            snippet["title"] = clean_title
        if description is not None:
            clean_desc = description.strip()
            if len(clean_desc) > 5000:
                raise ValueError(f"Descrição excede 5000 caracteres ({len(clean_desc)}).")
            if "<" in clean_desc or ">" in clean_desc:
                raise ValueError("Descrição do YouTube não pode conter '<' ou '>'.")
            snippet["description"] = clean_desc
        if tags is not None:
            snippet["tags"] = parse_tags(tags)
        if category_id is not None:
            snippet["categoryId"] = str(category_id)

        parts: list[str] = []
        body: dict[str, Any] = {"id": clean_id}
        if has_snippet_updates:
            parts.append("snippet")
            body["snippet"] = snippet

        if privacy_status is not None or publish_at is not None:
            writable_status = {k: v for k, v in status_cur.items() if k in WRITABLE_STATUS_FIELDS}
            if privacy_status is not None:
                if privacy_status not in VALID_PRIVACY_STATES:
                    raise ValueError(f"privacy_status inválido: {privacy_status!r}.")
                writable_status["privacyStatus"] = privacy_status
            if publish_at is not None:
                if writable_status.get("privacyStatus", "private") != "private":
                    raise ValueError("Para agendar publicação (publish_at), privacy_status precisa ser 'private'.")
                writable_status["privacyStatus"] = "private"
                writable_status["publishAt"] = publish_at
            parts.append("status")
            body["status"] = writable_status

        res = services.data.videos().update(part=",".join(parts), body=body).execute()
        out["video"] = {
            "video_id": res.get("id", clean_id),
            "title": res.get("snippet", {}).get("title", snippet.get("title")),
            "privacy": res.get("status", {}).get("privacyStatus", status_cur.get("privacyStatus")),
            "publish_at": res.get("status", {}).get("publishAt", status_cur.get("publishAt")),
        }

    if playlist_id:
        out["playlist"] = add_to_playlist(services, clean_id, playlist_id)

    return out


def set_thumbnail_from_url(services: YouTubeServices, video_id: str, image_url: str) -> dict[str, Any]:
    """Download an HTTPS JPG/PNG image safely and set it as the video's YouTube thumbnail."""
    safe_url = validate_public_https_url(image_url)
    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        resp = client.get(safe_url, headers={"User-Agent": "BearPixelIntegrations/1.0"})
        resp.raise_for_status()
        content = resp.content
        ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()

    if not content:
        raise ValueError("Arquivo de thumbnail vazio.")
    if len(content) > MAX_THUMB_BYTES:
        raise ValueError("Thumbnail excede o limite de 50 MB.")

    suffix = Path(urlparse(safe_url).path).suffix.lower()
    if ctype == "image/png" or (not ctype and suffix == ".png"):
        mime_type = "image/png"
    elif ctype in {"image/jpeg", "image/jpg"} or (not ctype and suffix in {".jpg", ".jpeg"}):
        mime_type = "image/jpeg"
    else:
        raise ValueError(f"Formato de imagem não suportado para thumbnail ({ctype or suffix or 'desconhecido'}). Use PNG ou JPEG.")

    media = MediaIoBaseUpload(io.BytesIO(content), mimetype=mime_type, resumable=False)
    res = services.data.thumbnails().set(videoId=video_id.strip(), media_body=media).execute()
    return {
        "video_id": video_id.strip(),
        "source_url": safe_url,
        "mime_type": mime_type,
        "size_bytes": len(content),
        "response": res,
    }


def get_analytics_overview(
    services: YouTubeServices,
    *,
    days: int = 28,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Query comprehensive YouTube Analytics v2 overview, top videos, traffic, demographics, devices, and daily trend."""
    def_start, def_end = default_date_range(days)
    s_date = start_date or def_start
    e_date = end_date or def_end

    def _q(**kwargs: Any) -> list[dict[str, Any]]:
        res = (
            services.analytics.reports()
            .query(ids="channel==MINE", startDate=s_date, endDate=e_date, **kwargs)
            .execute()
        )
        return _rows_to_dicts(res)

    overview_rows = _q(
        metrics=(
            "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
            "subscribersGained,subscribersLost,likes,comments,shares"
        )
    )
    top_videos = _q(
        dimensions="video",
        metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
        sort="-views",
        maxResults=min(max(1, limit), 50),
    )
    traffic_sources = _q(
        dimensions="insightTrafficSourceType",
        metrics="views,estimatedMinutesWatched",
        sort="-views",
    )
    demographics = _q(
        dimensions="ageGroup,gender",
        metrics="viewerPercentage",
        sort="-viewerPercentage",
    )
    devices = _q(
        dimensions="deviceType",
        metrics="views,estimatedMinutesWatched",
        sort="-views",
    )
    daily_trend = _q(
        dimensions="day",
        metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost,likes,comments,shares",
        sort="day",
    )
    content_types: list[dict[str, Any]] = []
    try:
        content_types = _q(
            dimensions="creatorContentType",
            metrics="views,estimatedMinutesWatched,subscribersGained",
        )
    except Exception:
        pass

    return {
        "start_date": s_date,
        "end_date": e_date,
        "overview": overview_rows[0] if overview_rows else {},
        "content_types": content_types,
        "top_videos": top_videos,
        "traffic_sources": traffic_sources,
        "demographics": demographics,
        "devices": devices,
        "daily_trend": daily_trend,
    }


def get_video_breakdown(
    services: YouTubeServices,
    video_id: str,
    *,
    days: int = 28,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Fetch summary, traffic sources, and retention curve for a single video."""
    def_start, def_end = default_date_range(days)
    s_date = start_date or def_start
    e_date = end_date or def_end
    vid = video_id.strip()

    summary_rows = _rows_to_dicts(
        services.analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=s_date,
            endDate=e_date,
            filters=f"video=={vid}",
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
        )
        .execute()
    )
    traffic_rows = _rows_to_dicts(
        services.analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=s_date,
            endDate=e_date,
            filters=f"video=={vid}",
            dimensions="insightTrafficSourceType",
            metrics="views,estimatedMinutesWatched",
            sort="-views",
        )
        .execute()
    )
    retention_rows = _rows_to_dicts(
        services.analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=s_date,
            endDate=e_date,
            filters=f"video=={vid};audienceType==ORGANIC",
            dimensions="elapsedVideoTimeRatio",
            metrics="audienceWatchRatio,relativeRetentionPerformance",
        )
        .execute()
    )
    return {
        "video_id": vid,
        "start_date": s_date,
        "end_date": e_date,
        "summary": summary_rows[0] if summary_rows else {},
        "traffic_sources": traffic_rows,
        "retention_curve": retention_rows,
    }


def deduplicate_reports(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only the newest report (latest createTime) for each reporting window."""
    latest_by_window: dict[tuple[str, str], dict[str, Any]] = {}
    for idx, rep in enumerate(reports):
        start_time = rep.get("startTime") or ""
        end_time = rep.get("endTime") or ""
        window_key = (start_time, end_time) if (start_time or end_time) else ("__missing__", str(idx))
        candidate = (rep.get("createTime") or "", rep.get("id") or "")
        existing = latest_by_window.get(window_key)
        if existing is None or candidate > (existing.get("createTime") or "", existing.get("id") or ""):
            latest_by_window[window_key] = rep
    return sorted(
        latest_by_window.values(),
        key=lambda r: (r.get("startTime") or "", r.get("createTime") or ""),
        reverse=True,
    )


def parse_reach_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse raw YouTube Reporting API reach CSV text."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, Any]] = []
    for row in reader:
        rows.append(
            {
                "date": (row.get("date") or "").strip(),
                "video_id": (row.get("video_id") or "").strip(),
                "impressions": int(float(row.get("video_thumbnail_impressions") or 0)),
                "ctr": float(row.get("video_thumbnail_impressions_ctr") or 0.0),
            }
        )
    return rows


def aggregate_reach_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate impressions and impression-weighted CTR across daily reach rows."""
    buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"impressions": 0, "estimated_clicks": 0.0, "dates": set()}
    )
    for row in rows:
        vid = row["video_id"]
        if not vid:
            continue
        impr = int(row["impressions"])
        ctr = float(row["ctr"])
        buckets[vid]["impressions"] += impr
        buckets[vid]["estimated_clicks"] += impr * ctr
        if row.get("date"):
            buckets[vid]["dates"].add(row["date"])

    summary: dict[str, dict[str, Any]] = {}
    for vid, data in buckets.items():
        impr = data["impressions"]
        clicks = data["estimated_clicks"]
        dates = sorted(data["dates"])
        summary[vid] = {
            "video_id": vid,
            "impressions": impr,
            "estimated_clicks": round(clicks, 2),
            "ctr": round((clicks / impr), 6) if impr > 0 else 0.0,
            "ctr_percent": round((clicks / impr) * 100.0, 2) if impr > 0 else 0.0,
            "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
        }
    return summary


def get_reach_summary(
    services: YouTubeServices,
    *,
    video_id: str | None = None,
    report_type: str = "channel_reach_basic_a1",
    max_reports: int = 14,
) -> dict[str, Any]:
    """Download available Reach CSV reports and aggregate impressions + CTR."""
    jobs = services.reporting.jobs().list().execute().get("jobs", [])
    job = next((j for j in jobs if j.get("reportTypeId") == report_type), None)
    if not job:
        return {
            "report_type": report_type,
            "job_id": None,
            "reports_found": 0,
            "videos": {},
            "note": "Job ainda não criado. Execute POST /api/youtube/reach/setup.",
        }

    reports: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        list_kwargs: dict[str, Any] = {"jobId": job["id"]}
        if page_token:
            list_kwargs["pageToken"] = page_token
        page = services.reporting.jobs().reports().list(**list_kwargs).execute()
        reports.extend(page.get("reports", []) or [])
        next_token = page.get("nextPageToken")
        if not isinstance(next_token, str) or not next_token:
            break
        page_token = next_token

    if not reports:
        return {
            "report_type": report_type,
            "job_id": job["id"],
            "reports_found": 0,
            "videos": {},
            "note": "Relatórios diários são gerados pelo YouTube 24–48h após a criação do job.",
        }

    deduped = deduplicate_reports(reports)
    selected = deduped[: max(1, min(max_reports, 45))]
    session = _retrying_authorized_session(services.credentials)
    all_rows: list[dict[str, Any]] = []
    with session:
        for rep in selected:
            resp = session.get(rep["downloadUrl"], timeout=60)
            resp.raise_for_status()
            all_rows.extend(parse_reach_csv(resp.text))

    aggregated = aggregate_reach_rows(all_rows)
    if video_id:
        vid = video_id.strip()
        aggregated = {vid: aggregated[vid]} if vid in aggregated else {}

    return {
        "report_type": report_type,
        "job_id": job["id"],
        "reports_found": len(reports),
        "unique_reports": len(deduped),
        "reports_parsed": len(selected),
        "videos": aggregated,
    }


def setup_reach_jobs(services: YouTubeServices) -> list[dict[str, Any]]:
    """Ensure YouTube Reporting API reach jobs exist."""
    existing_jobs = services.reporting.jobs().list().execute().get("jobs", [])
    by_type = {job["reportTypeId"]: job for job in existing_jobs}
    results: list[dict[str, Any]] = []
    for report_type in REACH_REPORT_TYPES:
        if report_type in by_type:
            job = by_type[report_type]
            results.append({"report_type": report_type, "job_id": job["id"], "status": "existing"})
            continue
        created = (
            services.reporting.jobs()
            .create(body={"reportTypeId": report_type, "name": f"BearPixel {report_type}"})
            .execute()
        )
        results.append({"report_type": report_type, "job_id": created["id"], "status": "created"})
    return results


def list_comments(
    services: YouTubeServices,
    *,
    video_id: str | None = None,
    max_results: int = 25,
) -> list[dict[str, Any]]:
    """List top-level comments for a specific video or across the entire channel."""
    params: dict[str, Any] = {
        "part": "snippet,replies",
        "maxResults": min(max(1, max_results), 100),
        "textFormat": "plainText",
        "order": "time",
    }
    if video_id and video_id.strip():
        params["videoId"] = video_id.strip()
    else:
        channel, _ = _get_channel_and_uploads_playlist(services.data)
        params["allThreadsRelatedToChannelId"] = channel["channel_id"]

    threads = services.data.commentThreads().list(**params).execute().get("items", [])
    parsed: list[dict[str, Any]] = []
    for thread in threads:
        top = thread["snippet"]["topLevelComment"]
        snip = top["snippet"]
        parsed.append(
            {
                "thread_id": thread["id"],
                "comment_id": top["id"],
                "video_id": snip.get("videoId"),
                "author": snip.get("authorDisplayName"),
                "text": snip.get("textDisplay"),
                "likes": int(snip.get("likeCount", 0)),
                "reply_count": int(thread["snippet"].get("totalReplyCount", 0)),
                "published_at": snip.get("publishedAt"),
            }
        )
    return parsed


def create_comment(services: YouTubeServices, video_id: str, text: str) -> dict[str, Any]:
    """Post a new top-level comment on a YouTube video (pinning still requires YouTube Studio UI)."""
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("O texto do comentário não pode ser vazio.")
    clean_vid = video_id.strip()
    if not clean_vid:
        raise ValueError("video_id não pode ser vazio.")

    res = (
        services.data.commentThreads()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": clean_vid,
                    "topLevelComment": {"snippet": {"textOriginal": clean_text}},
                }
            },
        )
        .execute()
    )
    top = res.get("snippet", {}).get("topLevelComment", {})
    return {
        "thread_id": res.get("id"),
        "comment_id": top.get("id"),
        "video_id": clean_vid,
        "text": top.get("snippet", {}).get("textOriginal", clean_text),
    }


def reply_to_comment(services: YouTubeServices, parent_comment_id: str, text: str) -> dict[str, Any]:
    """Reply to an existing top-level YouTube comment."""
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("O texto da resposta não pode ser vazio.")
    clean_cid = parent_comment_id.strip()
    if not clean_cid:
        raise ValueError("comment_id não pode ser vazio.")

    res = (
        services.data.comments()
        .insert(
            part="snippet",
            body={"snippet": {"parentId": clean_cid, "textOriginal": clean_text}},
        )
        .execute()
    )
    return {
        "comment_id": res.get("id"),
        "parent_id": clean_cid,
        "text": res.get("snippet", {}).get("textOriginal", clean_text),
    }
