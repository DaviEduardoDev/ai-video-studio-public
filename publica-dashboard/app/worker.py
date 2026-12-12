"""Background scheduler worker for multi-platform publishing, retries, alerts, and token refresh."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import time
from typing import Any

from . import buffer_client, db, meta_client, notifier, threads_client
from .config import Settings, get_settings, utc_iso_to_brt_label, utc_now_iso
from .meta_client import MetaApiError

PLATFORM_LABELS = {
    "threads": "Threads",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "tiktok": "TikTok",
    "kwai": "Kwai",
}


class PublisherWorker:
    """Async background loop checking due posts across Threads/IG/FB, retries, and token freshness."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.publish_lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._last_token_refresh_check: float = 0.0
        self.state: dict[str, Any] = {
            "running": False,
            "last_check_utc": None,
            "last_publish_utc": None,
            "last_token_check_utc": None,
            "last_error": None,
        }

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self.state["running"] = True
        self._task = asyncio.create_task(self._loop(), name="meta-publisher-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        self.state["running"] = False
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=10.0)
            except asyncio.TimeoutError:
                self._task.cancel()

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.run_tick()
            except Exception as exc:
                self.state["last_error"] = str(exc)
                db.add_log(self.settings.db_path, "ERROR", "worker_loop_error", str(exc))
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.settings.worker_interval_sec)
            except asyncio.TimeoutError:
                pass

    def _dispatch_publish(self, claimed: dict[str, Any]) -> dict[str, Any]:
        platform = str(claimed.get("platform") or "threads").lower()
        if str(claimed.get("delivery_mode") or "").lower() == "manual" or platform in db.MANUAL_PLATFORMS:
            raise RuntimeError(
                f"[{platform}] Publicação automática bloqueada: plataforma em modo manual (somente lembrete WhatsApp)."
            )
        if platform == "threads":
            return threads_client.publish_thread(
                self.settings.tokens_path,
                text=claimed["caption"],
                media_type=claimed["media_type"],
                video_url=claimed.get("video_url"),
                image_url=claimed.get("image_url"),
                image_urls=claimed.get("image_urls") or None,
                default_username=self.settings.default_username,
            )
        if platform == "tiktok":
            return buffer_client.publish_tiktok_via_buffer(
                self.settings,
                caption=claimed["caption"],
                media_type=claimed["media_type"],
                video_url=claimed.get("video_url"),
                image_url=claimed.get("image_url"),
                image_urls=claimed.get("image_urls") or None,
                title=claimed.get("title"),
            )
        return meta_client.publish_post_to_platform(
            self.settings.tokens_path,
            claimed,
            default_username=self.settings.default_username,
        )

    def _deliver_manual_reminder(self, claimed: dict[str, Any]) -> dict[str, Any]:
        """Send a formatted WhatsApp manual-post reminder without calling any social publish API."""
        msg = notifier.build_manual_reminder_message(claimed, self.settings.public_base_url)
        res = notifier.send_whatsapp_message(self.settings, self.settings.db_path, msg, force=False)
        if not res.get("sent"):
            raise notifier.WhatsAppSendError(
                f"Lembrete WhatsApp não enviado ({res.get('reason')}). Verifique a aba Config.",
                transient=False,
            )
        return res

    async def publish_single_post(
        self,
        post_id: int,
        allowed_statuses: tuple[str, ...] = ("scheduled", "retrying", "paused", "failed"),
        *,
        auto_retry: bool = False,
    ) -> dict[str, Any]:
        """Atomically claim and publish a post (or send manual WhatsApp reminder) under publish_lock."""
        async with self.publish_lock:
            claimed = db.claim_post_for_publish(
                self.settings.db_path,
                post_id,
                allowed_statuses=allowed_statuses,
            )
            if claimed is None:
                existing = db.get_post(self.settings.db_path, post_id)
                if existing is None:
                    raise KeyError("Post não encontrado.")
                raise RuntimeError(
                    f"Post '{existing['cut_id']}' ({existing['platform']}) não pode ser publicado agora (status atual: {existing['status']})."
                )

            cut_id = claimed["cut_id"]
            platform = str(claimed.get("platform") or "threads").lower()
            plat_label = PLATFORM_LABELS.get(platform, platform)
            title = claimed.get("title") or cut_id
            is_manual = (
                str(claimed.get("delivery_mode") or "").lower() == "manual"
                or platform in db.MANUAL_PLATFORMS
            )

            if is_manual:
                db.add_log(
                    self.settings.db_path,
                    "INFO",
                    "manual_reminder_start",
                    f"[{plat_label}] Enviando lembrete manual por WhatsApp para '{cut_id}'...",
                    cut_id=cut_id,
                )
                try:
                    wa_res = await asyncio.to_thread(self._deliver_manual_reminder, claimed)
                    sent_utc = utc_now_iso()
                    updated = db.mark_reminder_sent(
                        self.settings.db_path,
                        post_id,
                        reminder_sent_at_utc=sent_utc,
                    )
                    self.state["last_error"] = None
                    db.add_log(
                        self.settings.db_path,
                        "INFO",
                        "manual_reminder_sent",
                        (
                            f"[{plat_label}] Lembrete enviado via WhatsApp ({wa_res.get('number')}, "
                            f"instância '{wa_res.get('instance')}') para '{cut_id}'. Aguardando confirmação manual."
                        ),
                        cut_id=cut_id,
                    )
                    assert updated is not None
                    return updated
                except Exception as exc:
                    err_msg = str(exc)
                    is_transient = isinstance(exc, notifier.WhatsAppSendError) and bool(exc.transient)
                    retry_count = int(claimed.get("retry_count") or 0)
                    max_retries = int(
                        claimed.get("max_retries")
                        if claimed.get("max_retries") is not None
                        else self.settings.default_max_retries
                    )
                    if auto_retry and is_transient and retry_count < max_retries:
                        seq = self.settings.retry_backoff_seconds or (120, 600, 1800)
                        delay_sec = seq[min(retry_count, len(seq) - 1)]
                        next_retry_iso = (datetime.now(timezone.utc) + timedelta(seconds=delay_sec)).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        )
                        updated = db.mark_retrying(self.settings.db_path, post_id, err_msg, next_retry_iso)
                        self.state["last_error"] = err_msg
                        next_brt = utc_iso_to_brt_label(next_retry_iso) or next_retry_iso
                        db.add_log(
                            self.settings.db_path,
                            "WARNING",
                            "manual_reminder_retry_scheduled",
                            f"[{plat_label}] Erro temporário ao enviar lembrete '{cut_id}' (tentativa {retry_count + 1}/{max_retries}). Nova tentativa às {next_brt}: {err_msg}",
                            cut_id=cut_id,
                        )
                        assert updated is not None
                        return updated

                    db.mark_failed(self.settings.db_path, post_id, err_msg, transient=is_transient)
                    self.state["last_error"] = err_msg
                    db.add_log(
                        self.settings.db_path,
                        "ERROR",
                        "manual_reminder_failed",
                        f"[{plat_label}] Falha ao enviar lembrete WhatsApp de '{cut_id}': {err_msg}",
                        cut_id=cut_id,
                    )
                    raise

            db.add_log(
                self.settings.db_path,
                "INFO",
                "publish_start",
                f"[{plat_label}] Iniciando publicação de '{cut_id}'...",
                cut_id=cut_id,
            )

            try:
                res = await asyncio.to_thread(self._dispatch_publish, claimed)
                updated = db.mark_published(
                    self.settings.db_path,
                    post_id,
                    remote_post_id=res["id"],
                    permalink=res["permalink"],
                    published_at_utc=res["published_at_utc"],
                )
                self.state["last_publish_utc"] = res["published_at_utc"]
                self.state["last_error"] = None
                db.add_log(
                    self.settings.db_path,
                    "INFO",
                    "publish_ok",
                    f"[{plat_label}] Publicado (ID {res['id']}): {res['permalink']}",
                    cut_id=cut_id,
                )
                ok_msg = (
                    f"✅ *Bear Pixel Publica — {plat_label}*\n"
                    f"Corte: *{title}* (`{cut_id}`)\n"
                    f"Link: {res['permalink']}"
                )
                await asyncio.to_thread(
                    notifier.notify_event,
                    self.settings,
                    self.settings.db_path,
                    "success",
                    ok_msg,
                )
                assert updated is not None
                return updated
            except Exception as exc:
                err_msg = str(exc)
                is_transient = isinstance(exc, MetaApiError) and bool(exc.transient)
                retry_count = int(claimed.get("retry_count") or 0)
                max_retries = int(claimed.get("max_retries") if claimed.get("max_retries") is not None else self.settings.default_max_retries)

                if auto_retry and is_transient and retry_count < max_retries:
                    seq = self.settings.retry_backoff_seconds or (120, 600, 1800)
                    delay_sec = seq[min(retry_count, len(seq) - 1)]
                    next_retry_iso = (datetime.now(timezone.utc) + timedelta(seconds=delay_sec)).strftime(
                        "%Y-%m-%dT%H:%M:%SZ"
                    )
                    updated = db.mark_retrying(self.settings.db_path, post_id, err_msg, next_retry_iso)
                    self.state["last_error"] = err_msg
                    next_brt = utc_iso_to_brt_label(next_retry_iso) or next_retry_iso
                    db.add_log(
                        self.settings.db_path,
                        "WARNING",
                        "publish_retry_scheduled",
                        f"[{plat_label}] Erro temporário em '{cut_id}' (tentativa {retry_count + 1}/{max_retries}). Nova tentativa às {next_brt}: {err_msg}",
                        cut_id=cut_id,
                    )
                    assert updated is not None
                    return updated

                db.mark_failed(self.settings.db_path, post_id, err_msg, transient=is_transient)
                self.state["last_error"] = err_msg
                db.add_log(
                    self.settings.db_path,
                    "ERROR",
                    "publish_failed",
                    f"[{plat_label}] Falha ao publicar '{cut_id}': {err_msg}",
                    cut_id=cut_id,
                )
                fail_msg = (
                    f"❌ *Falha no Publica — {plat_label}*\n"
                    f"Corte: *{title}* (`{cut_id}`)\n"
                    f"Erro: {err_msg[:300]}\n"
                    f"Painel: {self.settings.public_base_url}"
                )
                await asyncio.to_thread(
                    notifier.notify_event,
                    self.settings,
                    self.settings.db_path,
                    "failure",
                    fail_msg,
                )
                raise

    async def maybe_refresh_token(self, force: bool = False) -> bool:
        """Check Threads token expiry every 12h and refresh if <= threshold days remain."""
        now_ts = time.time()
        if not force and (now_ts - self._last_token_refresh_check) < 12 * 3600:
            return False
        self._last_token_refresh_check = now_ts
        self.state["last_token_check_utc"] = utc_now_iso()

        cfg = threads_client.load_tokens(self.settings.tokens_path)
        raw_exp = cfg.get("threads_token_expires_at")
        token = cfg.get("threads_access_token")
        if not token or not raw_exp:
            return False

        days_left = (int(raw_exp) - now_ts) / 86400.0
        if days_left > self.settings.token_refresh_threshold_days and not force:
            return False

        try:
            ref = await asyncio.to_thread(threads_client.refresh_threads_token, self.settings.tokens_path)
            msg = (
                f"Token do Threads renovado automaticamente por mais ~{ref['days_remaining']} dias "
                f"(expira em {ref['token_expires_at_utc']})."
            )
            db.add_log(self.settings.db_path, "INFO", "token_auto_refresh", msg)
            await asyncio.to_thread(
                notifier.notify_event,
                self.settings,
                self.settings.db_path,
                "token",
                f"🔑 *Bear Pixel Publica*\n{msg}",
            )
            return True
        except Exception as exc:
            err = f"Erro ao renovar token do Threads: {exc}"
            db.add_log(self.settings.db_path, "ERROR", "token_refresh_error", err)
            await asyncio.to_thread(
                notifier.notify_event,
                self.settings,
                self.settings.db_path,
                "token",
                f"⚠️ *Bear Pixel Publica — Token*\n{err}\nPainel: {self.settings.public_base_url}",
            )
            return False

    async def run_tick(self) -> int:
        """Process any due scheduled/retrying posts and run periodic token check."""
        now_iso = utc_now_iso()
        self.state["last_check_utc"] = now_iso

        due_ids = db.get_due_post_ids(self.settings.db_path, now_iso)
        published_now = 0
        for idx, pid in enumerate(due_ids):
            try:
                res = await self.publish_single_post(
                    pid,
                    allowed_statuses=("scheduled", "retrying"),
                    auto_retry=True,
                )
                if res.get("status") in ("published", "reminder_sent"):
                    published_now += 1
            except Exception:
                # Failure already recorded in SQLite, logs & WhatsApp alert; continue queue
                pass
            if idx + 1 < len(due_ids) and not self._stop_event.is_set():
                await asyncio.sleep(5)

        await self.maybe_refresh_token(force=False)
        return published_now

    def get_public_state(self) -> dict[str, Any]:
        """Serialize worker heartbeat timestamps with BRT labels."""
        return {
            **self.state,
            "last_check_brt": utc_iso_to_brt_label(self.state.get("last_check_utc")),
            "last_publish_brt": utc_iso_to_brt_label(self.state.get("last_publish_utc")),
            "last_token_check_brt": utc_iso_to_brt_label(self.state.get("last_token_check_utc")),
            "interval_sec": self.settings.worker_interval_sec,
        }
