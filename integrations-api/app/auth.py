"""Bearer and X-API-Key authentication dependencies for Meta Muse and REST clients."""

from __future__ import annotations

import hmac
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings

bearer_scheme = HTTPBearer(
    auto_error=False,
    bearerFormat="API Key",
    description="Use your configured API_KEY as: Authorization: Bearer <API_KEY>",
)


def authenticate_request(
    request: Request,
    bearer: HTTPAuthorizationCredentials | None,
    settings: Settings,
) -> str:
    """Verify Authorization: Bearer or X-API-Key against Settings.api_key in constant time."""
    expected = settings.api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API_KEY não configurada no servidor.",
        )

    if bearer and bearer.scheme.lower() == "bearer":
        candidate = bearer.credentials.strip()
        if candidate and hmac.compare_digest(candidate, expected):
            return "bearer"

    api_key_hdr = request.headers.get("x-api-key", "").strip()
    if api_key_hdr and hmac.compare_digest(api_key_hdr, expected):
        return "x-api-key"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticação necessária. Envie Authorization: Bearer <API_KEY> ou X-API-Key.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_auth(
    request: Request,
    bearer: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """FastAPI dependency enforcing Bearer or X-API-Key authentication."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return authenticate_request(request, bearer, settings)


def require_write_access(
    request: Request,
    actor: str = Depends(require_auth),
) -> str:
    """FastAPI dependency blocking mutating endpoints when READ_ONLY_MODE=true."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    if settings.read_only_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Servidor configurado em modo somente leitura (READ_ONLY_MODE=true).",
        )
    return actor
