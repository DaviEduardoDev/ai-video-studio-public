"""Buffer GraphQL API client for TikTok (@bear.pixel) and connected channels."""

from __future__ import annotations

import re
from typing import Any
import httpx

from ..config import Settings, validate_public_https_url

BUFFER_GRAPHQL_ENDPOINT = "https://api.buffer.com"
SUPPORTED_SERVICES = ("tiktok", "instagram", "facebook")


class BufferIntegrationError(RuntimeError):
    """Raised when Buffer GraphQL calls fail or credentials are missing."""


def _execute_graphql(
    settings: Settings,
    query: str,
    variables: dict[str, Any] | None = None,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    token = settings.buffer_access_token
    if not token:
        raise BufferIntegrationError("BUFFER_ACCESS_TOKEN não configurado.")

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
                    "User-Agent": "BearPixelIntegrations/1.0",
                },
            )
    except httpx.HTTPError as exc:
        raise BufferIntegrationError(f"Erro de rede ao consultar Buffer API: {exc}") from exc

    if resp.status_code >= 400:
        raise BufferIntegrationError(f"Buffer API HTTP {resp.status_code}: {resp.text[:400]}")

    data = resp.json()
    if "errors" in data and not data.get("data"):
        raise BufferIntegrationError(f"Erro GraphQL Buffer: {data['errors']}")
    return data


def _sanitize_caption_for_service(text: str, service: str) -> str:
    out = re.sub(r"#trilhasorora\b", "#trilhasonora", str(text or ""), flags=re.IGNORECASE)
    svc_norm = service.strip().lower()
    if svc_norm in {"instagram", "facebook"}:
        has_reelsgames = bool(re.search(r"#reelsgames\b", out, flags=re.IGNORECASE))

        def _replace_tk(_m: re.Match[str]) -> str:
            nonlocal has_reelsgames
            if not has_reelsgames:
                has_reelsgames = True
                return "#reelsgames"
            return ""

        out = re.sub(r"#(?:gamesnotiktok|tiktokgames|fyp)\b", _replace_tk, out, flags=re.IGNORECASE)
    return "\n".join(" ".join(line.split()) for line in out.split("\n"))


def _resolve_org_id(settings: Settings) -> str:
    if settings.buffer_org_id:
        return settings.buffer_org_id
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
    res = _execute_graphql(settings, query)
    orgs = ((res.get("data") or {}).get("account") or {}).get("organizations") or []
    if not orgs:
        raise BufferIntegrationError("Nenhuma organização encontrada na conta do Buffer.")
    return str(orgs[0]["id"])


def _list_channels(settings: Settings, org_id: str) -> list[dict[str, Any]]:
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
    res = _execute_graphql(settings, query, {"input": {"organizationId": org_id}})
    return (res.get("data") or {}).get("channels") or []


def _resolve_channel_id(settings: Settings, service: str, org_id: str) -> str:
    svc_norm = service.strip().lower()
    if svc_norm not in SUPPORTED_SERVICES:
        raise ValueError(f"Serviço Buffer inválido: {service!r}. Use: {', '.join(SUPPORTED_SERVICES)}.")

    if svc_norm == "tiktok" and settings.buffer_tiktok_channel_id:
        return settings.buffer_tiktok_channel_id

    for ch in _list_channels(settings, org_id):
        if str(ch.get("service", "")).lower() == svc_norm and ch.get("id"):
            return str(ch["id"])
    raise BufferIntegrationError(f"Nenhum canal {svc_norm} conectado no Buffer.")


def get_status(settings: Settings) -> dict[str, Any]:
    """Fetch Buffer account, connected channels, and schedules."""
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
    res = _execute_graphql(settings, query)
    account = (res.get("data") or {}).get("account") or {}
    orgs = account.get("organizations") or []
    org_id = settings.buffer_org_id or (str(orgs[0]["id"]) if orgs else "")
    channels = _list_channels(settings, org_id) if org_id else []

    details: dict[str, Any] = {}
    detail_query = """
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
    for ch in channels:
        cid = ch.get("id")
        if cid:
            d_res = _execute_graphql(settings, detail_query, {"id": cid})
            details[str(cid)] = (d_res.get("data") or {}).get("channel") or {}

    return {
        "account": account,
        "channels": channels,
        "channel_details": details,
    }


def list_posts(settings: Settings, *, service: str = "tiktok", limit: int = 20) -> dict[str, Any]:
    """List scheduled, draft, or sent posts for a Buffer channel."""
    org_id = _resolve_org_id(settings)
    svc_norm = service.strip().lower()
    channel_id = _resolve_channel_id(settings, svc_norm, org_id)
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
              ... on ImageAsset {
                source
                thumbnail
              }
            }
          }
        }
      }
    }
    """
    res = _execute_graphql(
        settings,
        query,
        {"orgId": org_id, "chId": channel_id, "limit": min(max(1, limit), 50)},
    )
    edges = (((res.get("data") or {}).get("posts") or {}).get("edges")) or []
    posts = [edge["node"] for edge in edges if isinstance(edge, dict) and edge.get("node")]
    return {
        "service": svc_norm,
        "channel_id": channel_id,
        "count": len(posts),
        "posts": posts,
    }


