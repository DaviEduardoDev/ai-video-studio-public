"""SQLite (WAL) persistence, v2 multi-platform migration, and atomic publishing claims."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from .config import parse_to_utc_iso, utc_iso_to_brt_label, utc_now_iso

VALID_PLATFORMS = frozenset({"threads", "instagram", "facebook", "tiktok", "kwai"})
MANUAL_PLATFORMS = frozenset({"kwai"})
VALID_STATUSES = frozenset({"scheduled", "retrying", "publishing", "reminder_sent", "published", "paused", "failed"})
VALID_MEDIA_TYPES = frozenset({"VIDEO", "IMAGE", "CAROUSEL", "TEXT"})
CAROUSEL_MIN_ITEMS = 2
CAROUSEL_MAX_BY_PLATFORM: dict[str, int] = {
    "instagram": 10,
    "facebook": 10,
    "tiktok": 10,
    "threads": 20,
}


def delivery_mode_for_platform(platform: str) -> str:
    """Return 'manual' for reminder-driven networks (e.g. Kwai) or 'automatic' otherwise."""
    return "manual" if str(platform or "").strip().lower() in MANUAL_PLATFORMS else "automatic"

V2_REQUIRED_COLUMNS = frozenset({
    "cover_url",
    "share_to_feed",
    "next_retry_at_utc",
    "max_retries",
    "last_error_transient",
    "media_cleaned_at_utc",
})


@contextmanager
def connect_db(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open SQLite connection configured with WAL mode and busy timeout."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        yield conn
    finally:
        conn.close()


def _create_posts_table_sql(table_name: str = "posts") -> str:
    return f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cut_id TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT 'threads',
            title TEXT NOT NULL,
            caption TEXT NOT NULL,
            media_type TEXT NOT NULL DEFAULT 'VIDEO',
            video_url TEXT,
            image_url TEXT,
            media_urls_json TEXT,
            cover_url TEXT,
            share_to_feed INTEGER NOT NULL DEFAULT 1,
            delivery_mode TEXT NOT NULL DEFAULT 'automatic',
            status TEXT NOT NULL DEFAULT 'scheduled',
            due_at_utc TEXT,
            next_retry_at_utc TEXT,
            reminder_sent_at_utc TEXT,
            published_at_utc TEXT,
            remote_post_id TEXT,
            permalink TEXT,
            error_message TEXT,
            retry_count INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 3,
            last_error_transient INTEGER NOT NULL DEFAULT 0,
            media_cleaned_at_utc TEXT,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            UNIQUE(cut_id, platform)
        );
    """


def _needs_v2_migration(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'posts';"
    ).fetchone()
    if row is None:
        return False
    table_sql = str(row["sql"] or "")
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(posts);").fetchall()}
    if not V2_REQUIRED_COLUMNS.issubset(cols):
        return True
    normalized_sql = " ".join(table_sql.upper().split())
    if "UNIQUE(CUT_ID, PLATFORM)" not in normalized_sql and "UNIQUE (CUT_ID, PLATFORM)" not in normalized_sql:
        return True
    return False


def _migrate_posts_to_v2(conn: sqlite3.Connection) -> None:
    """Migrate legacy v1 posts table (cut_id UNIQUE) to v2 (UNIQUE(cut_id, platform) + retry/cover cols)."""
    existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(posts);").fetchall()}
    now_iso = utc_now_iso()

    def _col(name: str, default_sql: str) -> str:
        return name if name in existing_cols else f"{default_sql} AS {name}"

    conn.execute("BEGIN IMMEDIATE;")
    try:
        conn.execute("DROP TABLE IF EXISTS posts_v2;")
        conn.execute(_create_posts_table_sql("posts_v2"))
        conn.execute(
            f"""
            INSERT INTO posts_v2 (
                id, cut_id, platform, title, caption, media_type,
                video_url, image_url, media_urls_json, cover_url, share_to_feed, delivery_mode,
                status, due_at_utc, next_retry_at_utc, reminder_sent_at_utc, published_at_utc,
                remote_post_id, permalink, error_message,
                retry_count, max_retries, last_error_transient, media_cleaned_at_utc,
                created_at_utc, updated_at_utc
            )
            SELECT
                id,
                cut_id,
                {_col("platform", "'threads'")},
                title,
                caption,
                {_col("media_type", "'VIDEO'")},
                video_url,
                image_url,
                {_col("media_urls_json", "NULL")},
                {_col("cover_url", "NULL")},
                {_col("share_to_feed", "1")},
                {_col("delivery_mode", "'automatic'")},
                {_col("status", "'scheduled'")},
                due_at_utc,
                {_col("next_retry_at_utc", "NULL")},
                {_col("reminder_sent_at_utc", "NULL")},
                published_at_utc,
                remote_post_id,
                permalink,
                error_message,
                COALESCE(retry_count, 0),
                {_col("max_retries", "3")},
                {_col("last_error_transient", "0")},
                {_col("media_cleaned_at_utc", "NULL")},
                COALESCE(created_at_utc, '{now_iso}'),
                COALESCE(updated_at_utc, '{now_iso}')
            FROM posts;
            """
        )
        conn.execute("DROP TABLE posts;")
        conn.execute("ALTER TABLE posts_v2 RENAME TO posts;")
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise


