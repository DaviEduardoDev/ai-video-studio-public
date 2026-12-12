"""Buffer GraphQL bridge client enabling TikTok (@bear.pixel) scheduling inside Publica Dashboard."""

from __future__ import annotations

from typing import Any
import httpx

from .config import Settings, utc_now_iso
from .meta_client import MetaApiError

BUFFER_GRAPHQL_ENDPOINT = "https://api.buffer.com"
DEFAULT_TIKTOK_USERNAME = "bear.pixel"


def _execute_graphql(
    settings: Settings,
    query: str,
    variables: dict[str, Any] | None = None,
    *,
    timeout: float = 35.0,
) -> dict[str, Any]:
    token = settings.buffer_access_token
    if not token:
        raise MetaApiError("BUFFER_ACCESS_TOKEN não configurado para ponte TikTok.", transient=False)

    payload: dict[str, Any] = {"query": query}
    if variables is not None:
        payload["variables"] = variables

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                BUFFER_GRAPHQL_ENDPOINT,
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "User-Agent": "BearPixelPublisher/2.2",
                },
            )
    except httpx.HTTPError as exc:
        raise MetaApiError(f"Erro de rede na ponte Buffer/TikTok: {exc}", transient=True) from exc

    if resp.status_code >= 400:
        is_transient = resp.status_code == 429 or resp.status_code >= 500
        raise MetaApiError(
            f"Buffer HTTP {resp.status_code}: {resp.text[:400]}",
            status_code=resp.status_code,
            transient=is_transient,
        )

    data = resp.json()
    if "errors" in data and not data.get("data"):
        raise MetaApiError(f"Erro GraphQL Buffer: {data['errors']}", transient=True)
    return data


def _resolve_org_id(settings: Settings) -> str:
    if settings.buffer_org_id:
        return settings.buffer_org_id
    res = _execute_graphql(settings, "query { account { organizations { id name } } }", timeout=20.0)
    orgs = ((res.get("data") or {}).get("account") or {}).get("organizations") or []
    if not orgs:
        raise MetaApiError("Nenhuma organização encontrada no Buffer para ponte TikTok.", transient=False)
    return str(orgs[0]["id"])


def _find_tiktok_channel(settings: Settings) -> dict[str, Any]:
    org_id = _resolve_org_id(settings)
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
    res = _execute_graphql(settings, query, {"input": {"organizationId": org_id}}, timeout=20.0)
    channels = (res.get("data") or {}).get("channels") or []

    if settings.buffer_tiktok_channel_id:
        for ch in channels:
            if str(ch.get("id") or "") == settings.buffer_tiktok_channel_id:
                return ch
        return {
            "id": settings.buffer_tiktok_channel_id,
            "name": DEFAULT_TIKTOK_USERNAME,
            "service": "tiktok",
        }

    for ch in channels:
        if str(ch.get("service") or "").lower() == "tiktok" and ch.get("id"):
            return ch
    raise MetaApiError("Nenhum canal TikTok conectado na conta do Buffer.", transient=False)


def get_tiktok_status(settings: Settings) -> dict[str, Any]:
    """Inspect TikTok channel connection via Buffer bridge without exposing secrets."""
    if not settings.buffer_access_token:
        return {
            "connected": False,
            "configured": False,
            "username": DEFAULT_TIKTOK_USERNAME,
            "bridge": "buffer",
            "error": "BUFFER_ACCESS_TOKEN não configurado.",
        }
    try:
        ch = _find_tiktok_channel(settings)
        return {
            "connected": True,
            "configured": True,
            "channel_id": str(ch.get("id") or ""),
            "username": str(ch.get("name") or DEFAULT_TIKTOK_USERNAME),
            "bridge": "buffer",
            "error": None,
        }
    except Exception as exc:
        return {
            "connected": False,
            "configured": True,
            "username": DEFAULT_TIKTOK_USERNAME,
            "bridge": "buffer",
            "error": str(exc),
        }


def publish_tiktok_via_buffer(
    settings: Settings,
    *,
    caption: str,
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Publish immediately to TikTok using Buffer GraphQL shareNow so Publica owns the schedule queue."""
    mtype = str(media_type or "VIDEO").strip().upper()
    if mtype == "TEXT":
        raise MetaApiError("TikTok não suporta postagem apenas de texto; use VIDEO, IMAGE ou CAROUSEL.", transient=False)

    assets: list[dict[str, Any]] = []
    if mtype == "VIDEO":
        if not (video_url or "").strip():
            raise MetaApiError("TikTok vídeo exige video_url.", transient=False)
        assets.append({"video": {"url": str(video_url).strip()}})
    elif mtype == "CAROUSEL":
        clean_urls = [str(u).strip() for u in (image_urls or []) if str(u or "").strip()]
        if len(clean_urls) < 2 or len(clean_urls) > 10:
            raise MetaApiError(
                f"Carrossel no TikTok (ponte Buffer) exige entre 2 e 10 imagens (recebido: {len(clean_urls)}).",
                transient=False,
            )
        assets.extend({"image": {"url": u}} for u in clean_urls)
    elif mtype == "IMAGE":
        if not (image_url or "").strip():
            raise MetaApiError("TikTok imagem exige image_url.", transient=False)
        assets.append({"image": {"url": str(image_url).strip()}})
    else:
        raise MetaApiError(f"media_type inválido para TikTok: {media_type}", transient=False)

    channel_id = settings.buffer_tiktok_channel_id or str(_find_tiktok_channel(settings)["id"])
    clean_text = str(caption or "").strip()
    if not clean_text:
        raise MetaApiError("Legenda/caption obrigatória para publicar no TikTok.", transient=False)

    input_payload: dict[str, Any] = {
        "channelId": channel_id,
        "text": clean_text,
        "mode": "shareNow",
        "schedulingType": "automatic",
        "needsApproval": False,
        "assets": assets,
        "saveToDraft": False,
    }
    if title and title.strip():
        input_payload["metadata"] = {"tiktok": {"title": title.strip()[:150]}}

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
        ... on InvalidInputError { message }
        ... on UnauthorizedError { message }
        ... on UnexpectedError { message }
        ... on LimitReachedError { message }
        ... on NotFoundError { message }
      }
    }
    """
    res = _execute_graphql(settings, mutation, {"input": input_payload}, timeout=45.0)
    action = (res.get("data") or {}).get("createPost") or {}
    typename = action.get("__typename")
    if typename and typename != "PostActionSuccess":
        msg = action.get("message") or f"Buffer rejeitou envio ao TikTok ({typename})"
        is_transient = typename in {"UnexpectedError", "LimitReachedError"}
        raise MetaApiError(f"Buffer/TikTok ({typename}): {msg}", transient=is_transient)

    post = action.get("post") or {}
    remote_id = str(post.get("id") or "").strip()
    if not remote_id:
        raise MetaApiError(f"Resposta Buffer sem ID do post TikTok: {res}", transient=True)

    return {
        "id": remote_id,
        "permalink": f"https://www.tiktok.com/@{DEFAULT_TIKTOK_USERNAME}",
        "published_at_utc": utc_now_iso(),
    }
