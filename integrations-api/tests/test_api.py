"""Comprehensive unit and integration tests for integrations-api."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from app import config
from app.clients import buffer, cloudinary, pipeline, publica, youtube
from app.main import create_app


def _make_settings(tmp_path: Path, *, read_only: bool = False, api_key: str = "test-secret-api-key-64") -> config.Settings:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    token_path = data_dir / "youtube_token.json"
    token_path.write_text(
        json.dumps(
            {
                "token": "ya29.fake_access",
                "refresh_token": "1//fake_refresh",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "client-123.apps.googleusercontent.com",
                "client_secret": "GOCSPX-fake",
                "scopes": list(youtube.YOUTUBE_SCOPES),
                "expiry": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    return config.Settings(
        data_dir=data_dir,
        public_base_url="https://integrations.example.com",
        api_key=api_key,
        read_only_mode=read_only,
        youtube_token_path=token_path,
        youtube_client_secret_path=data_dir / "client_secret.json",
        buffer_access_token="buf_tok_test",
        buffer_org_id="org_123",
        buffer_tiktok_channel_id="ch_tk_123",
        cloudinary_cloud_name="demo_cloud",
        cloudinary_upload_preset="preset_unsigned",
        publica_url="https://publica.example.com",
        publica_api_key="pub_key_123",
        openrouter_api_key="or_key_123",
        openrouter_model="anthropic/claude-sonnet-4.5",
    )


def test_auth_bearer_x_api_key_and_openapi_schema(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    app = create_app(settings)

    with TestClient(app) as client:
        # Public endpoints work without auth and expose no secrets
        h = client.get("/healthz")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        spec = client.get("/openapi.json")
        assert spec.status_code == 200
        schema = spec.json()
        assert schema["servers"][0]["url"] == "https://integrations.example.com"
        assert "HTTPBearer" in schema["components"]["securitySchemes"]
        assert "/mcp" not in schema["paths"]
        assert not any("delete" in ops for ops in schema["paths"].values())

        # Unauthenticated calls fail
        assert client.get("/api/integrations/status").status_code == 401
        assert client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401

        # Both Bearer and X-API-Key work
        r1 = client.get("/api/integrations/status", headers={"Authorization": f"Bearer {settings.api_key}"})
        assert r1.status_code == 200
        assert "fake_refresh" not in r1.text
        assert "GOCSPX-fake" not in r1.text

        r2 = client.get("/api/integrations/status", headers={"X-API-Key": settings.api_key})
        assert r2.status_code == 200


def test_unconfigured_api_key_fails_closed(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, api_key="")
    app = create_app(settings)
    with TestClient(app) as client:
        r = client.get("/api/integrations/status", headers={"Authorization": "Bearer anything"})
        assert r.status_code == 503


def test_ssrf_url_validation_blocks_private_and_non_https(monkeypatch) -> None:
    for bad in [
        "",
        "http://example.com/a.mp4",
        "file:///etc/passwd",
        "https://localhost/test.png",
        "https://127.0.0.1/test.png",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/video.mp4",
        "https://internal.local/a.png",
    ]:
        with pytest.raises(ValueError):
            config.validate_public_https_url(bad, resolve_dns=False)

    # DNS resolving to private IP must be rejected
    monkeypatch.setattr(
        config.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(2, 1, 6, "", ("192.168.1.10", 443))],
    )
    with pytest.raises(ValueError):
        config.validate_public_https_url("https://evil.example.com/a.png", resolve_dns=True)

    # Public global IP passes
    monkeypatch.setattr(
        config.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(2, 1, 6, "", ("104.16.1.1", 443))],
    )
    assert config.validate_public_https_url("https://res.cloudinary.com/demo/video/upload/v1/x.mp4")


def test_read_only_mode_blocks_rest_and_mcp_writes(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, read_only=True)
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        # REST write blocked with 403
        r = client.post(
            "/api/youtube/comments",
            headers=headers,
            json={"video_id": "6m1SFDDju74", "text": "Olá!"},
        )
        assert r.status_code == 403

        # MCP write returns tool isError
        mcp_res = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "youtube_create_comment", "arguments": {"video_id": "6m1SFDDju74", "text": "Oi"}},
            },
        )
        assert mcp_res.status_code == 200
        body = mcp_res.json()
        assert body["result"]["isError"] is True
        assert "somente leitura" in body["result"]["content"][0]["text"]


def test_youtube_endpoints_and_token_upload(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    mock_data = MagicMock()
    mock_data.channels.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": "UC0VVsOtHcwKH5VHVtmGBT5g",
                "snippet": {"title": "Bear Pixel BR", "customUrl": "@bearpixelbr"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU0VVs"}},
                "statistics": {"subscriberCount": "35", "viewCount": "7153", "videoCount": "12"},
            }
        ]
    }
    mock_data.playlistItems.return_value.list.return_value.execute.return_value = {
        "items": [{"contentDetails": {"videoId": "6m1SFDDju74"}}]
    }
    mock_data.videos.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": "6m1SFDDju74",
                "snippet": {
                    "title": "GTA San Andreas no PS2",
                    "description": "Desc original",
                    "tags": ["gta", "ps2"],
                    "categoryId": "20",
                    "publishedAt": "2026-12-02T20:00:30Z",
                },
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                "statistics": {"viewCount": "15", "likeCount": "1", "commentCount": "0"},
                "contentDetails": {"duration": "PT10M25S"},
            }
        ]
    }
    mock_data.videos.return_value.update.return_value.execute.return_value = {
        "id": "6m1SFDDju74",
        "snippet": {"title": "GTA San Andreas no PS2"},
        "status": {"privacyStatus": "public"},
    }
    mock_data.commentThreads.return_value.insert.return_value.execute.return_value = {
        "id": "thread_new",
        "snippet": {
            "topLevelComment": {
                "id": "cmt_new",
                "snippet": {"textOriginal": "Qual truque mais te impressionou?"},
            }
        },
    }

    mock_analytics = MagicMock()
    mock_analytics.reports.return_value.query.return_value.execute.return_value = {
        "columnHeaders": [{"name": "views"}, {"name": "estimatedMinutesWatched"}],
        "rows": [[6779, 3967]],
    }

    mock_reporting = MagicMock()
    mock_reporting.jobs.return_value.list.return_value.execute.return_value = {"jobs": []}

    fake_svc = youtube.YouTubeServices(
        data=mock_data,
        analytics=mock_analytics,
        reporting=mock_reporting,
        credentials=MagicMock(),
    )
    monkeypatch.setattr(youtube, "build_youtube_services", lambda _s: fake_svc)

    with TestClient(app) as client:
        res_v = client.get("/api/youtube/videos", headers=headers)
        assert res_v.status_code == 200
        assert res_v.json()["channel"]["title"] == "Bear Pixel BR"
        assert res_v.json()["videos"][0]["video_id"] == "6m1SFDDju74"

        res_upd = client.patch(
            "/api/youtube/videos/6m1SFDDju74",
            headers=headers,
            json={"description": "Nova descrição com redes sociais"},
        )
        assert res_upd.status_code == 200
        upd_body = mock_data.videos.return_value.update.call_args.kwargs["body"]
        assert upd_body["snippet"]["description"] == "Nova descrição com redes sociais"
        assert upd_body["snippet"]["tags"] == ["gta", "ps2"]

        # Reject '<' in description
        bad_upd = client.patch(
            "/api/youtube/videos/6m1SFDDju74",
            headers=headers,
            json={"description": "Texto <script> inválido"},
        )
        assert bad_upd.status_code == 400

        res_cmt = client.post(
            "/api/youtube/comments",
            headers=headers,
            json={"video_id": "6m1SFDDju74", "text": "Qual truque mais te impressionou?"},
        )
        assert res_cmt.status_code == 201
        assert res_cmt.json()["comment_id"] == "cmt_new"

        res_ana = client.get("/api/youtube/analytics/overview", headers=headers)
        assert res_ana.status_code == 200
        assert res_ana.json()["overview"]["views"] == 6779

        # Token upload saves atomically with 0600 permissions
        tok_res = client.post(
            "/api/youtube/token",
            headers=headers,
            json={
                "token": "ya29.new",
                "refresh_token": "1//new_refresh",
                "client_id": "cid",
                "client_secret": "csec",
            },
        )
        assert tok_res.status_code == 200
        assert tok_res.json()["has_refresh_token"] is True
        mode = stat.S_IMODE(os.stat(settings.youtube_token_path).st_mode)
        assert mode == 0o600


def test_buffer_cloudinary_publica_pipeline_and_mcp(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    monkeypatch.setattr(config, "validate_public_https_url", lambda u, **_kw: u)
    monkeypatch.setattr(buffer, "validate_public_https_url", lambda u, **_kw: u)
    monkeypatch.setattr(cloudinary, "validate_public_https_url", lambda u, **_kw: u)
    monkeypatch.setattr(publica, "validate_public_https_url", lambda u, **_kw: u)

    monkeypatch.setattr(
        buffer,
        "_execute_graphql",
        lambda _s, query, variables=None, **_kw: (
            {"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "p1", "status": "scheduled", "dueAt": "2026-12-10T22:00:00Z"}}}}
            if "createPost" in query
            else {"data": {"posts": {"edges": [{"node": {"id": "p1", "status": "scheduled", "dueAt": "2026-12-10T22:00:00Z", "text": "Post 1", "assets": []}}]}}}
        ),
    )

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def post(self, url, **_kw):
            if "cloudinary.com" in url:
                return _FakeResp(200, {"secure_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/ok.mp4", "public_id": "ok", "resource_type": "video", "format": "mp4", "bytes": 1234})
            if "openrouter.ai" in url:
                return _FakeResp(200, {"model": "anthropic/claude-sonnet-4.5", "choices": [{"message": {"content": "Resposta OpenRouter"}}], "usage": {"total_tokens": 10}})
            return _FakeResp(404, {})

        def request(self, _method, url, **_kw):
            if "/api/status" in url:
                return _FakeResp(200, {"threads": {"connected": True}, "counts": {"scheduled": 4}})
            if "/api/posts" in url:
                return _FakeResp(200, {"posts": [{"cut_id": "crash_02", "status": "scheduled"}], "counts": {"scheduled": 1}})
            return _FakeResp(404, {})

    monkeypatch.setattr(cloudinary.httpx, "Client", _FakeHttpxClient)
    monkeypatch.setattr(publica.httpx, "Client", _FakeHttpxClient)
    monkeypatch.setattr(pipeline.httpx, "Client", _FakeHttpxClient)
    monkeypatch.setattr(
        pipeline,
        "search_public_youtube",
        lambda q, max_results=5, **_kw: {"query": q, "count": 1, "results": [{"video_id": "LxyHSJEV6CQ", "title": "Crash PS1"}]},
    )

    with TestClient(app) as client:
        buf_res = client.post(
            "/api/buffer/posts",
            headers=headers,
            json={
                "service": "tiktok",
                "caption": "GTA San Andreas no PS2 #gtasanandreas",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/gta.mp4",
                "due_at": "2026-12-10T22:00:00Z",
            },
        )
        assert buf_res.status_code == 201
        assert buf_res.json()["post"]["id"] == "p1"

        cld_res = client.post(
            "/api/cloudinary/upload-url",
            headers=headers,
            json={"source_url": "https://example.com/clip.mp4", "resource_type": "video"},
        )
        assert cld_res.status_code == 201
        assert cld_res.json()["secure_url"].startswith("https://res.cloudinary.com/")

        pub_res = client.get("/api/publica/status", headers=headers)
        assert pub_res.status_code == 200
        assert pub_res.json()["threads"]["connected"] is True

        or_res = client.post(
            "/api/pipeline/openrouter/chat",
            headers=headers,
            json={"prompt": "Resuma em 1 linha"},
        )
        assert or_res.status_code == 200
        assert or_res.json()["content"] == "Resposta OpenRouter"

        # Invalid yt-dlp target must be rejected
        bad_pip = client.get("/api/pipeline/youtube/info", headers=headers, params={"video_id_or_url": "/etc/passwd"})
        assert bad_pip.status_code == 400

        # MCP initialize + notification + tools/list + tools/call
        init_res = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert init_res.status_code == 200
        assert init_res.json()["result"]["serverInfo"]["name"] == "bearpixel-integrations-mcp"

        notif_res = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert notif_res.status_code == 202

        tools_res = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert tools_res.status_code == 200
        tool_names = {t["name"] for t in tools_res.json()["result"]["tools"]}
        assert {"youtube_status", "youtube_analytics_overview", "buffer_schedule_post", "cloudinary_upload_url", "publica_status", "pipeline_youtube_search"}.issubset(tool_names)

        call_res = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "pipeline_youtube_search", "arguments": {"query": "GTA San Andreas PS2", "max_results": 3}},
            },
        )
        assert call_res.status_code == 200
        assert "LxyHSJEV6CQ" in call_res.json()["result"]["content"][0]["text"]


def test_youtube_refresh_connection_error_returns_502(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    # Force token to appear expired
    tok = json.loads(settings.youtube_token_path.read_text(encoding="utf-8"))
    tok["expiry"] = "2020-01-01T00:00:00Z"
    settings.youtube_token_path.write_text(json.dumps(tok), encoding="utf-8")

    class _FailCreds:
        valid = False
        expired = True
        refresh_token = "1//fake_refresh"

        def refresh(self, _req):
            raise ConnectionError("RemoteDisconnected")

    monkeypatch.setattr(youtube.Credentials, "from_authorized_user_file", lambda *_a, **_kw: _FailCreds())
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        res = client.get("/api/youtube/status", headers=headers)
        assert res.status_code == 502
        assert "Erro de conexão" in res.json()["detail"]


def test_pipeline_youtube_falls_back_to_data_api_when_yt_dlp_blocked(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)

    class _BlockedYdl:
        def __init__(self, *_a, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def extract_info(self, *_a, **_kw):
            raise RuntimeError("Sign in to confirm you’re not a bot")

    fake_data = MagicMock()
    fake_data.videos.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": "6m1SFDDju74",
                "snippet": {
                    "title": "GTA San Andreas no PS2",
                    "channelTitle": "Bear Pixel BR",
                    "channelId": "UCbear",
                    "publishedAt": "2026-12-02T20:00:00Z",
                    "description": "Como coube no DVD",
                    "tags": ["gta", "ps2"],
                    "thumbnails": {"high": {"url": "https://i.ytimg.com/vi/6m1SFDDju74/hqdefault.jpg"}},
                },
                "statistics": {"viewCount": "15", "likeCount": "3", "commentCount": "1"},
                "contentDetails": {"duration": "PT10M25S"},
            }
        ]
    }
    fake_data.search.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": {"videoId": "6m1SFDDju74"},
                "snippet": {"title": "GTA San Andreas no PS2", "channelTitle": "Bear Pixel BR"},
            }
        ]
    }
    fake_services = youtube.YouTubeServices(
        data=fake_data,
        analytics=MagicMock(),
        reporting=MagicMock(),
        credentials=MagicMock(),
    )

    monkeypatch.setattr(pipeline.yt_dlp, "YoutubeDL", _BlockedYdl)
    monkeypatch.setattr(youtube, "build_youtube_services", lambda _s: fake_services)
    monkeypatch.setattr(
        youtube,
        "list_comments",
        lambda _svc, video_id=None, max_results=20: [{"author": "@bear", "text": "Fixado!", "likes": 1}],
    )

    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        info = client.get(
            "/api/pipeline/youtube/info",
            headers=headers,
            params={"video_id_or_url": "6m1SFDDju74", "include_comments": True},
        )
        assert info.status_code == 200
        body = info.json()
        assert body["source"] == "youtube_data_api_fallback"
        assert body["duration_sec"] == 625
        assert body["view_count"] == 15
        assert body["comments"][0]["text"] == "Fixado!"

        search = client.get(
            "/api/pipeline/youtube/search",
            headers=headers,
            params={"query": "GTA San Andreas PS2", "max_results": 3},
        )
        assert search.status_code == 200
        s_body = search.json()
        assert s_body["source"] == "youtube_data_api_fallback"
        assert s_body["results"][0]["duration_sec"] == 625


def test_publica_v2_multiplatform_and_social_endpoints(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    recorded_calls: list[dict] = []

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _RecordingPublicaClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method: str, url: str, **kw):
            recorded_calls.append({"method": method, "url": url, "params": kw.get("params"), "json": kw.get("json")})
            if url.endswith("/api/posts") and method == "GET":
                return _FakeResp(200, {"posts": [{"id": 77, "platform": (kw.get("params") or {}).get("platform", "instagram")}], "counts": {"scheduled": 1}})
            if url.endswith("/api/posts") and method == "POST":
                body = kw.get("json") or {}
                if body.get("platform") in ("instagram", "facebook") and body.get("media_type") == "TEXT":
                    return _FakeResp(400, {"detail": "TEXT não suportado para Instagram/Facebook"})
                return _FakeResp(201, {"post": {"id": 88, **body}})
            if url.endswith("/api/posts/multi") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(
                    201,
                    {
                        "created_count": len(body.get("targets", [])),
                        "posts": [{"id": 90 + i, "platform": t["platform"]} for i, t in enumerate(body.get("targets", []))],
                    },
                )
            if url.endswith("/api/posts/42") and method == "PATCH":
                body = kw.get("json") or {}
                return _FakeResp(200, {"post": {"id": 42, **body}})
            if url.endswith("/api/posts/42/publish-now") and method == "POST":
                return _FakeResp(200, {"post": {"id": 42, "status": "published"}})
            if url.endswith("/api/social/overview") and method == "GET":
                return _FakeResp(200, {"accounts": {"threads": {"connected": True}, "instagram": {"connected": True}}, "posts": []})
            if url.endswith("/api/social/comments") and method == "GET":
                return _FakeResp(200, {"comments": [{"id": "c_1", "text": "Brabo!"}]})
            if url.endswith("/api/social/comments/reply") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(200, {"reply": {"id": "r_1", **body}})
            return _FakeResp(404, {"detail": "Not found"})

    monkeypatch.setattr(publica.httpx, "Client", _RecordingPublicaClient)
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        # OpenAPI spec reflects Publica v2 endpoints + platform fields, zero DELETE
        schema = client.get("/openapi.json").json()
        assert schema["info"]["version"] == "2.3.0"
        assert "/api/publica/posts/multi" in schema["paths"]
        assert "/api/publica/social/overview" in schema["paths"]
        assert "/api/publica/social/comments" in schema["paths"]
        assert "/api/publica/social/comments/reply" in schema["paths"]
        assert not any("delete" in ops for ops in schema["paths"].values())
        create_props = schema["components"]["schemas"]["PublicaCreatePostRequest"]["properties"]
        assert {"platform", "cover_url", "share_to_feed"}.issubset(create_props.keys())

        # Create Instagram Reels post with cover_url & share_to_feed
        ig_res = client.post(
            "/api/publica/posts",
            headers=headers,
            json={
                "title": "Driver 2 GBA",
                "caption": "Driver 2 em 3D no Game Boy Advance!",
                "platform": "instagram",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/gba_03.mp4",
                "cover_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/gba_03_cover.jpg",
                "share_to_feed": False,
                "due_at_utc": "2026-12-06T20:00:00Z",
                "cut_id": "gba_03",
            },
        )
        assert ig_res.status_code == 201
        assert ig_res.json()["post"]["platform"] == "instagram"
        assert ig_res.json()["post"]["share_to_feed"] is False
        assert ig_res.json()["post"]["cover_url"].endswith("gba_03_cover.jpg")

        # Default platform remains threads when omitted (backward compatibility)
        th_res = client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "Texto Threads", "caption": "Olá Threads", "media_type": "TEXT"},
        )
        assert th_res.status_code == 201
        assert th_res.json()["post"]["platform"] == "threads"

        # Invalid platform or unsupported TEXT on Instagram/TikTok returns 400
        bad_plat = client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "X", "caption": "Y", "platform": "youtube", "media_type": "VIDEO"},
        )
        assert bad_plat.status_code == 400
        bad_tk_text = client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "X", "caption": "Y", "platform": "tiktok", "media_type": "TEXT"},
        )
        assert bad_tk_text.status_code == 400
        bad_ig_text = client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "X", "caption": "Y", "platform": "instagram", "media_type": "TEXT"},
        )
        assert bad_ig_text.status_code == 400
        bad_cover_ssrf = client.post(
            "/api/publica/posts",
            headers=headers,
            json={
                "title": "SSRF",
                "caption": "Cap",
                "platform": "instagram",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/gba_03.mp4",
                "cover_url": "http://127.0.0.1:5015/secret.jpg",
            },
        )
        assert bad_cover_ssrf.status_code == 400

        # Multi-network scheduling
        multi_res = client.post(
            "/api/publica/posts/multi",
            headers=headers,
            json={
                "title": "V-Rally 3 GBA",
                "media_type": "VIDEO",
                "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/gba_02.mp4",
                "cover_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/gba_02_cover.jpg",
                "cut_id": "gba_02",
                "targets": [
                    {"platform": "instagram", "caption": "IG legenda", "due_at_utc": "2026-12-08T15:00:00Z"},
                    {"platform": "facebook", "caption": "FB legenda", "due_at_utc": "2026-12-08T15:10:00Z"},
                ],
            },
        )
        assert multi_res.status_code == 201
        assert multi_res.json()["created_count"] == 2

        # List posts filtered by platform
        list_res = client.get("/api/publica/posts", headers=headers, params={"platform": "instagram", "status": "scheduled"})
        assert list_res.status_code == 200
        assert list_res.json()["posts"][0]["platform"] == "instagram"

        # Patch with media_type, cover_url & share_to_feed
        patch_res = client.patch(
            "/api/publica/posts/42",
            headers=headers,
            json={
                "media_type": "VIDEO",
                "cover_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/new_cover.jpg",
                "share_to_feed": True,
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["post"]["cover_url"].endswith("new_cover.jpg")

        # Social overview, comments & reply
        ov_res = client.get("/api/publica/social/overview", headers=headers, params={"platform": "all", "limit": 5, "refresh": True})
        assert ov_res.status_code == 200
        assert ov_res.json()["accounts"]["instagram"]["connected"] is True

        cm_res = client.get("/api/publica/social/comments", headers=headers, params={"platform": "instagram", "post_id": "ig_123", "limit": 10})
        assert cm_res.status_code == 200
        assert cm_res.json()["comments"][0]["id"] == "c_1"

        rp_res = client.post(
            "/api/publica/social/comments/reply",
            headers=headers,
            json={"platform": "instagram", "comment_id": "c_1", "message": "Valeu!"},
        )
        assert rp_res.status_code == 200
        assert rp_res.json()["reply"]["platform"] == "instagram"

        # MCP exposes all Publica v2 tools and executes multi-post scheduling
        tools_res = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 10, "method": "tools/list"})
        tool_names = {t["name"] for t in tools_res.json()["result"]["tools"]}
        assert {
            "publica_status",
            "publica_list_posts",
            "publica_create_post",
            "publica_create_multi_posts",
            "publica_update_post",
            "publica_publish_now",
            "publica_social_overview",
            "publica_social_comments",
            "publica_reply_comment",
            "publica_logs",
        }.issubset(tool_names)

        mcp_multi = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "publica_create_multi_posts",
                    "arguments": {
                        "title": "MCP Multi",
                        "media_type": "VIDEO",
                        "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/mcp.mp4",
                        "targets": [{"platform": "instagram", "caption": "MCP IG"}],
                    },
                },
            },
        )
        assert mcp_multi.status_code == 200
        assert '"created_count": 1' in mcp_multi.json()["result"]["content"][0]["text"]

    # READ_ONLY_MODE blocks new Publica v2 write endpoints and MCP write tools
    ro_app = create_app(_make_settings(tmp_path, read_only=True))
    with TestClient(ro_app) as ro_client:
        ro_reply = ro_client.post(
            "/api/publica/social/comments/reply",
            headers=headers,
            json={"platform": "threads", "comment_id": "c_2", "message": "Teste"},
        )
        assert ro_reply.status_code == 403

        ro_mcp = ro_client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "publica_reply_comment",
                    "arguments": {"platform": "threads", "comment_id": "c_2", "message": "Teste"},
                },
            },
        )
        assert ro_mcp.status_code == 200
        ro_body = ro_mcp.json()
        assert ro_body["result"]["isError"] is True
        assert "somente leitura" in ro_body["result"]["content"][0]["text"]
        assert any(
            c["method"] == "POST" and c["url"].endswith("/api/posts") and c["json"]["platform"] == "threads"
            for c in recorded_calls
        )
        assert any(
            c["method"] == "GET" and c["url"].endswith("/api/posts") and c["params"] == {"status": "scheduled", "platform": "instagram"}
            for c in recorded_calls
        )


def test_carousel_support_publica_buffer_and_mcp(tmp_path: Path, monkeypatch) -> None:
    settings = _make_settings(tmp_path)
    pub_calls: list[dict] = []
    buf_calls: list[dict] = []

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _PubClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method: str, url: str, **kw):
            pub_calls.append({"method": method, "url": url, "json": kw.get("json")})
            if url.endswith("/api/posts") and method == "POST":
                return _FakeResp(201, {"post": {"id": 101, **(kw.get("json") or {})}})
            if url.endswith("/api/posts/multi") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(201, {"posts": [{"id": 200 + i, "platform": t["platform"], "image_urls": body.get("image_urls")} for i, t in enumerate(body.get("targets", []))]})
            if url.endswith("/api/posts/101") and method == "PATCH":
                return _FakeResp(200, {"post": {"id": 101, **(kw.get("json") or {})}})
            return _FakeResp(404, {})

    def _fake_buffer_gql(_settings, query: str, variables: dict | None = None, **_kw):
        buf_calls.append({"query": query, "variables": variables})
        if "createPost" in query:
            return {"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "buf_car_1", "status": "scheduled", "dueAt": (variables or {}).get("input", {}).get("dueAt")}}}}
        if "editPost" in query:
            return {"data": {"editPost": {"__typename": "PostActionSuccess", "post": {"id": "buf_car_1", "status": "scheduled", "dueAt": "2026-12-20T22:00:00Z"}}}}
        return {"data": {}}

    monkeypatch.setattr(publica.httpx, "Client", _PubClient)
    monkeypatch.setattr(buffer, "_execute_graphql", _fake_buffer_gql)

    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}
    slides = [
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/slide1.png",
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/slide2.png",
        "https://res.cloudinary.com/demo_cloud/image/upload/v1/slide3.png",
    ]

    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert schema["info"]["version"] == "2.3.0"
        assert not any("delete" in ops for ops in schema["paths"].values())
        for schema_name in (
            "PublicaCreatePostRequest",
            "PublicaCreateMultiPostRequest",
            "PublicaUpdatePostRequest",
            "BufferCreatePostRequest",
            "BufferEditPostRequest",
        ):
            assert "image_urls" in schema["components"]["schemas"][schema_name]["properties"]

        # Publica single CAROUSEL
        r_pub = client.post(
            "/api/publica/posts",
            headers=headers,
            json={
                "title": "Carrossel IG",
                "caption": "Swipe para ver",
                "platform": "instagram",
                "media_type": "CAROUSEL",
                "image_urls": slides,
                "cut_id": "car_ig_01",
            },
        )
        assert r_pub.status_code == 201
        assert r_pub.json()["post"]["image_urls"] == slides

        # Publica validation errors (<2 slides, >10 on IG, SSRF slide #2)
        assert client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "Few", "caption": "Cap", "platform": "instagram", "media_type": "CAROUSEL", "image_urls": [slides[0]]},
        ).status_code == 400
        assert client.post(
            "/api/publica/posts/multi",
            headers=headers,
            json={
                "title": "Too Many",
                "media_type": "CAROUSEL",
                "image_urls": [f"https://res.cloudinary.com/demo_cloud/image/upload/v1/s{i}.jpg" for i in range(11)],
                "targets": [{"platform": "instagram", "caption": "IG"}, {"platform": "threads", "caption": "TH"}],
            },
        ).status_code == 400
        assert client.post(
            "/api/publica/posts",
            headers=headers,
            json={
                "title": "SSRF",
                "caption": "Cap",
                "platform": "threads",
                "media_type": "CAROUSEL",
                "image_urls": [slides[0], "http://127.0.0.1:8080/internal.png"],
            },
        ).status_code == 400

        # Publica multi CAROUSEL
        r_multi = client.post(
            "/api/publica/posts/multi",
            headers=headers,
            json={
                "title": "Carrossel Multi",
                "media_type": "CAROUSEL",
                "image_urls": slides,
                "targets": [
                    {"platform": "threads", "caption": "TH swipe"},
                    {"platform": "instagram", "caption": "IG swipe"},
                    {"platform": "facebook", "caption": "FB swipe"},
                ],
            },
        )
        assert r_multi.status_code == 201
        assert len(r_multi.json()["posts"]) == 3

        # Buffer (TikTok Photo Mode) multi-image create + edit
        r_buf = client.post(
            "/api/buffer/posts",
            headers=headers,
            json={
                "service": "tiktok",
                "caption": "TikTok carrossel #games",
                "image_urls": slides,
                "due_at": "2026-12-19T22:00:00Z",
                "tiktok_title": "Comparativo PS1",
            },
        )
        assert r_buf.status_code == 201
        last_buf_input = buf_calls[-1]["variables"]["input"]
        assert last_buf_input["assets"] == [{"image": {"url": u}} for u in slides]

        r_buf_edit = client.patch(
            "/api/buffer/posts/buf_car_1",
            headers=headers,
            json={"image_urls": slides[:2]},
        )
        assert r_buf_edit.status_code == 200
        assert buf_calls[-1]["variables"]["input"]["assets"] == [{"image": {"url": u}} for u in slides[:2]]

        # Buffer rejects >10 images (422 Pydantic / 400 client), SSRF, or mixing video_url + image_urls
        assert client.post(
            "/api/buffer/posts",
            headers=headers,
            json={"service": "tiktok", "caption": "Many", "image_urls": [f"https://res.cloudinary.com/demo_cloud/image/upload/v1/b{i}.jpg" for i in range(11)]},
        ).status_code == 422
        assert client.post(
            "/api/buffer/posts",
            headers=headers,
            json={"service": "tiktok", "caption": "Mix", "video_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/v.mp4", "image_urls": slides},
        ).status_code == 400
        assert client.post(
            "/api/buffer/posts",
            headers=headers,
            json={"service": "tiktok", "caption": "SSRF", "image_urls": ["https://169.254.169.254/a.jpg"]},
        ).status_code == 400

        # MCP tools/list exposes image_urls and executes both carousel tools
        tools_res = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 30, "method": "tools/list"}).json()
        by_name = {t["name"]: t for t in tools_res["result"]["tools"]}
        for tname in ("publica_create_post", "publica_create_multi_posts", "publica_update_post", "buffer_schedule_post"):
            assert "image_urls" in by_name[tname]["inputSchema"]["properties"]

        mcp_pub = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {
                    "name": "publica_create_multi_posts",
                    "arguments": {
                        "title": "MCP Carrossel",
                        "media_type": "CAROUSEL",
                        "image_urls": slides[:2],
                        "targets": [{"platform": "instagram", "caption": "MCP IG Car"}],
                    },
                },
            },
        )
        assert mcp_pub.status_code == 200
        assert mcp_pub.json()["result"].get("isError") is not True

        mcp_buf = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 32,
                "method": "tools/call",
                "params": {
                    "name": "buffer_schedule_post",
                    "arguments": {
                        "service": "tiktok",
                        "caption": "MCP TikTok Slides",
                        "image_urls": slides[:2],
                    },
                },
            },
        )
        assert mcp_buf.status_code == 200
        assert mcp_buf.json()["result"].get("isError") is not True


def test_muse_v22_orchestration_cloudinary_assets_bulk_and_mcp_parity(tmp_path: Path, monkeypatch) -> None:
    from datetime import date
    from dataclasses import replace

    settings = _make_settings(tmp_path)
    pub_calls: list[dict] = []
    buf_calls: list[dict] = []

    today_ymd = date.today().isoformat()
    sample_clip_url = "https://res.cloudinary.com/demo_cloud/video/upload/v1795/gba_03.mp4"
    sample_cover_url = "https://res.cloudinary.com/demo_cloud/image/upload/v1795/gba_03_cover.jpg"

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _PubClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method: str, url: str, **kw):
            pub_calls.append({"method": method, "url": url, "json": kw.get("json"), "params": kw.get("params")})
            if url.endswith("/api/posts") and method == "GET":
                return _FakeResp(
                    200,
                    {
                        "posts": [
                            {
                                "id": 10,
                                "cut_id": "gba_03",
                                "platform": "instagram",
                                "title": "Driver 2 GBA",
                                "media_type": "VIDEO",
                                "video_url": sample_clip_url,
                                "cover_url": sample_cover_url,
                                "status": "scheduled",
                                "due_at_utc": f"{today_ymd}T22:00:00Z",
                                "updated_at_utc": "2026-12-03T18:00:00Z",
                            },
                            {
                                "id": 11,
                                "cut_id": "gba_03",
                                "platform": "threads",
                                "title": "Driver 2 GBA",
                                "media_type": "VIDEO",
                                "video_url": sample_clip_url,
                                "status": "scheduled",
                                "due_at_utc": f"{today_ymd}T22:02:00Z",
                                "updated_at_utc": "2026-12-03T18:00:00Z",
                            },
                        ],
                        "counts": {"scheduled": 2},
                    },
                )
            if url.endswith("/api/posts/multi") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(201, {"posts": [{"id": 50 + i, "platform": t["platform"], "caption": t["caption"]} for i, t in enumerate(body.get("targets", []))]})
            if url.endswith("/api/posts/batch") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(200, {"inserted": len(body.get("items", [])), "updated": 0, "skipped_published": 0, "skipped_existing": 0})
            if url.endswith("/api/posts/bulk-status") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(200, {"updated_count": 2, "updated_ids": [10, 11], "target_status": body.get("target_status")})
            if url.endswith("/api/posts/shift-schedule") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(200, {"shifted_count": 2, "delta_hours": body.get("delta_hours"), "posts": []})
            if url.endswith("/api/social/overview") and method == "GET":
                return _FakeResp(
                    200,
                    {
                        "accounts": {},
                        "items": [
                            {"id": "ig_post_1", "platform": "instagram", "caption": "Post IG", "metrics": {"comments": 2}},
                            {"id": "th_post_1", "platform": "threads", "caption": "Post TH", "metrics": {"comments": 0}},
                        ],
                    },
                )
            if url.endswith("/api/social/comments") and method == "GET":
                return _FakeResp(
                    200,
                    {
                        "comments": [
                            {"id": "c_ig_unanswered", "author": "fan_retro", "text": "Qual emulador?", "timestamp": "2026-12-03T20:00:00Z", "replies": []},
                            {"id": "c_ig_replied", "author": "outro_fan", "text": "Show!", "timestamp": "2026-12-03T19:00:00Z", "replies": [{"author": "bearpixelbr", "text": "Valeu!"}]},
                            {"id": "c_ig_owner", "author": "bearpixelbr", "text": "Comentário fixado", "timestamp": "2026-12-03T18:00:00Z", "replies": []},
                        ]
                    },
                )
            return _FakeResp(404, {})

    monkeypatch.setattr(publica.httpx, "Client", _PubClient)
    monkeypatch.setattr(
        buffer,
        "list_posts",
        lambda _s, service="tiktok", limit=50: {
            "service": service,
            "channel_id": "ch_tk_123",
            "count": 1,
            "posts": [
                {
                    "id": "buf_legacy_1",
                    "status": "scheduled",
                    "dueAt": f"{today_ymd}T22:10:00Z",
                    "text": "V-Rally 3 no GBA! #retrogaming",
                    "assets": [{"__typename": "VideoAsset", "source": "https://res.cloudinary.com/demo_cloud/video/upload/v1795/legacy_vrally.mp4", "thumbnail": None}],
                }
            ],
        },
    )
    monkeypatch.setattr(
        buffer,
        "_execute_graphql",
        lambda _s, query, variables=None, **_kw: buf_calls.append({"query": query, "variables": variables})
        or {
            "data": {
                "createPost" if "createPost" in query else "editPost": {
                    "__typename": "PostActionSuccess",
                    "post": {"id": "buf_tk_new", "status": "scheduled", "dueAt": "2026-12-12T22:00:00Z"},
                }
            }
        },
    )
    monkeypatch.setattr(youtube, "build_youtube_services", lambda _s: MagicMock())
    monkeypatch.setattr(
        youtube,
        "list_videos",
        lambda _svc, max_results=30: {
            "channel": {"channel_id": "UCbear"},
            "videos": [
                {
                    "video_id": "re2_long_yt",
                    "title": "Resident Evil 2 N64",
                    "privacy": "private",
                    "publish_at": f"{today_ymd}T21:00:00Z",
                    "duration": "PT18M30S",
                    "url": "https://www.youtube.com/watch?v=re2_long_yt",
                }
            ],
        },
    )
    monkeypatch.setattr(
        youtube,
        "list_comments",
        lambda _svc, max_results=20: [
            {"comment_id": "yt_c_1", "video_id": "re2_long_yt", "author": "@gamer_br", "text": "Incrível!", "likes": 4, "reply_count": 0, "published_at": "2026-12-03T21:00:00Z"},
            {"comment_id": "yt_c_done", "video_id": "re2_long_yt", "author": "@ja_respondido", "text": "Oi", "likes": 1, "reply_count": 1, "published_at": "2026-12-03T17:00:00Z"},
        ],
    )

    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        # 1. OpenAPI schema check
        schema = client.get("/openapi.json").json()
        assert schema["info"]["version"] == "2.3.0"
        assert not any("delete" in ops for ops in schema["paths"].values())
        for expected_path in (
            "/api/brand/guidelines",
            "/api/editorial/calendar",
            "/api/schedule/crosspost",
            "/api/social/inbox",
            "/api/cloudinary/assets",
            "/api/publica/posts/batch",
            "/api/publica/posts/bulk-status",
            "/api/publica/posts/shift-schedule",
        ):
            assert expected_path in schema["paths"]

        # 2. Brand guidelines
        gl = client.get("/api/brand/guidelines", headers=headers)
        assert gl.status_code == 200
        assert gl.json()["handles"]["tiktok"] == "@bear.pixel"

        # 3. Cloudinary assets fallback (indexed_from_posts)
        cld_fb = client.get("/api/cloudinary/assets", headers=headers, params={"q": "gba_03"})
        assert cld_fb.status_code == 200
        fb_body = cld_fb.json()
        assert fb_body["source"] == "indexed_from_posts"
        assert fb_body["admin_api_configured"] is False
        assert any(a["public_id"] == "gba_03" for a in fb_body["assets"])

        # 4. Editorial calendar
        cal = client.get("/api/editorial/calendar", headers=headers, params={"days_ahead": 7, "include_past_days": 1})
        assert cal.status_code == 200
        cal_body = cal.json()
        assert cal_body["summary"]["youtube_upcoming_count"] >= 1
        assert cal_body["summary"]["buffer_tiktok_scheduled"] == 1
        assert set(cal_body["by_cut"]["gba_03"]["missing_platforms"]) == {"facebook", "tiktok"}
        assert len(cal_body["gaps"]) >= 1

        # 5. Crosspost with tiktok_via="publica" (default)
        long_text = "Curiosidade absurda do PS2 e #trilhasorora #gamesnotiktok\n\n" + ("A" * 470) + "\n\n🎬 Documentário completo no YouTube (@bearpixelbr — link na bio)"
        cp_pub = client.post(
            "/api/schedule/crosspost",
            headers=headers,
            json={
                "title": "PS2 Curiosidade",
                "cut_id": "ps2_01",
                "caption": long_text,
                "media_type": "VIDEO",
                "video_url": sample_clip_url,
                "base_due_at_utc": "2026-12-12T22:00:00Z",
                "stagger_minutes": 3,
            },
        )
        assert cp_pub.status_code == 201
        cp_data = cp_pub.json()
        assert cp_data["tiktok_via"] == "publica"
        assert "publica" in cp_data["results"]
        th_t = next(t for t in cp_data["targets"] if t["platform"] == "threads")
        fb_t = next(t for t in cp_data["targets"] if t["platform"] == "facebook")
        assert len(th_t["caption"]) <= 500
        assert "#trilhasonora" in th_t["caption"]
        assert 'botão "Assistir agora"' in fb_t["caption"]
        assert "#reelsgames" in fb_t["caption"]

        # 6. Crosspost with tiktok_via="buffer" splits cleanly
        cp_buf = client.post(
            "/api/schedule/crosspost",
            headers=headers,
            json={
                "title": "PS2 Split",
                "cut_id": "ps2_02",
                "caption": "Texto curto",
                "media_type": "VIDEO",
                "video_url": sample_clip_url,
                "tiktok_via": "buffer",
            },
        )
        assert cp_buf.status_code == 201
        assert "publica" in cp_buf.json()["results"]
        assert "buffer_tiktok" in cp_buf.json()["results"]

        # 7. Unified inbox filters answered & owner comments
        inbox = client.get("/api/social/inbox", headers=headers, params={"unanswered_only": True})
        assert inbox.status_code == 200
        ib = inbox.json()
        cids = {it["comment_id"] for it in ib["items"]}
        assert cids == {"yt_c_1", "c_ig_unanswered"}

        # 8. Publica batch, bulk-status & shift-schedule (+ SSRF block)
        assert client.post(
            "/api/publica/posts/batch",
            headers=headers,
            json={"items": [{"cut_id": "bad", "platform": "tiktok", "title": "X", "caption": "Y", "video_url": "http://127.0.0.1/x.mp4"}]},
        ).status_code == 400
        assert client.post(
            "/api/publica/posts/batch",
            headers=headers,
            json={"items": [{"cut_id": "ok1", "platform": "tiktok", "title": "OK", "caption": "Cap", "video_url": sample_clip_url}]},
        ).status_code == 200
        assert client.post(
            "/api/publica/posts/bulk-status",
            headers=headers,
            json={"target_status": "paused", "cut_id_prefix": "gba_"},
        ).json()["updated_count"] == 2
        assert client.post(
            "/api/publica/posts/shift-schedule",
            headers=headers,
            json={"delta_hours": 24, "cut_id_prefix": "gba_"},
        ).json()["shifted_count"] == 2

        # 9. MCP tools/list has all 39 tools (full parity)
        mcp_tools = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 40, "method": "tools/list"}).json()["result"]["tools"]
        tool_names = {t["name"] for t in mcp_tools}
        assert len(tool_names) == 39
        assert {
            "youtube_reach_setup",
            "buffer_edit_post",
            "cloudinary_list_assets",
            "publica_batch_upsert",
            "publica_bulk_status",
            "publica_shift_schedule",
            "brand_guidelines",
            "editorial_calendar",
            "schedule_crosspost",
            "social_inbox",
        }.issubset(tool_names)

    # 10. Cloudinary Admin API mode test
    admin_settings = replace(settings, cloudinary_api_key="adm_k", cloudinary_api_secret="adm_s")

    class _AdminHttpxClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def get(self, url: str, **_kw):
            if "/resources/image" in url:
                return _FakeResp(200, {"resources": [{"public_id": "gba_03_cover", "resource_type": "image", "format": "jpg", "bytes": 12000, "width": 1080, "height": 1920, "created_at": "2026-12-03T10:00:00Z", "secure_url": sample_cover_url}]})
            if "/resources/video" in url:
                return _FakeResp(200, {"resources": []})
            return _FakeResp(404, {})

    monkeypatch.setattr(cloudinary.httpx, "Client", _AdminHttpxClient)
    admin_app = create_app(admin_settings)
    with TestClient(admin_app) as adm_client:
        adm_res = adm_client.get("/api/cloudinary/assets", headers=headers).json()
        assert adm_res["source"] == "cloudinary_admin_api"
        assert adm_res["admin_api_configured"] is True
        assert adm_res["assets"][0]["public_id"] == "gba_03_cover"

    # 11. READ_ONLY_MODE blocks all new write endpoints and MCP write tools
    ro_app = create_app(_make_settings(tmp_path, read_only=True))
    with TestClient(ro_app) as ro_client:
        for ep, body in (
            ("/api/schedule/crosspost", {"title": "T", "caption": "C", "video_url": sample_clip_url}),
            ("/api/publica/posts/batch", {"items": [{"cut_id": "x", "platform": "threads", "title": "T", "caption": "C", "media_type": "TEXT"}]}),
            ("/api/publica/posts/bulk-status", {"target_status": "paused", "cut_id_prefix": "re2_"}),
            ("/api/publica/posts/shift-schedule", {"delta_hours": 24, "cut_id_prefix": "re2_"}),
        ):
            assert ro_client.post(ep, headers=headers, json=body).status_code == 403

        for tname, targs in (
            ("schedule_crosspost", {"title": "T", "caption": "C", "video_url": sample_clip_url}),
            ("publica_bulk_status", {"target_status": "paused", "cut_id_prefix": "re2_"}),
            ("publica_shift_schedule", {"delta_hours": 24, "cut_id_prefix": "re2_"}),
            ("publica_batch_upsert", {"items": [{"cut_id": "x", "platform": "threads", "title": "T", "caption": "C"}]}),
            ("buffer_edit_post", {"post_id": "p1", "caption": "New"}),
        ):
            ro_mcp = ro_client.post(
                "/mcp",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": tname, "arguments": targs}},
            ).json()
            assert ro_mcp["result"]["isError"] is True


def test_kwai_platform_validation_confirm_posted_and_calendar(tmp_path: Path, monkeypatch) -> None:
    from datetime import date

    settings = _make_settings(tmp_path)
    pub_calls: list[dict] = []
    today_ymd = date.today().isoformat()
    sample_vid = "https://res.cloudinary.com/demo_cloud/video/upload/v1795/kwai_clip.mp4"

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class _PubClient:
        def __init__(self, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method: str, url: str, **kw):
            pub_calls.append({"method": method, "url": url, "json": kw.get("json"), "params": kw.get("params")})
            if url.endswith("/api/posts") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(201, {"post": {"id": 301, "delivery_mode": "manual" if body.get("platform") == "kwai" else "automatic", **body}})
            if url.endswith("/api/posts/multi") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(201, {"posts": [{"id": 310 + i, "platform": t["platform"]} for i, t in enumerate(body.get("targets", []))]})
            if url.endswith("/api/posts/301/confirm-posted") and method == "POST":
                body = kw.get("json") or {}
                return _FakeResp(200, {"post": {"id": 301, "platform": "kwai", "status": "published", "permalink": body.get("permalink"), "published_at_utc": "2026-12-04T04:00:00Z"}})
            if url.endswith("/api/social/overview") and method == "GET":
                return _FakeResp(200, {"accounts": {"kwai": {"connected": True, "delivery_mode": "manual", "username": "bearpixelbr"}}, "items": [], "errors": {"kwai": "Sem API"}})
            if url.endswith("/api/posts") and method == "GET":
                return _FakeResp(
                    200,
                    {
                        "posts": [
                            {"id": 1, "cut_id": "kw_sched", "platform": "kwai", "delivery_mode": "manual", "title": "Kw Sched", "media_type": "VIDEO", "status": "scheduled", "due_at_utc": f"{today_ymd}T22:00:00Z"},
                            {"id": 2, "cut_id": "kw_sched_dup", "platform": "kwai", "delivery_mode": "manual", "title": "Kw Dup", "media_type": "VIDEO", "status": "scheduled", "due_at_utc": f"{today_ymd}T22:00:00Z"},
                            {"id": 3, "cut_id": "kw_rem", "platform": "kwai", "delivery_mode": "manual", "title": "Kw Rem", "media_type": "VIDEO", "status": "reminder_sent", "due_at_utc": f"{today_ymd}T20:00:00Z", "reminder_sent_at_utc": f"{today_ymd}T20:00:10Z"},
                            {"id": 4, "cut_id": "kw_pub", "platform": "kwai", "delivery_mode": "manual", "title": "Kw Pub", "media_type": "VIDEO", "status": "published", "due_at_utc": f"{today_ymd}T15:00:00Z", "published_at_utc": f"{today_ymd}T15:05:00Z"},
                        ]
                    },
                )
            return _FakeResp(404, {})

    monkeypatch.setattr(publica.httpx, "Client", _PubClient)
    monkeypatch.setattr(buffer, "list_posts", lambda *_a, **_kw: {"posts": []})
    monkeypatch.setattr(youtube, "build_youtube_services", lambda _s: MagicMock())
    monkeypatch.setattr(youtube, "list_videos", lambda *_a, **_kw: {"videos": []})

    app = create_app(settings)
    headers = {"Authorization": f"Bearer {settings.api_key}"}

    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "/api/publica/posts/{post_id}/confirm-posted" in schema["paths"]

        # 1. Kwai accepts VIDEO and rejects TEXT / IMAGE / CAROUSEL
        r_ok = client.post(
            "/api/publica/posts",
            headers=headers,
            json={"title": "Kwai Cut", "caption": "Cap #kwai", "platform": "kwai", "media_type": "VIDEO", "video_url": sample_vid, "cut_id": "kw_cut_1"},
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["post"]["platform"] == "kwai"

        for bad_type, extra in (
            ("TEXT", {}),
            ("IMAGE", {"image_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg"}),
            ("CAROUSEL", {"image_urls": ["https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg", "https://res.cloudinary.com/demo_cloud/image/upload/v1/b.jpg"]}),
        ):
            assert client.post(
                "/api/publica/posts",
                headers=headers,
                json={"title": "Bad Kwai", "caption": "Cap", "platform": "kwai", "media_type": bad_type, **extra},
            ).status_code == 400

        assert client.post(
            "/api/publica/posts/multi",
            headers=headers,
            json={
                "title": "Bad Multi",
                "media_type": "IMAGE",
                "image_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/a.jpg",
                "targets": [{"platform": "instagram", "caption": "IG"}, {"platform": "kwai", "caption": "KW"}],
            },
        ).status_code == 400

        # 2. Multi-post with Kwai VIDEO succeeds
        r_multi = client.post(
            "/api/publica/posts/multi",
            headers=headers,
            json={
                "title": "Multi + Kwai",
                "media_type": "VIDEO",
                "video_url": sample_vid,
                "targets": [{"platform": "threads", "caption": "TH"}, {"platform": "kwai", "caption": "KW"}],
            },
        )
        assert r_multi.status_code == 201
        assert len(r_multi.json()["posts"]) == 2

        # 3. confirm-posted works with permalink & empty body, blocks SSRF
        assert client.post(
            "/api/publica/posts/301/confirm-posted",
            headers=headers,
            json={"permalink": "http://127.0.0.1/secret"},
        ).status_code == 400

        c_ok1 = client.post(
            "/api/publica/posts/301/confirm-posted",
            headers=headers,
            json={"permalink": "https://www.kwai.com/@bearpixelbr/video/301"},
        )
        assert c_ok1.status_code == 200
        assert c_ok1.json()["post"]["status"] == "published"

        c_ok2 = client.post("/api/publica/posts/301/confirm-posted", headers=headers)
        assert c_ok2.status_code == 200

        # MCP confirm_posted tool works
        mcp_conf = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 77, "method": "tools/call", "params": {"name": "publica_confirm_posted", "arguments": {"post_id": 301}}},
        )
        assert mcp_conf.status_code == 200
        assert mcp_conf.json()["result"].get("isError") is not True

        # 4. Social overview kwai + Brand guidelines + Editorial calendar with Kwai & collision detection
        ov_kw = client.get("/api/publica/social/overview", headers=headers, params={"platform": "kwai"})
        assert ov_kw.status_code == 200
        assert ov_kw.json()["accounts"]["kwai"]["delivery_mode"] == "manual"

        gl = client.get("/api/brand/guidelines", headers=headers).json()
        assert gl["handles"]["kwai"] == "@bearpixelbr"
        assert gl["platform_specs"]["kwai"]["delivery_mode"] == "manual"

        cal = client.get("/api/editorial/calendar", headers=headers, params={"days_ahead": 7, "include_past_days": 1}).json()
        assert cal["summary"]["publica_reminder_sent"] == 1
        kw_items = [it for it in cal["by_day"].get(today_ymd, []) if it.get("platform") == "kwai"]
        assert {it["status"] for it in kw_items} == {"scheduled", "reminder_sent", "published"}
        assert any("Colisão de horário em kwai" in a for a in cal["alerts"])
        assert any("Lembrete manual enviado" in a for a in cal["alerts"])

    # 5. READ_ONLY_MODE blocks confirm-posted on REST & MCP
    ro_app = create_app(_make_settings(tmp_path, read_only=True))
    with TestClient(ro_app) as ro_client:
        assert ro_client.post("/api/publica/posts/301/confirm-posted", headers=headers).status_code == 403
        ro_mcp = ro_client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 78, "method": "tools/call", "params": {"name": "publica_confirm_posted", "arguments": {"post_id": 301}}},
        ).json()
        assert ro_mcp["result"]["isError"] is True