def init_db(db_path: Path) -> None:
    """Create tables/indexes and run idempotent v1 -> v2 migration if required."""
    with connect_db(db_path) as conn:
        if _needs_v2_migration(conn):
            _migrate_posts_to_v2(conn)
        else:
            conn.execute(_create_posts_table_sql("posts"))

        existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(posts);").fetchall()}
        if "media_urls_json" not in existing_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN media_urls_json TEXT;")
        if "delivery_mode" not in existing_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN delivery_mode TEXT NOT NULL DEFAULT 'automatic';")
            conn.execute("UPDATE posts SET delivery_mode = 'manual' WHERE platform = 'kwai';")
        if "reminder_sent_at_utc" not in existing_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN reminder_sent_at_utc TEXT;")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_posts_status_due ON posts(status, due_at_utc);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_posts_retry ON posts(status, next_retry_at_utc);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_posts_platform ON posts(platform, status);"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS execution_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at_utc TEXT NOT NULL,
                level TEXT NOT NULL,
                event TEXT NOT NULL,
                cut_id TEXT,
                message TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_logs_created ON execution_logs(id DESC);"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            );
            """
        )


def recover_stale_publishing(db_path: Path) -> int:
    """Mark any interrupted 'publishing' rows as 'failed' on service boot to prevent silent duplicates."""
    now_iso = utc_now_iso()
    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        cur = conn.execute(
            """
            UPDATE posts
               SET status = 'failed',
                   error_message = 'Interrompido durante publicação (reinício do serviço) — confirme na rede antes de reprocessar',
                   updated_at_utc = ?
             WHERE status = 'publishing';
            """,
            (now_iso,),
        )
        count = cur.rowcount
        if count > 0:
            conn.execute(
                """
                INSERT INTO execution_logs (created_at_utc, level, event, cut_id, message)
                VALUES (?, 'WARNING', 'startup_recovery', NULL, ?);
                """,
                (now_iso, f"{count} post(s) presos em 'publishing' foram marcados como 'failed' após reinício."),
            )
        conn.execute("COMMIT;")
        return count


def _normalize_image_urls(image_urls: list[str] | str | None) -> list[str]:
    """Normalize and validate an ordered list of HTTPS image URLs for carousel posts."""
    if image_urls is None:
        return []
    raw_items: list[Any]
    if isinstance(image_urls, str):
        stripped = image_urls.strip()
        if not stripped:
            return []
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                raw_items = parsed
            else:
                raw_items = stripped.splitlines()
        except Exception:
            raw_items = stripped.splitlines()
    elif isinstance(image_urls, (list, tuple)):
        raw_items = list(image_urls)
    else:
        raise ValueError("image_urls deve ser uma lista de URLs HTTPS.")

    out: list[str] = []
    for item in raw_items:
        u = str(item or "").strip()
        if not u:
            continue
        if not u.startswith("https://"):
            raise ValueError(f"Todas as imagens do carrossel devem usar HTTPS público: {u!r}")
        out.append(u)
    return out


def _parse_stored_image_urls(raw_json: Any) -> list[str]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(str(raw_json))
        if isinstance(parsed, list):
            return [str(u).strip() for u in parsed if str(u or "").strip()]
    except Exception:
        pass
    return []


def _serialize_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    plat = str(d.get("platform") or "threads").strip().lower()
    d["delivery_mode"] = str(d.get("delivery_mode") or delivery_mode_for_platform(plat))
    d["due_at_brt"] = utc_iso_to_brt_label(d.get("due_at_utc"))
    d["next_retry_at_brt"] = utc_iso_to_brt_label(d.get("next_retry_at_utc"))
    d["reminder_sent_at_brt"] = utc_iso_to_brt_label(d.get("reminder_sent_at_utc"))
    d["published_at_brt"] = utc_iso_to_brt_label(d.get("published_at_utc"))
    d["share_to_feed"] = bool(d.get("share_to_feed", 1))
    d["last_error_transient"] = bool(d.get("last_error_transient", 0))
    d["image_urls"] = _parse_stored_image_urls(d.get("media_urls_json"))
    return d


def _normalize_platform(platform: str | None) -> str:
    val = (platform or "threads").strip().lower() or "threads"
    if val not in VALID_PLATFORMS:
        raise ValueError(f"Plataforma inválida: {platform}. Use: threads, instagram, facebook, tiktok ou kwai.")
    return val


def add_log(db_path: Path, level: str, event: str, message: str, cut_id: str | None = None) -> None:
    """Append an execution log record."""
    with connect_db(db_path) as conn:
        conn.execute(
            """
            INSERT INTO execution_logs (created_at_utc, level, event, cut_id, message)
            VALUES (?, ?, ?, ?, ?);
            """,
            (utc_now_iso(), level.upper(), event, cut_id, message),
        )


def list_logs(db_path: Path, limit: int = 100) -> list[dict[str, Any]]:
    """Return latest execution log entries."""
    with connect_db(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM execution_logs ORDER BY id DESC LIMIT ?;",
            (max(1, min(limit, 500)),),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["created_at_brt"] = utc_iso_to_brt_label(d.get("created_at_utc"))
            out.append(d)
        return out


def get_counts(db_path: Path, platform: str | None = None) -> dict[str, Any]:
    """Return aggregate counts by status, per-platform breakdown, and next scheduled item."""
    plat_filter = platform.strip().lower() if platform and platform != "all" else None
    status_keys = ("scheduled", "retrying", "publishing", "reminder_sent", "published", "paused", "failed")
    with connect_db(db_path) as conn:
        by_platform: dict[str, dict[str, int]] = {
            p: {k: 0 for k in (*status_keys, "total")}
            for p in ("threads", "instagram", "facebook", "tiktok", "kwai")
        }
        p_rows = conn.execute("SELECT platform, status, COUNT(*) AS cnt FROM posts GROUP BY platform, status;").fetchall()
        for r in p_rows:
            p = r["platform"]
            st = r["status"]
            cnt = int(r["cnt"])
            if p not in by_platform:
                by_platform[p] = {k: 0 for k in (*status_keys, "total")}
            if st in by_platform[p]:
                by_platform[p][st] = cnt
            by_platform[p]["total"] += cnt

        counts: dict[str, Any] = {k: 0 for k in status_keys}
        total = 0
        if plat_filter:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM posts WHERE platform = ? GROUP BY status;",
                (plat_filter,),
            ).fetchall()
            plat_where = " AND platform = ?"
            plat_params: tuple[Any, ...] = (plat_filter,)
        else:
            rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM posts GROUP BY status;").fetchall()
            plat_where = ""
            plat_params = ()

        for r in rows:
            counts[r["status"]] = int(r["cnt"])
            total += int(r["cnt"])
        counts["total"] = total
        counts["by_platform"] = by_platform

        next_row = conn.execute(
            f"""
            SELECT * FROM posts
             WHERE status IN ('scheduled', 'retrying')
               AND COALESCE(next_retry_at_utc, due_at_utc) IS NOT NULL
               {plat_where}
             ORDER BY COALESCE(next_retry_at_utc, due_at_utc) ASC, id ASC
             LIMIT 1;
            """,
            plat_params,
        ).fetchone()
        counts["next_post"] = _serialize_row(next_row)
        return counts


def list_posts(
    db_path: Path,
    status: str | None = None,
    q: str | None = None,
    platform: str | None = None,
) -> list[dict[str, Any]]:
    """List posts filtered by status, platform, and/or text search, sorted meaningfully."""
    clauses: list[str] = []
    params: list[Any] = []
    if platform and platform != "all":
        clauses.append("platform = ?")
        params.append(_normalize_platform(platform))
    if status and status != "all":
        if status == "scheduled":
            clauses.append("status IN ('scheduled', 'retrying')")
        else:
            clauses.append("status = ?")
            params.append(status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(cut_id LIKE ? OR title LIKE ? OR caption LIKE ? OR platform LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_sql = """
        ORDER BY
            CASE status
                WHEN 'publishing' THEN 0
                WHEN 'reminder_sent' THEN 1
                WHEN 'retrying' THEN 2
                WHEN 'failed' THEN 3
                WHEN 'scheduled' THEN 4
                WHEN 'paused' THEN 5
                WHEN 'published' THEN 6
                ELSE 7
            END ASC,
            CASE WHEN status = 'published' THEN COALESCE(published_at_utc, updated_at_utc) END DESC,
            COALESCE(next_retry_at_utc, due_at_utc, created_at_utc) ASC,
            id ASC
    """
    with connect_db(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM posts {where_sql} {order_sql};", params).fetchall()
        return [_serialize_row(r) for r in rows if r is not None]


def get_post(db_path: Path, post_id: int) -> dict[str, Any] | None:
    """Fetch a single post by integer ID."""
    with connect_db(db_path) as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?;", (post_id,)).fetchone()
        return _serialize_row(row)


def get_post_by_cut_id(
    db_path: Path,
    cut_id: str,
    platform: str = "threads",
) -> dict[str, Any] | None:
    """Fetch a single post by (cut_id, platform)."""
    plat = _normalize_platform(platform)
    with connect_db(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM posts WHERE cut_id = ? AND platform = ?;",
            (cut_id, plat),
        ).fetchone()
        return _serialize_row(row)


def _validate_post_fields(
    *,
    platform: str,
    media_type: str,
    video_url: str | None,
    image_url: str | None,
    image_urls: list[str] | str | None = None,
    caption: str,
    status: str,
) -> tuple[str, str]:
    plat = _normalize_platform(platform)
    mtype = media_type.upper()
    if mtype not in VALID_MEDIA_TYPES:
        raise ValueError(f"media_type inválido: {media_type}")
    if status not in VALID_STATUSES:
        raise ValueError(f"status inválido: {status}")
    if plat == "kwai" and mtype != "VIDEO":
        raise ValueError("Kwai suporta apenas postagem de vídeo (media_type='VIDEO').")
    if plat in ("instagram", "tiktok") and mtype == "TEXT":
        raise ValueError(f"{plat.capitalize()} não suporta postagem apenas de texto; selecione VIDEO, IMAGE ou CAROUSEL.")
    if mtype == "VIDEO" and not (video_url or "").strip():
        raise ValueError("Posts de vídeo exigem video_url.")
    if mtype == "IMAGE" and not (image_url or "").strip():
        raise ValueError("Posts de imagem exigem image_url.")
    if mtype == "CAROUSEL":
        norm_urls = _normalize_image_urls(image_urls)
        if len(norm_urls) < CAROUSEL_MIN_ITEMS:
            raise ValueError("Posts em carrossel exigem pelo menos 2 URLs HTTPS em image_urls.")
        max_items = CAROUSEL_MAX_BY_PLATFORM.get(plat, 10)
        if len(norm_urls) > max_items:
            raise ValueError(
                f"Carrossel no {plat} suporta no máximo {max_items} imagens (recebido: {len(norm_urls)})."
            )
    if plat == "threads" and len(caption.strip()) > 500:
        raise ValueError(f"Legenda do Threads excede o limite de 500 caracteres ({len(caption.strip())}).")
    return plat, mtype


def create_post(
    db_path: Path,
    *,
    cut_id: str,
    title: str,
    caption: str,
    media_type: str = "VIDEO",
    video_url: str | None = None,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    cover_url: str | None = None,
    share_to_feed: bool = True,
    due_at_utc: str | None = None,
    status: str = "scheduled",
    platform: str = "threads",
    max_retries: int = 3,
) -> dict[str, Any]:
    """Insert a new post into SQLite."""
    norm_urls = _normalize_image_urls(image_urls)
    plat, mtype = _validate_post_fields(
        platform=platform,
        media_type=media_type,
        video_url=video_url,
        image_url=image_url,
        image_urls=norm_urls,
        caption=caption,
        status=status,
    )
    eff_video = None if mtype == "CAROUSEL" else ((video_url or "").strip() or None)
    eff_image = norm_urls[0] if mtype == "CAROUSEL" else ((image_url or "").strip() or None)
    media_urls_json = json.dumps(norm_urls, ensure_ascii=False) if mtype == "CAROUSEL" else None
    norm_due = parse_to_utc_iso(due_at_utc) if due_at_utc else None
    now_iso = utc_now_iso()
    delivery_mode = delivery_mode_for_platform(plat)
    with connect_db(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO posts (
                cut_id, platform, title, caption, media_type, video_url, image_url,
                media_urls_json, cover_url, share_to_feed, delivery_mode, status, due_at_utc, max_retries,
                created_at_utc, updated_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                cut_id.strip(),
                plat,
                title.strip(),
                caption.strip(),
                mtype,
                eff_video,
                eff_image,
                media_urls_json,
                (cover_url or "").strip() or None,
                1 if share_to_feed else 0,
                delivery_mode,
                status,
                norm_due,
                max(0, int(max_retries)),
                now_iso,
                now_iso,
            ),
        )
        new_id = cur.lastrowid
    created = get_post(db_path, int(new_id))
    assert created is not None
    return created


def create_multi_posts(db_path: Path, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Atomically insert 1-3 linked platform posts inside a single SQLite transaction."""
    if not entries:
        raise ValueError("Nenhuma plataforma informada para criação.")

    prepared: list[tuple[Any, ...]] = []
    now_iso = utc_now_iso()
    for item in entries:
        norm_urls = _normalize_image_urls(item.get("image_urls"))
        plat, mtype = _validate_post_fields(
            platform=str(item.get("platform") or "threads"),
            media_type=str(item.get("media_type") or "VIDEO"),
            video_url=item.get("video_url"),
            image_url=item.get("image_url"),
            image_urls=norm_urls,
            caption=str(item.get("caption") or ""),
            status=str(item.get("status") or "scheduled"),
        )
        eff_video = None if mtype == "CAROUSEL" else ((item.get("video_url") or "").strip() or None)
        eff_image = norm_urls[0] if mtype == "CAROUSEL" else ((item.get("image_url") or "").strip() or None)
        media_urls_json = json.dumps(norm_urls, ensure_ascii=False) if mtype == "CAROUSEL" else None
        raw_due = item.get("due_at_utc") or item.get("due_at_brt")
        norm_due = parse_to_utc_iso(raw_due) if raw_due else None
        prepared.append(
            (
                str(item["cut_id"]).strip(),
                plat,
                str(item["title"]).strip(),
                str(item["caption"]).strip(),
                mtype,
                eff_video,
                eff_image,
                media_urls_json,
                (item.get("cover_url") or "").strip() or None,
                1 if item.get("share_to_feed", True) else 0,
                delivery_mode_for_platform(plat),
                str(item.get("status") or "scheduled"),
                norm_due,
                max(0, int(item.get("max_retries", 3))),
                now_iso,
                now_iso,
            )
        )

    inserted_ids: list[int] = []
    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for row_params in prepared:
                cur = conn.execute(
                    """
                    INSERT INTO posts (
                        cut_id, platform, title, caption, media_type, video_url, image_url,
                        media_urls_json, cover_url, share_to_feed, delivery_mode, status, due_at_utc, max_retries,
                        created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    row_params,
                )
                assert cur.lastrowid is not None
                inserted_ids.append(int(cur.lastrowid))
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    return [p for pid in inserted_ids if (p := get_post(db_path, pid)) is not None]


def update_post(db_path: Path, post_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    """Update editable fields of a post; rejects edits to published/publishing posts."""
    existing = get_post(db_path, post_id)
    if not existing:
        raise KeyError("Post não encontrado.")
    if existing["status"] in ("published", "publishing"):
        raise ValueError("Posts já publicados ou em publicação não podem ser editados.")

    allowed = {
        "title",
        "caption",
        "media_type",
        "video_url",
        "image_url",
        "cover_url",
        "share_to_feed",
        "due_at_utc",
        "status",
    }
    col_updates: dict[str, Any] = {}

    for key, val in updates.items():
        if key not in allowed:
            continue
        if key == "due_at_utc":
            val = parse_to_utc_iso(val) if val else None
        elif key == "media_type":
            val = str(val).upper()
            if val not in VALID_MEDIA_TYPES:
                raise ValueError(f"media_type inválido: {val}")
        elif key == "status":
            if val not in ("scheduled", "paused", "failed"):
                raise ValueError(f"Transição de status inválida: {val}")
        elif key == "share_to_feed":
            val = 1 if bool(val) else 0
        elif key in ("video_url", "image_url", "cover_url"):
            val = (str(val).strip() if val is not None else "") or None
        elif isinstance(val, str):
            val = val.strip()

        col_updates[key] = val

    # Validate resulting state consistency (e.g. Threads 500 char cap / IG TEXT block / Carousel items)
    eff_plat = existing["platform"]
    eff_mtype = str(col_updates.get("media_type") or existing["media_type"]).upper()
    eff_caption = str(col_updates["caption"] if "caption" in col_updates and col_updates["caption"] is not None else existing["caption"])
    eff_video = col_updates["video_url"] if "video_url" in col_updates else existing.get("video_url")
    eff_image = col_updates["image_url"] if "image_url" in col_updates else existing.get("image_url")
    has_image_urls_update = "image_urls" in updates
    eff_image_urls = _normalize_image_urls(
        updates["image_urls"] if has_image_urls_update else (existing.get("image_urls") or [])
    )

    _validate_post_fields(
        platform=eff_plat,
        media_type=eff_mtype,
        video_url=eff_video,
        image_url=eff_image,
        image_urls=eff_image_urls,
        caption=eff_caption,
        status=str(col_updates.get("status") or existing["status"]),
    )

    if eff_mtype == "CAROUSEL":
        if has_image_urls_update or col_updates.get("media_type") == "CAROUSEL":
            col_updates["media_urls_json"] = json.dumps(eff_image_urls, ensure_ascii=False)
            col_updates["image_url"] = eff_image_urls[0]
            col_updates["video_url"] = None
    elif ("media_type" in col_updates and existing.get("media_type") == "CAROUSEL") or has_image_urls_update:
        col_updates["media_urls_json"] = None

    sets: list[str] = []
    params: list[Any] = []
    for k, v in col_updates.items():
        sets.append(f"{k} = ?")
        params.append(v)

    if col_updates.get("status") == "scheduled":
        sets.extend([
            "error_message = NULL",
            "next_retry_at_utc = NULL",
            "reminder_sent_at_utc = NULL",
            "retry_count = 0",
            "last_error_transient = 0",
        ])

    if not sets:
        return existing

    sets.append("updated_at_utc = ?")
    params.append(utc_now_iso())
    params.append(post_id)

    with connect_db(db_path) as conn:
        conn.execute(f"UPDATE posts SET {', '.join(sets)} WHERE id = ?;", params)

    updated = get_post(db_path, post_id)
    assert updated is not None
    return updated


def delete_post(db_path: Path, post_id: int) -> dict[str, Any]:
    """Delete a post unless it is actively publishing."""
    existing = get_post(db_path, post_id)
    if not existing:
        raise KeyError("Post não encontrado.")
    if existing["status"] == "publishing":
        raise ValueError("Post em publicação ativa não pode ser excluído.")
    with connect_db(db_path) as conn:
        conn.execute("DELETE FROM posts WHERE id = ?;", (post_id,))
    return existing


def bulk_update_status(
    db_path: Path,
    *,
    target_status: str,
    post_ids: list[int] | None = None,
    platform: str | None = None,
    cut_id_prefix: str | None = None,
    current_status: str | None = None,
) -> dict[str, Any]:
    """Atomically pause or resume multiple non-published posts matching provided filters."""
    tgt = str(target_status or "").strip().lower()
    if tgt not in ("scheduled", "paused"):
        raise ValueError(f"target_status inválido: {target_status}. Use 'scheduled' ou 'paused'.")

    clean_ids = [int(pid) for pid in (post_ids or []) if pid is not None]
    plat = _normalize_platform(platform) if platform and platform.strip().lower() != "all" else None
    prefix = (cut_id_prefix or "").strip()
    if not clean_ids and not plat and not prefix:
        raise ValueError("Informe ao menos um filtro (post_ids, platform ou cut_id_prefix).")

    cur_st = current_status.strip().lower() if current_status and current_status.strip().lower() != "all" else None
    if cur_st is not None and cur_st not in VALID_STATUSES:
        raise ValueError(f"current_status inválido: {current_status}")

    clauses = (
        ["status NOT IN ('published', 'publishing')"]
        if cur_st == "reminder_sent"
        else ["status NOT IN ('published', 'publishing', 'reminder_sent')"]
    )
    params: list[Any] = []
    if clean_ids:
        placeholders = ", ".join("?" for _ in clean_ids)
        clauses.append(f"id IN ({placeholders})")
        params.extend(clean_ids)
    if plat:
        clauses.append("platform = ?")
        params.append(plat)
    if prefix:
        clauses.append("cut_id LIKE ?")
        params.append(f"{prefix}%")
    if cur_st is not None:
        clauses.append("status = ?")
        params.append(cur_st)

    where_sql = " AND ".join(clauses)
    now_iso = utc_now_iso()

    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            rows = conn.execute(f"SELECT id FROM posts WHERE {where_sql};", params).fetchall()
            matched_ids = [int(r["id"]) for r in rows]
            if matched_ids:
                id_ph = ", ".join("?" for _ in matched_ids)
                if tgt == "scheduled":
                    conn.execute(
                        f"""
                        UPDATE posts
                           SET status = 'scheduled',
                               error_message = NULL,
                               next_retry_at_utc = NULL,
                               reminder_sent_at_utc = NULL,
                               retry_count = 0,
                               last_error_transient = 0,
                               updated_at_utc = ?
                         WHERE id IN ({id_ph});
                        """,
                        (now_iso, *matched_ids),
                    )
                else:
                    conn.execute(
                        f"""
                        UPDATE posts
                           SET status = 'paused',
                               updated_at_utc = ?
                         WHERE id IN ({id_ph});
                        """,
                        (now_iso, *matched_ids),
                    )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    return {
        "updated_count": len(matched_ids),
        "updated_ids": matched_ids,
        "target_status": tgt,
    }


def _shift_utc_iso(raw_iso: str, delta: timedelta) -> str:
    dt = datetime.fromisoformat(raw_iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt + delta).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def shift_schedule(
    db_path: Path,
    *,
    delta_hours: float,
    post_ids: list[int] | None = None,
    platform: str | None = None,
    cut_id_prefix: str | None = None,
    from_utc: str | None = None,
) -> dict[str, Any]:
    """Shift due_at_utc (and next_retry_at_utc) by delta_hours for scheduled/retrying/paused rows."""
    hours = float(delta_hours)
    if hours == 0 or hours < -8760 or hours > 8760:
        raise ValueError("delta_hours deve ser diferente de 0 e estar entre -8760 e +8760 horas.")

    clean_ids = [int(pid) for pid in (post_ids or []) if pid is not None]
    plat = _normalize_platform(platform) if platform and platform.strip().lower() != "all" else None
    prefix = (cut_id_prefix or "").strip()
    norm_from = parse_to_utc_iso(from_utc) if from_utc else None
    if not clean_ids and not plat and not prefix and not norm_from:
        raise ValueError("Informe ao menos um filtro (post_ids, platform, cut_id_prefix ou from_utc).")

    clauses = ["status IN ('scheduled', 'retrying', 'paused')", "due_at_utc IS NOT NULL"]
    params: list[Any] = []
    if clean_ids:
        placeholders = ", ".join("?" for _ in clean_ids)
        clauses.append(f"id IN ({placeholders})")
        params.extend(clean_ids)
    if plat:
        clauses.append("platform = ?")
        params.append(plat)
    if prefix:
        clauses.append("cut_id LIKE ?")
        params.append(f"{prefix}%")
    if norm_from:
        clauses.append("due_at_utc >= ?")
        params.append(norm_from)

    where_sql = " AND ".join(clauses)
    delta = timedelta(hours=hours)
    now_iso = utc_now_iso()
    changed: list[dict[str, Any]] = []

    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            rows = conn.execute(
                f"SELECT id, cut_id, platform, title, due_at_utc, next_retry_at_utc FROM posts WHERE {where_sql} ORDER BY due_at_utc ASC, id ASC;",
                params,
            ).fetchall()
            for r in rows:
                old_due = str(r["due_at_utc"])
                new_due = _shift_utc_iso(old_due, delta)
                old_retry = r["next_retry_at_utc"]
                new_retry = _shift_utc_iso(str(old_retry), delta) if old_retry else None
                conn.execute(
                    """
                    UPDATE posts
                       SET due_at_utc = ?,
                           next_retry_at_utc = ?,
                           updated_at_utc = ?
                     WHERE id = ?;
                    """,
                    (new_due, new_retry, now_iso, int(r["id"])),
                )
                changed.append(
                    {
                        "id": int(r["id"]),
                        "cut_id": str(r["cut_id"]),
                        "platform": str(r["platform"]),
                        "title": str(r["title"]),
                        "old_due_at_utc": old_due,
                        "old_due_at_brt": utc_iso_to_brt_label(old_due),
                        "new_due_at_utc": new_due,
                        "new_due_at_brt": utc_iso_to_brt_label(new_due),
                    }
                )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    return {
        "shifted_count": len(changed),
        "delta_hours": hours,
        "posts": changed,
    }


def get_due_post_ids(db_path: Path, now_utc_iso: str | None = None) -> list[int]:
    """Return IDs of due 'scheduled' or 'retrying' posts ready to publish."""
    cutoff = now_utc_iso or utc_now_iso()
    with connect_db(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id FROM posts
             WHERE (
                    status = 'scheduled'
                AND due_at_utc IS NOT NULL
                AND due_at_utc <= ?
             )
             OR (
                    status = 'retrying'
                AND next_retry_at_utc IS NOT NULL
                AND next_retry_at_utc <= ?
             )
             ORDER BY COALESCE(next_retry_at_utc, due_at_utc) ASC, id ASC;
            """,
            (cutoff, cutoff),
        ).fetchall()
        return [int(r["id"]) for r in rows]


