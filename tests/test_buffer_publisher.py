import io
import json
from pathlib import Path
import sys
import tempfile
from typing import Optional
import unittest
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = REPO_ROOT / "faceless-toolkit"
if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

import buffer_publisher as bp  # noqa: E402


class TestBufferPublisher(unittest.TestCase):
    def test_get_tiktok_channel_id_supports_dict_string_and_api_fallback(self):
        self.assertEqual(
            bp.get_tiktok_channel_id({"channels": {"tiktok": {"id": "ch_dict", "name": "bear.pixel"}}}),
            "ch_dict",
        )
        self.assertEqual(
            bp.get_tiktok_channel_id({"channels": {"tiktok": "ch_str"}}),
            "ch_str",
        )
        with patch.object(bp, "list_channels", return_value=[{"id": "ch_api", "service": "tiktok"}]):
            self.assertEqual(bp.get_tiktok_channel_id({}), "ch_api")

    def test_create_post_builds_payload_and_raises_on_error_union(self):
        captured = {}

        def fake_gql(query, variables=None):
            captured["variables"] = variables
            return {
                "data": {
                    "createPost": {
                        "__typename": "PostActionSuccess",
                        "post": {"id": "post_1", "status": "scheduled", "dueAt": "2026-12-10T22:00:00Z"},
                    }
                }
            }

        with patch.object(bp, "execute_graphql", side_effect=fake_gql):
            res = bp.create_post(
                channel_id="ch_tk",
                text="Hook TikTok #bearpixelbr",
                video_url="https://files.catbox.moe/abc.mp4",
                due_at="2026-12-10T22:00:00Z",
                tiktok_title="Hook TikTok",
                is_ai_generated=False,
            )
        self.assertEqual(res["data"]["createPost"]["post"]["id"], "post_1")
        inp = captured["variables"]["input"]
        self.assertEqual(inp["mode"], "customScheduled")
        self.assertEqual(inp["assets"], [{"video": {"url": "https://files.catbox.moe/abc.mp4"}}])
        self.assertEqual(inp["metadata"], {"tiktok": {"title": "Hook TikTok", "isAiGenerated": False}})

        with patch.object(
            bp,
            "execute_graphql",
            return_value={"data": {"createPost": {"__typename": "InvalidInputError", "message": "Bad video URL"}}},
        ):
            with self.assertRaises(RuntimeError) as ctx:
                bp.create_post(channel_id="ch_tk", text="Teste", video_url="https://bad.url/x.mp4")
            self.assertIn("Bad video URL", str(ctx.exception))

    def test_compute_episode_schedule_converts_brt_to_utc(self):
        slots = bp.compute_episode_schedule(5, start_date="2026-12-10")
        self.assertEqual(
            slots,
            [
                "2026-12-10T22:00:00Z",
                "2026-12-11T21:30:00Z",
                "2026-12-12T22:00:00Z",
                "2026-12-13T21:30:00Z",
                "2026-12-14T22:00:00Z",
            ],
        )

        weekly_slots = bp.compute_episode_schedule(5, start_date="2026-12-10", cadence="weekly5")
        self.assertEqual(
            weekly_slots,
            [
                "2026-12-10T22:00:00Z",  # Qui 19:00 BRT
                "2026-12-11T22:00:00Z",  # Sex 19:00 BRT
                "2026-12-12T19:00:00Z",  # Sáb 16:00 BRT
                "2026-12-13T21:00:00Z",  # Dom 18:00 BRT
                "2026-12-15T22:00:00Z",  # Ter 19:00 BRT
            ],
        )

    def test_verify_video_url_readable_checks_content_length(self):
        class _HeadResp:
            def __init__(self, status: int, headers: dict):
                self.status = status
                self.headers = headers

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch.object(
            bp.urllib.request,
            "urlopen",
            return_value=_HeadResp(200, {"Content-Length": "12345", "Content-Type": "video/mp4"}),
        ):
            info = bp.verify_video_url_readable("https://pomf.lain.la/f/ok.mp4")
        self.assertEqual(info["content_length"], 12345)

        # Catbox HEAD returning Content-Length: 0 must fail before Buffer is called
        with patch.object(
            bp.urllib.request,
            "urlopen",
            return_value=_HeadResp(200, {"Content-Length": "0", "Content-Type": "video/mp4"}),
        ):
            with self.assertRaises(RuntimeError):
                bp.verify_video_url_readable("https://files.catbox.moe/bad.mp4")

    def test_upload_video_to_host_pomf_quax_cloudinary_and_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            vid = Path(tmp) / "cut.mp4"
            vid.write_bytes(b"\x00\x00\x00\x18ftypmp42")

            seen = []

            class _FakeResp:
                def __init__(self, body: bytes, headers: Optional[dict] = None):
                    self._body = body
                    self.status = 200
                    self.headers = headers or {}

                def read(self):
                    return self._body

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def fake_urlopen(req, timeout=0):
                seen.append((req.full_url, req.method, req.data))
                if req.full_url == bp.CATBOX_API_URL:
                    return _FakeResp(b"https://files.catbox.moe/ok123.mp4\n")
                if req.full_url == bp.POMF_API_URL:
                    return _FakeResp(json.dumps({"success": True, "files": [{"url": "https://pomf2.lain.la/f/abc.mp4"}]}).encode())
                if req.full_url == bp.QUAX_API_URL:
                    return _FakeResp(json.dumps({"success": True, "files": [{"url": "https://qu.ax/xyz.mp4"}]}).encode())
                if "api.cloudinary.com" in req.full_url:
                    return _FakeResp(json.dumps({"secure_url": "https://res.cloudinary.com/demo/video/upload/v1/cut.mp4"}).encode())
                if req.method == "HEAD":
                    if "pomf2.lain.la/f/fail.mp4" in req.full_url:
                        return _FakeResp(b"", {"Content-Length": "0"})
                    return _FakeResp(b"", {"Content-Length": "42000", "Content-Type": "video/mp4"})
                raise AssertionError(f"Unexpected URL: {req.full_url}")

            with patch.object(bp.urllib.request, "urlopen", side_effect=fake_urlopen):
                out_catbox = bp.upload_video_to_host(vid, host="catbox", verify_head=False)
                out_pomf = bp.upload_video_to_host(vid, host="pomf")
                out_quax = bp.upload_video_to_host(vid, host="quax")
            self.assertEqual(out_catbox, "https://files.catbox.moe/ok123.mp4")
            self.assertEqual(out_pomf, "https://pomf2.lain.la/f/abc.mp4")
            self.assertEqual(out_quax, "https://qu.ax/xyz.mp4")

            # Cloudinary via env vars
            with (
                patch.object(bp, "_load_cloudinary_env", return_value=("demo_cloud", "unsigned_preset")),
                patch.object(bp.urllib.request, "urlopen", side_effect=fake_urlopen),
            ):
                out_cld = bp.upload_video_to_host(vid, host="auto")
            self.assertEqual(out_cld, "https://res.cloudinary.com/demo/video/upload/v1/cut.mp4")

            # Auto without Cloudinary: pomf fails HEAD (CL=0) -> falls back to quax (NEVER litterbox)
            def fake_pomf_fail_head(req, timeout=0):
                if req.full_url == bp.POMF_API_URL:
                    return _FakeResp(json.dumps({"success": True, "files": [{"url": "https://pomf2.lain.la/f/fail.mp4"}]}).encode())
                return fake_urlopen(req, timeout=timeout)

            with (
                patch.object(bp, "_load_cloudinary_env", return_value=(None, None)),
                patch.object(bp.urllib.request, "urlopen", side_effect=fake_pomf_fail_head),
            ):
                out_auto = bp.upload_video_to_host(vid, host="auto")
            self.assertEqual(out_auto, "https://qu.ax/xyz.mp4")
            self.assertTrue(all(bp.LITTERBOX_API_URL not in u for u, _, _ in seen))

            with self.assertRaises(FileNotFoundError):
                bp.upload_video_to_host(Path(tmp) / "missing.mp4")

    def test_schedule_episode_cuts_dry_run_dedupe_and_live_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cuts = []
            for idx in range(5):
                mp4 = tmp_dir / f"cut_{idx+1}.mp4"
                mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
                cuts.append(
                    {
                        "id": f"ep_cut_{idx+1:02d}",
                        "compositionId": f"BearPixelShort0{idx+1}" if idx < 3 else f"BearPixelTikTok0{idx-2}",
                        "slot_type": "youtube_short" if idx < 3 else "tiktok_extra",
                        "hook_title": f"HOOK #{idx+1}",
                        "video_file": str(mp4),
                        "caption": f"Legenda única do corte {idx+1} #bearpixelbr",
                    }
                )
            manifest = tmp_dir / "tiktok-buffer-manifest.json"
            manifest.write_text(json.dumps({"cuts": cuts}), encoding="utf-8")

            existing = [{"id": "old_1", "text": "Legenda única do corte 1 #bearpixelbr"}]

            with (
                patch.object(bp, "get_tiktok_channel_id", return_value="ch_tk"),
                patch.object(bp, "list_posts", return_value=existing),
                patch.object(bp, "upload_video_to_host") as mock_up,
                patch.object(bp, "create_post") as mock_cp,
            ):
                dry_res = bp.schedule_episode_cuts(
                    manifest_path=manifest,
                    start_date="2026-12-10",
                    dry_run=True,
                )
                self.assertEqual(len(dry_res), 5)
                self.assertEqual(dry_res[0]["status"], "skipped_duplicate")
                self.assertTrue(all(r["status"] == "dry_run" for r in dry_res[1:]))
                mock_up.assert_not_called()
                mock_cp.assert_not_called()

            with (
                patch.object(bp, "get_tiktok_channel_id", return_value="ch_tk"),
                patch.object(bp, "list_posts", return_value=[]),
                patch.object(bp, "upload_video_to_host", side_effect=lambda p, host="catbox": f"https://files.catbox.moe/{p.name}"),
                patch.object(
                    bp,
                    "create_post",
                    return_value={"data": {"createPost": {"post": {"id": "p_new", "status": "scheduled", "dueAt": "2026-12-10T22:00:00Z"}}}},
                ) as mock_live_cp,
            ):
                live_res = bp.schedule_episode_cuts(
                    manifest_path=manifest,
                    start_date="2026-12-10",
                    dry_run=False,
                )
                self.assertEqual(len(live_res), 5)
                self.assertEqual(mock_live_cp.call_count, 5)
                self.assertTrue(all(r["post_id"] == "p_new" for r in live_res))

    def test_edit_post_video_updates_assets_and_raises_on_error(self):
        captured = {}

        def fake_edit(query, variables=None):
            captured["variables"] = variables
            return {
                "data": {
                    "editPost": {
                        "__typename": "PostActionSuccess",
                        "post": {
                            "id": "post_1",
                            "status": "scheduled",
                            "dueAt": "2026-11-25T20:30:00.000Z",
                            "assets": [{"source": "https://res.cloudinary.com/demo/video/upload/v1/ok.mp4"}],
                        },
                    }
                }
            }

        with patch.object(bp, "execute_graphql", side_effect=fake_edit):
            res = bp.edit_post_video("post_1", "https://res.cloudinary.com/demo/video/upload/v1/ok.mp4")

        self.assertEqual(
            captured["variables"]["input"],
            {"id": "post_1", "assets": [{"video": {"url": "https://res.cloudinary.com/demo/video/upload/v1/ok.mp4"}}]},
        )
        self.assertEqual(res["data"]["editPost"]["post"]["status"], "scheduled")

        with patch.object(
            bp,
            "execute_graphql",
            return_value={"data": {"editPost": {"__typename": "InvalidInputError", "message": "Invalid URL"}}},
        ):
            with self.assertRaises(RuntimeError) as ctx:
                bp.edit_post_video("post_1", "https://bad.example/x.mp4")
            self.assertIn("Invalid URL", str(ctx.exception))

    def test_edit_post_updates_due_at_and_video_preserving_omitted_fields(self):
        captured = {}

        def fake_edit(query, variables=None):
            captured["variables"] = variables
            return {
                "data": {
                    "editPost": {
                        "__typename": "PostActionSuccess",
                        "post": {
                            "id": "post_9",
                            "status": "scheduled",
                            "dueAt": "2026-12-03T22:00:00.000Z",
                            "assets": [{"source": "https://res.cloudinary.com/demo/video/upload/v1/re2.mp4"}],
                        },
                    }
                }
            }

        with patch.object(bp, "execute_graphql", side_effect=fake_edit):
            res = bp.edit_post(
                "post_9",
                due_at="2026-12-03T22:00:00Z",
                mode="customScheduled",
                video_url="https://res.cloudinary.com/demo/video/upload/v1/re2.mp4",
            )
        self.assertEqual(
            captured["variables"]["input"],
            {
                "id": "post_9",
                "dueAt": "2026-12-03T22:00:00Z",
                "mode": "customScheduled",
                "assets": [{"video": {"url": "https://res.cloudinary.com/demo/video/upload/v1/re2.mp4"}}],
            },
        )
        self.assertEqual(res["data"]["editPost"]["post"]["dueAt"], "2026-12-03T22:00:00.000Z")

    def test_get_channel_id_for_instagram_and_facebook(self):
        cfg = {
            "channels": {
                "instagram": {"id": "ch_ig_cfg"},
                "facebook": "ch_fb_cfg",
            }
        }
        self.assertEqual(bp.get_channel_id("instagram", cfg), "ch_ig_cfg")
        self.assertEqual(bp.get_channel_id("facebook", cfg), "ch_fb_cfg")
        with patch.object(
            bp,
            "list_channels",
            return_value=[
                {"id": "ch_ig_api", "service": "instagram"},
                {"id": "ch_fb_api", "service": "facebook"},
            ],
        ):
            self.assertEqual(bp.get_channel_id("instagram", {}), "ch_ig_api")
            self.assertEqual(bp.get_channel_id("facebook", {}), "ch_fb_api")

    def test_sanitize_caption_for_service(self):
        raw = "Orquestra em KB!\n\n#zelda #trilhasorora #gamesnotiktok #fyp #bearpixel"
        ig_clean = bp.sanitize_caption_for_service(raw, "instagram")
        self.assertEqual(ig_clean, "Orquestra em KB!\n\n#zelda #trilhasonora #reelsgames #bearpixel")
        fb_clean = bp.sanitize_caption_for_service(raw, "facebook")
        self.assertEqual(fb_clean, ig_clean)
        # Existing #reelsgames must not be duplicated
        raw_dup = "Teste\n#reelsgames #gamesnotiktok"
        self.assertEqual(bp.sanitize_caption_for_service(raw_dup, "instagram"), "Teste\n#reelsgames")

    def test_create_post_instagram_and_facebook_metadata(self):
        captured = []

        def fake_gql(query, variables=None):
            captured.append(variables["input"])
            return {
                "data": {
                    "createPost": {
                        "__typename": "PostActionSuccess",
                        "post": {"id": "post_reel", "status": "scheduled", "dueAt": "2026-11-24T22:00:00Z"},
                    }
                }
            }

        with patch.object(bp, "execute_graphql", side_effect=fake_gql):
            bp.create_post(
                channel_id="ch_ig",
                text="IG Reel",
                video_url="https://res.cloudinary.com/demo/video/upload/v1/reel.mp4",
                due_at="2026-11-24T22:00:00Z",
                service="instagram",
            )
            bp.create_post(
                channel_id="ch_fb",
                text="FB Reel",
                video_url="https://res.cloudinary.com/demo/video/upload/v1/reel.mp4",
                due_at="2026-11-24T22:00:00Z",
                service="facebook",
                first_comment="Link no YouTube: https://youtube.com/watch?v=abc",
            )

        self.assertEqual(
            captured[0]["metadata"],
            {"instagram": {"type": "reel", "shouldShareToFeed": True}},
        )
        self.assertEqual(
            captured[1]["metadata"],
            {"facebook": {"type": "reel", "firstComment": "Link no YouTube: https://youtube.com/watch?v=abc"}},
        )

    def test_schedule_episode_cuts_instagram_and_facebook_reuses_video_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            manifest = tmp_dir / "reels-manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "cuts": [
                            {
                                "id": "zelda_01",
                                "slot_type": "reel",
                                "due_at": "2026-11-24T22:00:00Z",
                                "video_url": "https://res.cloudinary.com/demo/video/upload/v1/z1.mp4",
                                "caption": "Como Hyrule coube em 32 MB?\n\n#trilhasorora #gamesnotiktok #bearpixel",
                                "first_comment": "Assista: https://www.youtube.com/watch?v=e6yl0ZfmaOg",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(bp, "get_channel_id", side_effect=lambda svc: f"ch_{svc}"),
                patch.object(bp, "list_posts", return_value=[]),
                patch.object(bp, "upload_video_to_host") as mock_up,
                patch.object(
                    bp,
                    "create_post",
                    return_value={"data": {"createPost": {"post": {"id": "p_1", "status": "scheduled", "dueAt": "2026-11-24T22:00:00Z"}}}},
                ) as mock_cp,
            ):
                ig_res = bp.schedule_episode_cuts(manifest, service="instagram")
                fb_res = bp.schedule_episode_cuts(manifest, service="facebook")

            mock_up.assert_not_called()
            self.assertEqual(ig_res[0]["service"], "instagram")
            self.assertEqual(fb_res[0]["service"], "facebook")
            self.assertEqual(mock_cp.call_count, 2)
            ig_kwargs = mock_cp.call_args_list[0].kwargs
            fb_kwargs = mock_cp.call_args_list[1].kwargs
            self.assertEqual(ig_kwargs["service"], "instagram")
            self.assertNotIn("#gamesnotiktok", ig_kwargs["text"])
            self.assertIn("#trilhasonora", ig_kwargs["text"])
            self.assertIn("#reelsgames", ig_kwargs["text"])
            self.assertEqual(fb_kwargs["service"], "facebook")
            self.assertEqual(fb_kwargs["first_comment"], "Assista: https://www.youtube.com/watch?v=e6yl0ZfmaOg")


if __name__ == "__main__":
    unittest.main()
