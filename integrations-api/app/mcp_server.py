"""Streamable HTTP MCP (JSON-RPC 2.0) server dispatching to monorepo integration clients."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable
import asyncio

from .clients import buffer, cloudinary, pipeline, publica, studio, youtube
from .config import Settings

MCP_PROTOCOL_VERSION = "2025-03-26"


@dataclass(frozen=True)
class McpToolSpec:
    """Definition and handler for a single MCP tool."""

    name: str
    description: str
    input_schema: dict[str, Any]
    is_write: bool
    handler: Callable[[Settings, dict[str, Any]], Any]


def _run_youtube_tool(
    settings: Settings,
    fn: Callable[[youtube.YouTubeServices], Any],
) -> Any:
    services = youtube.build_youtube_services(settings)
    return fn(services)


def _tool_specs() -> list[McpToolSpec]:
    return [
        McpToolSpec(
            name="youtube_status",
            description="[READ] Check YouTube OAuth token health, channel stats, recent videos, playlists, and reporting jobs.",
            input_schema={
                "type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15}},
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s, lambda svc: youtube.get_channel_status(svc, s, limit=int(args.get("limit", 15)))
            ),
        ),
        McpToolSpec(
            name="youtube_list_videos",
            description="[READ] List recent channel videos (public and scheduled/private) with views, likes, comments, and optionally descriptions/tags.",
            input_schema={
                "type": "object",
                "properties": {
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                    "include_description": {"type": "boolean", "default": False},
                },
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.list_videos(
                    svc,
                    max_results=int(args.get("max_results", 20)),
                    include_description=bool(args.get("include_description", False)),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_get_video",
            description="[READ] Get complete metadata, description, tags, privacy, publishAt schedule, and stats for one YouTube video.",
            input_schema={
                "type": "object",
                "properties": {"video_id": {"type": "string"}},
                "required": ["video_id"],
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(s, lambda svc: youtube.get_video(svc, args["video_id"])),
        ),
        McpToolSpec(
            name="youtube_update_video",
            description="[WRITE] Safely update title, description, tags, privacyStatus, categoryId, publishAt schedule, or playlistId (delete is disabled).",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "privacy_status": {"type": "string", "enum": ["private", "unlisted", "public"]},
                    "category_id": {"type": "string"},
                    "publish_at": {"type": "string"},
                    "playlist_id": {"type": "string"},
                },
                "required": ["video_id"],
            },
            is_write=True,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.update_video_metadata(
                    svc,
                    args["video_id"],
                    title=args.get("title"),
                    description=args.get("description"),
                    tags=args.get("tags"),
                    privacy_status=args.get("privacy_status"),
                    category_id=args.get("category_id"),
                    publish_at=args.get("publish_at"),
                    playlist_id=args.get("playlist_id"),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_set_thumbnail_url",
            description="[WRITE] Set a custom JPG/PNG thumbnail on a YouTube video from a public HTTPS image URL.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "image_url": {"type": "string"},
                },
                "required": ["video_id", "image_url"],
            },
            is_write=True,
            handler=lambda s, args: _run_youtube_tool(
                s, lambda svc: youtube.set_thumbnail_from_url(svc, args["video_id"], args["image_url"])
            ),
        ),
        McpToolSpec(
            name="youtube_analytics_overview",
            description="[READ] Fetch YouTube Analytics v2 channel overview, Shorts vs VOD breakdown, top videos, traffic sources, demographics, devices, and daily trend.",
            input_schema={
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 28},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                },
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.get_analytics_overview(
                    svc,
                    days=int(args.get("days", 28)),
                    start_date=args.get("start_date"),
                    end_date=args.get("end_date"),
                    limit=int(args.get("limit", 20)),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_video_breakdown",
            description="[READ] Fetch summary, traffic sources, and retention curve for a single YouTube video.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 28},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
                "required": ["video_id"],
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.get_video_breakdown(
                    svc,
                    args["video_id"],
                    days=int(args.get("days", 28)),
                    start_date=args.get("start_date"),
                    end_date=args.get("end_date"),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_reach",
            description="[READ] Fetch YouTube Reporting API thumbnail impressions and CTR per video.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "report_type": {"type": "string", "default": "channel_reach_basic_a1"},
                    "max_reports": {"type": "integer", "minimum": 1, "maximum": 45, "default": 14},
                },
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.get_reach_summary(
                    svc,
                    video_id=args.get("video_id"),
                    report_type=str(args.get("report_type", "channel_reach_basic_a1")),
                    max_reports=int(args.get("max_reports", 14)),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_reach_setup",
            description="[WRITE] Ensure YouTube Reporting API reach/CTR jobs exist for the channel.",
            input_schema={"type": "object", "properties": {}},
            is_write=True,
            handler=lambda s, _args: _run_youtube_tool(s, youtube.setup_reach_jobs),
        ),
        McpToolSpec(
            name="youtube_list_comments",
            description="[READ] List recent top-level comments for a YouTube video or across the whole channel.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                },
            },
            is_write=False,
            handler=lambda s, args: _run_youtube_tool(
                s,
                lambda svc: youtube.list_comments(
                    svc,
                    video_id=args.get("video_id"),
                    max_results=int(args.get("max_results", 25)),
                ),
            ),
        ),
        McpToolSpec(
            name="youtube_create_comment",
            description="[WRITE] Post a new top-level comment on a YouTube video.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["video_id", "text"],
            },
            is_write=True,
            handler=lambda s, args: _run_youtube_tool(
                s, lambda svc: youtube.create_comment(svc, args["video_id"], args["text"])
            ),
        ),
        McpToolSpec(
            name="youtube_reply_comment",
            description="[WRITE] Reply to an existing YouTube comment thread.",
            input_schema={
                "type": "object",
                "properties": {
                    "comment_id": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["comment_id", "text"],
            },
            is_write=True,
            handler=lambda s, args: _run_youtube_tool(
                s, lambda svc: youtube.reply_to_comment(svc, args["comment_id"], args["text"])
            ),
        ),
        McpToolSpec(
            name="buffer_status",
            description="[READ] Get Buffer account, connected channels (TikTok @bear.pixel, Instagram, Facebook), and schedules.",
            input_schema={"type": "object", "properties": {}},
            is_write=False,
            handler=lambda s, _args: buffer.get_status(s),
        ),
        McpToolSpec(
            name="buffer_list_posts",
            description="[READ] List scheduled, draft, or sent posts in Buffer for a channel service.",
            input_schema={
                "type": "object",
                "properties": {
                    "service": {"type": "string", "enum": ["tiktok", "instagram", "facebook"], "default": "tiktok"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                },
            },
            is_write=False,
            handler=lambda s, args: buffer.list_posts(
                s,
                service=str(args.get("service", "tiktok")),
                limit=int(args.get("limit", 20)),
            ),
        ),
        McpToolSpec(
            name="buffer_schedule_post",
            description="[WRITE] Schedule or draft a video, single image, or multi-image carousel/Photo Mode post (2-10 images) in Buffer (e.g., TikTok @bear.pixel) from HTTPS URLs.",
            input_schema={
                "type": "object",
                "properties": {
                    "service": {"type": "string", "enum": ["tiktok", "instagram", "facebook"], "default": "tiktok"},
                    "caption": {"type": "string"},
                    "video_url": {"type": "string"},
                    "image_url": {"type": "string"},
                    "image_urls": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 10,
                        "items": {"type": "string"},
                    },
                    "due_at": {"type": "string"},
                    "save_to_draft": {"type": "boolean", "default": False},
                    "tiktok_title": {"type": "string"},
                },
                "required": ["caption"],
            },
            is_write=True,
            handler=lambda s, args: buffer.create_post(
                s,
                service=str(args.get("service", "tiktok")),
                caption=args["caption"],
                video_url=args.get("video_url"),
                image_url=args.get("image_url"),
                image_urls=args.get("image_urls"),
                due_at=args.get("due_at"),
                save_to_draft=bool(args.get("save_to_draft", False)),
                tiktok_title=args.get("tiktok_title"),
            ),
        ),
        McpToolSpec(
            name="buffer_edit_post",
            description="[WRITE] Edit an existing Buffer post's schedule time, video URL, image carousel, or caption.",
            input_schema={
                "type": "object",
                "properties": {
                    "post_id": {"type": "string"},
                    "due_at": {"type": "string"},
                    "video_url": {"type": "string"},
                    "image_urls": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 10,
                        "items": {"type": "string"},
                    },
                    "caption": {"type": "string"},
                },
                "required": ["post_id"],
            },
            is_write=True,
            handler=lambda s, args: buffer.edit_post(
                s,
                post_id=args["post_id"],
                due_at=args.get("due_at"),
                video_url=args.get("video_url"),
                image_urls=args.get("image_urls"),
                caption=args.get("caption"),
            ),
        ),
        McpToolSpec(
            name="cloudinary_upload_url",
            description="[WRITE] Upload a remote HTTPS video or image URL to Cloudinary for permanent CDN hosting.",
            input_schema={
                "type": "object",
                "properties": {
                    "source_url": {"type": "string"},
                    "resource_type": {"type": "string", "enum": ["video", "image", "auto"], "default": "video"},
                    "folder": {"type": "string"},
                    "public_id": {"type": "string"},
                },
                "required": ["source_url"],
            },
            is_write=True,
            handler=lambda s, args: cloudinary.upload_from_url(
                s,
                source_url=args["source_url"],
                resource_type=str(args.get("resource_type", "video")),
                folder=args.get("folder"),
                public_id=args.get("public_id"),
            ),
        ),
        McpToolSpec(
            name="cloudinary_list_assets",
            description="[READ] List and search Cloudinary videos, images, and covers (Admin API or indexed from Publica/Buffer).",
            input_schema={
                "type": "object",
                "properties": {
                    "resource_type": {"type": "string", "enum": ["all", "video", "image"], "default": "all"},
                    "prefix": {"type": "string"},
                    "q": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
                },
            },
            is_write=False,
            handler=lambda s, args: cloudinary.list_assets(
                s,
                resource_type=str(args.get("resource_type", "all")),
                prefix=args.get("prefix"),
                q=args.get("q"),
                limit=int(args.get("limit", 30)),
            ),
        ),
        McpToolSpec(
            name="publica_status",
            description="[READ] Check Publica Dashboard (PUBLICA_URL) multi-platform worker status (Threads, Instagram, Facebook, TikTok, Kwai) and queue counts.",
            input_schema={"type": "object", "properties": {}},
            is_write=False,
            handler=lambda s, _args: publica.get_status(s),
        ),
        McpToolSpec(
            name="publica_list_posts",
            description="[READ] List posts in Publica Dashboard queue, optionally filtered by status, platform, or search query.",
            input_schema={
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "platform": {
                        "type": "string",
                        "enum": ["threads", "instagram", "facebook", "tiktok", "kwai", "all"],
                    },
                    "q": {"type": "string"},
                },
            },
            is_write=False,
            handler=lambda s, args: publica.list_posts(
                s,
                status_filter=args.get("status"),
                platform=args.get("platform"),
                q=args.get("q"),
            ),
        ),
        McpToolSpec(
            name="publica_create_post",
            description="[WRITE] Schedule or draft a post in Publica Dashboard: Threads (VIDEO/IMAGE/TEXT/2-20 CAROUSEL), Instagram/TikTok (VIDEO/IMAGE/2-10 CAROUSEL), Facebook (VIDEO/IMAGE/TEXT/2-10 CAROUSEL), or Kwai (VIDEO only, manual WhatsApp reminder).",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "caption": {"type": "string"},
                    "platform": {
                        "type": "string",
                        "enum": ["threads", "instagram", "facebook", "tiktok", "kwai"],
                        "default": "threads",
                    },
                    "media_type": {"type": "string", "default": "VIDEO"},
                    "video_url": {"type": "string"},
                    "image_url": {"type": "string"},
                    "image_urls": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 20,
                        "items": {"type": "string"},
                    },
                    "cover_url": {"type": "string"},
                    "share_to_feed": {"type": "boolean", "default": True},
                    "due_at_utc": {"type": "string"},
                    "cut_id": {"type": "string"},
                    "status": {"type": "string", "default": "scheduled"},
                },
                "required": ["title", "caption"],
            },
            is_write=True,
            handler=lambda s, args: publica.create_post(
                s,
                title=args["title"],
                caption=args["caption"],
                platform=str(args.get("platform", "threads")),
                media_type=str(args.get("media_type", "VIDEO")),
                video_url=args.get("video_url"),
                image_url=args.get("image_url"),
                image_urls=args.get("image_urls"),
                cover_url=args.get("cover_url"),
                share_to_feed=bool(args.get("share_to_feed", True)),
                due_at_utc=args.get("due_at_utc"),
                cut_id=args.get("cut_id"),
                status=str(args.get("status", "scheduled")),
            ),
        ),
        McpToolSpec(
            name="publica_create_multi_posts",
            description="[WRITE] Schedule the same media (video, image, or CAROUSEL via image_urls) across multiple platforms (Threads, Instagram, Facebook, TikTok, Kwai) with per-network captions and schedules.",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "targets": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "platform": {
                                    "type": "string",
                                    "enum": ["threads", "instagram", "facebook", "tiktok", "kwai"],
                                },
                                "caption": {"type": "string"},
                                "due_at_utc": {"type": "string"},
                                "due_at_brt": {"type": "string"},
                            },
                            "required": ["platform", "caption"],
                        },
                    },
                    "media_type": {"type": "string", "default": "VIDEO"},
                    "video_url": {"type": "string"},
                    "image_url": {"type": "string"},
                    "image_urls": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 20,
                        "items": {"type": "string"},
                    },
                    "cover_url": {"type": "string"},
                    "share_to_feed": {"type": "boolean", "default": True},
                    "cut_id": {"type": "string"},
                    "status": {"type": "string", "default": "scheduled"},
                },
                "required": ["title", "targets"],
            },
            is_write=True,
            handler=lambda s, args: publica.create_multi_posts(
                s,
                title=args["title"],
                targets=args["targets"],
                media_type=str(args.get("media_type", "VIDEO")),
                video_url=args.get("video_url"),
                image_url=args.get("image_url"),
                image_urls=args.get("image_urls"),
                cover_url=args.get("cover_url"),
                share_to_feed=bool(args.get("share_to_feed", True)),
                cut_id=args.get("cut_id"),
                status=str(args.get("status", "scheduled")),
            ),
        ),
        McpToolSpec(
            name="publica_update_post",
            description="[WRITE] Update an existing post in Publica Dashboard (title, caption, media, carousel image_urls, cover, due_at_utc, status).",
            input_schema={
                "type": "object",
                "properties": {
                    "post_id": {"type": "integer", "minimum": 1},
                    "title": {"type": "string"},
                    "caption": {"type": "string"},
                    "media_type": {"type": "string"},
                    "due_at_utc": {"type": "string"},
                    "status": {"type": "string"},
                    "video_url": {"type": "string"},
                    "image_url": {"type": "string"},
                    "image_urls": {
                        "type": "array",
                        "maxItems": 20,
                        "items": {"type": "string"},
                    },
                    "cover_url": {"type": "string"},
                    "share_to_feed": {"type": "boolean"},
                },
                "required": ["post_id"],
            },
            is_write=True,
            handler=lambda s, args: publica.update_post(
                s,
                int(args["post_id"]),
                title=args.get("title"),
                caption=args.get("caption"),
                media_type=args.get("media_type"),
                due_at_utc=args.get("due_at_utc"),
                status=args.get("status"),
                video_url=args.get("video_url"),
                image_url=args.get("image_url"),
                image_urls=args.get("image_urls"),
                cover_url=args.get("cover_url"),
                share_to_feed=(
                    None if args.get("share_to_feed") is None else bool(args.get("share_to_feed"))
                ),
            ),
        ),
        McpToolSpec(
            name="publica_publish_now",
            description="[WRITE] Trigger immediate publication (or manual WhatsApp reminder for Kwai) of a scheduled Publica Dashboard post.",
            input_schema={
                "type": "object",
                "properties": {"post_id": {"type": "integer", "minimum": 1}},
                "required": ["post_id"],
            },
            is_write=True,
            handler=lambda s, args: publica.publish_now(s, int(args["post_id"])),
        ),
        McpToolSpec(
            name="publica_confirm_posted",
            description="[WRITE] Confirm a manual-delivery post (e.g. Kwai) has been published and transition it to 'published'.",
            input_schema={
                "type": "object",
                "properties": {
                    "post_id": {"type": "integer", "minimum": 1},
                    "permalink": {"type": "string"},
                },
                "required": ["post_id"],
            },
            is_write=True,
            handler=lambda s, args: publica.confirm_posted(
                s,
                int(args["post_id"]),
                permalink=args.get("permalink"),
            ),
        ),
        McpToolSpec(
            name="publica_social_overview",
            description="[READ] Fetch live social metrics and recent published posts across Threads, Instagram, Facebook, TikTok, and Kwai via Publica.",
            input_schema={
                "type": "object",
                "properties": {
                    "platform": {
                        "type": "string",
                        "enum": ["all", "threads", "instagram", "facebook", "tiktok", "kwai"],
                        "default": "all",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 12},
                    "refresh": {"type": "boolean", "default": False},
                },
            },
            is_write=False,
            handler=lambda s, args: publica.get_social_overview(
                s,
                platform=str(args.get("platform", "all")),
                limit=int(args.get("limit", 12)),
                refresh=bool(args.get("refresh", False)),
            ),
        ),
        McpToolSpec(
            name="publica_social_comments",
            description="[READ] List comments on a published Threads, Instagram, or Facebook post via Publica.",
            input_schema={
                "type": "object",
                "properties": {
                    "platform": {
                        "type": "string",
                        "enum": ["threads", "instagram", "facebook"],
                    },
                    "post_id": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                },
                "required": ["platform", "post_id"],
            },
            is_write=False,
            handler=lambda s, args: publica.list_social_comments(
                s,
                platform=args["platform"],
                post_id=args["post_id"],
                limit=int(args.get("limit", 25)),
            ),
        ),
        McpToolSpec(
            name="publica_reply_comment",
            description="[WRITE] Reply to a comment on Threads, Instagram, or Facebook via Publica.",
            input_schema={
                "type": "object",
                "properties": {
                    "platform": {
                        "type": "string",
                        "enum": ["threads", "instagram", "facebook"],
                    },
                    "comment_id": {"type": "string"},
                    "message": {"type": "string"},
                },
                "required": ["platform", "comment_id", "message"],
            },
            is_write=True,
            handler=lambda s, args: publica.reply_social_comment(
                s,
                platform=args["platform"],
                comment_id=args["comment_id"],
                message=args["message"],
            ),
        ),
        McpToolSpec(
            name="publica_logs",
            description="[READ] Fetch recent worker logs from Publica Dashboard.",
            input_schema={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                },
            },
            is_write=False,
            handler=lambda s, args: publica.list_logs(s, limit=int(args.get("limit", 50))),
        ),
        McpToolSpec(
            name="publica_batch_upsert",
            description="[WRITE] Batch upsert/import posts into Publica Dashboard.",
            input_schema={
                "type": "object",
                "properties": {
                    "items": {"type": "array", "minItems": 1, "items": {"type": "object"}},
                    "allow_import_published": {"type": "boolean", "default": False},
                    "overwrite_scheduled": {"type": "boolean", "default": False},
                },
                "required": ["items"],
            },
            is_write=True,
            handler=lambda s, args: publica.batch_upsert_posts(
                s,
                items=args["items"],
                allow_import_published=bool(args.get("allow_import_published", False)),
                overwrite_scheduled=bool(args.get("overwrite_scheduled", False)),
            ),
        ),
        McpToolSpec(
            name="publica_bulk_status",
            description="[WRITE] Pause or resume multiple Publica posts by post_ids, platform, or cut_id_prefix.",
            input_schema={
                "type": "object",
                "properties": {
                    "target_status": {"type": "string", "enum": ["scheduled", "paused"]},
                    "post_ids": {"type": "array", "items": {"type": "integer"}},
                    "platform": {"type": "string", "enum": ["all", "threads", "instagram", "facebook", "tiktok", "kwai"]},
                    "cut_id_prefix": {"type": "string"},
                    "current_status": {"type": "string"},
                },
                "required": ["target_status"],
            },
            is_write=True,
            handler=lambda s, args: publica.bulk_update_status(
                s,
                target_status=args["target_status"],
                post_ids=args.get("post_ids"),
                platform=args.get("platform"),
                cut_id_prefix=args.get("cut_id_prefix"),
                current_status=args.get("current_status"),
            ),
        ),
        McpToolSpec(
            name="publica_shift_schedule",
            description="[WRITE] Shift scheduled post due_at_utc by delta_hours on matching Publica rows.",
            input_schema={
                "type": "object",
                "properties": {
                    "delta_hours": {"type": "number"},
                    "post_ids": {"type": "array", "items": {"type": "integer"}},
                    "platform": {"type": "string", "enum": ["all", "threads", "instagram", "facebook", "tiktok", "kwai"]},
                    "cut_id_prefix": {"type": "string"},
                    "from_utc": {"type": "string"},
                },
                "required": ["delta_hours"],
            },
            is_write=True,
            handler=lambda s, args: publica.shift_schedule(
                s,
                delta_hours=float(args["delta_hours"]),
                post_ids=args.get("post_ids"),
                platform=args.get("platform"),
                cut_id_prefix=args.get("cut_id_prefix"),
                from_utc=args.get("from_utc"),
            ),
        ),
        McpToolSpec(
            name="brand_guidelines",
            description="[READ] Fetch canonical Bear Pixel editorial rules, CTAs per network, limits, and carousel specs.",
            input_schema={"type": "object", "properties": {}},
            is_write=False,
            handler=lambda _s, _args: studio.get_brand_guidelines(),
        ),
        McpToolSpec(
            name="editorial_calendar",
            description="[READ] Unified BRT editorial calendar combining YouTube, Publica (TH/IG/FB/TK/KW), and legacy Buffer TikTok queues with gaps and alerts.",
            input_schema={
                "type": "object",
                "properties": {
                    "days_ahead": {"type": "integer", "minimum": 1, "maximum": 90, "default": 21},
                    "include_past_days": {"type": "integer", "minimum": 0, "maximum": 30, "default": 3},
                },
            },
            is_write=False,
            handler=lambda s, args: studio.get_editorial_calendar(
                s,
                days_ahead=int(args.get("days_ahead", 21)),
                include_past_days=int(args.get("include_past_days", 3)),
            ),
        ),
        McpToolSpec(
            name="schedule_crosspost",
            description="[WRITE] Schedule across Threads, Instagram, Facebook, TikTok, and optionally Kwai in 1 call with automatic CTA/hashtag/length adaptation.",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "caption": {"type": "string"},
                    "media_type": {"type": "string", "default": "VIDEO"},
                    "video_url": {"type": "string"},
                    "image_url": {"type": "string"},
                    "image_urls": {"type": "array", "maxItems": 20, "items": {"type": "string"}},
                    "cover_url": {"type": "string"},
                    "share_to_feed": {"type": "boolean", "default": True},
                    "cut_id": {"type": "string"},
                    "platforms": {"type": "array", "items": {"type": "string"}},
                    "captions_by_platform": {"type": "object"},
                    "due_at_by_platform": {"type": "object"},
                    "base_due_at_utc": {"type": "string"},
                    "stagger_minutes": {"type": "integer", "minimum": 0, "maximum": 120, "default": 2},
                    "tiktok_via": {"type": "string", "enum": ["publica", "buffer"], "default": "publica"},
                    "save_tiktok_draft": {"type": "boolean", "default": False},
                    "tiktok_title": {"type": "string"},
                },
                "required": ["title", "caption"],
            },
            is_write=True,
            handler=lambda s, args: studio.schedule_crosspost(
                s,
                title=args["title"],
                caption=args["caption"],
                media_type=str(args.get("media_type", "VIDEO")),
                video_url=args.get("video_url"),
                image_url=args.get("image_url"),
                image_urls=args.get("image_urls"),
                cover_url=args.get("cover_url"),
                share_to_feed=bool(args.get("share_to_feed", True)),
                cut_id=args.get("cut_id"),
                platforms=args.get("platforms"),
                captions_by_platform=args.get("captions_by_platform"),
                due_at_by_platform=args.get("due_at_by_platform"),
                base_due_at_utc=args.get("base_due_at_utc"),
                stagger_minutes=int(args.get("stagger_minutes", 2)),
                tiktok_via=str(args.get("tiktok_via", "publica")),
                save_tiktok_draft=bool(args.get("save_tiktok_draft", False)),
                tiktok_title=args.get("tiktok_title"),
            ),
        ),
        McpToolSpec(
            name="social_inbox",
            description="[READ] Fetch unified recent unanswered comments across YouTube, Threads, Instagram, and Facebook.",
            input_schema={
                "type": "object",
                "properties": {
                    "limit_per_platform": {"type": "integer", "minimum": 1, "maximum": 25, "default": 8},
                    "unanswered_only": {"type": "boolean", "default": True},
                },
            },
            is_write=False,
            handler=lambda s, args: studio.get_unified_inbox(
                s,
                limit_per_platform=int(args.get("limit_per_platform", 8)),
                unanswered_only=bool(args.get("unanswered_only", True)),
            ),
        ),
        McpToolSpec(
            name="pipeline_youtube_search",
            description="[READ] Search public YouTube videos via yt-dlp for benchmark or B-roll research.",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 15, "default": 5},
                },
                "required": ["query"],
            },
            is_write=False,
            handler=lambda s, args: pipeline.search_public_youtube(
                args["query"], max_results=int(args.get("max_results", 5)), settings=s
            ),
        ),
        McpToolSpec(
            name="pipeline_youtube_info",
            description="[READ] Inspect public YouTube video metadata, view/like/comment counts, tags, and captions via yt-dlp.",
            input_schema={
                "type": "object",
                "properties": {
                    "video_id_or_url": {"type": "string"},
                    "include_comments": {"type": "boolean", "default": False},
                },
                "required": ["video_id_or_url"],
            },
            is_write=False,
            handler=lambda s, args: pipeline.get_public_youtube_info(
                args["video_id_or_url"],
                include_comments=bool(args.get("include_comments", False)),
                settings=s,
            ),
        ),
        McpToolSpec(
            name="pipeline_openrouter_chat",
            description="[READ] Run a prompt on OpenRouter using the monorepo OPENROUTER_API_KEY.",
            input_schema={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string"},
                    "system_prompt": {"type": "string"},
                    "model": {"type": "string"},
                    "max_tokens": {"type": "integer", "minimum": 64, "maximum": 4096, "default": 1200},
                },
                "required": ["prompt"],
            },
            is_write=False,
            handler=lambda s, args: pipeline.openrouter_chat(
                s,
                prompt=args["prompt"],
                system_prompt=args.get("system_prompt"),
                model=args.get("model"),
                max_tokens=int(args.get("max_tokens", 1200)),
            ),
        ),
    ]


TOOLS_BY_NAME: dict[str, McpToolSpec] = {t.name: t for t in _tool_specs()}


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


async def handle_mcp_payload(settings: Settings, payload: Any) -> tuple[int, dict[str, Any] | None]:
    """Process an MCP JSON-RPC 2.0 request or notification over Streamable HTTP."""
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return 400, _jsonrpc_error(None, -32600, "Invalid JSON-RPC 2.0 request")

    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    # Notifications (no id) require HTTP 202 Accepted with empty body per Streamable HTTP spec
    if req_id is None:
        return 202, None

    if method == "initialize":
        return 200, _jsonrpc_result(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "bearpixel-integrations-mcp", "version": "1.0.0"},
            },
        )

    if method == "ping":
        return 200, _jsonrpc_result(req_id, {})

    if method == "tools/list":
        tools = [
            {
                "name": spec.name,
                "description": spec.description,
                "inputSchema": spec.input_schema,
            }
            for spec in TOOLS_BY_NAME.values()
        ]
        return 200, _jsonrpc_result(req_id, {"tools": tools})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or name not in TOOLS_BY_NAME:
            return 200, _jsonrpc_error(req_id, -32602, f"Unknown tool: {name!r}")
        if not isinstance(arguments, dict):
            return 200, _jsonrpc_error(req_id, -32602, "Tool arguments must be an object")

        spec = TOOLS_BY_NAME[name]
        if spec.is_write and settings.read_only_mode:
            return 200, _jsonrpc_result(
                req_id,
                {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": "Erro: servidor configurado em modo somente leitura (READ_ONLY_MODE=true).",
                        }
                    ],
                },
            )
        try:
            res = await asyncio.to_thread(spec.handler, settings, arguments)
            return 200, _jsonrpc_result(
                req_id,
                {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]},
            )
        except Exception as exc:
            return 200, _jsonrpc_result(
                req_id,
                {"isError": True, "content": [{"type": "text", "text": f"Erro ({type(exc).__name__}): {exc}"}]},
            )

    return 200, _jsonrpc_error(req_id, -32601, f"Method not found: {method!r}")