def claim_post_for_publish(
    db_path: Path,
    post_id: int,
    allowed_statuses: tuple[str, ...] = ("scheduled", "retrying"),
) -> dict[str, Any] | None:
    """Atomically transition post from allowed_statuses -> 'publishing'. Returns post dict if claimed."""
    placeholders = ", ".join("?" for _ in allowed_statuses)
    now_iso = utc_now_iso()
    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        cur = conn.execute(
            f"""
            UPDATE posts
               SET status = 'publishing',
                   error_message = NULL,
                   updated_at_utc = ?
             WHERE id = ?
               AND status IN ({placeholders});
            """,
            (now_iso, post_id, *allowed_statuses),
        )
        if cur.rowcount != 1:
            conn.execute("ROLLBACK;")
            return None
        row = conn.execute("SELECT * FROM posts WHERE id = ?;", (post_id,)).fetchone()
        conn.execute("COMMIT;")
        return _serialize_row(row)


def mark_published(
    db_path: Path,
    post_id: int,
    remote_post_id: str,
    permalink: str,
    published_at_utc: str | None = None,
) -> dict[str, Any] | None:
    """Mark a claimed post as published with remote social metadata."""
    now_iso = utc_now_iso()
    pub_iso = parse_to_utc_iso(published_at_utc) if published_at_utc else now_iso
    with connect_db(db_path) as conn:
        conn.execute(
            """
            UPDATE posts
               SET status = 'published',
                   remote_post_id = ?,
                   permalink = ?,
                   published_at_utc = ?,
                   next_retry_at_utc = NULL,
                   error_message = NULL,
                   last_error_transient = 0,
                   updated_at_utc = ?
             WHERE id = ?;
            """,
            (remote_post_id, permalink, pub_iso, now_iso, post_id),
        )
    return get_post(db_path, post_id)


