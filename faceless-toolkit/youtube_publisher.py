"""YouTube publishing helpers: resumable video uploads, thumbnails, captions, playlists, and updates."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from googleapiclient.http import MediaFileUpload

VALID_PRIVACY_STATES = frozenset({"private", "unlisted", "public"})
VALID_THUMB_SUFFIXES = frozenset({".jpg", ".jpeg", ".png"})
MAX_THUMB_BYTES = 50 * 1024 * 1024
MAX_TAG_BUDGET_CHARS = 500
WRITABLE_STATUS_FIELDS = (
    "privacyStatus",
    "publishAt",
    "license",
    "embeddable",
    "publicStatsViewable",
    "selfDeclaredMadeForKids",
    "containsSyntheticMedia",
)


def parse_tags(raw_tags: str | list[str] | None) -> list[str]:
    """Normalize, deduplicate (case-insensitive), and cap tags within YouTube's 500-char limit."""
    if not raw_tags:
        return []
    candidates = raw_tags.split(",") if isinstance(raw_tags, str) else list(raw_tags)

    cleaned: list[str] = []
    seen_lower: set[str] = set()
    used_chars = 0

    for item in candidates:
        tag = item.strip()
        if not tag or tag.lower() in seen_lower:
            continue
        added_len = len(tag) + (1 if cleaned else 0)
        if used_chars + added_len > MAX_TAG_BUDGET_CHARS:
            break
        seen_lower.add(tag.lower())
        cleaned.append(tag)
        used_chars += added_len

    return cleaned


def build_video_metadata(
    title: str,
    description: str = "",
    tags: str | list[str] | None = None,
    category_id: str = "20",
    language: str = "pt-BR",
    privacy_status: str = "private",
    publish_at: str | None = None,
    made_for_kids: bool = False,
    contains_synthetic_media: bool = False,
) -> dict[str, Any]:
    """Build a validated YouTube videos.insert / videos.update request body."""
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("O título do vídeo não pode ser vazio.")
    if len(clean_title) > 100:
        raise ValueError(f"Título excede o limite de 100 caracteres do YouTube ({len(clean_title)}).")

    if privacy_status not in VALID_PRIVACY_STATES:
        raise ValueError(f"privacy_status inválido: {privacy_status!r}. Use: {sorted(VALID_PRIVACY_STATES)}")

    if publish_at and privacy_status != "private":
        raise ValueError("Para agendar publicação (publish_at), privacy_status precisa ser 'private'.")

    snippet: dict[str, Any] = {
        "title": clean_title,
        "description": description.strip(),
        "categoryId": str(category_id),
        "defaultLanguage": language,
        "defaultAudioLanguage": language,
    }
    parsed_tags = parse_tags(tags)
    if parsed_tags:
        snippet["tags"] = parsed_tags

    status: dict[str, Any] = {
        "privacyStatus": privacy_status,
        "selfDeclaredMadeForKids": made_for_kids,
    }
    if publish_at:
        status["publishAt"] = publish_at
    if contains_synthetic_media:
        status["containsSyntheticMedia"] = True

    return {"snippet": snippet, "status": status}


