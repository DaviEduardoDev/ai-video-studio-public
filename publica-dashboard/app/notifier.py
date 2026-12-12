"""WhatsApp alert dispatcher using VPS Evolution API."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any
import httpx

from . import db
from .config import Settings, utc_iso_to_brt_label


class WhatsAppSendError(RuntimeError):
    """Raised when sending a WhatsApp message via Evolution API fails."""

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


def normalize_phone(raw: str | None) -> str:
    """Strip non-digits from a WhatsApp destination number."""
    return re.sub(r"\D+", "", str(raw or ""))


def get_effective_notification_config(settings: Settings, db_path: Path) -> dict[str, Any]:
    """Merge environment Evolution API config with user-saved app_settings overrides."""
    saved = db.get_app_settings(db_path)
    env_configured = bool(settings.evolution_api_url and settings.evolution_api_key)
    number = normalize_phone(saved.get("whatsapp_number") if "whatsapp_number" in saved else settings.whatsapp_notify_number)
    instance = str(saved.get("whatsapp_instance") or settings.evolution_instance or "default").strip()

    enabled_default = env_configured and bool(number)
    return {
        "configured": env_configured,
        "whatsapp_enabled": bool(saved.get("whatsapp_enabled", enabled_default)),
        "whatsapp_number": number,
        "whatsapp_instance": instance,
        "notify_on_success": bool(saved.get("notify_on_success", True)),
        "notify_on_failure": bool(saved.get("notify_on_failure", True)),
        "notify_on_token": bool(saved.get("notify_on_token", True)),
    }


def check_evolution_status(settings: Settings, db_path: Path) -> dict[str, Any]:
    """Check connectionState of the configured Evolution API WhatsApp instance."""
    cfg = get_effective_notification_config(settings, db_path)
    if not cfg["configured"]:
        return {"configured": False, "enabled": cfg["whatsapp_enabled"], "connection_state": "not_configured"}
    url = f"{settings.evolution_api_url}/instance/connectionState/{cfg['whatsapp_instance']}"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers={"apikey": settings.evolution_api_key})
        if resp.status_code >= 400:
            return {
                "configured": True,
                "enabled": cfg["whatsapp_enabled"],
                "instance": cfg["whatsapp_instance"],
                "connection_state": f"error_{resp.status_code}",
            }
        data = resp.json() if resp.content else {}
        inst_state = (data.get("instance") or {}).get("state") or data.get("state") or "unknown"
        return {
            "configured": True,
            "enabled": cfg["whatsapp_enabled"],
            "instance": cfg["whatsapp_instance"],
            "connection_state": str(inst_state),
        }
    except Exception as exc:
        return {
            "configured": True,
            "enabled": cfg["whatsapp_enabled"],
            "instance": cfg["whatsapp_instance"],
            "connection_state": "unreachable",
            "error": str(exc),
        }


def send_whatsapp_message(
    settings: Settings,
    db_path: Path,
    text: str,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Send a WhatsApp text message via Evolution API v2 (supporting v2 text / textMessage fallback)."""
    cfg = get_effective_notification_config(settings, db_path)
    if not cfg["configured"]:
        if force:
            raise RuntimeError("Evolution API não configurada no .env (EVOLUTION_API_URL / EVOLUTION_API_KEY).")
        return {"sent": False, "reason": "not_configured"}

    if not cfg["whatsapp_enabled"] and not force:
        return {"sent": False, "reason": "disabled"}

    number = cfg["whatsapp_number"]
    instance = cfg["whatsapp_instance"]
    if not number:
        if force:
            raise RuntimeError("Número de WhatsApp de destino não configurado.")
        return {"sent": False, "reason": "missing_number"}

    endpoint = f"{settings.evolution_api_url}/message/sendText/{instance}"
    headers = {"apikey": settings.evolution_api_key, "Content-Type": "application/json"}
    payload = {"number": number, "text": text, "linkPreview": False}

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(endpoint, json=payload, headers=headers)
            if resp.status_code == 400 and "textMessage" in resp.text:
                fallback_payload = {
                    "number": number,
                    "textMessage": {"text": text},
                    "linkPreview": False,
                }
                resp = client.post(endpoint, json=fallback_payload, headers=headers)
    except httpx.HTTPError as exc:
        raise WhatsAppSendError(f"Erro de rede Evolution API: {exc}", transient=True) from exc

    if resp.status_code >= 400:
        is_transient = resp.status_code == 429 or resp.status_code >= 500
        raise WhatsAppSendError(
            f"Evolution API HTTP {resp.status_code}: {resp.text[:300]}",
            transient=is_transient,
        )

    body = resp.json() if resp.content else {}
    return {"sent": True, "instance": instance, "number": number, "response": body}


def build_manual_reminder_message(post: dict[str, Any], public_base_url: str = "") -> str:
    """Format a ready-to-post WhatsApp manual publishing reminder (e.g. for Kwai)."""
    platform = str(post.get("platform") or "kwai").strip().lower()
    plat_label = "Kwai" if platform == "kwai" else platform.capitalize()
    post_id = post.get("id")
    cut_id = str(post.get("cut_id") or "")
    title = str(post.get("title") or cut_id)
    due_label = str(post.get("due_at_brt") or utc_iso_to_brt_label(post.get("due_at_utc")) or "Agora")
    video_url = str(post.get("video_url") or "").strip() or "(sem link de vídeo)"
    caption = str(post.get("caption") or "").strip()
    panel_url = (public_base_url or "https://publica.example.com").rstrip("/")

    lines = [
        f"📲 *Lembrete de Publicação Manual — {plat_label}*",
        f"Título: *{title}*",
        f"ID: `{cut_id}` (#{post_id}) · Horário: {due_label}",
        "",
        "📥 *1) Link direto do vídeo (baixar no celular):*",
        video_url,
        "",
        "📝 *2) Legenda pronta para copiar:*",
        caption,
        "",
        "📌 *Passo a passo:*",
        "1. Abrir o link acima e baixar o vídeo",
        f"2. Abrir o app {plat_label}",
        "3. Tocar em +",
        "4. Escolher o vídeo baixado",
        "5. Colar a legenda",
        "6. Publicar",
        "",
        f"✅ Depois, confirme no painel: {panel_url}",
    ]
    return "\n".join(lines)


def notify_event(settings: Settings, db_path: Path, event_type: str, text: str) -> bool:
    """Safely deliver a typed alert ('success' | 'failure' | 'token'), logging instead of raising."""
    cfg = get_effective_notification_config(settings, db_path)
    if not cfg["configured"] or not cfg["whatsapp_enabled"]:
        return False

    toggle_map = {
        "success": cfg["notify_on_success"],
        "failure": cfg["notify_on_failure"],
        "token": cfg["notify_on_token"],
    }
    if not toggle_map.get(event_type, False):
        return False

    try:
        res = send_whatsapp_message(settings, db_path, text, force=False)
        return bool(res.get("sent"))
    except Exception as exc:
        try:
            db.add_log(db_path, "WARNING", "whatsapp_notify_error", f"Falha ao notificar WhatsApp ({event_type}): {exc}")
        except Exception:
            pass
        return False