def mark_reminder_sent(
    db_path: Path,
    post_id: int,
    reminder_sent_at_utc: str | None = None,
) -> dict[str, Any] | None:
    """Mark a claimed manual-delivery post as 'reminder_sent' without marking it published."""
    now_iso = utc_now_iso()
    rem_iso = parse_to_utc_iso(reminder_sent_at_utc) if reminder_sent_at_utc else now_iso
    with connect_db(db_path) as conn:
        conn.execute(
            """
            UPDATE posts
               SET status = 'reminder_sent',
                   reminder_sent_at_utc = ?,
                   next_retry_at_utc = NULL,
                   error_message = NULL,
                   last_error_transient = 0,
                   updated_at_utc = ?
             WHERE id = ?;
            """,
            (rem_iso, now_iso, post_id),
        )
    return get_post(db_path, post_id)


def confirm_manual_posted(
    db_path: Path,
    post_id: int,
    permalink: str | None = None,
    published_at_utc: str | None = None,
) -> dict[str, Any]:
    """Confirm a manual-delivery post (e.g. Kwai) has been posted by transitioning it to 'published'."""
    existing = get_post(db_path, post_id)
    if existing is None:
        raise KeyError("Post não encontrado.")
    if existing["status"] == "published":
        raise RuntimeError("Post já está marcado como publicado.")
    if existing["status"] == "publishing":
        raise RuntimeError("Post está em processamento no momento.")
    if existing.get("delivery_mode") != "manual" and existing["status"] != "reminder_sent":
        raise ValueError("Confirmação manual permitida apenas para posts em modo manual (ex: Kwai).")

    clean_permalink = (str(permalink).strip() if permalink is not None else "") or None
    if clean_permalink and not clean_permalink.startswith("https://"):
        raise ValueError("Permalink opcional deve começar com https://")

    now_iso = utc_now_iso()
    pub_iso = parse_to_utc_iso(published_at_utc) if published_at_utc else now_iso
    remote_id = existing.get("remote_post_id") or f"manual_{post_id}"
    with connect_db(db_path) as conn:
        conn.execute(
            """
            UPDATE posts
               SET status = 'published',
                   remote_post_id = ?,
                   permalink = ?,
                   published_at_utc = ?,
                   next_retry_at_utc = NULL,
                   error_message = NULL,
                   last_error_transient = 0,
                   updated_at_utc = ?
             WHERE id = ?;
            """,
            (remote_id, clean_permalink, pub_iso, now_iso, post_id),
        )
    updated = get_post(db_path, post_id)
    assert updated is not None
    return updated


