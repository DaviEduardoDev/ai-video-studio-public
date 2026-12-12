"""FastAPI entrypoint for Bear Pixel Multi-Platform Meta Publisher & Dashboard."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
import time
from typing import Any
import uuid

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import buffer_client, cloudinary_client, db, meta_client, notifier
from .auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_token,
    get_client_ip,
    get_effective_password_hash,
    hash_password,
    login_limiter,
    require_auth,
    verify_password,
    verify_session_token,
)
from .config import (
    Settings,
    default_due_tomorrow_brt_utc,
    get_settings,
    parse_to_utc_iso,
    utc_iso_to_brt_label,
)
from .worker import PublisherWorker

STATIC_DIR = Path(__file__).resolve().parent / "static"
SOCIAL_CACHE_TTL_SEC = 300.0


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class CreatePostRequest(BaseModel):
    cut_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(min_length=1, max_length=5000)
    media_type: str = "VIDEO"
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = None
    cover_url: str | None = None
    share_to_feed: bool = True
    due_at_utc: str | None = None
    due_at_brt: str | None = None
    status: str = "scheduled"
    platform: str = "threads"


class MultiTargetItem(BaseModel):
    platform: str
    caption: str = Field(min_length=1, max_length=5000)
    due_at_utc: str | None = None
    due_at_brt: str | None = None


class CreateMultiPostRequest(BaseModel):
    cut_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    media_type: str = "VIDEO"
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = None
    cover_url: str | None = None
    share_to_feed: bool = True
    status: str = "scheduled"
    targets: list[MultiTargetItem] = Field(min_length=1, max_length=5)


class ConfirmPostedRequest(BaseModel):
    permalink: str | None = Field(default=None, max_length=1000)


class BulkStatusRequest(BaseModel):
    target_status: str = Field(description="'scheduled' ou 'paused'")
    post_ids: list[int] | None = None
    platform: str | None = None
    cut_id_prefix: str | None = None
    current_status: str | None = None


class ShiftScheduleRequest(BaseModel):
    delta_hours: float = Field(ge=-8760, le=8760)
    post_ids: list[int] | None = None
    platform: str | None = None
    cut_id_prefix: str | None = None
    from_utc: str | None = None


class UpdatePostRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    caption: str | None = Field(default=None, min_length=1, max_length=5000)
    media_type: str | None = None
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = None
    cover_url: str | None = None
    share_to_feed: bool | None = None
    due_at_utc: str | None = None
    due_at_brt: str | None = None
    status: str | None = None


class BatchImportRequest(BaseModel):
    items: list[dict[str, Any]]
    allow_import_published: bool = False
    overwrite_scheduled: bool = False


class ReplyCommentRequest(BaseModel):
    platform: str
    comment_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=2000)


class UpdateSettingsRequest(BaseModel):
    whatsapp_enabled: bool | None = None
    whatsapp_number: str | None = Field(default=None, max_length=32)
    whatsapp_instance: str | None = Field(default=None, max_length=64)
    notify_on_success: bool | None = None
    notify_on_failure: bool | None = None
    notify_on_token: bool | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class CloudinaryCleanupRequest(BaseModel):
    min_age_days: int = Field(default=30, ge=0, le=3650)
    urls: list[str] | None = None


def _fetch_social_overview(tokens_path: Path, platform_filter: str, limit: int) -> dict[str, Any]:
    """Fetch account summaries, recent media, and insights across selected Meta platforms."""
    want = {"threads", "instagram", "facebook"} if platform_filter == "all" else {platform_filter}
    accounts = meta_client.get_all_platform_status(tokens_path)
    items: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    def _enrich_threads() -> list[dict[str, Any]]:
        posts = meta_client.list_threads(tokens_path, limit=limit)
        out: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {p["id"]: pool.submit(meta_client.get_thread_insights, tokens_path, p["id"]) for p in posts if p.get("id")}
            for p in posts:
                pid = str(p.get("id") or "")
                m: dict[str, int] = {}
                if pid in futs:
                    try:
                        m = futs[pid].result()
                    except Exception:
                        m = {}
                ts = p.get("timestamp")
                out.append(
                    {
                        "id": pid,
                        "platform": "threads",
                        "caption": p.get("text") or "",
                        "timestamp": ts,
                        "timestamp_brt": utc_iso_to_brt_label(ts) if ts else None,
                        "permalink": p.get("permalink"),
                        "media_type": p.get("media_type"),
                        "thumbnail_url": p.get("thumbnail_url"),
                        "metrics": {
                            "views": m.get("views"),
                            "reach": None,
                            "likes": m.get("likes"),
                            "comments": m.get("replies"),
                            "shares": (m.get("reposts", 0) or 0) + (m.get("quotes", 0) or 0) if ("reposts" in m or "quotes" in m) else None,
                            "saved": None,
                        },
                    }
                )
        return out

    def _enrich_instagram() -> list[dict[str, Any]]:
        posts = meta_client.list_instagram_media(tokens_path, limit=limit)
        out: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {p["id"]: pool.submit(meta_client.get_instagram_insights, tokens_path, p["id"]) for p in posts if p.get("id")}
            for p in posts:
                pid = str(p.get("id") or "")
                m: dict[str, int] = {}
                if pid in futs:
                    try:
                        m = futs[pid].result()
                    except Exception:
                        m = {}
                ts = p.get("timestamp")
                out.append(
                    {
                        "id": pid,
                        "platform": "instagram",
                        "caption": p.get("caption") or "",
                        "timestamp": ts,
                        "timestamp_brt": utc_iso_to_brt_label(ts) if ts else None,
                        "permalink": p.get("permalink"),
                        "media_type": p.get("media_product_type") or p.get("media_type"),
                        "thumbnail_url": p.get("thumbnail_url") or p.get("media_url"),
                        "metrics": {
                            "views": m.get("views"),
                            "reach": m.get("reach"),
                            "likes": m.get("likes") if "likes" in m else p.get("like_count"),
                            "comments": m.get("comments") if "comments" in m else p.get("comments_count"),
                            "shares": m.get("shares"),
                            "saved": m.get("saved"),
                        },
                    }
                )
        return out

    def _enrich_facebook() -> list[dict[str, Any]]:
        posts = meta_client.list_facebook_media(tokens_path, limit=limit)
        out: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {p["id"]: pool.submit(meta_client.get_facebook_video_counts, tokens_path, p["id"]) for p in posts if p.get("id")}
            for p in posts:
                pid = str(p.get("id") or "")
                counts: dict[str, int] = {}
                if pid in futs:
                    try:
                        counts = futs[pid].result()
                    except Exception:
                        counts = {}
                ts = p.get("created_time")
                out.append(
                    {
                        "id": pid,
                        "platform": "facebook",
                        "caption": p.get("description") or "",
                        "timestamp": ts,
                        "timestamp_brt": utc_iso_to_brt_label(ts) if ts else None,
                        "permalink": p.get("permalink"),
                        "media_type": "REELS",
                        "thumbnail_url": None,
                        "metrics": {
                            "views": p.get("views"),
                            "reach": None,
                            "likes": counts.get("likes"),
                            "comments": counts.get("comments"),
                            "shares": None,
                            "saved": None,
                        },
                    }
                )
        return out

    tasks: list[tuple[str, Any]] = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        if "threads" in want:
            tasks.append(("threads", pool.submit(_enrich_threads)))
        if "instagram" in want:
            tasks.append(("instagram", pool.submit(_enrich_instagram)))
        if "facebook" in want:
            tasks.append(("facebook", pool.submit(_enrich_facebook)))
        for plat, fut in tasks:
            try:
                items.extend(fut.result())
            except Exception as exc:
                errors[plat] = str(exc)

    items.sort(key=lambda it: str(it.get("timestamp") or ""), reverse=True)
    return {
        "accounts": accounts,
        "items": items,
        "errors": errors,
        "cached": False,
        "fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _get_kwai_status(s: Settings, evo_status: dict[str, Any]) -> dict[str, Any]:
    """Summarize manual-delivery Kwai channel health and reminder queue counts."""
    counts = db.get_counts(s.db_path, platform="kwai")
    wa_ready = bool(
        evo_status.get("configured")
        and evo_status.get("enabled")
        and str(evo_status.get("connection_state") or "").lower() == "open"
    )
    return {
        "connected": True,
        "configured": True,
        "delivery_mode": "manual",
        "username": s.kwai_username,
        "followers_count": 19,
        "manual_posts_baseline": 2,
        "whatsapp_ready": wa_ready,
        "scheduled_count": counts.get("scheduled", 0),
        "reminder_sent_count": counts.get("reminder_sent", 0),
        "published_count": counts.get("published", 0),
        "note": "Publicação manual via app Kwai com lembrete automático por WhatsApp.",
        "error": None if wa_ready else "WhatsApp de alertas desconectado/desabilitado.",
    }


def create_app(custom_settings: Settings | None = None, start_worker: bool = True) -> FastAPI:
    """Application factory enabling clean test isolation and production startup."""
    cfg = custom_settings or get_settings()
    worker = PublisherWorker(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(cfg.db_path)
        db.recover_stale_publishing(cfg.db_path)
        app.state.settings = cfg
        app.state.worker = worker
        app.state.social_cache = {}
        if start_worker:
            worker.start()
        try:
            yield
        finally:
            if start_worker:
                await worker.stop()

    app = FastAPI(
        title="Bear Pixel — Publica Dashboard",
        version="2.3.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.worker = worker
    app.state.social_cache = {}

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def cache_control_headers(request: Request, call_next):
        resp = await call_next(request)
        path = request.url.path
        if path in ("/", "/manifest.json", "/sw.js"):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        elif path.startswith("/static/"):
            if "v=" in str(request.url.query):
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                resp.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
        return resp

    def _cfg(request: Request) -> Settings:
        return getattr(request.app.state, "settings", cfg)

    def _worker(request: Request) -> PublisherWorker:
        return getattr(request.app.state, "worker", worker)

    def _auth_dep(request: Request) -> str:
        return require_auth(request, settings=_cfg(request))

    @app.get("/healthz", tags=["system"])
    def healthz(request: Request) -> dict[str, Any]:
        s = _cfg(request)
        w = _worker(request)
        counts = db.get_counts(s.db_path)
        return {
            "status": "ok",
            "db": "ok",
            "worker_running": bool(w.state.get("running")),
            "scheduled": counts.get("scheduled", 0),
            "retrying": counts.get("retrying", 0),
            "reminder_sent": counts.get("reminder_sent", 0),
        }

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/favicon.ico", include_in_schema=False)
    def serve_favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")

    @app.get("/manifest.json", include_in_schema=False)
    def serve_manifest() -> FileResponse:
        return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")

    @app.get("/sw.js", include_in_schema=False)
    def serve_sw() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "sw.js",
            media_type="application/javascript",
            headers={"Service-Worker-Allowed": "/"},
        )

    @app.post("/api/auth/login")
    def auth_login(payload: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
        s = _cfg(request)
        ip = get_client_ip(request)
        if login_limiter.is_blocked(ip):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitas tentativas de login. Aguarde alguns minutos antes de tentar novamente.",
            )

        effective_hash = get_effective_password_hash(s.db_path, s)
        if not verify_password(payload.password, effective_hash):
            attempts = login_limiter.record_failure(ip)
            remaining = max(0, login_limiter.max_attempts - attempts)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Senha incorreta. Tentativas restantes: {remaining}.",
            )

        login_limiter.clear(ip)
        token = create_session_token(s.session_secret)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            max_age=SESSION_TTL_SECONDS,
            httponly=True,
            secure=s.cookie_secure,
            samesite="lax",
            path="/",
        )
        return {"authenticated": True}

    @app.post("/api/auth/logout")
    def auth_logout(request: Request, response: Response) -> dict[str, Any]:
        s = _cfg(request)
        response.delete_cookie(
            key=SESSION_COOKIE_NAME,
            path="/",
            httponly=True,
            secure=s.cookie_secure,
            samesite="lax",
        )
        return {"authenticated": False}

    @app.get("/api/auth/me")
    def auth_me(request: Request) -> dict[str, Any]:
        s = _cfg(request)
        cookie_ok = verify_session_token(request.cookies.get(SESSION_COOKIE_NAME), s.session_secret)
        if cookie_ok:
            return {"authenticated": True, "mode": "session"}
        try:
            actor = require_auth(request, settings=s)
            return {"authenticated": True, "mode": actor}
        except HTTPException:
            return {"authenticated": False}

    @app.get("/api/status")
    async def api_status(request: Request, _: str = Depends(_auth_dep)) -> dict[str, Any]:
        s = _cfg(request)
        w = _worker(request)
        plat_status, tiktok_status, evo_status = await asyncio.gather(
            asyncio.to_thread(meta_client.get_all_platform_status, s.tokens_path),
            asyncio.to_thread(buffer_client.get_tiktok_status, s),
            asyncio.to_thread(notifier.check_evolution_status, s, s.db_path),
        )
        counts = db.get_counts(s.db_path)
        return {
            "threads": plat_status["threads"],
            "instagram": plat_status["instagram"],
            "facebook": plat_status["facebook"],
            "tiktok": tiktok_status,
            "kwai": _get_kwai_status(s, evo_status),
            "worker": w.get_public_state(),
            "counts": counts,
            "cloudinary": {
                "enabled": bool(s.cloudinary_cloud_name and s.cloudinary_upload_preset),
                "cloud_name": s.cloudinary_cloud_name,
                "upload_preset": s.cloudinary_upload_preset,
                "destroy_enabled": bool(s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret),
            },
            "whatsapp": evo_status,
        }

    @app.post("/api/token/refresh")
    async def api_token_refresh(request: Request, _: str = Depends(_auth_dep)) -> dict[str, Any]:
        s = _cfg(request)
        try:
            res = await asyncio.to_thread(meta_client.refresh_threads_token, s.tokens_path)
            db.add_log(
                s.db_path,
                "INFO",
                "token_manual_refresh",
                f"Token do Threads renovado manualmente via dashboard (válido até {res['token_expires_at_utc']}).",
            )
            return res
        except Exception as exc:
            db.add_log(s.db_path, "ERROR", "token_refresh_error", str(exc))
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/posts")
    def api_list_posts(
        request: Request,
        status_filter: str | None = Query(default=None, alias="status"),
        platform: str | None = Query(default="all"),
        q: str | None = Query(default=None),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            posts = db.list_posts(s.db_path, status=status_filter, q=q, platform=platform)
            counts = db.get_counts(s.db_path, platform=platform)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"posts": posts, "counts": counts}

    @app.post("/api/posts", status_code=status.HTTP_201_CREATED)
    def api_create_post(
        payload: CreatePostRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        cut_id = (payload.cut_id or "").strip() or f"custom_{uuid.uuid4().hex[:10]}"
        raw_due = payload.due_at_utc or payload.due_at_brt
        try:
            due_utc = parse_to_utc_iso(raw_due) if raw_due else default_due_tomorrow_brt_utc()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Data/horário inválido: {exc}") from exc

        try:
            created = db.create_post(
                s.db_path,
                cut_id=cut_id,
                title=payload.title,
                caption=payload.caption,
                media_type=payload.media_type,
                video_url=payload.video_url,
                image_url=payload.image_url,
                image_urls=payload.image_urls,
                cover_url=payload.cover_url,
                share_to_feed=payload.share_to_feed,
                due_at_utc=due_utc,
                status=payload.status,
                platform=payload.platform,
                max_retries=s.default_max_retries,
            )
            db.add_log(
                s.db_path,
                "INFO",
                "post_created",
                f"[{created['platform']}] Post '{cut_id}' agendado para {created['due_at_brt']}.",
                cut_id=cut_id,
            )
            return {"post": created}
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise HTTPException(
                    status_code=409,
                    detail=f"Já existe um item '{cut_id}' agendado para '{payload.platform}'.",
                ) from exc
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/posts/multi", status_code=status.HTTP_201_CREATED)
    def api_create_multi_posts(
        payload: CreateMultiPostRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        cut_id = (payload.cut_id or "").strip() or f"custom_{uuid.uuid4().hex[:10]}"
        seen_platforms: set[str] = set()
        entries: list[dict[str, Any]] = []
        default_due = default_due_tomorrow_brt_utc()

        for t in payload.targets:
            plat = t.platform.strip().lower()
            if plat in seen_platforms:
                raise HTTPException(status_code=400, detail=f"Plataforma duplicada no envio multi-rede: {plat}")
            seen_platforms.add(plat)
            raw_due = t.due_at_utc or t.due_at_brt
            try:
                due_utc = parse_to_utc_iso(raw_due) if raw_due else default_due
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"Data/horário inválido para {plat}: {exc}") from exc

            entries.append(
                {
                    "cut_id": cut_id,
                    "platform": plat,
                    "title": payload.title,
                    "caption": t.caption,
                    "media_type": payload.media_type,
                    "video_url": payload.video_url,
                    "image_url": payload.image_url,
                    "image_urls": payload.image_urls,
                    "cover_url": payload.cover_url,
                    "share_to_feed": payload.share_to_feed,
                    "due_at_utc": due_utc,
                    "status": payload.status,
                    "max_retries": s.default_max_retries,
                }
            )

        try:
            created = db.create_multi_posts(s.db_path, entries)
            plats_label = ", ".join(p["platform"] for p in created)
            db.add_log(
                s.db_path,
                "INFO",
                "post_multi_created",
                f"Corte '{cut_id}' agendado em {len(created)} rede(s): {plats_label}.",
                cut_id=cut_id,
            )
            return {"posts": created}
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise HTTPException(
                    status_code=409,
                    detail=f"Conflito: '{cut_id}' já existe em uma das redes selecionadas.",
                ) from exc
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/posts/batch")
    def api_batch_upsert(
        payload: BatchImportRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            summary = db.batch_upsert_posts(
                s.db_path,
                payload.items,
                allow_import_published=payload.allow_import_published,
                overwrite_scheduled=payload.overwrite_scheduled,
            )
            db.add_log(
                s.db_path,
                "INFO",
                "batch_import",
                f"Sincronização em lote: +{summary['inserted']} novos, {summary['updated']} atualizados, {summary['skipped_published']} já publicados preservados, {summary['skipped_existing']} existentes.",
            )
            return summary
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/api/posts/{post_id}")
    def api_update_post(
        post_id: int,
        payload: UpdatePostRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        raw = payload.model_dump(exclude_unset=True)
        if "due_at_brt" in raw:
            due_brt = raw.pop("due_at_brt")
            if "due_at_utc" not in raw and due_brt is not None:
                raw["due_at_utc"] = due_brt
        try:
            updated = db.update_post(s.db_path, post_id, raw)
            db.add_log(
                s.db_path,
                "INFO",
                "post_updated",
                f"[{updated['platform']}] Post '{updated['cut_id']}' atualizado (status={updated['status']}, agendamento={updated.get('due_at_brt')}).",
                cut_id=updated["cut_id"],
            )
            return {"post": updated}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/posts/{post_id}")
    def api_delete_post(
        post_id: int,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            deleted = db.delete_post(s.db_path, post_id)
            db.add_log(
                s.db_path,
                "INFO",
                "post_deleted",
                f"[{deleted['platform']}] Post '{deleted['cut_id']}' removido da fila.",
                cut_id=deleted["cut_id"],
            )
            return {"deleted": True, "cut_id": deleted["cut_id"], "platform": deleted["platform"]}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/posts/{post_id}/publish-now")
    async def api_publish_now(
        post_id: int,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        w = _worker(request)
        existing = db.get_post(s.db_path, post_id)
        allowed = (
            ("scheduled", "retrying", "paused", "failed", "reminder_sent")
            if existing and existing.get("delivery_mode") == "manual"
            else ("scheduled", "retrying", "paused", "failed")
        )
        try:
            post = await w.publish_single_post(
                post_id,
                allowed_statuses=allowed,
                auto_retry=False,
            )
            return {"post": post}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Erro ao publicar: {exc}") from exc

    @app.post("/api/posts/{post_id}/confirm-posted")
    def api_confirm_posted(
        post_id: int,
        request: Request,
        payload: ConfirmPostedRequest | None = Body(default=None),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            updated = db.confirm_manual_posted(
                s.db_path,
                post_id,
                permalink=payload.permalink if payload else None,
            )
            db.add_log(
                s.db_path,
                "INFO",
                "manual_publish_confirmed",
                f"[{updated['platform']}] Publicação manual confirmada para '{updated['cut_id']}'"
                + (f" ({updated['permalink']})." if updated.get("permalink") else "."),
                cut_id=updated["cut_id"],
            )
            return {"post": updated}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/posts/bulk-status")
    def api_bulk_update_status(
        payload: BulkStatusRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            res = db.bulk_update_status(
                s.db_path,
                target_status=payload.target_status,
                post_ids=payload.post_ids,
                platform=payload.platform,
                cut_id_prefix=payload.cut_id_prefix,
                current_status=payload.current_status,
            )
            db.add_log(
                s.db_path,
                "INFO",
                "posts_bulk_status",
                f"Status atualizado em lote para '{res['target_status']}': {res['updated_count']} item(ns).",
            )
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/posts/shift-schedule")
    def api_shift_schedule(
        payload: ShiftScheduleRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        try:
            res = db.shift_schedule(
                s.db_path,
                delta_hours=payload.delta_hours,
                post_ids=payload.post_ids,
                platform=payload.platform,
                cut_id_prefix=payload.cut_id_prefix,
                from_utc=payload.from_utc,
            )
            db.add_log(
                s.db_path,
                "INFO",
                "posts_shift_schedule",
                f"Agenda deslocada em {payload.delta_hours:+.1f}h: {res['shifted_count']} item(ns).",
            )
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Social Metrics & Comments Inbox
    # ------------------------------------------------------------------

    @app.get("/api/social/overview")
    async def api_social_overview(
        request: Request,
        platform: str = Query(default="all"),
        limit: int = Query(default=12, ge=1, le=25),
        refresh: bool = Query(default=False),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        plat = platform.strip().lower()
        if plat not in ("all", "threads", "instagram", "facebook", "tiktok", "kwai"):
            raise HTTPException(status_code=400, detail=f"Plataforma inválida: {platform}")

        s = _cfg(request)
        if plat in ("tiktok", "kwai"):
            meta_accounts, tiktok_status, evo_status = await asyncio.gather(
                asyncio.to_thread(meta_client.get_all_platform_status, s.tokens_path),
                asyncio.to_thread(buffer_client.get_tiktok_status, s),
                asyncio.to_thread(notifier.check_evolution_status, s, s.db_path),
            )
            kwai_status = _get_kwai_status(s, evo_status)
            err_msg = (
                "Métricas e comentários do TikTok não são expostos pela ponte Buffer."
                if plat == "tiktok"
                else "Métricas e comentários do Kwai não possuem API oficial — acompanhe no app Kwai."
            )
            return {
                "accounts": {**meta_accounts, "tiktok": tiktok_status, "kwai": kwai_status},
                "items": [],
                "errors": {plat: err_msg},
                "cached": False,
                "fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }

        cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = request.app.state.social_cache
        cache_key = (plat, limit)
        now = time.time()
        if not refresh and cache_key in cache:
            ts, cached_data = cache[cache_key]
            if now - ts < SOCIAL_CACHE_TTL_SEC:
                evo_status = await asyncio.to_thread(notifier.check_evolution_status, s, s.db_path)
                kwai_status = _get_kwai_status(s, evo_status)
                return {
                    **cached_data,
                    "accounts": {**cached_data.get("accounts", {}), "kwai": kwai_status},
                    "cached": True,
                }

        data, tiktok_status, evo_status = await asyncio.gather(
            asyncio.to_thread(_fetch_social_overview, s.tokens_path, plat, limit),
            asyncio.to_thread(buffer_client.get_tiktok_status, s),
            asyncio.to_thread(notifier.check_evolution_status, s, s.db_path),
        )
        kwai_status = _get_kwai_status(s, evo_status)
        data = {**data, "accounts": {**data.get("accounts", {}), "tiktok": tiktok_status, "kwai": kwai_status}}
        cache[cache_key] = (now, data)
        return data

    @app.get("/api/social/comments")
    async def api_social_comments(
        request: Request,
        platform: str = Query(...),
        post_id: str = Query(...),
        limit: int = Query(default=25, ge=1, le=50),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        plat = platform.strip().lower()
        s = _cfg(request)
        try:
            if plat == "threads":
                comments = await asyncio.to_thread(meta_client.list_thread_replies, s.tokens_path, post_id, limit)
            elif plat == "instagram":
                comments = await asyncio.to_thread(meta_client.list_instagram_comments, s.tokens_path, post_id, limit)
            elif plat == "facebook":
                comments = await asyncio.to_thread(meta_client.list_facebook_comments, s.tokens_path, post_id, limit)
            elif plat in ("kwai", "tiktok"):
                raise HTTPException(status_code=400, detail=f"Comentários do {plat.capitalize()} não possuem API oficial.")
            else:
                raise HTTPException(status_code=400, detail=f"Plataforma inválida: {platform}")
            return {"platform": plat, "post_id": post_id, "comments": comments}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/social/comments/reply")
    async def api_social_comment_reply(
        payload: ReplyCommentRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        plat = payload.platform.strip().lower()
        s = _cfg(request)
        try:
            if plat == "threads":
                res = await asyncio.to_thread(meta_client.reply_thread, s.tokens_path, payload.comment_id, payload.message.strip())
            elif plat == "instagram":
                res = await asyncio.to_thread(meta_client.reply_instagram_comment, s.tokens_path, payload.comment_id, payload.message.strip())
            elif plat == "facebook":
                res = await asyncio.to_thread(meta_client.reply_facebook_comment, s.tokens_path, payload.comment_id, payload.message.strip())
            elif plat in ("kwai", "tiktok"):
                raise HTTPException(status_code=400, detail=f"Comentários do {plat.capitalize()} não possuem API oficial.")
            else:
                raise HTTPException(status_code=400, detail=f"Plataforma inválida: {payload.platform}")

            request.app.state.social_cache.clear()
            db.add_log(
                s.db_path,
                "INFO",
                "comment_replied",
                f"[{plat}] Resposta enviada ao comentário {payload.comment_id}.",
            )
            return {"replied": True, **res}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Settings, Password Rotation & Cloudinary Cleanup
    # ------------------------------------------------------------------

    @app.get("/api/settings")
    async def api_get_settings(request: Request, _: str = Depends(_auth_dep)) -> dict[str, Any]:
        s = _cfg(request)
        notif_cfg = notifier.get_effective_notification_config(s, s.db_path)
        evo_status = await asyncio.to_thread(notifier.check_evolution_status, s, s.db_path)
        return {
            "whatsapp": {
                **notif_cfg,
                "connection_state": evo_status.get("connection_state"),
            },
            "cloudinary": {
                "enabled": bool(s.cloudinary_cloud_name and s.cloudinary_upload_preset),
                "cloud_name": s.cloudinary_cloud_name,
                "destroy_enabled": bool(s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret),
            },
        }

    @app.patch("/api/settings")
    async def api_update_settings(
        payload: UpdateSettingsRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        raw = payload.model_dump(exclude_unset=True)
        updates: dict[str, Any] = {}
        for k in ("whatsapp_enabled", "notify_on_success", "notify_on_failure", "notify_on_token"):
            if k in raw and raw[k] is not None:
                updates[k] = bool(raw[k])
        if "whatsapp_number" in raw and raw["whatsapp_number"] is not None:
            updates["whatsapp_number"] = notifier.normalize_phone(raw["whatsapp_number"])
        if "whatsapp_instance" in raw and raw["whatsapp_instance"] is not None:
            updates["whatsapp_instance"] = raw["whatsapp_instance"].strip() or s.evolution_instance

        if updates:
            db.set_app_settings(s.db_path, updates)
            db.add_log(s.db_path, "INFO", "settings_updated", "Preferências de alertas WhatsApp atualizadas pelo painel.")

        return await api_get_settings(request)

    @app.post("/api/settings/whatsapp-test")
    async def api_test_whatsapp(request: Request, _: str = Depends(_auth_dep)) -> dict[str, Any]:
        s = _cfg(request)
        msg = (
            "🐻 *Bear Pixel · Publica*\n"
            "Alerta de teste conectado com sucesso! Você receberá avisos aqui quando posts forem publicados ou precisarem de atenção."
        )
        try:
            res = await asyncio.to_thread(notifier.send_whatsapp_message, s, s.db_path, msg, force=True)
            db.add_log(s.db_path, "INFO", "whatsapp_test_ok", f"Mensagem de teste enviada para {res.get('number')} ({res.get('instance')}).")
            return res
        except Exception as exc:
            db.add_log(s.db_path, "ERROR", "whatsapp_test_error", str(exc))
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/settings/password")
    def api_change_password(
        payload: ChangePasswordRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        current_hash = get_effective_password_hash(s.db_path, s)
        if not verify_password(payload.current_password, current_hash):
            raise HTTPException(status_code=401, detail="Senha atual incorreta.")
        new_hash = hash_password(payload.new_password)
        db.set_app_settings(s.db_path, {"admin_password_hash": new_hash})
        db.add_log(s.db_path, "INFO", "password_changed", "Senha do painel alterada via aba Config.")
        return {"changed": True}

    @app.get("/api/maintenance/cloudinary-candidates")
    def api_cloudinary_candidates(
        request: Request,
        min_age_days: int = Query(default=30, ge=0, le=3650),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        candidates = db.find_cloudinary_cleanup_candidates(
            s.db_path,
            s.cloudinary_cloud_name,
            min_age_days=min_age_days,
        )
        return {
            "candidates": candidates,
            "min_age_days": min_age_days,
            "destroy_enabled": bool(s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret),
        }

    @app.post("/api/maintenance/cloudinary-cleanup")
    async def api_cloudinary_cleanup(
        payload: CloudinaryCleanupRequest,
        request: Request,
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        if not (s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret):
            raise HTTPException(
                status_code=400,
                detail="CLOUDINARY_API_KEY e CLOUDINARY_API_SECRET precisam estar configurados no .env da VPS para apagar arquivos do Cloudinary.",
            )

        candidates = db.find_cloudinary_cleanup_candidates(
            s.db_path,
            s.cloudinary_cloud_name,
            min_age_days=payload.min_age_days,
        )
        eligible_urls = {c["url"] for c in candidates}
        target_urls = (
            [u for u in payload.urls if u in eligible_urls]
            if payload.urls is not None
            else [c["url"] for c in candidates]
        )

        deleted: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        cleaned_urls: list[str] = []

        for url in target_urls:
            parsed = cloudinary_client.parse_cloudinary_url(url, s.cloudinary_cloud_name)
            if not parsed:
                errors.append({"url": url, "error": "URL Cloudinary não reconhecida."})
                continue
            try:
                res = await asyncio.to_thread(
                    cloudinary_client.destroy_cloudinary_asset,
                    cloud_name=s.cloudinary_cloud_name,
                    api_key=s.cloudinary_api_key,
                    api_secret=s.cloudinary_api_secret,
                    public_id=parsed["public_id"],
                    resource_type=parsed["resource_type"],
                )
                deleted.append({"url": url, **res})
                if res.get("result") in ("ok", "not found"):
                    cleaned_urls.append(url)
            except Exception as exc:
                errors.append({"url": url, "error": str(exc)})

        rows_marked = db.mark_media_cleaned(s.db_path, cleaned_urls)
        db.add_log(
            s.db_path,
            "INFO" if not errors else "WARNING",
            "cloudinary_cleanup",
            f"Limpeza Cloudinary: {len(cleaned_urls)} asset(s) removidos ({rows_marked} registro(s) marcados), {len(errors)} erro(s).",
        )
        return {
            "deleted": deleted,
            "errors": errors,
            "rows_marked": rows_marked,
        }

    @app.get("/api/logs")
    def api_logs(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        _: str = Depends(_auth_dep),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return {"logs": db.list_logs(s.db_path, limit=limit)}

    return app


app = create_app()