def _check_post_action_result(res: dict[str, Any], op_name: str) -> dict[str, Any]:
    action = (res.get("data") or {}).get(op_name) or {}
    typename = action.get("__typename")
    if typename and typename != "PostActionSuccess":
        msg = action.get("message") or f"Buffer rejeitou ({typename})"
        raise BufferIntegrationError(f"Buffer {op_name} falhou ({typename}): {msg}")
    return action.get("post") or action


def _normalize_buffer_image_urls(image_urls: list[str] | None) -> list[str]:
    clean: list[str] = []
    for raw in image_urls or []:
        u = str(raw or "").strip()
        if not u:
            continue
        clean.append(validate_public_https_url(u))
    if not clean:
        raise ValueError("Informe entre 1 e 10 URLs HTTPS em image_urls para o Buffer.")
    if len(clean) > 10:
        raise ValueError(f"Buffer suporta no máximo 10 imagens por carrossel (recebido: {len(clean)}).")
    return clean


def create_post(
    settings: Settings,
    *,
    service: str = "tiktok",
    caption: str,
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    due_at: str | None = None,
    save_to_draft: bool = False,
    tiktok_title: str | None = None,
) -> dict[str, Any]:
    """Create or schedule a single-media or carousel post on Buffer using public HTTPS URLs."""
    svc_norm = service.strip().lower()
    org_id = _resolve_org_id(settings)
    channel_id = _resolve_channel_id(settings, svc_norm, org_id)

    clean_caption = _sanitize_caption_for_service(caption, svc_norm)
    if not clean_caption:
        raise ValueError("Legenda/caption não pode ser vazia.")

    if video_url and (image_url or image_urls):
        raise ValueError("Não misture video_url com image_url/image_urls no mesmo post Buffer.")

    assets: list[dict[str, Any]] = []
    if video_url:
        safe_video = validate_public_https_url(video_url)
        assets.append({"video": {"url": safe_video}})
    elif image_urls is not None:
        for safe_img in _normalize_buffer_image_urls(image_urls):
            assets.append({"image": {"url": safe_img}})
    elif image_url:
        safe_img = validate_public_https_url(image_url)
        assets.append({"image": {"url": safe_img}})

    input_payload: dict[str, Any] = {
        "channelId": channel_id,
        "text": clean_caption,
        "mode": "customScheduled" if due_at else "addToQueue",
        "schedulingType": "automatic",
        "needsApproval": False,
        "assets": assets,
        "saveToDraft": bool(save_to_draft),
    }
    if due_at:
        input_payload["dueAt"] = due_at.strip()

    if svc_norm == "instagram":
        input_payload["metadata"] = {
            "instagram": {"type": "reel" if video_url else "post", "shouldShareToFeed": True}
        }
    elif svc_norm == "facebook":
        input_payload["metadata"] = {
            "facebook": {"type": "reel" if video_url else "post"}
        }
    elif tiktok_title:
        input_payload["metadata"] = {"tiktok": {"title": tiktok_title.strip()}}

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
    res = _execute_graphql(settings, mutation, {"input": input_payload})
    post = _check_post_action_result(res, "createPost")
    return {"service": svc_norm, "channel_id": channel_id, "post": post}


def edit_post(
    settings: Settings,
    *,
    post_id: str,
    due_at: str | None = None,
    video_url: str | None = None,
    image_urls: list[str] | None = None,
    caption: str | None = None,
) -> dict[str, Any]:
    """Update a scheduled/draft Buffer post's schedule time, video URL, image carousel, or caption."""
    if video_url is not None and image_urls is not None:
        raise ValueError("Não misture video_url com image_urls ao editar post no Buffer.")
    payload: dict[str, Any] = {"id": post_id.strip()}
    if due_at is not None:
        payload["dueAt"] = due_at.strip()
        payload["mode"] = "customScheduled"
    if video_url is not None:
        payload["assets"] = [{"video": {"url": validate_public_https_url(video_url)}}]
    elif image_urls is not None:
        payload["assets"] = [{"image": {"url": u}} for u in _normalize_buffer_image_urls(image_urls)]
    if caption is not None:
        payload["text"] = caption.strip()

    if len(payload) == 1:
        raise ValueError("Informe ao menos um campo (due_at, video_url, image_urls ou caption) para editar.")

    mutation = """
    mutation EditPost($input: EditPostInput!) {
      editPost(input: $input) {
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
        ... on NotFoundError { message }
      }
    }
    """
    res = _execute_graphql(settings, mutation, {"input": payload})
    post = _check_post_action_result(res, "editPost")
    return {"post": post}