def mark_retrying(
    db_path: Path,
    post_id: int,
    error_message: str,
    next_retry_at_utc: str,
) -> dict[str, Any] | None:
    """Schedule automatic retry for a claimed post after a transient failure."""
    now_iso = utc_now_iso()
    norm_next = parse_to_utc_iso(next_retry_at_utc)
    with connect_db(db_path) as conn:
        conn.execute(
            """
            UPDATE posts
               SET status = 'retrying',
                   error_message = ?,
                   next_retry_at_utc = ?,
                   retry_count = retry_count + 1,
                   last_error_transient = 1,
                   updated_at_utc = ?
             WHERE id = ?;
            """,
            (error_message[:1000], norm_next, now_iso, post_id),
        )
    return get_post(db_path, post_id)


def mark_failed(
    db_path: Path,
    post_id: int,
    error_message: str,
    transient: bool = False,
) -> dict[str, Any] | None:
    """Mark a claimed post as failed, incrementing retry_count."""
    now_iso = utc_now_iso()
    with connect_db(db_path) as conn:
        conn.execute(
            """
            UPDATE posts
               SET status = 'failed',
                   next_retry_at_utc = NULL,
                   error_message = ?,
                   retry_count = retry_count + 1,
                   last_error_transient = ?,
                   updated_at_utc = ?
             WHERE id = ?;
            """,
            (error_message[:1000], 1 if transient else 0, now_iso, post_id),
        )
    return get_post(db_path, post_id)


