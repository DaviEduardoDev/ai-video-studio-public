"""FastAPI OpenAPI + Streamable HTTP MCP gateway exposing non-Meta monorepo integrations for Meta Muse."""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from googleapiclient.errors import HttpError
from pydantic import BaseModel, Field

from .auth import require_auth, require_write_access
from .clients import buffer, cloudinary, pipeline, publica, studio, youtube
from .config import Settings, get_settings
from .mcp_server import handle_mcp_payload


class YouTubeUpdateVideoRequest(BaseModel):
    title: str | None = Field(default=None, max_length=100, description="Novo título (máximo 100 caracteres).")
    description: str | None = Field(default=None, max_length=5000, description="Nova descrição completa (máx 5000 chars, sem '<' ou '>').")
    tags: list[str] | None = Field(default=None, description="Lista de tags do vídeo (orçamento máximo de 500 chars no total).")
    privacy_status: str | None = Field(default=None, description="Status de privacidade: private, unlisted ou public.")
    category_id: str | None = Field(default=None, description="ID da categoria no YouTube (ex: '20' para Gaming).")
    publish_at: str | None = Field(default=None, description="Data/hora agendada ISO-8601 UTC (requer privacy_status='private').")
    playlist_id: str | None = Field(default=None, description="Opcional: ID da playlist para adicionar o vídeo.")


class YouTubeThumbnailUrlRequest(BaseModel):
    image_url: str = Field(description="URL HTTPS pública da imagem JPG ou PNG (<= 50 MB).")


class YouTubeCommentCreateRequest(BaseModel):
    video_id: str = Field(min_length=1, description="ID do vídeo do YouTube onde comentar.")
    text: str = Field(min_length=1, max_length=5000, description="Texto do comentário principal.")


class YouTubeCommentReplyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000, description="Texto da resposta ao comentário.")


class YouTubeTokenUploadRequest(BaseModel):
    token: str | None = Field(default=None, description="Access token OAuth atual.")
    refresh_token: str = Field(min_length=1, description="Refresh token OAuth válido.")
    token_uri: str = Field(default="https://oauth2.googleapis.com/token")
    client_id: str = Field(min_length=1)
    client_secret: str = Field(min_length=1)
    scopes: list[str] = Field(default_factory=lambda: list(youtube.YOUTUBE_SCOPES))
    universe_domain: str = Field(default="googleapis.com")
    account: str = Field(default="")
    expiry: str | None = Field(default=None)


class BufferCreatePostRequest(BaseModel):
    service: str = Field(default="tiktok", description="Canal de destino no Buffer: tiktok, instagram ou facebook.")
    caption: str = Field(min_length=1, max_length=4000, description="Legenda completa do post com hashtags.")
    video_url: str | None = Field(default=None, description="URL HTTPS pública e permanente do vídeo MP4 (ex: Cloudinary).")
    image_url: str | None = Field(default=None, description="URL HTTPS pública de uma imagem (caso não seja vídeo).")
    image_urls: list[str] | None = Field(
        default=None,
        max_length=10,
        description="Lista ordenada de 2 a 10 URLs HTTPS de imagens para carrossel/Photo Mode (ex: TikTok).",
    )
    due_at: str | None = Field(default=None, description="Horário agendado ISO-8601 UTC (ex: 2026-12-10T22:00:00Z).")
    save_to_draft: bool = Field(default=False, description="Se true, salva como rascunho no Buffer sem publicar.")
    tiktok_title: str | None = Field(default=None, max_length=150, description="Título opcional específico para TikTok.")


class BufferEditPostRequest(BaseModel):
    due_at: str | None = Field(default=None, description="Novo horário ISO-8601 UTC.")
    video_url: str | None = Field(default=None, description="Nova URL HTTPS do vídeo.")
    image_urls: list[str] | None = Field(
        default=None,
        max_length=10,
        description="Nova lista ordenada de URLs HTTPS de imagens para carrossel no Buffer.",
    )
    caption: str | None = Field(default=None, max_length=4000, description="Nova legenda.")


class CloudinaryUploadUrlRequest(BaseModel):
    source_url: str = Field(description="URL HTTPS pública da mídia a enviar para o Cloudinary.")
    resource_type: str = Field(default="video", description="Tipo de mídia: video, image ou auto.")
    folder: str | None = Field(default=None, description="Pasta opcional no Cloudinary.")
    public_id: str | None = Field(default=None, description="public_id opcional no Cloudinary.")


class PublicaCreatePostRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(min_length=1, max_length=5000)
    platform: str = Field(
        default="threads",
        description="Rede de destino: 'threads', 'instagram', 'facebook', 'tiktok' ou 'kwai' (padrão: 'threads').",
    )
    media_type: str = Field(
        default="VIDEO",
        description="'VIDEO', 'IMAGE', 'CAROUSEL' ou 'TEXT' (Kwai aceita apenas VIDEO; IG/TikTok exigem VIDEO, IMAGE ou CAROUSEL; TEXT apenas no Threads/Facebook).",
    )
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = Field(
        default=None,
        max_length=20,
        description="Lista ordenada de URLs HTTPS de imagens para media_type='CAROUSEL' (2-10 no IG/FB/TikTok, 2-20 no Threads).",
    )
    cover_url: str | None = Field(
        default=None,
        description="URL HTTPS opcional da capa (thumbnail) do Reels no Instagram.",
    )
    share_to_feed: bool = Field(
        default=True,
        description="Para Instagram Reels: compartilhar também no feed principal.",
    )
    due_at_utc: str | None = Field(default=None, description="Horário UTC ISO-8601 ou '... BRT'.")
    cut_id: str | None = None
    status: str = Field(default="scheduled")


class PublicaMultiTargetRequest(BaseModel):
    platform: str = Field(description="Rede de destino: 'threads', 'instagram', 'facebook', 'tiktok' ou 'kwai'.")
    caption: str = Field(min_length=1, max_length=5000)
    due_at_utc: str | None = Field(default=None, description="Horário UTC ISO-8601 ou '... BRT'.")
    due_at_brt: str | None = Field(default=None, description="Horário opcional em BRT (alternativa a due_at_utc).")


class PublicaCreateMultiPostRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    targets: list[PublicaMultiTargetRequest] = Field(min_length=1, max_length=10)
    media_type: str = Field(default="VIDEO", description="'VIDEO', 'IMAGE', 'CAROUSEL' ou 'TEXT'.")
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = Field(
        default=None,
        max_length=20,
        description="Lista ordenada de URLs HTTPS de imagens para media_type='CAROUSEL' (2-10 no IG/FB/TikTok, 2-20 no Threads).",
    )
    cover_url: str | None = Field(
        default=None,
        description="URL HTTPS opcional da capa (thumbnail) do Reels no Instagram.",
    )
    share_to_feed: bool = Field(
        default=True,
        description="Para Instagram Reels: compartilhar também no feed principal.",
    )
    cut_id: str | None = None
    status: str = Field(default="scheduled")


class PublicaUpdatePostRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    caption: str | None = Field(default=None, min_length=1, max_length=5000)
    media_type: str | None = Field(default=None, description="'VIDEO', 'IMAGE', 'CAROUSEL' ou 'TEXT'.")
    due_at_utc: str | None = None
    status: str | None = None
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = Field(
        default=None,
        max_length=20,
        description="Lista ordenada de URLs HTTPS de imagens para media_type='CAROUSEL' (2-10 no IG/FB/TikTok, 2-20 no Threads).",
    )
    cover_url: str | None = None
    share_to_feed: bool | None = None


class PublicaBatchImportRequest(BaseModel):
    items: list[dict[str, Any]] = Field(min_length=1, max_length=200)
    allow_import_published: bool = False
    overwrite_scheduled: bool = False


class PublicaBulkStatusRequest(BaseModel):
    target_status: str = Field(description="'scheduled' (retomar) ou 'paused' (pausar).")
    post_ids: list[int] | None = None
    platform: str | None = Field(default=None, description="'all', 'threads', 'instagram', 'facebook', 'tiktok' ou 'kwai'.")
    cut_id_prefix: str | None = None
    current_status: str | None = None


class PublicaShiftScheduleRequest(BaseModel):
    delta_hours: float = Field(ge=-8760, le=8760, description="Horas a deslocar (ex: 24 ou -24).")
    post_ids: list[int] | None = None
    platform: str | None = Field(default=None, description="'all', 'threads', 'instagram', 'facebook', 'tiktok' ou 'kwai'.")
    cut_id_prefix: str | None = None
    from_utc: str | None = None


class PublicaConfirmPostedRequest(BaseModel):
    permalink: str | None = Field(
        default=None,
        max_length=1000,
        description="URL HTTPS opcional do post publicado manualmente no Kwai.",
    )


class CrosspostScheduleRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(min_length=1, max_length=5000, description="Legenda base (adaptada por rede automaticamente se captions_by_platform não for enviado).")
    media_type: str = Field(default="VIDEO", description="'VIDEO', 'IMAGE', 'CAROUSEL' ou 'TEXT'.")
    video_url: str | None = None
    image_url: str | None = None
    image_urls: list[str] | None = Field(default=None, max_length=20)
    cover_url: str | None = None
    share_to_feed: bool = True
    cut_id: str | None = None
    platforms: list[str] | None = Field(
        default=None,
        description="Lista de redes (padrão: ['threads', 'instagram', 'facebook', 'tiktok']).",
    )
    captions_by_platform: dict[str, str] | None = None
    due_at_by_platform: dict[str, str] | None = None
    base_due_at_utc: str | None = Field(default=None, description="Horário base UTC ISO-8601 ou '... BRT'.")
    stagger_minutes: int = Field(default=2, ge=0, le=120)
    tiktok_via: str = Field(default="publica", description="'publica' (padrão, fila unificada) ou 'buffer'.")
    save_tiktok_draft: bool = False
    tiktok_title: str | None = Field(default=None, max_length=150)


