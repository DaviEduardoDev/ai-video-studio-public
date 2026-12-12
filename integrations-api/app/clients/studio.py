"""High-level editorial calendar, crosspost orchestration, brand guidelines, and unified social inbox."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from zoneinfo import ZoneInfo

from ..config import Settings, validate_public_https_url
from . import buffer, publica, youtube

BRT_TZ = ZoneInfo("America/Sao_Paulo")
ALL_SOCIAL_PLATFORMS = ("threads", "instagram", "facebook", "tiktok")
OWNER_HANDLES = frozenset(
    {
        "bearpixelbr",
        "bear pixel",
        "bear pixel br",
        "bear.pixel",
        "bear.pixel.br",
        "@bearpixelbr",
        "@bear.pixel",
        "@bear.pixel.br",
    }
)
_ISO_DUR_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def _parse_iso_duration_sec(raw: str | None) -> int:
    if not raw:
        return 0
    m = _ISO_DUR_RE.match(raw.strip())
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def _parse_utc_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    val = str(raw).strip()
    if not val:
        return None
    if val.upper().endswith(" BRT"):
        core = val[:-4].strip()
        return datetime.strptime(core, "%Y-%m-%d %H:%M").replace(tzinfo=BRT_TZ).astimezone(timezone.utc)
    iso = val.replace("Z", "+00:00")
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BRT_TZ)
    return dt.astimezone(timezone.utc)


def _dt_to_brt_ymd_and_label(dt_utc: datetime | None) -> tuple[str | None, str | None]:
    if dt_utc is None:
        return None, None
    brt = dt_utc.astimezone(BRT_TZ)
    return brt.strftime("%Y-%m-%d"), brt.strftime("%d/%m/%Y %H:%M BRT")


def _adapt_caption(base_caption: str, platform: str) -> str:
    text = re.sub(r"#trilhasorora\b", "#trilhasonora", str(base_caption or "").strip(), flags=re.IGNORECASE)
    if platform in ("instagram", "facebook"):
        has_reels = bool(re.search(r"#reelsgames\b", text, flags=re.IGNORECASE))

        def _swap_tk(_m: re.Match[str]) -> str:
            nonlocal has_reels
            if not has_reels:
                has_reels = True
                return "#reelsgames"
            return ""

        text = re.sub(r"#(?:gamesnotiktok|tiktokgames|fyp)\b", _swap_tk, text, flags=re.IGNORECASE)

    if platform == "kwai":
        text = re.sub(r"#(?:gamesnotiktok|tiktokgames|fyp)\b", "", text, flags=re.IGNORECASE)

    if platform == "facebook":
        text = re.sub(
            r"(?:—|-)?\s*link na bio",
            '— botão "Assistir agora" na página',
            text,
            flags=re.IGNORECASE,
        )

    lines = [" ".join(line.split()) for line in text.split("\n")]
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

    if platform == "threads" and len(cleaned) > 500:
        cta_marker = "🎬"
        if cta_marker in cleaned:
            idx = cleaned.rfind(cta_marker)
            tail = cleaned[idx:]
            if len(tail) < 350:
                budget = max(20, 500 - len(tail) - 5)
                head = cleaned[:idx].strip()
                if len(head) > budget:
                    head = head[:budget].rstrip() + "..."
                return f"{head}\n\n{tail}"[:500]
        return (cleaned[:497].rstrip() + "...")[:500]
    return cleaned


def get_brand_guidelines() -> dict[str, Any]:
    """Return canonical Bear Pixel editorial rules, CTAs, limits, and architecture for Meta Muse."""
    return {
        "brand": "Bear Pixel",
        "topic": "Curiosidades, hardware, história dos videogames e documentários retro/clássicos",
        "handles": {
            "youtube": "@bearpixelbr",
            "threads": "@bearpixelbr",
            "instagram": "@bearpixelbr",
            "facebook": "Bear Pixel",
            "tiktok": "@bear.pixel",
            "kwai": "@bearpixelbr",
        },
        "ctas": {
            "threads": '🎬 Documentário completo no YouTube (@bearpixelbr — link na bio)',
            "instagram": '🎬 Documentário completo no YouTube (@bearpixelbr — link na bio)',
            "tiktok": '🎬 Vídeo completo no YouTube (@bearpixelbr — link na bio)',
            "facebook": '🎬 Documentário completo no YouTube (@bearpixelbr — botão "Assistir agora" na página)',
            "kwai": '🎬 Documentário completo no YouTube (@bearpixelbr)',
        },
        "platform_specs": {
            "threads": {"max_caption_chars": 500, "media_types": ["VIDEO", "IMAGE", "CAROUSEL", "TEXT"], "carousel_max_items": 20},
            "instagram": {
                "max_caption_chars": 2200,
                "media_types": ["VIDEO", "IMAGE", "CAROUSEL"],
                "carousel_min_items": 2,
                "carousel_max_items": 10,
                "carousel_recommended_ratio": "4:5 (1080x1350 JPG/PNG auto-convertido)",
                "reels_options": ["cover_url (JPEG 9:16)", "share_to_feed (bool)"],
            },
            "facebook": {
                "max_caption_chars": 5000,
                "media_types": ["VIDEO", "IMAGE", "CAROUSEL", "TEXT"],
                "carousel_min_items": 2,
                "carousel_max_items": 10,
            },
            "tiktok": {
                "max_caption_chars": 2200,
                "media_types": ["VIDEO", "IMAGE", "CAROUSEL"],
                "carousel_min_items": 2,
                "carousel_max_items": 10,
                "publishing_bridge": "Publica fila ilimitada -> despacha via Buffer shareNow (conta pública)",
            },
            "kwai": {
                "max_caption_chars": 2200,
                "media_types": ["VIDEO"],
                "delivery_mode": "manual",
                "manual_flow": (
                    "No horário agendado (due_at_utc), o worker envia lembrete por WhatsApp com link do vídeo + "
                    "legenda + passo a passo e marca status 'reminder_sent'; após postar no app Kwai, confirme em "
                    "POST /api/publica/posts/{post_id}/confirm-posted."
                ),
            },
        },
        "scheduling_rules": {
            "default_window_brt": "19:00 BRT (com intervalo de ~2 min entre redes)",
            "long_form_alignment": "Evitar publicar cortes com spoiler antes da estreia do vídeo longo correspondente no YouTube, salvo teasers explícitos.",
            "recommended_endpoints": {
                "one_call_crosspost": "POST /api/schedule/crosspost",
                "calendar_overview": "GET /api/editorial/calendar",
                "asset_lookup": "GET /api/cloudinary/assets",
                "unanswered_comments": "GET /api/social/inbox",
                "confirm_manual_post": "POST /api/publica/posts/{post_id}/confirm-posted",
            },
        },
    }


def get_editorial_calendar(
    settings: Settings,
    *,
    days_ahead: int = 21,
    include_past_days: int = 3,
) -> dict[str, Any]:
    """Merge YouTube, Publica (TH/IG/FB/TK), and legacy Buffer TikTok queues into a unified BRT calendar."""
    ahead = min(max(1, int(days_ahead)), 90)
    past = min(max(0, int(include_past_days)), 30)

    today_brt = datetime.now(BRT_TZ).date()
    start_date = today_brt - timedelta(days=past)
    end_date = today_brt + timedelta(days=ahead)
    start_ymd = start_date.isoformat()
    today_ymd = today_brt.isoformat()
    end_ymd = end_date.isoformat()

    errors: dict[str, str] = {}
    yt_videos: list[dict[str, Any]] = []
    pub_posts: list[dict[str, Any]] = []
    buf_posts: list[dict[str, Any]] = []

    def _fetch_yt() -> list[dict[str, Any]]:
        svc = youtube.build_youtube_services(settings)
        return (youtube.list_videos(svc, max_results=30) or {}).get("videos") or []

    def _fetch_pub() -> list[dict[str, Any]]:
        return (publica.list_posts(settings) or {}).get("posts") or []

    def _fetch_buf() -> list[dict[str, Any]]:
        return (buffer.list_posts(settings, service="tiktok", limit=50) or {}).get("posts") or []

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_yt = pool.submit(_fetch_yt)
        f_pub = pool.submit(_fetch_pub) if (settings.publica_url and settings.publica_api_key) else None
        f_buf = pool.submit(_fetch_buf) if settings.buffer_access_token else None

        try:
            yt_videos = f_yt.result()
        except Exception as exc:
            errors["youtube"] = str(exc)
        if f_pub is not None:
            try:
                pub_posts = f_pub.result()
            except Exception as exc:
                errors["publica"] = str(exc)
        if f_buf is not None:
            try:
                buf_posts = f_buf.result()
            except Exception as exc:
                errors["buffer"] = str(exc)

    by_day: dict[str, list[dict[str, Any]]] = {}
    by_cut: dict[str, dict[str, Any]] = {}
    youtube_upcoming: list[dict[str, Any]] = []
    alerts: list[str] = []

    def _add_day_item(ymd: str | None, item: dict[str, Any]) -> None:
        if not ymd or ymd < start_ymd or ymd > end_ymd:
            return
        by_day.setdefault(ymd, []).append(item)

    # 1. YouTube videos (long-form & Shorts)
    for v in yt_videos:
        dur_sec = _parse_iso_duration_sec(v.get("duration"))
        kind = "long_form" if dur_sec > 65 else "short"
        raw_ts = v.get("publish_at") or v.get("published_at")
        dt_utc = _parse_utc_dt(raw_ts)
        ymd, brt_label = _dt_to_brt_ymd_and_label(dt_utc)
        is_upcoming = bool(v.get("publish_at")) or v.get("privacy") in ("private", "unlisted")
        entry = {
            "source": "youtube",
            "kind": kind,
            "video_id": v.get("video_id"),
            "title": v.get("title"),
            "privacy": v.get("privacy"),
            "duration_sec": dur_sec,
            "when_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ") if dt_utc else raw_ts,
            "when_brt": brt_label,
            "url": v.get("url"),
        }
        _add_day_item(ymd, entry)
        if is_upcoming or (ymd and ymd >= today_ymd):
            youtube_upcoming.append(entry)

    # 2. Publica posts (Threads, IG, FB, TikTok & Kwai)
    publica_tk_signatures: set[tuple[str, str]] = set()
    active_slots: dict[tuple[str, str], tuple[str | None, list[str]]] = {}
    pub_reminder_sent = 0
    for p in pub_posts:
        st = str(p.get("status") or "scheduled")
        plat = str(p.get("platform") or "threads")
        raw_ts = p.get("published_at_utc") if st == "published" else (p.get("next_retry_at_utc") or p.get("due_at_utc"))
        dt_utc = _parse_utc_dt(raw_ts)
        ymd, brt_label = _dt_to_brt_ymd_and_label(dt_utc)
        cid = str(p.get("cut_id") or "")
        when_utc = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ") if dt_utc else raw_ts
        if st == "reminder_sent":
            pub_reminder_sent += 1
        if plat == "tiktok" and ymd:
            publica_tk_signatures.add((ymd, str(p.get("caption") or "")[:40]))
        if st in ("scheduled", "retrying") and when_utc:
            slot_key = (plat, str(when_utc))
            if slot_key not in active_slots:
                active_slots[slot_key] = (brt_label, [])
            active_slots[slot_key][1].append(cid or f"#{p.get('id')}")

        item = {
            "source": "publica",
            "post_id": p.get("id"),
            "cut_id": cid,
            "platform": plat,
            "delivery_mode": p.get("delivery_mode") or ("manual" if plat == "kwai" else "automatic"),
            "media_type": p.get("media_type"),
            "status": st,
            "title": p.get("title"),
            "when_utc": when_utc,
            "when_brt": brt_label,
            "reminder_sent_at_utc": p.get("reminder_sent_at_utc"),
            "permalink": p.get("permalink"),
        }
        _add_day_item(ymd, item)

        if cid and (st in ("scheduled", "retrying", "paused", "failed", "reminder_sent") or (ymd and ymd >= start_ymd)):
            grp = by_cut.setdefault(
                cid,
                {
                    "cut_id": cid,
                    "title": p.get("title"),
                    "media_type": p.get("media_type"),
                    "platforms": [],
                    "statuses": {},
                },
            )
            if plat not in grp["platforms"]:
                grp["platforms"].append(plat)
            grp["statuses"][plat] = st

        if st in ("failed", "retrying"):
            alerts.append(f"Post '{cid}' ({plat}) em status '{st}': {p.get('error_message') or 'verificar'}")
        elif st == "reminder_sent":
            alerts.append(f"Lembrete manual enviado para '{cid}' ({plat}) — confirmar postagem no app após publicar.")

    for (col_plat, col_ts), (col_brt, col_cids) in sorted(active_slots.items()):
        if len(col_cids) > 1:
            alerts.append(
                f"Colisão de horário em {col_plat} ({col_brt or col_ts}): {', '.join(col_cids)}."
            )

    # 3. Buffer legacy TikTok queue
    buf_scheduled = 0
    buf_draft = 0
    for bp in buf_posts:
        bst = str(bp.get("status") or "").lower()
        if bst == "scheduled":
            buf_scheduled += 1
        elif bst == "draft":
            buf_draft += 1
        if bst not in ("scheduled", "draft", "sending", "error"):
            continue
        dt_utc = _parse_utc_dt(bp.get("dueAt"))
        ymd, brt_label = _dt_to_brt_ymd_and_label(dt_utc)
        txt = str(bp.get("text") or "")
        if ymd and (ymd, txt[:40]) in publica_tk_signatures:
            continue
        _add_day_item(
            ymd,
            {
                "source": "buffer_legacy",
                "buffer_id": bp.get("id"),
                "platform": "tiktok",
                "status": bst,
                "title": txt.splitlines()[0][:90] if txt else "TikTok Buffer",
                "when_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ") if dt_utc else bp.get("dueAt"),
                "when_brt": brt_label,
            },
        )
        if bst == "error":
            alerts.append(f"Post TikTok no Buffer ({bp.get('id')}) com erro.")

    for cid, grp in by_cut.items():
        grp["missing_platforms"] = [p for p in ALL_SOCIAL_PLATFORMS if p not in grp["platforms"]]
        has_active = any(s in ("scheduled", "retrying", "paused", "reminder_sent") for s in grp["statuses"].values())
        if has_active and grp["missing_platforms"]:
            alerts.append(
                f"Corte '{cid}' agendado apenas em {', '.join(grp['platforms'])} "
                f"(faltando: {', '.join(grp['missing_platforms'])})."
            )

    if buf_scheduled >= 9:
        alerts.append(
            f"Fila direta do Buffer TikTok está com {buf_scheduled}/10 vagas ocupadas — "
            "novos agendamentos do TikTok devem usar o Publica (tiktok_via='publica')."
        )

    # Sort daily lists and detect future empty days
    sorted_by_day = {
        day: sorted(items, key=lambda x: str(x.get("when_utc") or ""))
        for day, items in sorted(by_day.items())
    }
    gaps: list[str] = []
    for offset in range(ahead + 1):
        d_str = (today_brt + timedelta(days=offset)).isoformat()
        if not sorted_by_day.get(d_str):
            gaps.append(d_str)

    youtube_upcoming.sort(key=lambda x: str(x.get("when_utc") or ""))

    return {
        "window_brt": {
            "start_ymd": start_ymd,
            "today_ymd": today_ymd,
            "end_ymd": end_ymd,
            "days_ahead": ahead,
            "include_past_days": past,
        },
        "summary": {
            "youtube_total": len(yt_videos),
            "youtube_upcoming_count": len(youtube_upcoming),
            "publica_total": len(pub_posts),
            "publica_reminder_sent": pub_reminder_sent,
            "buffer_tiktok_scheduled": buf_scheduled,
            "buffer_tiktok_draft": buf_draft,
            "gaps_count": len(gaps),
            "alerts_count": len(alerts),
        },
        "youtube_upcoming": youtube_upcoming,
        "by_day": sorted_by_day,
        "by_cut": by_cut,
        "gaps": gaps,
        "alerts": alerts,
        "errors": errors,
    }


def schedule_crosspost(
    settings: Settings,
    *,
    title: str,
    caption: str,
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    cover_url: str | None = None,
    share_to_feed: bool = True,
    cut_id: str | None = None,
    platforms: list[str] | None = None,
    captions_by_platform: dict[str, str] | None = None,
    due_at_by_platform: dict[str, str] | None = None,
    base_due_at_utc: str | None = None,
    stagger_minutes: int = 2,
    tiktok_via: str = "publica",
    save_tiktok_draft: bool = False,
    tiktok_title: str | None = None,
) -> dict[str, Any]:
    """Schedule a post across Threads, Instagram, Facebook, and TikTok in one unified call."""
    raw_plats = platforms if platforms else list(ALL_SOCIAL_PLATFORMS)
    norm_plats: list[str] = []
    for p in raw_plats:
        np = publica.normalize_platform(p, allow_all=False)
        if np not in norm_plats:
            norm_plats.append(np)
    if not norm_plats:
        raise ValueError("Informe ao menos 1 plataforma.")

    tk_via = (tiktok_via or "publica").strip().lower()
    if tk_via not in ("publica", "buffer"):
        raise ValueError("tiktok_via inválido. Use 'publica' ou 'buffer'.")

    mtype = media_type.strip().upper()
    if mtype != "VIDEO" and "kwai" in norm_plats:
        raise ValueError("Kwai suporta apenas postagem de vídeo (media_type='VIDEO').")
    if mtype == "TEXT":
        bad = [p for p in norm_plats if p in ("instagram", "tiktok")]
        if bad:
            raise ValueError(f"media_type='TEXT' não é suportado para: {', '.join(bad)}.")

    safe_video = validate_public_https_url(video_url) if video_url else None
    safe_image = validate_public_https_url(image_url) if image_url else None
    safe_cover = validate_public_https_url(cover_url) if cover_url else None
    safe_urls = publica._validate_carousel_urls(
        image_urls,
        platforms=norm_plats,
        require_min=(mtype == "CAROUSEL"),
    ) if (mtype == "CAROUSEL" or image_urls is not None) else None

    base_dt = _parse_utc_dt(base_due_at_utc) if base_due_at_utc else None
    cap_overrides = {k.strip().lower(): v for k, v in (captions_by_platform or {}).items()}
    due_overrides = {k.strip().lower(): v for k, v in (due_at_by_platform or {}).items()}
    stagger = max(0, int(stagger_minutes))

    per_platform: dict[str, dict[str, Any]] = {}
    for idx, plat in enumerate(norm_plats):
        plat_cap = str(cap_overrides[plat]).strip() if plat in cap_overrides and cap_overrides[plat] else _adapt_caption(caption, plat)
        if plat == "threads" and len(plat_cap) > 500:
            raise ValueError(f"Legenda do Threads excede 500 caracteres ({len(plat_cap)}).")
        if plat in due_overrides and due_overrides[plat]:
            plat_due = str(due_overrides[plat]).strip()
        elif base_dt is not None:
            plat_due = (base_dt + timedelta(minutes=idx * stagger)).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            plat_due = None
        per_platform[plat] = {"platform": plat, "caption": plat_cap}
        if plat_due:
            per_platform[plat]["due_at_utc"] = plat_due

    publica_targets: list[dict[str, Any]] = []
    buffer_target: dict[str, Any] | None = None
    for plat in norm_plats:
        if plat == "tiktok" and tk_via == "buffer":
            buffer_target = per_platform[plat]
        else:
            publica_targets.append(per_platform[plat])

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}

    if publica_targets:
        try:
            pub_res = publica.create_multi_posts(
                settings,
                title=title,
                targets=publica_targets,
                media_type=mtype,
                video_url=safe_video,
                image_url=safe_image,
                image_urls=safe_urls,
                cover_url=safe_cover,
                share_to_feed=share_to_feed,
                cut_id=cut_id,
                status="scheduled",
            )
            results["publica"] = pub_res
        except Exception as exc:
            errors["publica"] = str(exc)

    if buffer_target is not None:
        try:
            buf_due = buffer_target.get("due_at_utc")
            if buf_due:
                dt = _parse_utc_dt(buf_due)
                buf_due = dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else buf_due
            buf_res = buffer.create_post(
                settings,
                service="tiktok",
                caption=buffer_target["caption"],
                video_url=safe_video,
                image_url=safe_image,
                image_urls=safe_urls,
                due_at=buf_due,
                save_to_draft=save_tiktok_draft,
                tiktok_title=tiktok_title or title,
            )
            results["buffer_tiktok"] = buf_res
        except Exception as exc:
            errors["buffer_tiktok"] = str(exc)

    if errors and not results:
        raise ValueError(f"Falha ao agendar crosspost: {errors}")

    return {
        "cut_id": cut_id,
        "media_type": mtype,
        "tiktok_via": tk_via,
        "targets": list(per_platform.values()),
        "results": results,
        "errors": errors,
    }


def _is_owner_author(author: str | None) -> bool:
    norm = str(author or "").strip().lower()
    if not norm:
        return False
    return norm in OWNER_HANDLES or norm.lstrip("@") in {h.lstrip("@") for h in OWNER_HANDLES}


def get_unified_inbox(
    settings: Settings,
    *,
    limit_per_platform: int = 8,
    unanswered_only: bool = True,
) -> dict[str, Any]:
    """Aggregate recent comments across YouTube, Threads, Instagram, and Facebook."""
    lim = min(max(1, int(limit_per_platform)), 25)
    errors: dict[str, str] = {}
    items: list[dict[str, Any]] = []

    def _fetch_yt_comments() -> list[dict[str, Any]]:
        svc = youtube.build_youtube_services(settings)
        return youtube.list_comments(svc, max_results=min(lim * 2, 50))

    def _fetch_meta_overview() -> dict[str, Any]:
        return publica.get_social_overview(settings, platform="all", limit=6, refresh=False)

    yt_comments: list[dict[str, Any]] = []
    meta_ov: dict[str, Any] = {}

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_yt = pool.submit(_fetch_yt_comments)
        f_meta = pool.submit(_fetch_meta_overview) if (settings.publica_url and settings.publica_api_key) else None
        try:
            yt_comments = f_yt.result()
        except Exception as exc:
            errors["youtube"] = str(exc)
        if f_meta is not None:
            try:
                meta_ov = f_meta.result()
            except Exception as exc:
                errors["publica_overview"] = str(exc)

    for c in yt_comments:
        if _is_owner_author(c.get("author")):
            continue
        replied = int(c.get("reply_count") or 0) > 0
        if unanswered_only and replied:
            continue
        items.append(
            {
                "platform": "youtube",
                "comment_id": str(c.get("comment_id") or ""),
                "post_id": str(c.get("video_id") or ""),
                "post_caption": None,
                "author": c.get("author"),
                "text": c.get("text"),
                "likes": c.get("likes", 0),
                "already_replied": replied,
                "timestamp": c.get("published_at"),
                "reply_hint": f"POST /api/youtube/comments/{c.get('comment_id')}/reply",
            }
        )

    meta_posts = [
        p
        for p in (meta_ov.get("items") or [])
        if p.get("id") and p.get("platform") in ("threads", "instagram", "facebook")
        and ((p.get("metrics") or {}).get("comments") is None or int((p.get("metrics") or {}).get("comments") or 0) > 0)
    ][:6]

    if meta_posts:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                (p, pool.submit(publica.list_social_comments, settings, platform=str(p["platform"]), post_id=str(p["id"]), limit=lim))
                for p in meta_posts
            ]
            for post_meta, fut in futs:
                plat = str(post_meta["platform"])
                pid = str(post_meta["id"])
                try:
                    res = fut.result()
                except Exception as exc:
                    errors[f"{plat}:{pid}"] = str(exc)
                    continue
                for c in (res or {}).get("comments") or []:
                    if _is_owner_author(c.get("author")):
                        continue
                    replies = c.get("replies") or []
                    replied = any(_is_owner_author(r.get("author")) for r in replies)
                    if unanswered_only and replied:
                        continue
                    items.append(
                        {
                            "platform": plat,
                            "comment_id": str(c.get("id") or ""),
                            "post_id": pid,
                            "post_caption": str(post_meta.get("caption") or "")[:90],
                            "author": c.get("author"),
                            "text": c.get("text"),
                            "likes": c.get("like_count"),
                            "already_replied": replied,
                            "timestamp": c.get("timestamp"),
                            "reply_hint": "POST /api/publica/social/comments/reply",
                        }
                    )

    items.sort(key=lambda it: str(it.get("timestamp") or ""), reverse=True)
    counts_by_platform: dict[str, int] = {}
    for it in items:
        p = str(it["platform"])
        counts_by_platform[p] = counts_by_platform.get(p, 0) + 1

    return {
        "unanswered_only": bool(unanswered_only),
        "total": len(items),
        "counts_by_platform": counts_by_platform,
        "items": items,
        "errors": errors,
    }