def batch_upsert_posts(
    db_path: Path,
    items: list[dict[str, Any]],
    *,
    allow_import_published: bool = False,
    overwrite_scheduled: bool = False,
) -> dict[str, Any]:
    """Import/upsert a batch of posts keyed by (cut_id, platform) without touching published items."""
    inserted = 0
    updated = 0
    skipped_published = 0
    skipped_existing = 0
    now_iso = utc_now_iso()

    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for raw in items:
                cut_id = str(raw.get("cut_id") or raw.get("id") or "").strip()
                if not cut_id:
                    raise ValueError("Item sem cut_id/id no lote.")
                plat = _normalize_platform(raw.get("platform") or "threads")

                existing = conn.execute(
                    "SELECT * FROM posts WHERE cut_id = ? AND platform = ?;",
                    (cut_id, plat),
                ).fetchone()
                if existing is not None:
                    if existing["status"] in ("published", "publishing"):
                        skipped_published += 1
                        continue
                    if not overwrite_scheduled:
                        skipped_existing += 1
                        continue
                    due_utc = parse_to_utc_iso(raw.get("due_at_utc") or raw.get("due_at_brt"))
                    norm_urls = _normalize_image_urls(raw.get("image_urls"))
                    raw_mtype = str(raw.get("media_type") or "").upper()
                    if not raw_mtype:
                        if raw.get("video_url"):
                            raw_mtype = "VIDEO"
                        elif len(norm_urls) >= CAROUSEL_MIN_ITEMS:
                            raw_mtype = "CAROUSEL"
                        elif raw.get("image_url"):
                            raw_mtype = "IMAGE"
                        else:
                            raw_mtype = "TEXT"
                    _, upd_mtype = _validate_post_fields(
                        platform=plat,
                        media_type=raw_mtype,
                        video_url=raw.get("video_url"),
                        image_url=raw.get("image_url"),
                        image_urls=norm_urls,
                        caption=str(raw.get("caption") or ""),
                        status=str(existing["status"]),
                    )
                    vid_val = None if upd_mtype == "CAROUSEL" else (raw.get("video_url") or None)
                    img_val = norm_urls[0] if upd_mtype == "CAROUSEL" else (raw.get("image_url") or None)
                    urls_json = json.dumps(norm_urls, ensure_ascii=False) if upd_mtype == "CAROUSEL" else None
                    conn.execute(
                        """
                        UPDATE posts
                           SET title = ?,
                               caption = ?,
                               media_type = ?,
                               video_url = ?,
                               image_url = ?,
                               media_urls_json = ?,
                               cover_url = ?,
                               share_to_feed = ?,
                               delivery_mode = ?,
                               due_at_utc = ?,
                               updated_at_utc = ?
                         WHERE id = ?;
                        """,
                        (
                            str(raw.get("title") or cut_id).strip(),
                            str(raw.get("caption") or "").strip(),
                            upd_mtype,
                            vid_val,
                            img_val,
                            urls_json,
                            raw.get("cover_url") or None,
                            1 if raw.get("share_to_feed", True) else 0,
                            delivery_mode_for_platform(plat),
                            due_utc,
                            now_iso,
                            existing["id"],
                        ),
                    )
                    updated += 1
                    continue

                item_status = str(raw.get("status") or "scheduled").strip().lower()
                due_utc = parse_to_utc_iso(raw.get("due_at_utc") or raw.get("due_at_brt"))
                pub_utc = None
                remote_id = None
                permalink = None

                if item_status == "published" and allow_import_published:
                    pub_utc = parse_to_utc_iso(raw.get("published_at") or raw.get("published_at_utc")) or now_iso
                    remote_id = raw.get("threads_post_id") or raw.get("remote_post_id")
                    permalink = raw.get("permalink")
                else:
                    if item_status not in ("scheduled", "paused"):
                        item_status = "scheduled"

                norm_urls = _normalize_image_urls(raw.get("image_urls"))
                media_type = str(raw.get("media_type") or "").upper()
                if not media_type:
                    if raw.get("video_url"):
                        media_type = "VIDEO"
                    elif len(norm_urls) >= CAROUSEL_MIN_ITEMS:
                        media_type = "CAROUSEL"
                    elif raw.get("image_url"):
                        media_type = "IMAGE"
                    else:
                        media_type = "TEXT"

                _, media_type = _validate_post_fields(
                    platform=plat,
                    media_type=media_type,
                    video_url=raw.get("video_url"),
                    image_url=raw.get("image_url"),
                    image_urls=norm_urls,
                    caption=str(raw.get("caption") or ""),
                    status=item_status,
                )

                vid_val = None if media_type == "CAROUSEL" else (raw.get("video_url") or None)
                img_val = norm_urls[0] if media_type == "CAROUSEL" else (raw.get("image_url") or None)
                urls_json = json.dumps(norm_urls, ensure_ascii=False) if media_type == "CAROUSEL" else None

                conn.execute(
                    """
                    INSERT INTO posts (
                        cut_id, platform, title, caption, media_type, video_url, image_url,
                        media_urls_json, cover_url, share_to_feed, delivery_mode, status, due_at_utc, published_at_utc,
                        remote_post_id, permalink, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        cut_id,
                        plat,
                        str(raw.get("title") or cut_id).strip(),
                        str(raw.get("caption") or "").strip(),
                        media_type,
                        vid_val,
                        img_val,
                        urls_json,
                        raw.get("cover_url") or None,
                        1 if raw.get("share_to_feed", True) else 0,
                        delivery_mode_for_platform(plat),
                        item_status,
                        due_utc,
                        pub_utc,
                        remote_id,
                        permalink,
                        now_iso,
                        now_iso,
                    ),
                )
                inserted += 1
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped_published": skipped_published,
        "skipped_existing": skipped_existing,
        "total_received": len(items),
    }


def get_app_settings(db_path: Path) -> dict[str, Any]:
    """Read all key/value JSON entries from app_settings."""
    with connect_db(db_path) as conn:
        rows = conn.execute("SELECT key, value_json FROM app_settings;").fetchall()
        out: dict[str, Any] = {}
        for r in rows:
            try:
                out[str(r["key"])] = json.loads(r["value_json"])
            except Exception:
                out[str(r["key"])] = r["value_json"]
        return out


def set_app_settings(db_path: Path, updates: dict[str, Any]) -> dict[str, Any]:
    """Upsert JSON settings atomically and return full settings map."""
    now_iso = utc_now_iso()
    with connect_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for k, v in updates.items():
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value_json, updated_at_utc)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at_utc = excluded.updated_at_utc;
                    """,
                    (str(k), json.dumps(v, ensure_ascii=False), now_iso),
                )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    return get_app_settings(db_path)