class PublicaReplyCommentRequest(BaseModel):
    platform: str = Field(description="Rede do comentário: 'threads', 'instagram' ou 'facebook'.")
    comment_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=2000)


class OpenRouterChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=16000)
    system_prompt: str | None = Field(default=None, max_length=8000)
    model: str | None = Field(default=None, description="Modelo OpenRouter (padrão: OPENROUTER_MODEL).")
    max_tokens: int = Field(default=1200, ge=64, le=4096)


def _translate_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, youtube.YouTubeAuthError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, KeyError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(
        exc,
        (
            HttpError,
            youtube.YouTubeIntegrationError,
            buffer.BufferIntegrationError,
            cloudinary.CloudinaryIntegrationError,
            publica.PublicaIntegrationError,
            pipeline.PipelineIntegrationError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


async def _run_sync(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return await asyncio.to_thread(fn, *args, **kwargs)
    except Exception as exc:
        raise _translate_exception(exc) from exc


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create the Bear Pixel Integrations FastAPI + MCP application."""
    cfg = custom_settings or get_settings()
    servers = [{"url": cfg.public_base_url, "description": "Production HTTPS Gateway"}] if cfg.public_base_url else None

    app = FastAPI(
        title="Bear Pixel — Studio Integrations API (YouTube, Buffer, Cloudinary, Publica & Pipeline)",
        version="2.3.0",
        description=(
            "Gateway unificado das integrações do monorepo Bear Pixel "
            "(YouTube Data/Analytics/Reporting, Buffer/TikTok, Cloudinary, Publica Dashboard v2.3 [Threads, Instagram, Facebook, TikTok via ponte Buffer e Kwai via lembrete WhatsApp], "
            "orquestração editorial para o Meta Muse e Pipeline yt-dlp/OpenRouter) "
            "pronto para consumo via OpenAPI (Meta Muse Custom Connector) e Streamable HTTP MCP (/mcp)."
        ),
        servers=servers,
    )
    app.state.settings = cfg

    def _cfg(request: Request) -> Settings:
        return getattr(request.app.state, "settings", cfg)

    @app.get("/healthz", tags=["system"], operation_id="healthz", summary="[READ] Healthcheck público")
    def healthz(request: Request) -> dict[str, Any]:
        s = _cfg(request)
        return {
            "status": "ok",
            "read_only_mode": s.read_only_mode,
            "services": {
                "youtube_token_configured": s.youtube_token_path.is_file(),
                "buffer_configured": bool(s.buffer_access_token),
                "cloudinary_configured": bool(s.cloudinary_cloud_name and s.cloudinary_upload_preset),
                "publica_configured": bool(s.publica_url and s.publica_api_key),
                "openrouter_configured": bool(s.openrouter_api_key),
            },
        }

    @app.get(
        "/api/integrations/status",
        tags=["system"],
        operation_id="integrations_status",
        summary="[READ] Status detalhado das integrações configuradas",
    )
    def integrations_status(request: Request, _: str = Depends(require_auth)) -> dict[str, Any]:
        s = _cfg(request)
        return {
            "read_only_mode": s.read_only_mode,
            "youtube": youtube.get_token_status(s),
            "buffer": {"configured": bool(s.buffer_access_token), "has_tiktok_channel_override": bool(s.buffer_tiktok_channel_id)},
            "cloudinary": cloudinary.get_status(s),
            "publica": {"configured": bool(s.publica_url and s.publica_api_key), "url": s.publica_url or None},
            "openrouter": {"configured": bool(s.openrouter_api_key), "default_model": s.openrouter_model},
        }

    # --- YouTube Endpoints ---

    @app.get(
        "/api/youtube/auth/status",
        tags=["youtube"],
        operation_id="youtube_auth_status",
        summary="[READ] Saúde do token OAuth do YouTube",
    )
    def yt_auth_status(request: Request, _: str = Depends(require_auth)) -> dict[str, Any]:
        return youtube.get_token_status(_cfg(request))

    @app.post(
        "/api/youtube/token",
        tags=["youtube"],
        operation_id="youtube_update_token",
        summary="[WRITE] Atualiza o arquivo youtube_token.json após reautenticação OAuth",
    )
    def yt_update_token(
        payload: YouTubeTokenUploadRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        try:
            return youtube.save_token_payload(_cfg(request), payload.model_dump(exclude_none=True))
        except Exception as exc:
            raise _translate_exception(exc) from exc

    @app.get(
        "/api/youtube/status",
        tags=["youtube"],
        operation_id="youtube_status",
        summary="[READ] Resumo do canal YouTube, vídeos recentes, playlists e jobs",
    )
    async def yt_status(
        request: Request,
        limit: int = Query(default=15, ge=1, le=50),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(lambda: youtube.get_channel_status(youtube.build_youtube_services(s), s, limit=limit))

    @app.get(
        "/api/youtube/videos",
        tags=["youtube"],
        operation_id="youtube_list_videos",
        summary="[READ] Lista vídeos do canal YouTube (públicos e agendados)",
    )
    async def yt_list_videos(
        request: Request,
        max_results: int = Query(default=20, ge=1, le=50),
        include_description: bool = Query(default=False),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.list_videos(
                youtube.build_youtube_services(s),
                max_results=max_results,
                include_description=include_description,
            )
        )

    @app.get(
        "/api/youtube/videos/{video_id}",
        tags=["youtube"],
        operation_id="youtube_get_video",
        summary="[READ] Detalhes completos de um vídeo do YouTube",
    )
    async def yt_get_video(
        video_id: str,
        request: Request,
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(lambda: youtube.get_video(youtube.build_youtube_services(s), video_id))

    @app.patch(
        "/api/youtube/videos/{video_id}",
        tags=["youtube"],
        operation_id="youtube_update_video",
        summary="[WRITE] Atualiza título, descrição, tags, privacidade, agendamento ou playlist",
    )
    async def yt_update_video(
        video_id: str,
        payload: YouTubeUpdateVideoRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.update_video_metadata(
                youtube.build_youtube_services(s),
                video_id,
                title=payload.title,
                description=payload.description,
                tags=payload.tags,
                privacy_status=payload.privacy_status,
                category_id=payload.category_id,
                publish_at=payload.publish_at,
                playlist_id=payload.playlist_id,
            )
        )

    @app.post(
        "/api/youtube/videos/{video_id}/thumbnail",
        tags=["youtube"],
        operation_id="youtube_set_thumbnail_url",
        summary="[WRITE] Define thumbnail do vídeo no YouTube a partir de URL HTTPS",
    )
    async def yt_set_thumbnail(
        video_id: str,
        payload: YouTubeThumbnailUrlRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.set_thumbnail_from_url(youtube.build_youtube_services(s), video_id, payload.image_url)
        )

    @app.get(
        "/api/youtube/analytics/overview",
        tags=["youtube"],
        operation_id="youtube_analytics_overview",
        summary="[READ] Métricas completas do canal (views, horas, Shorts vs VOD, fontes, demografia, tendência diária)",
    )
    async def yt_analytics_overview(
        request: Request,
        days: int = Query(default=28, ge=1, le=365),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=50),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.get_analytics_overview(
                youtube.build_youtube_services(s),
                days=days,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
            )
        )

    @app.get(
        "/api/youtube/analytics/videos/{video_id}",
        tags=["youtube"],
        operation_id="youtube_video_breakdown",
        summary="[READ] Detalhamento de um vídeo no YouTube Analytics (resumo, fontes de tráfego e curva de retenção)",
    )
    async def yt_video_breakdown(
        video_id: str,
        request: Request,
        days: int = Query(default=28, ge=1, le=365),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.get_video_breakdown(
                youtube.build_youtube_services(s),
                video_id,
                days=days,
                start_date=start_date,
                end_date=end_date,
            )
        )

    @app.get(
        "/api/youtube/reach",
        tags=["youtube"],
        operation_id="youtube_reach",
        summary="[READ] Impressões e CTR dos relatórios CSV da YouTube Reporting API",
    )
    async def yt_reach(
        request: Request,
        video_id: str | None = Query(default=None),
        report_type: str = Query(default="channel_reach_basic_a1"),
        max_reports: int = Query(default=14, ge=1, le=45),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.get_reach_summary(
                youtube.build_youtube_services(s),
                video_id=video_id,
                report_type=report_type,
                max_reports=max_reports,
            )
        )

    @app.post(
        "/api/youtube/reach/setup",
        tags=["youtube"],
        operation_id="youtube_reach_setup",
        summary="[WRITE] Garante que os jobs de Reach/CTR existem na Reporting API",
    )
    async def yt_reach_setup(
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        s = _cfg(request)
        jobs = await _run_sync(lambda: youtube.setup_reach_jobs(youtube.build_youtube_services(s)))
        return {"reach_jobs": jobs}

    @app.get(
        "/api/youtube/comments",
        tags=["youtube"],
        operation_id="youtube_list_comments",
        summary="[READ] Lista comentários recentes do canal ou de um vídeo específico",
    )
    async def yt_list_comments(
        request: Request,
        video_id: str | None = Query(default=None),
        max_results: int = Query(default=25, ge=1, le=100),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        s = _cfg(request)
        items = await _run_sync(
            lambda: youtube.list_comments(
                youtube.build_youtube_services(s),
                video_id=video_id,
                max_results=max_results,
            )
        )
        return {"count": len(items), "comments": items}

    @app.post(
        "/api/youtube/comments",
        status_code=status.HTTP_201_CREATED,
        tags=["youtube"],
        operation_id="youtube_create_comment",
        summary="[WRITE] Publica um novo comentário principal em um vídeo do YouTube",
    )
    async def yt_create_comment(
        payload: YouTubeCommentCreateRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.create_comment(youtube.build_youtube_services(s), payload.video_id, payload.text)
        )

    @app.post(
        "/api/youtube/comments/{comment_id}/reply",
        status_code=status.HTTP_201_CREATED,
        tags=["youtube"],
        operation_id="youtube_reply_comment",
        summary="[WRITE] Responde a um comentário existente no YouTube",
    )
    async def yt_reply_comment(
        comment_id: str,
        payload: YouTubeCommentReplyRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        s = _cfg(request)
        return await _run_sync(
            lambda: youtube.reply_to_comment(youtube.build_youtube_services(s), comment_id, payload.text)
        )

    # --- Buffer Endpoints ---

    @app.get(
        "/api/buffer/status",
        tags=["buffer"],
        operation_id="buffer_status",
        summary="[READ] Conta Buffer, canais conectados (TikTok @bear.pixel) e horários",
    )
    async def buf_status(request: Request, _: str = Depends(require_auth)) -> dict[str, Any]:
        return await _run_sync(buffer.get_status, _cfg(request))

    @app.get(
        "/api/buffer/posts",
        tags=["buffer"],
        operation_id="buffer_list_posts",
        summary="[READ] Lista fila de posts agendados/rascunhos/enviados no Buffer",
    )
    async def buf_posts(
        request: Request,
        service: str = Query(default="tiktok"),
        limit: int = Query(default=20, ge=1, le=50),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(buffer.list_posts, _cfg(request), service=service, limit=limit)

    @app.post(
        "/api/buffer/posts",
        status_code=status.HTTP_201_CREATED,
        tags=["buffer"],
        operation_id="buffer_schedule_post",
        summary="[WRITE] Agenda ou cria rascunho de post no Buffer (ex: TikTok @bear.pixel)",
    )
    async def buf_create_post(
        payload: BufferCreatePostRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            buffer.create_post,
            _cfg(request),
            service=payload.service,
            caption=payload.caption,
            video_url=payload.video_url,
            image_url=payload.image_url,
            image_urls=payload.image_urls,
            due_at=payload.due_at,
            save_to_draft=payload.save_to_draft,
            tiktok_title=payload.tiktok_title,
        )

    @app.patch(
        "/api/buffer/posts/{post_id}",
        tags=["buffer"],
        operation_id="buffer_edit_post",
        summary="[WRITE] Atualiza horário, URL do vídeo, carrossel de imagens ou legenda de um post no Buffer",
    )
    async def buf_edit_post(
        post_id: str,
        payload: BufferEditPostRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            buffer.edit_post,
            _cfg(request),
            post_id=post_id,
            due_at=payload.due_at,
            video_url=payload.video_url,
            image_urls=payload.image_urls,
            caption=payload.caption,
        )

    # --- Cloudinary Endpoints ---

    @app.get(
        "/api/cloudinary/status",
        tags=["cloudinary"],
        operation_id="cloudinary_status",
        summary="[READ] Status da configuração Cloudinary",
    )
    def cld_status(request: Request, _: str = Depends(require_auth)) -> dict[str, Any]:
        return cloudinary.get_status(_cfg(request))

    @app.get(
        "/api/cloudinary/assets",
        tags=["cloudinary"],
        operation_id="cloudinary_list_assets",
        summary="[READ] Lista e pesquisa vídeos/imagens/capas no Cloudinary (Admin API ou índice do Publica/Buffer)",
    )
    async def cld_assets(
        request: Request,
        resource_type: str = Query(default="all", description="'all', 'video' ou 'image'."),
        prefix: str | None = Query(default=None),
        q: str | None = Query(default=None, description="Termo para buscar por cut_id, título ou public_id."),
        limit: int = Query(default=30, ge=1, le=100),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            cloudinary.list_assets,
            _cfg(request),
            resource_type=resource_type,
            prefix=prefix,
            q=q,
            limit=limit,
        )

    @app.post(
        "/api/cloudinary/upload-url",
        status_code=status.HTTP_201_CREATED,
        tags=["cloudinary"],
        operation_id="cloudinary_upload_url",
        summary="[WRITE] Envia vídeo ou imagem de uma URL HTTPS para o Cloudinary",
    )
    async def cld_upload_url(
        payload: CloudinaryUploadUrlRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            cloudinary.upload_from_url,
            _cfg(request),
            source_url=payload.source_url,
            resource_type=payload.resource_type,
            folder=payload.folder,
            public_id=payload.public_id,
        )

    # --- Publica Dashboard Endpoints ---

    @app.get(
        "/api/publica/status",
        tags=["publica"],
        operation_id="publica_status",
        summary="[READ] Status do Publica Dashboard (Threads, Instagram, Facebook, TikTok e Kwai)",
    )
    async def pub_status(request: Request, _: str = Depends(require_auth)) -> dict[str, Any]:
        return await _run_sync(publica.get_status, _cfg(request))

    @app.get(
        "/api/publica/posts",
        tags=["publica"],
        operation_id="publica_list_posts",
        summary="[READ] Lista posts na fila remota do Publica Dashboard (filtrável por rede)",
    )
    async def pub_posts(
        request: Request,
        status_filter: str | None = Query(default=None, alias="status"),
        platform: str | None = Query(
            default=None,
            description="Filtrar por rede: 'threads', 'instagram', 'facebook', 'tiktok', 'kwai' ou 'all'.",
        ),
        q: str | None = Query(default=None),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.list_posts,
            _cfg(request),
            status_filter=status_filter,
            platform=platform,
            q=q,
        )

    @app.post(
        "/api/publica/posts",
        status_code=status.HTTP_201_CREATED,
        tags=["publica"],
        operation_id="publica_create_post",
        summary="[WRITE] Cria/agenda post ou carrossel no Publica Dashboard (Threads, Instagram, Facebook, TikTok ou Kwai)",
    )
    async def pub_create_post(
        payload: PublicaCreatePostRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.create_post,
            _cfg(request),
            title=payload.title,
            caption=payload.caption,
            platform=payload.platform,
            media_type=payload.media_type,
            video_url=payload.video_url,
            image_url=payload.image_url,
            image_urls=payload.image_urls,
            cover_url=payload.cover_url,
            share_to_feed=payload.share_to_feed,
            due_at_utc=payload.due_at_utc,
            cut_id=payload.cut_id,
            status=payload.status,
        )

    @app.post(
        "/api/publica/posts/multi",
        status_code=status.HTTP_201_CREATED,
        tags=["publica"],
        operation_id="publica_create_multi_posts",
        summary="[WRITE] Agenda o mesmo conteúdo (vídeo, imagem ou carrossel) em múltiplas redes (Threads, Instagram, Facebook) com legenda e horário por rede",
    )
    async def pub_create_multi_posts(
        payload: PublicaCreateMultiPostRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.create_multi_posts,
            _cfg(request),
            title=payload.title,
            targets=[t.model_dump(exclude_none=True) for t in payload.targets],
            media_type=payload.media_type,
            video_url=payload.video_url,
            image_url=payload.image_url,
            image_urls=payload.image_urls,
            cover_url=payload.cover_url,
            share_to_feed=payload.share_to_feed,
            cut_id=payload.cut_id,
            status=payload.status,
        )

    @app.patch(
        "/api/publica/posts/{post_id}",
        tags=["publica"],
        operation_id="publica_update_post",
        summary="[WRITE] Edita post na fila remota do Publica Dashboard",
    )
    async def pub_update_post(
        post_id: int,
        payload: PublicaUpdatePostRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.update_post,
            _cfg(request),
            post_id,
            title=payload.title,
            caption=payload.caption,
            media_type=payload.media_type,
            due_at_utc=payload.due_at_utc,
            status=payload.status,
            video_url=payload.video_url,
            image_url=payload.image_url,
            image_urls=payload.image_urls,
            cover_url=payload.cover_url,
            share_to_feed=payload.share_to_feed,
        )

    @app.post(
        "/api/publica/posts/{post_id}/publish-now",
        tags=["publica"],
        operation_id="publica_publish_now",
        summary="[WRITE] Dispara publicação imediata (ou lembrete manual) de um post agendado no Publica Dashboard",
    )
    async def pub_publish_now(
        post_id: int,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(publica.publish_now, _cfg(request), post_id)

    @app.post(
        "/api/publica/posts/{post_id}/confirm-posted",
        tags=["publica"],
        operation_id="publica_confirm_posted",
        summary="[WRITE] Confirma que um post manual (ex: Kwai) foi publicado e marca como 'published'",
    )
    async def pub_confirm_posted(
        post_id: int,
        request: Request,
        payload: PublicaConfirmPostedRequest | None = Body(default=None),
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.confirm_posted,
            _cfg(request),
            post_id,
            permalink=payload.permalink if payload else None,
        )

    @app.get(
        "/api/publica/social/overview",
        tags=["publica"],
        operation_id="publica_social_overview",
        summary="[READ] Métricas e últimos posts publicados de Threads, Instagram, Facebook, TikTok e Kwai via Publica",
    )
    async def pub_social_overview(
        request: Request,
        platform: str = Query(default="all", description="'all', 'threads', 'instagram', 'facebook', 'tiktok' ou 'kwai'."),
        limit: int = Query(default=12, ge=1, le=50),
        refresh: bool = Query(default=False),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.get_social_overview,
            _cfg(request),
            platform=platform,
            limit=limit,
            refresh=refresh,
        )

    @app.get(
        "/api/publica/social/comments",
        tags=["publica"],
        operation_id="publica_social_comments",
        summary="[READ] Lista comentários de um post publicado no Threads, Instagram ou Facebook via Publica",
    )
    async def pub_social_comments(
        request: Request,
        platform: str = Query(..., description="'threads', 'instagram' ou 'facebook'."),
        post_id: str = Query(..., min_length=1),
        limit: int = Query(default=25, ge=1, le=100),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.list_social_comments,
            _cfg(request),
            platform=platform,
            post_id=post_id,
            limit=limit,
        )

    @app.post(
        "/api/publica/social/comments/reply",
        tags=["publica"],
        operation_id="publica_reply_comment",
        summary="[WRITE] Responde a um comentário no Threads, Instagram ou Facebook via Publica",
    )
    async def pub_reply_comment(
        payload: PublicaReplyCommentRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.reply_social_comment,
            _cfg(request),
            platform=payload.platform,
            comment_id=payload.comment_id,
            message=payload.message,
        )

    @app.get(
        "/api/publica/logs",
        tags=["publica"],
        operation_id="publica_logs",
        summary="[READ] Últimos logs do worker do Publica Dashboard",
    )
    async def pub_logs(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(publica.list_logs, _cfg(request), limit=limit)

    @app.post(
        "/api/publica/posts/batch",
        tags=["publica"],
        operation_id="publica_batch_upsert",
        summary="[WRITE] Importa ou atualiza múltiplos posts em lote no Publica Dashboard",
    )
    async def pub_batch_upsert(
        payload: PublicaBatchImportRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.batch_upsert_posts,
            _cfg(request),
            items=payload.items,
            allow_import_published=payload.allow_import_published,
            overwrite_scheduled=payload.overwrite_scheduled,
        )

    @app.post(
        "/api/publica/posts/bulk-status",
        tags=["publica"],
        operation_id="publica_bulk_status",
        summary="[WRITE] Pausa ou retoma múltiplos posts na fila do Publica por IDs, rede ou prefixo",
    )
    async def pub_bulk_status(
        payload: PublicaBulkStatusRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.bulk_update_status,
            _cfg(request),
            target_status=payload.target_status,
            post_ids=payload.post_ids,
            platform=payload.platform,
            cut_id_prefix=payload.cut_id_prefix,
            current_status=payload.current_status,
        )

    @app.post(
        "/api/publica/posts/shift-schedule",
        tags=["publica"],
        operation_id="publica_shift_schedule",
        summary="[WRITE] Desloca horários agendados no Publica em N horas (ex: +24h se um vídeo longo atrasar)",
    )
    async def pub_shift_schedule(
        payload: PublicaShiftScheduleRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            publica.shift_schedule,
            _cfg(request),
            delta_hours=payload.delta_hours,
            post_ids=payload.post_ids,
            platform=payload.platform,
            cut_id_prefix=payload.cut_id_prefix,
            from_utc=payload.from_utc,
        )

    # --- Muse Studio Orchestration Endpoints (Calendar, Crosspost, Inbox & Brand Guide) ---

    @app.get(
        "/api/brand/guidelines",
        tags=["studio"],
        operation_id="brand_guidelines",
        summary="[READ] Diretrizes oficiais Bear Pixel (handles, CTAs, limites, formatos e regras de agendamento)",
    )
    def st_brand_guidelines(_: str = Depends(require_auth)) -> dict[str, Any]:
        return studio.get_brand_guidelines()

    @app.get(
        "/api/editorial/calendar",
        tags=["studio"],
        operation_id="editorial_calendar",
        summary="[READ] Calendário editorial unificado (YouTube + Publica + Buffer TikTok) em BRT com lacunas e alertas",
    )
    async def st_editorial_calendar(
        request: Request,
        days_ahead: int = Query(default=21, ge=1, le=90),
        include_past_days: int = Query(default=3, ge=0, le=30),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            studio.get_editorial_calendar,
            _cfg(request),
            days_ahead=days_ahead,
            include_past_days=include_past_days,
        )

    @app.post(
        "/api/schedule/crosspost",
        status_code=status.HTTP_201_CREATED,
        tags=["studio"],
        operation_id="schedule_crosspost",
        summary="[WRITE] Agenda em 1 chamada nas 4 redes (Threads, Instagram, Facebook e TikTok) com adaptação automática",
    )
    async def st_schedule_crosspost(
        payload: CrosspostScheduleRequest,
        request: Request,
        _: str = Depends(require_write_access),
    ) -> dict[str, Any]:
        return await _run_sync(
            studio.schedule_crosspost,
            _cfg(request),
            title=payload.title,
            caption=payload.caption,
            media_type=payload.media_type,
            video_url=payload.video_url,
            image_url=payload.image_url,
            image_urls=payload.image_urls,
            cover_url=payload.cover_url,
            share_to_feed=payload.share_to_feed,
            cut_id=payload.cut_id,
            platforms=payload.platforms,
            captions_by_platform=payload.captions_by_platform,
            due_at_by_platform=payload.due_at_by_platform,
            base_due_at_utc=payload.base_due_at_utc,
            stagger_minutes=payload.stagger_minutes,
            tiktok_via=payload.tiktok_via,
            save_tiktok_draft=payload.save_tiktok_draft,
            tiktok_title=payload.tiktok_title,
        )

    @app.get(
        "/api/social/inbox",
        tags=["studio"],
        operation_id="social_inbox",
        summary="[READ] Inbox unificada de comentários recentes sem resposta (YouTube + Threads + Instagram + Facebook)",
    )
    async def st_social_inbox(
        request: Request,
        limit_per_platform: int = Query(default=8, ge=1, le=25),
        unanswered_only: bool = Query(default=True),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            studio.get_unified_inbox,
            _cfg(request),
            limit_per_platform=limit_per_platform,
            unanswered_only=unanswered_only,
        )

    # --- Pipeline / Research Endpoints (yt-dlp & OpenRouter) ---

    @app.get(
        "/api/pipeline/youtube/search",
        tags=["pipeline"],
        operation_id="pipeline_youtube_search",
        summary="[READ] Busca vídeos públicos no YouTube via yt-dlp (referências/B-roll/benchmarks)",
    )
    async def pip_yt_search(
        request: Request,
        query: str = Query(min_length=1, max_length=200),
        max_results: int = Query(default=5, ge=1, le=15),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            pipeline.search_public_youtube,
            query,
            max_results=max_results,
            settings=_cfg(request),
        )

    @app.get(
        "/api/pipeline/youtube/info",
        tags=["pipeline"],
        operation_id="pipeline_youtube_info",
        summary="[READ] Metadados públicos de um vídeo do YouTube via yt-dlp (views, tags, legendas e comentários)",
    )
    async def pip_yt_info(
        request: Request,
        video_id_or_url: str = Query(min_length=11),
        include_comments: bool = Query(default=False),
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            pipeline.get_public_youtube_info,
            video_id_or_url,
            include_comments=include_comments,
            settings=_cfg(request),
        )

    @app.post(
        "/api/pipeline/openrouter/chat",
        tags=["pipeline"],
        operation_id="pipeline_openrouter_chat",
        summary="[READ] Executa consulta em modelo do OpenRouter configurado no monorepo",
    )
    async def pip_openrouter(
        payload: OpenRouterChatRequest,
        request: Request,
        _: str = Depends(require_auth),
    ) -> dict[str, Any]:
        return await _run_sync(
            pipeline.openrouter_chat,
            _cfg(request),
            prompt=payload.prompt,
            system_prompt=payload.system_prompt,
            model=payload.model,
            max_tokens=payload.max_tokens,
        )

    # --- Streamable HTTP MCP Endpoint (/mcp) ---

    @app.get("/mcp", include_in_schema=False)
    def mcp_info(_: str = Depends(require_auth)) -> dict[str, Any]:
        return {
            "name": "bearpixel-integrations-mcp",
            "transport": "streamable_http",
            "endpoint": "/mcp",
            "method": "POST",
        }

    @app.post("/mcp", include_in_schema=False)
    async def mcp_endpoint(request: Request, _: str = Depends(require_auth)) -> Response:
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            )
        http_status, body = await handle_mcp_payload(_cfg(request), payload)
        if body is None:
            return Response(status_code=http_status)
        return JSONResponse(status_code=http_status, content=body)

    return app


app = create_app()