def upload_video(
    youtube: Any,
    video_path: str | Path,
    title: str,
    description: str = "",
    tags: str | list[str] | None = None,
    category_id: str = "20",
    language: str = "pt-BR",
    privacy_status: str = "private",
    publish_at: str | None = None,
    made_for_kids: bool = False,
    contains_synthetic_media: bool = False,
    notify_subscribers: bool = True,
    chunk_size_bytes: int = 8 * 1024 * 1024,
    progress_cb: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Upload a video file via resumable MediaFileUpload and report any unverified private lock."""
    path = Path(video_path).expanduser().resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Arquivo de vídeo inválido ou vazio: {path}")

    body = build_video_metadata(
        title=title,
        description=description,
        tags=tags,
        category_id=category_id,
        language=language,
        privacy_status=privacy_status,
        publish_at=publish_at,
        made_for_kids=made_for_kids,
        contains_synthetic_media=contains_synthetic_media,
    )

    media = MediaFileUpload(str(path), chunksize=chunk_size_bytes, resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=notify_subscribers,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status and progress_cb:
            progress_cb(float(status.progress()))

    if progress_cb:
        progress_cb(1.0)

    video_id = response["id"]
    actual_privacy = response.get("status", {}).get("privacyStatus", privacy_status)
    private_locked = privacy_status != "private" and actual_privacy == "private"

    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "requested_privacy": privacy_status,
        "actual_privacy": actual_privacy,
        "private_locked_warning": private_locked,
        "file_size_bytes": path.stat().st_size,
    }


def set_thumbnail(youtube: Any, video_id: str, thumb_path: str | Path) -> dict[str, Any]:
    """Upload a custom JPG/PNG thumbnail (<= 50 MB) for a YouTube video."""
    path = Path(thumb_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Thumbnail não encontrada: {path}")
    if path.suffix.lower() not in VALID_THUMB_SUFFIXES:
        raise ValueError(f"Formato inválido de thumbnail ({path.suffix}). Use .jpg, .jpeg ou .png.")

    size_bytes = path.stat().st_size
    if size_bytes > MAX_THUMB_BYTES:
        raise ValueError(f"Thumbnail excede 50 MB ({size_bytes / (1024 * 1024):.1f} MB).")

    mime_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    media = MediaFileUpload(str(path), mimetype=mime_type, resumable=False)
    response = youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
    return {"video_id": video_id, "thumbnail_file": str(path), "size_bytes": size_bytes, "response": response}


def upload_caption(
    youtube: Any,
    video_id: str,
    srt_path: str | Path,
    language: str = "pt-BR",
    name: str = "Português (Brasil)",
    is_draft: bool = False,
) -> dict[str, Any]:
    """Upload or update an SRT caption track for an existing video."""
    path = Path(srt_path).expanduser().resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Arquivo .srt inválido ou vazio: {path}")

    existing_items = (
        youtube.captions().list(part="snippet", videoId=video_id).execute().get("items", [])
    )
    matched_id = next(
        (
            item["id"]
            for item in existing_items
            if item.get("snippet", {}).get("language") == language
            and item.get("snippet", {}).get("name", "") == name
        ),
        None,
    )

    media = MediaFileUpload(str(path), mimetype="application/x-subrip", resumable=False)
    if matched_id:
        res = (
            youtube.captions()
            .update(
                part="snippet",
                body={"id": matched_id, "snippet": {"isDraft": is_draft}},
                media_body=media,
            )
            .execute()
        )
        return {"action": "updated", "caption_id": res.get("id", matched_id), "language": language}

    res = (
        youtube.captions()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "language": language,
                    "name": name,
                    "isDraft": is_draft,
                }
            },
            media_body=media,
        )
        .execute()
    )
    return {"action": "inserted", "caption_id": res.get("id"), "language": language}


def add_to_playlist(youtube: Any, video_id: str, playlist_id: str) -> dict[str, Any]:
    """Insert a video into a YouTube playlist."""
    res = (
        youtube.playlistItems()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        )
        .execute()
    )
    return {"playlist_item_id": res.get("id"), "playlist_id": playlist_id, "video_id": video_id}


def update_video(
    youtube: Any,
    video_id: str,
    title: str | None = None,
    description: str | None = None,
    tags: str | list[str] | None = None,
    privacy_status: str | None = None,
    category_id: str | None = None,
    publish_at: str | None = None,
) -> dict[str, Any]:
    """Partially update video metadata/privacy without clobbering existing fields."""
    items = youtube.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if not items:
        raise ValueError(f"Vídeo {video_id!r} não encontrado.")

    current = items[0]
    snippet = dict(current.get("snippet", {}))
    status = dict(current.get("status", {}))

    has_snippet_updates = any(x is not None for x in (title, description, tags, category_id))
    if title is not None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Título não pode ser vazio.")
        snippet["title"] = clean_title
    if description is not None:
        snippet["description"] = description.strip()
    if tags is not None:
        snippet["tags"] = parse_tags(tags)
    if category_id is not None:
        snippet["categoryId"] = str(category_id)

    parts: list[str] = []
    body: dict[str, Any] = {"id": video_id}

    if has_snippet_updates:
        parts.append("snippet")
        body["snippet"] = snippet

    if privacy_status is not None or publish_at is not None:
        writable_status = {k: v for k, v in status.items() if k in WRITABLE_STATUS_FIELDS}
        if privacy_status is not None:
            if privacy_status not in VALID_PRIVACY_STATES:
                raise ValueError(f"privacy_status inválido: {privacy_status!r}")
            writable_status["privacyStatus"] = privacy_status
        if publish_at is not None:
            if writable_status.get("privacyStatus", "private") != "private":
                raise ValueError("Para agendar publicação (publish_at), privacy_status precisa ser 'private'.")
            writable_status["privacyStatus"] = "private"
            writable_status["publishAt"] = publish_at
        parts.append("status")
        body["status"] = writable_status

    if not parts:
        raise ValueError("Nenhum campo informado para atualização.")

    res = youtube.videos().update(part=",".join(parts), body=body).execute()
    return {
        "video_id": res.get("id", video_id),
        "title": res.get("snippet", {}).get("title", snippet.get("title")),
        "privacy": res.get("status", {}).get("privacyStatus", status.get("privacyStatus")),
        "publish_at": res.get("status", {}).get("publishAt", status.get("publishAt")),
    }


def list_my_videos(youtube: Any, max_results: int = 20) -> list[dict[str, Any]]:
    """List recent uploads from the authenticated channel's uploads playlist."""
    ch_res = youtube.channels().list(part="id,snippet,contentDetails,statistics", mine=True).execute()
    channels = ch_res.get("items", [])
    if not channels:
        return []

    uploads_playlist = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    pl_items = (
        youtube.playlistItems()
        .list(part="contentDetails", playlistId=uploads_playlist, maxResults=min(max_results, 50))
        .execute()
        .get("items", [])
    )
    video_ids = [it["contentDetails"]["videoId"] for it in pl_items]
    if not video_ids:
        return []

    videos = (
        youtube.videos()
        .list(part="snippet,status,statistics,contentDetails", id=",".join(video_ids))
        .execute()
        .get("items", [])
    )
    return [
        {
            "video_id": v["id"],
            "title": v["snippet"]["title"],
            "published_at": v["snippet"]["publishedAt"],
            "privacy": v["status"]["privacyStatus"],
            "duration": v["contentDetails"]["duration"],
            "views": int(v.get("statistics", {}).get("viewCount", 0)),
            "likes": int(v.get("statistics", {}).get("likeCount", 0)),
            "comments": int(v.get("statistics", {}).get("commentCount", 0)),
        }
        for v in videos
    ]


def list_my_playlists(youtube: Any, max_results: int = 25) -> list[dict[str, Any]]:
    """List playlists owned by the authenticated channel."""
    items = (
        youtube.playlists()
        .list(part="snippet,contentDetails,status", mine=True, maxResults=min(max_results, 50))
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


def delete_video(youtube: Any, video_id: str) -> dict[str, Any]:
    """Delete a YouTube video belonging to the authenticated channel."""
    clean_id = video_id.strip()
    if not clean_id:
        raise ValueError("video_id não pode ser vazio.")
    youtube.videos().delete(id=clean_id).execute()
    return {"deleted": True, "video_id": clean_id}