def _extract_row_cloudinary_urls(row_dict: dict[str, Any], marker: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    candidates: list[str] = [
        str(row_dict.get("video_url") or ""),
        str(row_dict.get("image_url") or ""),
        str(row_dict.get("cover_url") or ""),
        *_parse_stored_image_urls(row_dict.get("media_urls_json")),
    ]
    for raw in candidates:
        u = raw.strip()
        if u and marker in u and u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def find_cloudinary_cleanup_candidates(
    db_path: Path,
    cloud_name: str,
    min_age_days: int = 30,
) -> list[dict[str, Any]]:
    """Return Cloudinary URLs whose referencing posts are ALL published for at least min_age_days."""
    if not cloud_name:
        return []
    marker = f"res.cloudinary.com/{cloud_name}/"
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=max(0, int(min_age_days)))
    cutoff_iso = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    cleaned_raw = get_app_settings(db_path).get("cleaned_cloudinary_urls") or []
    cleaned_set = {str(u).strip() for u in cleaned_raw if str(u or "").strip()}

    with connect_db(db_path) as conn:
        rows = conn.execute(
            "SELECT cut_id, platform, title, status, published_at_utc, video_url, image_url, media_urls_json, cover_url, media_cleaned_at_utc FROM posts;"
        ).fetchall()

    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        d = dict(r)
        for u in _extract_row_cloudinary_urls(d, marker):
            grouped.setdefault(u, []).append(d)

    candidates: list[dict[str, Any]] = []
    for url, refs in grouped.items():
        if url in cleaned_set:
            continue
        if not any(not r.get("media_cleaned_at_utc") for r in refs):
            continue
        if not all(r.get("status") == "published" and r.get("published_at_utc") for r in refs):
            continue
        latest_pub = max(str(r["published_at_utc"]) for r in refs)
        if latest_pub > cutoff_iso:
            continue
        candidates.append(
            {
                "url": url,
                "cut_ids": sorted({str(r["cut_id"]) for r in refs}),
                "platforms": sorted({str(r["platform"]) for r in refs}),
                "titles": sorted({str(r["title"]) for r in refs}),
                "last_published_at_utc": latest_pub,
                "last_published_at_brt": utc_iso_to_brt_label(latest_pub),
            }
        )

    candidates.sort(key=lambda c: c["last_published_at_utc"])
    return candidates


