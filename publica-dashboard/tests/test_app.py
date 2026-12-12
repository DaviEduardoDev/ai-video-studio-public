"""Unit and integration tests for Bear Pixel Publica Dashboard v2."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import time

from fastapi.testclient import TestClient

from app import auth, buffer_client, cloudinary_client, db, meta_client, notifier, threads_client
from app.config import Settings
from app.main import create_app
from app.meta_client import MetaApiError
from app.worker import PublisherWorker


def _make_settings(
    tmp_path: Path,
    password: str = "SenhaForte@2026",
    *,
    with_evolution: bool = False,
    with_cloudinary_secrets: bool = False,
    with_buffer: bool = False,
) -> Settings:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    tokens_path = data_dir / "meta_tokens.json"
    tokens_path.write_text(
        json.dumps(
            {
                "threads_user_id": "29160634150296110",
                "threads_username": "bearpixelbr",
                "threads_access_token": "tok_test_initial",
                "threads_token_expires_at": int(time.time() + 40 * 86400),
                "fb_page_id": "1417058694832841",
                "fb_page_name": "Bear Pixel",
                "fb_page_access_token": "fb_tok_test",
                "ig_user_id": "17841459405620500",
                "ig_username": "bearpixelbr",
                "graph_api_version": "v22.0",
            }
        ),
        encoding="utf-8",
    )
    return Settings(
        data_dir=data_dir,
        db_path=data_dir / "publisher.db",
        tokens_path=tokens_path,
        admin_password_hash=auth.hash_password(password),
        session_secret="0123456789abcdef" * 4,
        api_key="fedcba9876543210" * 4,
        worker_interval_sec=60,
        token_refresh_threshold_days=15,
        cookie_secure=False,
        cloudinary_cloud_name="demo_cloud",
        cloudinary_upload_preset="preset_test",
        default_username="bearpixelbr",
        cloudinary_api_key="cld_key_123" if with_cloudinary_secrets else "",
        cloudinary_api_secret="cld_sec_456" if with_cloudinary_secrets else "",
        evolution_api_url="http://evolution-api:8080" if with_evolution else "",
        evolution_api_key="evo_key_abc" if with_evolution else "",
        evolution_instance="default",
        whatsapp_notify_number="5511999999999" if with_evolution else "",
        default_max_retries=2,
        retry_backoff_seconds=(60, 180),
        buffer_access_token="buf_tok_test" if with_buffer else "",
        buffer_org_id="org_123" if with_buffer else "",
        buffer_tiktok_channel_id="ch_tk_123" if with_buffer else "",
    )


def test_auth_login_rate_limit_and_api_key(tmp_path: Path) -> None:
    auth.login_limiter._attempts.clear()
    settings = _make_settings(tmp_path)
    app = create_app(settings, start_worker=False)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/posts").status_code == 401
        assert client.get("/api/auth/me").json()["authenticated"] is False

        api_res = client.get("/api/posts", headers={"X-API-Key": settings.api_key})
        assert api_res.status_code == 200
        assert api_res.json()["posts"] == []

        for _ in range(5):
            r = client.post("/api/auth/login", json={"password": "wrong"})
            assert r.status_code == 401
        blocked = client.post("/api/auth/login", json={"password": "SenhaForte@2026"})
        assert blocked.status_code == 429

        auth.login_limiter._attempts.clear()
        ok = client.post("/api/auth/login", json={"password": "SenhaForte@2026"})
        assert ok.status_code == 200
        assert client.get("/api/posts").status_code == 200

        client.post("/api/auth/logout")
        assert client.get("/api/posts").status_code == 401


def test_atomic_claim_and_batch_upsert_preserves_published(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    db.init_db(settings.db_path)

    summary = db.batch_upsert_posts(
        settings.db_path,
        [
            {
                "id": "zelda_01",
                "title": "Zelda 01",
                "caption": "Cap 1",
                "video_url": "https://res.cloudinary.com/demo/video/upload/z.mp4",
                "status": "published",
                "published_at": "2026-11-29T05:16:15Z",
                "threads_post_id": "18040502018847257",
                "permalink": "https://www.threads.com/@bearpixelbr/post/DgUDoWLxvrr",
            },
            {
                "id": "gba_02",
                "title": "V-Rally 3",
                "caption": "Cap 2",
                "video_url": "https://res.cloudinary.com/demo/video/upload/g.mp4",
                "status": "scheduled",
                "due_at_utc": "2026-12-03T22:00:00Z",
            },
        ],
        allow_import_published=True,
    )
    assert summary["inserted"] == 2

    res2 = db.batch_upsert_posts(
        settings.db_path,
        [
            {
                "id": "zelda_01",
                "title": "Zelda Alterado",
                "caption": "Cap alterado",
                "video_url": "https://res.cloudinary.com/demo/video/upload/z2.mp4",
                "status": "scheduled",
                "due_at_utc": "2026-12-20T22:00:00Z",
            },
            {
                "id": "gta5_short_01",
                "title": "GTA5 S01",
                "caption": "Cap GTA5",
                "video_url": "https://res.cloudinary.com/demo/video/upload/gta5.mp4",
                "status": "scheduled",
                "due_at_utc": "2026-12-17T22:00:00Z",
            },
        ],
        overwrite_scheduled=True,
    )
    assert res2["skipped_published"] == 1
    assert res2["inserted"] == 1
    z1 = db.get_post_by_cut_id(settings.db_path, "zelda_01")
    assert z1 is not None and z1["status"] == "published" and z1["title"] == "Zelda 01"

    g2 = db.get_post_by_cut_id(settings.db_path, "gba_02")
    assert g2 is not None
    c1 = db.claim_post_for_publish(settings.db_path, g2["id"], allowed_statuses=("scheduled",))
    c2 = db.claim_post_for_publish(settings.db_path, g2["id"], allowed_statuses=("scheduled",))
    assert c1 is not None and c1["status"] == "publishing"
    assert c2 is None

    recovered = db.recover_stale_publishing(settings.db_path)
    assert recovered == 1
    g2_after = db.get_post(settings.db_path, g2["id"])
    assert g2_after is not None and g2_after["status"] == "failed"


def test_worker_publishes_due_and_handles_failure(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    db.init_db(settings.db_path)

    past_due = (datetime.now(timezone.utc) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    future_due = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")

    p_due = db.create_post(
        settings.db_path,
        cut_id="due_01",
        title="Due Post",
        caption="Texto due",
        video_url="https://res.cloudinary.com/demo/video/upload/due.mp4",
        due_at_utc=past_due,
    )
    p_fail = db.create_post(
        settings.db_path,
        cut_id="fail_01",
        title="Fail Post",
        caption="Texto fail",
        video_url="https://res.cloudinary.com/demo/video/upload/fail.mp4",
        due_at_utc=past_due,
    )
    p_future = db.create_post(
        settings.db_path,
        cut_id="future_01",
        title="Future Post",
        caption="Texto future",
        video_url="https://res.cloudinary.com/demo/video/upload/fut.mp4",
        due_at_utc=future_due,
    )

    def fake_publish(tokens_path: Path, *, text: str, **kwargs):
        if "fail" in text:
            raise threads_client.ThreadsApiError("Erro simulado Threads")
        return {
            "id": "999888777",
            "permalink": "https://www.threads.com/@bearpixelbr/post/999888777",
            "published_at_utc": "2026-12-03T16:00:00Z",
        }

    monkeypatch.setattr(threads_client, "publish_thread", fake_publish)

    worker = PublisherWorker(settings)
    pub_count = asyncio.run(worker.run_tick())
    assert pub_count == 1

    r_due = db.get_post(settings.db_path, p_due["id"])
    r_fail = db.get_post(settings.db_path, p_fail["id"])
    r_fut = db.get_post(settings.db_path, p_future["id"])
    assert r_due is not None and r_due["status"] == "published" and r_due["remote_post_id"] == "999888777"
    assert r_fail is not None and r_fail["status"] == "failed" and r_fail["retry_count"] == 1
    assert r_fut is not None and r_fut["status"] == "scheduled"


def test_token_auto_refresh_threshold(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    db.init_db(settings.db_path)

    called = {"n": 0}

    def fake_refresh(tokens_path: Path):
        called["n"] += 1
        return {"refreshed": True, "token_expires_at_utc": "2027-02-01T00:00:00Z", "days_remaining": 60.0}

    monkeypatch.setattr(meta_client, "refresh_threads_token", fake_refresh)
    monkeypatch.setattr(threads_client, "refresh_threads_token", fake_refresh)
    worker = PublisherWorker(settings)

    assert asyncio.run(worker.maybe_refresh_token(force=False)) is False
    assert called["n"] == 0

    cfg = threads_client.load_tokens(settings.tokens_path)
    cfg["threads_token_expires_at"] = int(time.time() + 5 * 86400)
    threads_client.save_tokens(settings.tokens_path, cfg)
    worker._last_token_refresh_check = 0.0

    assert asyncio.run(worker.maybe_refresh_token(force=False)) is True
    assert called["n"] == 1


def test_v1_to_v2_migration_preserves_data_and_allows_multi_platform(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    # Create legacy v1 schema with cut_id TEXT UNIQUE and fewer columns
    conn = sqlite3.connect(str(settings.db_path))
    conn.executescript(
        """
        CREATE TABLE posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cut_id TEXT UNIQUE NOT NULL,
            platform TEXT NOT NULL DEFAULT 'threads',
            title TEXT NOT NULL,
            caption TEXT NOT NULL,
            media_type TEXT NOT NULL DEFAULT 'VIDEO',
            video_url TEXT,
            image_url TEXT,
            status TEXT NOT NULL DEFAULT 'scheduled',
            due_at_utc TEXT,
            published_at_utc TEXT,
            remote_post_id TEXT,
            permalink TEXT,
            error_message TEXT,
            retry_count INTEGER NOT NULL DEFAULT 0,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        );
        INSERT INTO posts (cut_id, platform, title, caption, video_url, status, published_at_utc, remote_post_id, permalink, created_at_utc, updated_at_utc)
        VALUES ('gba_02', 'threads', 'V-Rally 3', 'Texto original', 'https://res.cloudinary.com/demo_cloud/video/upload/v1/gba.mp4', 'published', '2026-12-03T22:01:08Z', '18027695699931984', 'https://www.threads.com/@bearpixelbr/post/DggJwd6Bo3X', '2026-12-01T00:00:00Z', '2026-12-03T22:01:08Z');
        """
    )
    conn.close()

    # Running init_db must migrate v1 -> v2 transparently
    db.init_db(settings.db_path)
    existing = db.get_post_by_cut_id(settings.db_path, "gba_02", platform="threads")
    assert existing is not None
    assert existing["id"] == 1
    assert existing["status"] == "published"
    assert existing["permalink"] == "https://www.threads.com/@bearpixelbr/post/DggJwd6Bo3X"

    # Now same cut_id can also be created for instagram & facebook
    ig = db.create_post(
        settings.db_path,
        cut_id="gba_02",
        platform="instagram",
        title="V-Rally 3",
        caption="Texto IG",
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/gba.mp4",
        cover_url="https://res.cloudinary.com/demo_cloud/image/upload/v1/gba_cover.png",
        due_at_utc="2026-12-10T22:00:00Z",
    )
    fb = db.create_post(
        settings.db_path,
        cut_id="gba_02",
        platform="facebook",
        title="V-Rally 3",
        caption="Texto FB",
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/gba.mp4",
        due_at_utc="2026-12-10T22:02:00Z",
    )
    assert ig["platform"] == "instagram" and fb["platform"] == "facebook"
    counts = db.get_counts(settings.db_path)
    assert counts["published"] == 1 and counts["scheduled"] == 2
    assert counts["by_platform"]["threads"]["published"] == 1
    assert counts["by_platform"]["instagram"]["scheduled"] == 1


def test_multi_post_create_and_validations(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}

    with TestClient(app) as client:
        # Reject Threads caption > 500 chars
        too_long = "x" * 505
        r_bad = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "ep07_01",
                "title": "Ep 07 Cut 1",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/ep07.mp4",
                "targets": [
                    {"platform": "threads", "caption": too_long, "due_at_utc": "2026-12-23T22:00:00Z"},
                    {"platform": "instagram", "caption": too_long, "due_at_utc": "2026-12-23T22:02:00Z"},
                ],
            },
        )
        assert r_bad.status_code == 400
        assert db.list_posts(settings.db_path) == []  # Atomic rollback!

        # Reject Instagram TEXT-only
        r_ig_txt = client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "txt_01",
                "platform": "instagram",
                "title": "Text IG",
                "caption": "Teste",
                "media_type": "TEXT",
            },
        )
        assert r_ig_txt.status_code == 400

        # Valid 3-network multi create
        r_ok = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "ep07_01",
                "title": "Ep 07 Cut 1",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/ep07.mp4",
                "cover_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/ep07_cover.png",
                "share_to_feed": True,
                "targets": [
                    {"platform": "threads", "caption": "Legenda Threads curta", "due_at_utc": "2026-12-23T22:00:00Z"},
                    {"platform": "instagram", "caption": "Legenda IG #retro", "due_at_utc": "2026-12-23T22:02:00Z"},
                    {"platform": "facebook", "caption": "Legenda FB #retro", "due_at_utc": "2026-12-23T22:04:00Z"},
                ],
            },
        )
        assert r_ok.status_code == 201
        assert len(r_ok.json()["posts"]) == 3

        ig_list = client.get("/api/posts?platform=instagram", headers=headers).json()["posts"]
        assert len(ig_list) == 1 and ig_list[0]["cut_id"] == "ep07_01"


def test_instagram_cover_normalization_and_facebook_reel_flow(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    calls: list[dict] = []

    def fake_meta_request(base_url, version, endpoint, *, method="GET", params=None, data=None, access_token=None, headers=None, timeout=40.0):
        calls.append({"base": base_url, "ep": endpoint, "method": method, "params": params, "data": data, "headers": headers})
        # IG Reel flow
        if endpoint.endswith("/media") and method == "POST":
            return {"id": "ig_container_1"}
        if endpoint == "ig_container_1":
            return {"status_code": "FINISHED"}
        if endpoint.endswith("/media_publish"):
            return {"id": "ig_media_99"}
        if endpoint == "ig_media_99":
            return {"id": "ig_media_99", "permalink": "https://www.instagram.com/reel/IG99/"}
        # FB Reel flow
        if endpoint.endswith("/video_reels") and (data or {}).get("upload_phase") == "start":
            return {"video_id": "fb_vid_1", "upload_url": "https://rupload.facebook.com/video-upload/v22.0/fb_vid_1"}
        if endpoint.startswith("https://rupload.facebook.com/"):
            return {"success": True}
        if endpoint.endswith("/video_reels") and (data or {}).get("upload_phase") == "finish":
            return {"success": True}
        if endpoint == "fb_vid_1":
            return {"id": "fb_vid_1", "permalink_url": "/reel/fb_vid_1/"}
        return {}

    monkeypatch.setattr(meta_client, "_meta_request", fake_meta_request)

    ig_res = meta_client.publish_instagram_reel(
        settings.tokens_path,
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/vid.mp4",
        caption="Reel IG",
        cover_url="https://res.cloudinary.com/demo_cloud/image/upload/v1/thumb.png",
    )
    assert ig_res["id"] == "ig_media_99"
    assert ig_res["permalink"] == "https://www.instagram.com/reel/IG99/"
    ig_create = next(c for c in calls if c["ep"].endswith("/media"))
    assert "f_jpg,q_auto/" in ig_create["data"]["cover_url"]
    assert ig_create["data"]["cover_url"].endswith(".jpg")

    fb_res = meta_client.publish_facebook_reel(
        settings.tokens_path,
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/vid.mp4",
        caption="Reel FB",
    )
    assert fb_res["id"] == "fb_vid_1"
    assert fb_res["permalink"] == "https://www.facebook.com/reel/fb_vid_1/"
    rupload_call = next(c for c in calls if c["ep"].startswith("https://rupload.facebook.com/"))
    assert rupload_call["headers"]["Authorization"] == "OAuth fb_tok_test"
    assert rupload_call["headers"]["file_url"] == "https://res.cloudinary.com/demo_cloud/video/upload/v1/vid.mp4"


def test_worker_retry_backoff_and_whatsapp_alerts(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path, with_evolution=True)
    db.init_db(settings.db_path)

    past_due = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    p_ig = db.create_post(
        settings.db_path,
        cut_id="ig_retry",
        platform="instagram",
        title="IG Retry Test",
        caption="Teste IG",
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/ig.mp4",
        due_at_utc=past_due,
        max_retries=2,
    )
    p_perm = db.create_post(
        settings.db_path,
        cut_id="fb_perm",
        platform="facebook",
        title="FB Perm Error",
        caption="Teste FB",
        video_url="https://res.cloudinary.com/demo_cloud/video/upload/v1/fb.mp4",
        due_at_utc=past_due,
        max_retries=2,
    )

    sent_wa: list[dict] = []

    class FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body
            self.content = json.dumps(body).encode()
            self.text = json.dumps(body)

        def json(self):
            return self._body

    class FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            sent_wa.append({"url": url, "json": json})
            # Simulate textMessage fallback on first call
            if len(sent_wa) == 1 and "text" in (json or {}):
                return FakeResp(400, {"message": "requires textMessage"})
            return FakeResp(200, {"key": {"id": "wa_msg_1"}})

    monkeypatch.setattr(notifier.httpx, "Client", FakeHttpClient)

    attempt = {"ig": 0}

    def fake_publish(tokens_path: Path, post: dict, **kwargs):
        if post["cut_id"] == "fb_perm":
            raise MetaApiError("Token sem permissão", status_code=400, error_code=10, transient=False)
        attempt["ig"] += 1
        if attempt["ig"] == 1:
            raise MetaApiError("Timeout temporário", status_code=503, transient=True)
        return {
            "id": "ig_ok_1",
            "permalink": "https://www.instagram.com/reel/OK1/",
            "published_at_utc": "2026-12-03T20:00:00Z",
        }

    monkeypatch.setattr(meta_client, "publish_post_to_platform", fake_publish)

    worker = PublisherWorker(settings)
    asyncio.run(worker.run_tick())

    ig_after_1 = db.get_post(settings.db_path, p_ig["id"])
    perm_after = db.get_post(settings.db_path, p_perm["id"])
    assert ig_after_1 is not None and ig_after_1["status"] == "retrying" and ig_after_1["retry_count"] == 1
    assert ig_after_1["next_retry_at_utc"] is not None
    assert perm_after is not None and perm_after["status"] == "failed" and perm_after["retry_count"] == 1
    # Only permanent failure triggered WA alert so far (2 HTTP calls because of fallback)
    assert any("fb_perm" in str(m["json"]) for m in sent_wa)
    assert not any("ig_retry" in str(m["json"]) for m in sent_wa)

    # Make ig_retry due right now and verify tick retries and succeeds + alerts success
    with db.connect_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE posts SET next_retry_at_utc = ? WHERE id = ?;",
            (past_due, p_ig["id"]),
        )
    pub2 = asyncio.run(worker.run_tick())
    assert pub2 == 1
    ig_after_2 = db.get_post(settings.db_path, p_ig["id"])
    assert ig_after_2 is not None and ig_after_2["status"] == "published"
    assert any("ig_retry" in str(m["json"]) and "OK1" in str(m["json"]) for m in sent_wa)


def test_social_overview_comments_and_reply(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}

    overview_calls = {"n": 0}

    monkeypatch.setattr(
        meta_client,
        "get_all_platform_status",
        lambda tp: {
            "threads": {"connected": True, "username": "bearpixelbr", "days_remaining": 50},
            "instagram": {"connected": True, "username": "bearpixelbr", "followers_count": 12, "media_count": 9},
            "facebook": {"connected": True, "name": "Bear Pixel", "followers_count": 7, "fan_count": 6},
        },
    )
    monkeypatch.setattr(meta_client, "list_threads", lambda tp, limit=12: [{"id": "th1", "text": "Post TH", "timestamp": "2026-12-03T22:01:02Z", "permalink": "https://threads.com/th1"}])
    monkeypatch.setattr(meta_client, "get_thread_insights", lambda tp, tid: {"views": 42, "likes": 3, "replies": 1, "reposts": 0, "quotes": 0})
    monkeypatch.setattr(meta_client, "list_instagram_media", lambda tp, limit=12: [])

    def fake_fb_list(tp, limit=12):
        overview_calls["n"] += 1
        return [{"id": "fb1", "description": "Reel FB", "created_time": "2026-12-03T22:02:39+0000", "permalink": "https://www.facebook.com/reel/fb1/", "views": 366}]

    monkeypatch.setattr(meta_client, "list_facebook_media", fake_fb_list)
    monkeypatch.setattr(meta_client, "get_facebook_video_counts", lambda tp, vid: {"likes": 5, "comments": 1})
    monkeypatch.setattr(meta_client, "list_instagram_comments", lambda tp, pid, limit=25: [{"id": "c_ig_1", "author": "gamer99", "text": "Top!", "replies": []}])
    monkeypatch.setattr(meta_client, "reply_instagram_comment", lambda tp, cid, msg: {"id": "rep_ig_1", "platform": "instagram"})

    with TestClient(app) as client:
        r1 = client.get("/api/social/overview?platform=all&limit=5", headers=headers)
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["cached"] is False
        assert len(d1["items"]) == 2
        assert overview_calls["n"] == 1

        # Second call hits cache
        r2 = client.get("/api/social/overview?platform=all&limit=5", headers=headers)
        assert r2.status_code == 200 and r2.json()["cached"] is True
        assert overview_calls["n"] == 1

        # Refresh bypasses cache
        r3 = client.get("/api/social/overview?platform=all&limit=5&refresh=true", headers=headers)
        assert r3.status_code == 200 and r3.json()["cached"] is False
        assert overview_calls["n"] == 2

        rc = client.get("/api/social/comments?platform=instagram&post_id=ig1", headers=headers)
        assert rc.status_code == 200 and rc.json()["comments"][0]["author"] == "gamer99"

        rr = client.post("/api/social/comments/reply", headers=headers, json={"platform": "instagram", "comment_id": "c_ig_1", "message": "Valeu!"})
        assert rr.status_code == 200 and rr.json()["replied"] is True


def test_cloudinary_cleanup_filters_shared_urls_and_destroys(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path, with_cloudinary_secrets=True)
    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}

    old_pub = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    shared_url = "https://res.cloudinary.com/demo_cloud/video/upload/v1764/shared_clip.mp4"
    old_only_url = "https://res.cloudinary.com/demo_cloud/video/upload/v1760/old_done.mp4"

    with TestClient(app) as client:
        # Shared URL: published on threads 45d ago, STILL scheduled on instagram -> must NOT be eligible
        p_sh_th = db.create_post(settings.db_path, cut_id="shared_1", platform="threads", title="Shared TH", caption="ok", video_url=shared_url, due_at_utc=old_pub)
        db.mark_published(settings.db_path, p_sh_th["id"], "r1", "https://threads.com/1", published_at_utc=old_pub)
        db.create_post(settings.db_path, cut_id="shared_1", platform="instagram", title="Shared IG", caption="ok", video_url=shared_url, due_at_utc="2026-12-25T22:00:00Z")

        # Old URL: published on threads & facebook > 45d ago -> ELIGIBLE
        p_old_th = db.create_post(settings.db_path, cut_id="old_1", platform="threads", title="Old TH", caption="ok", video_url=old_only_url, due_at_utc=old_pub)
        p_old_fb = db.create_post(settings.db_path, cut_id="old_1", platform="facebook", title="Old FB", caption="ok", video_url=old_only_url, due_at_utc=old_pub)
        db.mark_published(settings.db_path, p_old_th["id"], "r2", "https://threads.com/2", published_at_utc=old_pub)
        db.mark_published(settings.db_path, p_old_fb["id"], "r3", "https://fb.com/3", published_at_utc=old_pub)

        cands = client.get("/api/maintenance/cloudinary-candidates?min_age_days=30", headers=headers).json()["candidates"]
        urls = [c["url"] for c in cands]
        assert old_only_url in urls
        assert shared_url not in urls

        destroyed: list[tuple[str, str]] = []
        monkeypatch.setattr(
            cloudinary_client,
            "destroy_cloudinary_asset",
            lambda **kw: destroyed.append((kw["public_id"], kw["resource_type"])) or {"result": "ok", "public_id": kw["public_id"], "resource_type": kw["resource_type"]},
        )

        res = client.post("/api/maintenance/cloudinary-cleanup", headers=headers, json={"min_age_days": 30})
        assert res.status_code == 200
        assert destroyed == [("old_done", "video")]
        assert res.json()["rows_marked"] == 2

        # Must no longer appear after being marked cleaned
        cands2 = client.get("/api/maintenance/cloudinary-candidates?min_age_days=30", headers=headers).json()["candidates"]
        assert cands2 == []


def test_password_rotation_and_pwa_routes(tmp_path: Path) -> None:
    auth.login_limiter._attempts.clear()
    settings = _make_settings(tmp_path, password="OldPassword@123")
    app = create_app(settings, start_worker=False)

    with TestClient(app) as client:
        assert client.head("/").status_code == 200
        assert client.get("/favicon.ico").status_code == 200
        assert client.get("/manifest.json").status_code == 200
        sw = client.get("/sw.js")
        assert sw.status_code == 200 and sw.headers.get("Service-Worker-Allowed") == "/"

        assert client.post("/api/auth/login", json={"password": "OldPassword@123"}).status_code == 200

        bad_chg = client.post("/api/settings/password", json={"current_password": "wrong", "new_password": "NewPassword@456"})
        assert bad_chg.status_code == 401

        ok_chg = client.post("/api/settings/password", json={"current_password": "OldPassword@123", "new_password": "NewPassword@456"})
        assert ok_chg.status_code == 200 and ok_chg.json()["changed"] is True

        client.post("/api/auth/logout")
        assert client.post("/api/auth/login", json={"password": "OldPassword@123"}).status_code == 401
        assert client.post("/api/auth/login", json={"password": "NewPassword@456"}).status_code == 200


def test_carousel_crud_validation_and_migration(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)

    # Create a v2 schema WITHOUT media_urls_json to verify idempotent ALTER TABLE migration
    conn = sqlite3.connect(str(settings.db_path))
    conn.executescript(
        """
        CREATE TABLE posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cut_id TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT 'threads',
            title TEXT NOT NULL,
            caption TEXT NOT NULL,
            media_type TEXT NOT NULL DEFAULT 'VIDEO',
            video_url TEXT,
            image_url TEXT,
            cover_url TEXT,
            share_to_feed INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'scheduled',
            due_at_utc TEXT,
            next_retry_at_utc TEXT,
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
        INSERT INTO posts (cut_id, platform, title, caption, media_type, video_url, status, created_at_utc, updated_at_utc)
        VALUES ('existing_v2', 'instagram', 'Legacy v2 Row', 'Cap v2', 'VIDEO', 'https://res.cloudinary.com/demo_cloud/video/upload/v1/old.mp4', 'scheduled', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');
        """
    )
    conn.close()

    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}
    slides_3 = [
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/s1.png",
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/s2.png",
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/s3.png",
    ]

    with TestClient(app) as client:
        # Existing v2 row survived and serializes image_urls: []
        list_init = client.get("/api/posts", headers=headers).json()["posts"]
        assert len(list_init) == 1
        assert list_init[0]["cut_id"] == "existing_v2"
        assert list_init[0]["image_urls"] == []

        # Reject < 2 slides
        r_one = client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "car_bad_1",
                "platform": "instagram",
                "title": "Bad 1",
                "caption": "Cap",
                "media_type": "CAROUSEL",
                "image_urls": [slides_3[0]],
            },
        )
        assert r_one.status_code == 400

        # Reject non-HTTPS slide
        r_http = client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "car_bad_http",
                "platform": "instagram",
                "title": "Bad HTTP",
                "caption": "Cap",
                "media_type": "CAROUSEL",
                "image_urls": [slides_3[0], "http://example.com/s2.jpg"],
            },
        )
        assert r_http.status_code == 400

        # Reject > 10 slides on IG/FB (atomic rollback on multi)
        slides_11 = [f"https://res.cloudinary.com/demo_cloud/image/upload/v1/i{i}.jpg" for i in range(11)]
        r_11 = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "car_too_many_ig",
                "title": "Too Many",
                "media_type": "CAROUSEL",
                "image_urls": slides_11,
                "targets": [
                    {"platform": "threads", "caption": "TH ok", "due_at_utc": "2026-12-20T20:00:00Z"},
                    {"platform": "instagram", "caption": "IG fails", "due_at_utc": "2026-12-20T20:02:00Z"},
                ],
            },
        )
        assert r_11.status_code == 400
        assert db.get_post_by_cut_id(settings.db_path, "car_too_many_ig", "threads") is None

        # Reject > 20 slides on Threads, allow 12 slides on Threads
        slides_21 = [f"https://res.cloudinary.com/demo_cloud/image/upload/v1/t{i}.jpg" for i in range(21)]
        r_21 = client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "car_21_th",
                "platform": "threads",
                "title": "21 TH",
                "caption": "Cap",
                "media_type": "CAROUSEL",
                "image_urls": slides_21,
            },
        )
        assert r_21.status_code == 400

        r_12_th = client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "car_12_th",
                "platform": "threads",
                "title": "12 TH",
                "caption": "Carrossel longo TH",
                "media_type": "CAROUSEL",
                "image_urls": slides_21[:12],
                "due_at_utc": "2026-12-21T20:00:00Z",
            },
        )
        assert r_12_th.status_code == 201
        assert len(r_12_th.json()["post"]["image_urls"]) == 12

        # Valid 3-network CAROUSEL multi create
        r_multi = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "car_ep08",
                "title": "Comparativo PS1",
                "media_type": "CAROUSEL",
                "image_urls": slides_3,
                "targets": [
                    {"platform": "threads", "caption": "TH cap", "due_at_utc": "2026-12-22T20:00:00Z"},
                    {"platform": "instagram", "caption": "IG cap", "due_at_utc": "2026-12-22T20:02:00Z"},
                    {"platform": "facebook", "caption": "FB cap", "due_at_utc": "2026-12-22T20:04:00Z"},
                ],
            },
        )
        assert r_multi.status_code == 201
        created_posts = r_multi.json()["posts"]
        assert len(created_posts) == 3
        for p in created_posts:
            assert p["media_type"] == "CAROUSEL"
            assert p["image_urls"] == slides_3
            assert p["image_url"] == slides_3[0]
            assert p["video_url"] is None

        # Switching CAROUSEL -> IMAGE clears image_urls
        ig_id = next(p["id"] for p in created_posts if p["platform"] == "instagram")
        r_patch = client.patch(
            f"/api/posts/{ig_id}",
            headers=headers,
            json={"media_type": "IMAGE", "image_url": slides_3[1]},
        )
        assert r_patch.status_code == 200
        patched = r_patch.json()["post"]
        assert patched["media_type"] == "IMAGE"
        assert patched["image_urls"] == []
        assert patched["image_url"] == slides_3[1]


def test_carousel_publishing_instagram_threads_and_facebook(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    db.init_db(settings.db_path)
    calls: list[dict] = []
    container_seq = {"n": 0}

    def fake_meta_request(base_url, version, endpoint, *, method="GET", params=None, data=None, access_token=None, headers=None, timeout=40.0):
        calls.append({"base": base_url, "ep": endpoint, "method": method, "params": params, "data": data})
        # Instagram carousel
        if endpoint.endswith("/media") and method == "POST":
            container_seq["n"] += 1
            if (data or {}).get("media_type") == "CAROUSEL":
                return {"id": "ig_parent_1"}
            return {"id": f"ig_child_{container_seq['n']}"}
        if endpoint.startswith("ig_child_") or endpoint == "ig_parent_1":
            return {"status_code": "FINISHED"}
        if endpoint.endswith("/media_publish"):
            return {"id": "ig_car_pub_1"}
        if endpoint == "ig_car_pub_1":
            return {"id": "ig_car_pub_1", "permalink": "https://www.instagram.com/p/IG_CAR/"}

        # Threads carousel
        if endpoint.endswith("/threads") and method == "POST":
            container_seq["n"] += 1
            if (data or {}).get("media_type") == "CAROUSEL":
                return {"id": "th_parent_1"}
            return {"id": f"th_child_{container_seq['n']}"}
        if endpoint.startswith("th_child_") or endpoint == "th_parent_1":
            return {"status": "FINISHED"}
        if endpoint.endswith("/threads_publish"):
            return {"id": "th_car_pub_1"}
        if endpoint == "th_car_pub_1":
            return {"id": "th_car_pub_1", "permalink": "https://www.threads.com/@bearpixelbr/post/TH_CAR"}

        # Facebook multi-photo
        if endpoint.endswith("/photos") and method == "POST":
            container_seq["n"] += 1
            return {"id": f"fb_photo_{container_seq['n']}"}
        if endpoint.endswith("/feed") and method == "POST":
            return {"id": "1417058694832841_999"}
        if endpoint == "1417058694832841_999":
            return {"id": "1417058694832841_999", "permalink_url": "https://www.facebook.com/bearpixel/posts/999"}
        return {}

    monkeypatch.setattr(meta_client, "_meta_request", fake_meta_request)

    slides = [
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/slide1.png",
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/slide2.webp",
    ]
    created = db.create_multi_posts(
        settings.db_path,
        [
            {"cut_id": "pub_car", "platform": "instagram", "title": "IG Car", "caption": "Cap IG", "media_type": "CAROUSEL", "image_urls": slides, "due_at_utc": "2026-12-01T12:00:00Z"},
            {"cut_id": "pub_car", "platform": "threads", "title": "TH Car", "caption": "Cap TH", "media_type": "CAROUSEL", "image_urls": slides, "due_at_utc": "2026-12-01T12:02:00Z"},
            {"cut_id": "pub_car", "platform": "facebook", "title": "FB Car", "caption": "Cap FB", "media_type": "CAROUSEL", "image_urls": slides, "due_at_utc": "2026-12-01T12:04:00Z"},
        ],
    )
    worker = PublisherWorker(settings)

    # 1. Instagram carousel via meta_client dispatch
    ig_row = next(r for r in created if r["platform"] == "instagram")
    ig_pub = worker._dispatch_publish(ig_row)
    assert ig_pub["id"] == "ig_car_pub_1"
    assert ig_pub["permalink"] == "https://www.instagram.com/p/IG_CAR/"
    ig_children = [c for c in calls if c["ep"].endswith("/media") and (c["data"] or {}).get("is_carousel_item") == "true"]
    assert len(ig_children) == 2
    assert all("f_jpg,q_auto/" in c["data"]["image_url"] and c["data"]["image_url"].endswith(".jpg") for c in ig_children)
    ig_parent = next(c for c in calls if c["ep"].endswith("/media") and (c["data"] or {}).get("media_type") == "CAROUSEL")
    assert ig_parent["data"]["children"] == "ig_child_1,ig_child_2"
    assert ig_parent["data"]["caption"] == "Cap IG"

    # 2. Threads carousel via worker._dispatch_publish -> threads_client.publish_thread
    th_row = next(r for r in created if r["platform"] == "threads")
    th_pub = worker._dispatch_publish(th_row)
    assert th_pub["id"] == "th_car_pub_1"
    assert th_pub["permalink"] == "https://www.threads.com/@bearpixelbr/post/TH_CAR"
    th_children = [c for c in calls if c["ep"].endswith("/threads") and (c["data"] or {}).get("is_carousel_item") == "true"]
    assert len(th_children) == 2
    assert all(c["data"]["media_type"] == "IMAGE" for c in th_children)
    th_parent = next(c for c in calls if c["ep"].endswith("/threads") and (c["data"] or {}).get("media_type") == "CAROUSEL")
    assert th_parent["data"]["children"] == "th_child_4,th_child_5"
    assert th_parent["data"]["text"] == "Cap TH"

    # 3. Facebook multi-photo via meta_client dispatch
    fb_row = next(r for r in created if r["platform"] == "facebook")
    fb_pub = worker._dispatch_publish(fb_row)
    assert fb_pub["id"] == "1417058694832841_999"
    fb_photos = [c for c in calls if c["ep"].endswith("/photos") and c["method"] == "POST"]
    assert len(fb_photos) == 2
    assert all(c["data"]["published"] == "false" for c in fb_photos)
    fb_feed = next(c for c in calls if c["ep"].endswith("/feed") and c["method"] == "POST")
    assert json.loads(fb_feed["data"]["attached_media[0]"]) == {"media_fbid": "fb_photo_7"}
    assert json.loads(fb_feed["data"]["attached_media[1]"]) == {"media_fbid": "fb_photo_8"}
    assert fb_feed["data"]["message"] == "Cap FB"


def test_cloudinary_cleanup_handles_carousel_slides(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path, with_cloudinary_secrets=True)
    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}

    old_pub = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    slide_1 = "https://res.cloudinary.com/demo_cloud/image/upload/v1760/car_s1.png"
    slide_2 = "https://res.cloudinary.com/demo_cloud/image/upload/v1760/car_s2.png"
    slide_shared = "https://res.cloudinary.com/demo_cloud/image/upload/v1760/car_shared.png"

    with TestClient(app) as client:
        # 3-slide carousel published 45d ago where slide_shared is still scheduled on FB
        p_ig = db.create_post(
            settings.db_path,
            cut_id="car_mix",
            platform="instagram",
            title="Carousel Mix",
            caption="Ok",
            media_type="CAROUSEL",
            image_urls=[slide_1, slide_2, slide_shared],
            due_at_utc=old_pub,
        )
        db.mark_published(settings.db_path, p_ig["id"], "ig_m1", "https://instagram.com/p/1", published_at_utc=old_pub)
        db.create_post(
            settings.db_path,
            cut_id="shared_still_sched",
            platform="facebook",
            title="Future Single",
            caption="Future",
            media_type="IMAGE",
            image_url=slide_shared,
            due_at_utc="2026-12-28T22:00:00Z",
        )

        # Standalone 2-slide carousel fully eligible for complete cleanup
        full_1 = "https://res.cloudinary.com/demo_cloud/image/upload/v1760/full_s1.jpg"
        full_2 = "https://res.cloudinary.com/demo_cloud/image/upload/v1760/full_s2.jpg"
        p_full = db.create_post(
            settings.db_path,
            cut_id="car_full_done",
            platform="threads",
            title="Full Done",
            caption="Done",
            media_type="CAROUSEL",
            image_urls=[full_1, full_2],
            due_at_utc=old_pub,
        )
        db.mark_published(settings.db_path, p_full["id"], "th_f1", "https://threads.com/1", published_at_utc=old_pub)

        cands = client.get("/api/maintenance/cloudinary-candidates?min_age_days=30", headers=headers).json()["candidates"]
        cand_urls = {c["url"] for c in cands}
        assert {slide_1, slide_2, full_1, full_2}.issubset(cand_urls)
        assert slide_shared not in cand_urls

        destroyed: list[str] = []
        monkeypatch.setattr(
            cloudinary_client,
            "destroy_cloudinary_asset",
            lambda **kw: destroyed.append(kw["public_id"]) or {"result": "ok", "public_id": kw["public_id"], "resource_type": kw["resource_type"]},
        )

        # Clean only full_1 first (partial cleanup): row is NOT stamped yet, but full_1 leaves candidates while full_2 stays
        res1 = client.post(
            "/api/maintenance/cloudinary-cleanup",
            headers=headers,
            json={"min_age_days": 30, "urls": [full_1]},
        )
        assert res1.status_code == 200
        assert res1.json()["rows_marked"] == 0
        cands_after_1 = {c["url"] for c in client.get("/api/maintenance/cloudinary-candidates?min_age_days=30", headers=headers).json()["candidates"]}
        assert full_1 not in cands_after_1
        assert full_2 in cands_after_1

        # Clean remaining full_2 -> row media_cleaned_at_utc gets stamped
        res2 = client.post(
            "/api/maintenance/cloudinary-cleanup",
            headers=headers,
            json={"min_age_days": 30, "urls": [full_2]},
        )
        assert res2.status_code == 200
        assert res2.json()["rows_marked"] == 1
        cands_after_2 = {c["url"] for c in client.get("/api/maintenance/cloudinary-candidates?min_age_days=30", headers=headers).json()["candidates"]}
        assert full_2 not in cands_after_2


def test_tiktok_buffer_bridge_and_bulk_operations(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path, with_buffer=True)
    gql_calls: list[dict] = []

    def fake_gql(_settings, query: str, variables: dict | None = None, **_kw):
        gql_calls.append({"query": query, "variables": variables})
        if "GetChannels" in query:
            return {
                "data": {
                    "channels": [
                        {"id": "ch_tk_123", "name": "bear.pixel", "service": "tiktok", "serviceId": "tk_svc"}
                    ]
                }
            }
        if "CreatePost" in query:
            return {
                "data": {
                    "createPost": {
                        "__typename": "PostActionSuccess",
                        "post": {"id": f"buf_pub_{len(gql_calls)}", "status": "sent", "dueAt": None},
                    }
                }
            }
        return {"data": {}}

    monkeypatch.setattr(buffer_client, "_execute_graphql", fake_gql)
    monkeypatch.setattr(
        meta_client,
        "get_all_platform_status",
        lambda _tp: {
            "threads": {"connected": True, "username": "bearpixelbr"},
            "instagram": {"connected": True, "username": "bearpixelbr"},
            "facebook": {"connected": True, "name": "Bear Pixel"},
        },
    )
    monkeypatch.setattr(notifier, "check_evolution_status", lambda *_a, **_kw: {"connection_state": "open"})

    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}

    with TestClient(app) as client:
        # 1. /api/status reports tiktok connected via Buffer bridge
        st = client.get("/api/status", headers=headers)
        assert st.status_code == 200
        assert st.json()["tiktok"]["connected"] is True
        assert st.json()["tiktok"]["bridge"] == "buffer"

        # 2. /api/social/overview?platform=tiktok returns 200 gracefully
        ov_tk = client.get("/api/social/overview?platform=tiktok", headers=headers)
        assert ov_tk.status_code == 200
        assert ov_tk.json()["accounts"]["tiktok"]["connected"] is True

        # 3. TikTok rejects TEXT-only and >10 carousel slides
        assert client.post(
            "/api/posts",
            headers=headers,
            json={"cut_id": "tk_txt", "platform": "tiktok", "title": "Txt", "caption": "Hi", "media_type": "TEXT"},
        ).status_code == 400
        assert client.post(
            "/api/posts",
            headers=headers,
            json={
                "cut_id": "tk_11",
                "platform": "tiktok",
                "title": "Car 11",
                "caption": "Slides",
                "media_type": "CAROUSEL",
                "image_urls": [f"https://res.cloudinary.com/demo_cloud/image/upload/v1/i{i}.jpg" for i in range(11)],
            },
        ).status_code == 400

        # 4. 4-network multi-create succeeds (Threads + IG + FB + TikTok)
        r_multi = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "re2_car_01",
                "title": "RE2 N64",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/re2.mp4",
                "targets": [
                    {"platform": "threads", "caption": "TH", "due_at_utc": "2026-12-10T20:00:00Z"},
                    {"platform": "instagram", "caption": "IG", "due_at_utc": "2026-12-10T20:02:00Z"},
                    {"platform": "facebook", "caption": "FB", "due_at_utc": "2026-12-10T20:04:00Z"},
                    {"platform": "tiktok", "caption": "TK #retrogaming", "due_at_utc": "2026-12-10T20:06:00Z"},
                ],
            },
        )
        assert r_multi.status_code == 201
        created = r_multi.json()["posts"]
        assert {p["platform"] for p in created} == {"threads", "instagram", "facebook", "tiktok"}

        # Mark threads row published to verify bulk actions never touch published rows
        th_id = next(p["id"] for p in created if p["platform"] == "threads")
        db.mark_published(settings.db_path, th_id, "r_th_1", "https://threads.com/1")

        # 5. Bulk pause & resume by cut_id_prefix
        r_pause = client.post(
            "/api/posts/bulk-status",
            headers=headers,
            json={"target_status": "paused", "cut_id_prefix": "re2_"},
        )
        assert r_pause.status_code == 200
        assert r_pause.json()["updated_count"] == 3  # ig, fb, tk paused; published th untouched

        r_resume = client.post(
            "/api/posts/bulk-status",
            headers=headers,
            json={"target_status": "scheduled", "cut_id_prefix": "re2_"},
        )
        assert r_resume.status_code == 200
        assert r_resume.json()["updated_count"] == 3

        # 6. Shift schedule +48h
        r_shift = client.post(
            "/api/posts/shift-schedule",
            headers=headers,
            json={"delta_hours": 48, "cut_id_prefix": "re2_"},
        )
        assert r_shift.status_code == 200
        assert r_shift.json()["shifted_count"] == 3
        tk_shifted = next(p for p in r_shift.json()["posts"] if p["platform"] == "tiktok")
        assert tk_shifted["old_due_at_utc"] == "2026-12-10T20:06:00Z"
        assert tk_shifted["new_due_at_utc"] == "2026-12-12T20:06:00Z"

        # 7. Worker dispatches TikTok VIDEO & CAROUSEL via Buffer shareNow
        worker = PublisherWorker(settings)
        tk_video_row = next(p for p in created if p["platform"] == "tiktok")
        res_vid = worker._dispatch_publish(tk_video_row)
        assert res_vid["id"].startswith("buf_pub_")
        vid_input = gql_calls[-1]["variables"]["input"]
        assert vid_input["mode"] == "shareNow"
        assert vid_input["assets"] == [{"video": {"url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/re2.mp4"}}]
        assert vid_input["metadata"]["tiktok"]["title"] == "RE2 N64"

        tk_car = db.create_post(
            settings.db_path,
            cut_id="tk_car_01",
            platform="tiktok",
            title="Carousel TK",
            caption="Photo mode",
            media_type="CAROUSEL",
            image_urls=[
                "https://res.cloudinary.com/demo_cloud/image/upload/v1/s1.jpg",
                "https://res.cloudinary.com/demo_cloud/image/upload/v1/s2.jpg",
            ],
            due_at_utc="2026-12-15T20:00:00Z",
        )
        res_car = worker._dispatch_publish(tk_car)
        assert res_car["id"].startswith("buf_pub_")
        car_input = gql_calls[-1]["variables"]["input"]
        assert car_input["mode"] == "shareNow"
        assert car_input["assets"] == [
            {"image": {"url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/s1.jpg"}},
            {"image": {"url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/s2.jpg"}},
        ]


def test_kwai_manual_delivery_whatsapp_reminder_and_confirm_posted(tmp_path: Path, monkeypatch) -> None:
    import pytest

    settings = _make_settings(tmp_path, with_evolution=True, with_buffer=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)

    # Create pre-Kwai v2 DB (with media_urls_json, without delivery_mode / reminder_sent_at_utc)
    conn = sqlite3.connect(str(settings.db_path))
    conn.executescript(
        """
        CREATE TABLE posts (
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
            status TEXT NOT NULL DEFAULT 'scheduled',
            due_at_utc TEXT,
            next_retry_at_utc TEXT,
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
        INSERT INTO posts (cut_id, platform, title, caption, media_type, video_url, status, due_at_utc, created_at_utc, updated_at_utc)
        VALUES ('existing_th', 'threads', 'Existing TH', 'Cap', 'VIDEO', 'https://res.cloudinary.com/demo_cloud/video/upload/v1/old.mp4', 'scheduled', '2026-12-29T22:00:00Z', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');
        """
    )
    conn.close()

    monkeypatch.setattr(
        meta_client,
        "get_all_platform_status",
        lambda _tp: {
            "threads": {"connected": True, "username": "bearpixelbr"},
            "instagram": {"connected": True, "username": "bearpixelbr"},
            "facebook": {"connected": True, "name": "Bear Pixel"},
        },
    )
    monkeypatch.setattr(buffer_client, "get_tiktok_status", lambda _s: {"connected": True, "username": "bear.pixel", "bridge": "buffer"})
    monkeypatch.setattr(notifier, "check_evolution_status", lambda *_a, **_kw: {"configured": True, "enabled": True, "connection_state": "open"})

    sent_wa: list[dict] = []

    class FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body
            self.content = json.dumps(body).encode()
            self.text = json.dumps(body)

        def json(self):
            return self._body

    class FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            sent_wa.append({"url": url, "json": json})
            return FakeResp(200, {"key": {"id": f"wa_kw_{len(sent_wa)}"}})

    monkeypatch.setattr(notifier.httpx, "Client", FakeHttpClient)

    # Assert worker NEVER invokes social publish clients for Kwai
    def _must_not_call(*_a, **_kw):
        raise AssertionError("Auto publish client must NEVER be called for manual platform Kwai")

    monkeypatch.setattr(threads_client, "publish_thread", _must_not_call)
    monkeypatch.setattr(meta_client, "publish_post_to_platform", _must_not_call)
    monkeypatch.setattr(buffer_client, "publish_tiktok_via_buffer", _must_not_call)

    app = create_app(settings, start_worker=False)
    headers = {"X-API-Key": settings.api_key}
    vid_url = "https://res.cloudinary.com/demo_cloud/video/upload/v1795/kw_test.mp4"

    with TestClient(app) as client:
        # 1. Existing row migrated idempotently as 'automatic'
        ex_th = db.get_post_by_cut_id(settings.db_path, "existing_th", "threads")
        assert ex_th is not None
        assert ex_th["delivery_mode"] == "automatic"
        assert ex_th["reminder_sent_at_utc"] is None

        # 2. Kwai rejects TEXT, IMAGE, and CAROUSEL across single, multi (atomic rollback), PATCH & batch
        for bad_type, extra in (
            ("TEXT", {}),
            ("IMAGE", {"image_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg"}),
            ("CAROUSEL", {"image_urls": ["https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg", "https://res.cloudinary.com/demo_cloud/image/upload/v1/b.jpg"]}),
        ):
            r_bad = client.post(
                "/api/posts",
                headers=headers,
                json={"cut_id": f"kw_bad_{bad_type}", "platform": "kwai", "title": "Bad", "caption": "Cap", "media_type": bad_type, **extra},
            )
            assert r_bad.status_code == 400

        r_multi_bad = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "kw_multi_bad",
                "title": "Bad Multi",
                "media_type": "IMAGE",
                "image_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg",
                "targets": [
                    {"platform": "threads", "caption": "TH ok", "due_at_utc": "2026-12-28T22:00:00Z"},
                    {"platform": "kwai", "caption": "KW fail", "due_at_utc": "2026-12-28T22:02:00Z"},
                ],
            },
        )
        assert r_multi_bad.status_code == 400
        assert db.get_post_by_cut_id(settings.db_path, "kw_multi_bad", "threads") is None

        with pytest.raises(ValueError):
            db.batch_upsert_posts(
                settings.db_path,
                [{"cut_id": "kw_batch_bad", "platform": "kwai", "title": "B", "caption": "C", "media_type": "IMAGE", "image_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg"}],
            )

        # 3. 5-network multi-create succeeds (threads, instagram, facebook, tiktok, kwai)
        past_due = (datetime.now(timezone.utc) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r_5 = client.post(
            "/api/posts/multi",
            headers=headers,
            json={
                "cut_id": "ep09_cut_01",
                "title": "Ep 09 Kwai + 4 Redes",
                "media_type": "VIDEO",
                "video_url": vid_url,
                "targets": [
                    {"platform": "threads", "caption": "TH", "due_at_utc": "2026-12-29T20:00:00Z"},
                    {"platform": "instagram", "caption": "IG", "due_at_utc": "2026-12-29T20:02:00Z"},
                    {"platform": "facebook", "caption": "FB", "due_at_utc": "2026-12-29T20:04:00Z"},
                    {"platform": "tiktok", "caption": "TK", "due_at_utc": "2026-12-29T20:06:00Z"},
                    {"platform": "kwai", "caption": "Legenda completa Kwai #driver2 #gba", "due_at_utc": past_due},
                ],
            },
        )
        assert r_5.status_code == 201
        created_5 = r_5.json()["posts"]
        assert {p["platform"] for p in created_5} == {"threads", "instagram", "facebook", "tiktok", "kwai"}
        kw_post = next(p for p in created_5 if p["platform"] == "kwai")
        assert kw_post["delivery_mode"] == "manual"
        assert all(p["delivery_mode"] == "automatic" for p in created_5 if p["platform"] != "kwai")

        # Reject PATCH changing Kwai to TEXT
        assert client.patch(
            f"/api/posts/{kw_post['id']}",
            headers=headers,
            json={"media_type": "TEXT"},
        ).status_code == 400

        # 4. /api/status and /api/social/overview?platform=kwai return 200
        st_res = client.get("/api/status", headers=headers)
        assert st_res.status_code == 200
        assert st_res.json()["kwai"]["connected"] is True
        assert st_res.json()["kwai"]["delivery_mode"] == "manual"
        assert st_res.json()["counts"]["by_platform"]["kwai"]["scheduled"] == 1

        ov_kw = client.get("/api/social/overview?platform=kwai", headers=headers)
        assert ov_kw.status_code == 200
        assert ov_kw.json()["accounts"]["kwai"]["username"] == "bearpixelbr"
        assert ov_kw.json()["items"] == []
        assert "kwai" in ov_kw.json()["errors"]

        # 5. Worker due tick dispatches WhatsApp reminder and sets status='reminder_sent'
        worker = PublisherWorker(settings)
        processed = asyncio.run(worker.run_tick())
        assert processed == 1

        kw_rem = db.get_post(settings.db_path, kw_post["id"])
        assert kw_rem is not None
        assert kw_rem["status"] == "reminder_sent"
        assert kw_rem["reminder_sent_at_utc"] is not None
        assert kw_rem["published_at_utc"] is None
        assert len(sent_wa) == 1
        wa_text = sent_wa[0]["json"]["text"]
        assert "Ep 09 Kwai + 4 Redes" in wa_text
        assert "ep09_cut_01" in wa_text
        assert vid_url in wa_text
        assert "Legenda completa Kwai #driver2 #gba" in wa_text
        assert "Tocar em +" in wa_text

        logs = db.list_logs(settings.db_path, limit=10)
        assert any(lg["event"] == "manual_reminder_sent" and lg["cut_id"] == "ep09_cut_01" for lg in logs)

        # Filtered list & bulk_update_status preserves reminder_sent by default
        assert len(client.get("/api/posts?status=reminder_sent&platform=kwai", headers=headers).json()["posts"]) == 1
        bulk_res = client.post("/api/posts/bulk-status", headers=headers, json={"target_status": "paused", "platform": "kwai"})
        assert bulk_res.json()["updated_count"] == 0

        # Cloudinary cleanup must NOT pick up reminder_sent video
        assert db.find_cloudinary_cleanup_candidates(settings.db_path, "demo_cloud", min_age_days=0) == []

        # 6. Confirm posted transitions reminder_sent -> published, rejects duplicate / automatic
        bad_auto = client.post(f"/api/posts/{ex_th['id']}/confirm-posted", headers=headers)
        assert bad_auto.status_code == 400

        bad_link = client.post(
            f"/api/posts/{kw_post['id']}/confirm-posted",
            headers=headers,
            json={"permalink": "http://insecure.kwai.com/123"},
        )
        assert bad_link.status_code == 400

        conf_res = client.post(
            f"/api/posts/{kw_post['id']}/confirm-posted",
            headers=headers,
            json={"permalink": "https://www.kwai.com/@bearpixelbr/video/123"},
        )
        assert conf_res.status_code == 200
        conf_post = conf_res.json()["post"]
        assert conf_post["status"] == "published"
        assert conf_post["published_at_utc"] is not None
        assert conf_post["permalink"] == "https://www.kwai.com/@bearpixelbr/video/123"

        # Second confirmation must fail with 409
        assert client.post(f"/api/posts/{kw_post['id']}/confirm-posted", headers=headers).status_code == 409

        # Confirm-posted with empty body also works on scheduled Kwai post directly
        r_kw2 = client.post(
            "/api/posts",
            headers=headers,
            json={"cut_id": "kw_direct_confirm", "platform": "kwai", "title": "Direct", "caption": "Cap", "media_type": "VIDEO", "video_url": vid_url, "due_at_utc": "2026-12-30T22:00:00Z"},
        )
        assert r_kw2.status_code == 201
        kw2_id = r_kw2.json()["post"]["id"]
        conf2 = client.post(f"/api/posts/{kw2_id}/confirm-posted", headers=headers)
        assert conf2.status_code == 200
        assert conf2.json()["post"]["status"] == "published"
        assert conf2.json()["post"]["permalink"] is None
