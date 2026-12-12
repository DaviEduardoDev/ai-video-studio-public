"""Public YouTube research (yt-dlp) and OpenRouter LLM pipeline helpers."""

from __future__ import annotations

import re
from typing import Any
import httpx
import yt_dlp

from ..config import Settings
from . import youtube

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YT_URL_RE = re.compile(
    r"^https://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
ISO_DURATION_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


class PipelineIntegrationError(RuntimeError):
    """Raised when yt-dlp or OpenRouter pipeline tools fail."""


def _extract_video_id_and_url(video_id_or_url: str) -> tuple[str, str]:
    raw = str(video_id_or_url or "").strip()
    if YT_ID_RE.match(raw):
        return raw, f"https://www.youtube.com/watch?v={raw}"
    m = YT_URL_RE.match(raw)
    if m:
        vid = m.group(1)
        return vid, f"https://www.youtube.com/watch?v={vid}"
    raise ValueError(
        "Informe um ID válido do YouTube (11 caracteres) ou URL HTTPS de youtube.com/youtu.be."
    )


def _parse_iso8601_duration(iso_duration: str | None) -> int | None:
    if not iso_duration:
        return None
    m = ISO_DURATION_RE.match(iso_duration.strip())
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def _pick_best_thumbnail(thumbnails: dict[str, Any] | None) -> str | None:
    if not isinstance(thumbnails, dict):
        return None
    for key in ("maxres", "standard", "high", "medium", "default"):
        entry = thumbnails.get(key)
        if isinstance(entry, dict) and entry.get("url"):
            return str(entry["url"])
    return None


def _can_fallback_to_youtube_api(settings: Settings | None) -> bool:
    return bool(settings is not None and settings.youtube_token_path.is_file())


def _search_via_youtube_api(settings: Settings, query: str, count: int) -> dict[str, Any]:
    services = youtube.build_youtube_services(settings)
    search_items = (
        services.data.search()
        .list(part="snippet", q=query, type="video", maxResults=count)
        .execute()
        .get("items", [])
    )
    video_ids = [
        (it.get("id") or {}).get("videoId")
        for it in search_items
        if (it.get("id") or {}).get("videoId")
    ]
    details_by_id: dict[str, dict[str, Any]] = {}
    if video_ids:
        raw_videos = (
            services.data.videos()
            .list(part="contentDetails,statistics", id=",".join(video_ids))
            .execute()
            .get("items", [])
        )
        for v in raw_videos:
            details_by_id[v["id"]] = v

    results: list[dict[str, Any]] = []
    for item in search_items:
        vid = (item.get("id") or {}).get("videoId")
        if not vid:
            continue
        snip = item.get("snippet") or {}
        det = details_by_id.get(vid) or {}
        stats = det.get("statistics") or {}
        cd = det.get("contentDetails") or {}
        raw_views = stats.get("viewCount")
        results.append(
            {
                "video_id": vid,
                "url": f"https://www.youtube.com/watch?v={vid}",
                "title": snip.get("title"),
                "channel": snip.get("channelTitle"),
                "duration_sec": _parse_iso8601_duration(cd.get("duration")),
                "view_count": int(raw_views) if raw_views is not None else None,
            }
        )
    return {
        "query": query,
        "count": len(results),
        "source": "youtube_data_api_fallback",
        "results": results,
    }


def _info_via_youtube_api(
    settings: Settings,
    video_id: str,
    target_url: str,
    *,
    include_comments: bool,
) -> dict[str, Any]:
    services = youtube.build_youtube_services(settings)
    items = (
        services.data.videos()
        .list(part="id,snippet,statistics,contentDetails", id=video_id)
        .execute()
        .get("items", [])
    )
    if not items:
        raise KeyError(f"Vídeo {video_id!r} não encontrado.")
    v = items[0]
    snip = v.get("snippet") or {}
    stats = v.get("statistics") or {}
    cd = v.get("contentDetails") or {}
    published_at = str(snip.get("publishedAt") or "")
    upload_date = published_at[:10].replace("-", "") if len(published_at) >= 10 else None
    out: dict[str, Any] = {
        "video_id": v.get("id") or video_id,
        "url": target_url,
        "title": snip.get("title"),
        "channel": snip.get("channelTitle"),
        "channel_id": snip.get("channelId"),
        "channel_follower_count": None,
        "upload_date": upload_date,
        "duration_sec": _parse_iso8601_duration(cd.get("duration")),
        "view_count": int(stats["viewCount"]) if "viewCount" in stats else None,
        "like_count": int(stats["likeCount"]) if "likeCount" in stats else None,
        "comment_count": int(stats["commentCount"]) if "commentCount" in stats else None,
        "tags": snip.get("tags") or [],
        "description": snip.get("description") or "",
        "thumbnail": _pick_best_thumbnail(snip.get("thumbnails")),
        "subtitles_langs": [],
        "auto_captions_langs": [],
        "source": "youtube_data_api_fallback",
    }
    if include_comments:
        comments: list[dict[str, Any]] = []
        try:
            for c in youtube.list_comments(services, video_id=video_id, max_results=20):
                comments.append(
                    {
                        "author": c.get("author"),
                        "text": c.get("text"),
                        "likes": c.get("likes"),
                        "is_pinned": None,
                    }
                )
        except Exception:
            comments = []
        out["comments"] = comments
    return out


def search_public_youtube(
    query: str,
    *,
    max_results: int = 5,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Search public YouTube videos via yt-dlp with YouTube Data API v3 fallback."""
    clean_q = str(query or "").strip()
    if not clean_q:
        raise ValueError("query não pode ser vazia.")
    if len(clean_q) > 200:
        raise ValueError("query excede 200 caracteres.")

    count = min(max(1, max_results), 15)
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": True,
        "noplaylist": True,
        "socket_timeout": 12,
        "retries": 1,
        "extractor_retries": 1,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch{count}:{clean_q}", download=False)
    except Exception as exc:
        if _can_fallback_to_youtube_api(settings):
            try:
                assert settings is not None
                return _search_via_youtube_api(settings, clean_q, count)
            except Exception as api_exc:
                raise PipelineIntegrationError(
                    f"Erro na busca via yt-dlp ({exc}) e fallback YouTube API ({api_exc})"
                ) from api_exc
        raise PipelineIntegrationError(f"Erro na busca via yt-dlp: {exc}") from exc

    entries = (info or {}).get("entries") or []
    results: list[dict[str, Any]] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        vid = item.get("id")
        results.append(
            {
                "video_id": vid,
                "url": item.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else None),
                "title": item.get("title"),
                "channel": item.get("channel") or item.get("uploader"),
                "duration_sec": item.get("duration"),
                "view_count": item.get("view_count"),
            }
        )
    return {"query": clean_q, "count": len(results), "source": "yt_dlp", "results": results}


def get_public_youtube_info(
    video_id_or_url: str,
    *,
    include_comments: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Inspect public YouTube video metadata via yt-dlp with YouTube Data API v3 fallback."""
    video_id, target_url = _extract_video_id_and_url(video_id_or_url)
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "socket_timeout": 12,
        "retries": 0,
        "extractor_retries": 0,
        "getcomments": bool(include_comments),
        "extractor_args": {"youtube": {"max_comments": ["20", "all", "0", "0"]}} if include_comments else {},
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            d = ydl.extract_info(target_url, download=False)
    except Exception as exc:
        if _can_fallback_to_youtube_api(settings):
            try:
                assert settings is not None
                return _info_via_youtube_api(
                    settings,
                    video_id,
                    target_url,
                    include_comments=include_comments,
                )
            except KeyError:
                raise
            except Exception as api_exc:
                raise PipelineIntegrationError(
                    f"Erro via yt-dlp ({exc}) e fallback YouTube API ({api_exc})"
                ) from api_exc
        raise PipelineIntegrationError(f"Erro ao extrair metadados públicos via yt-dlp: {exc}") from exc

    subtitles = sorted(list((d.get("subtitles") or {}).keys()))
    auto_captions = sorted(list((d.get("automatic_captions") or {}).keys()))
    out: dict[str, Any] = {
        "video_id": d.get("id"),
        "url": target_url,
        "title": d.get("title"),
        "channel": d.get("channel") or d.get("uploader"),
        "channel_id": d.get("channel_id"),
        "channel_follower_count": d.get("channel_follower_count"),
        "upload_date": d.get("upload_date"),
        "duration_sec": d.get("duration"),
        "view_count": d.get("view_count"),
        "like_count": d.get("like_count"),
        "comment_count": d.get("comment_count"),
        "tags": d.get("tags") or [],
        "description": d.get("description") or "",
        "thumbnail": d.get("thumbnail"),
        "subtitles_langs": subtitles,
        "auto_captions_langs": auto_captions[:15],
        "source": "yt_dlp",
    }
    if include_comments:
        raw_comments = d.get("comments") or []
        out["comments"] = [
            {
                "author": c.get("author"),
                "text": c.get("text"),
                "likes": c.get("like_count"),
                "is_pinned": c.get("is_pinned"),
            }
            for c in raw_comments[:20]
        ]
    return out


def openrouter_chat(
    settings: Settings,
    *,
    prompt: str,
    system_prompt: str | None = None,
    model: str | None = None,
    max_tokens: int = 1200,
) -> dict[str, Any]:
    """Run a completion through OpenRouter using the configured monorepo key."""
    if not settings.openrouter_api_key:
        raise PipelineIntegrationError("OPENROUTER_API_KEY não configurada.")
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        raise ValueError("prompt não pode ser vazio.")

    messages: list[dict[str, str]] = []
    if system_prompt and system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()})
    messages.append({"role": "user", "content": clean_prompt})

    chosen_model = (model or settings.openrouter_model).strip()
    try:
        with httpx.Client(timeout=90.0) as client:
            resp = client.post(
                OPENROUTER_CHAT_URL,
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/ai-video-studio",
                },
                json={
                    "model": chosen_model,
                    "messages": messages,
                    "max_tokens": min(max(64, max_tokens), 4096),
                },
            )
    except httpx.HTTPError as exc:
        raise PipelineIntegrationError(f"Erro de rede no OpenRouter: {exc}") from exc

    if resp.status_code >= 400:
        raise PipelineIntegrationError(f"OpenRouter HTTP {resp.status_code}: {resp.text[:400]}")

    payload = resp.json()
    choices = payload.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        content = ((choices[0].get("message") or {}).get("content")) or ""
    return {
        "model": payload.get("model") or chosen_model,
        "content": content,
        "usage": payload.get("usage") or {},
    }
