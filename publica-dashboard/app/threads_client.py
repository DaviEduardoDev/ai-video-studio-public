"""Backward-compatible Threads client wrapper backed by app.meta_client."""

from __future__ import annotations

from .meta_client import (
    MetaApiError,
    THREADS_API_VERSION,
    THREADS_GRAPH_BASE,
    get_threads_status,
    load_tokens,
    publish_thread,
    publish_threads_carousel,
    refresh_threads_token,
    save_tokens,
)

ThreadsApiError = MetaApiError

__all__ = [
    "MetaApiError",
    "ThreadsApiError",
    "THREADS_API_VERSION",
    "THREADS_GRAPH_BASE",
    "get_threads_status",
    "load_tokens",
    "publish_thread",
    "publish_threads_carousel",
    "refresh_threads_token",
    "save_tokens",
]