def mark_media_cleaned(db_path: Path, urls: list[str]) -> int:
    """Record cleaned URLs and stamp media_cleaned_at_utc on rows once all their Cloudinary URLs are cleaned."""
    clean_urls = [u.strip() for u in urls if u and u.strip()]
    if not clean_urls:
        return 0
    clean_set = set(clean_urls)

    existing_cleaned = get_app_settings(db_path).get("cleaned_cloudinary_urls") or []
    merged_list = list(
        dict.fromkeys([*(str(u).strip() for u in existing_cleaned if str(u or "").strip()), *clean_urls])
    )
    set_app_settings(db_path, {"cleaned_cloudinary_urls": merged_list})
    combined_cleaned = set(merged_list)

    now_iso = utc_now_iso()
    with connect_db(db_path) as conn:
        rows = conn.execute(
            "SELECT id, video_url, image_url, media_urls_json, cover_url FROM posts WHERE media_cleaned_at_utc IS NULL;"
        ).fetchall()
        ids_to_mark: list[int] = []
        for r in rows:
            row_urls = _extract_row_cloudinary_urls(dict(r), "res.cloudinary.com/")
            if not row_urls:
                continue
            if any(u in clean_set for u in row_urls) and all(u in combined_cleaned for u in row_urls):
                ids_to_mark.append(int(r["id"]))

        if not ids_to_mark:
            return 0

        placeholders = ", ".join("?" for _ in ids_to_mark)
        cur = conn.execute(
            f"""
            UPDATE posts
               SET media_cleaned_at_utc = ?,
                   updated_at_utc = ?
             WHERE id IN ({placeholders});
            """,
            (now_iso, now_iso, *ids_to_mark),
        )
        return int(cur.rowcount)
