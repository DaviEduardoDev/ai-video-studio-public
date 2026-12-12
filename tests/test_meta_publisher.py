import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = REPO_ROOT / "faceless-toolkit"
if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

import meta_publisher as mp  # noqa: E402


class TestMetaPublisher(unittest.TestCase):
    def test_load_meta_config_fallback_to_env(self):
        mock_file = MagicMock()
        mock_file.exists.return_value = False
        with patch.dict("os.environ", {"META_FB_PAGE_ID": "12345", "META_FB_PAGE_ACCESS_TOKEN": "token_abc"}):
            with patch("meta_publisher.META_SECRETS_FILE", mock_file):
                cfg = mp.load_meta_config()
                self.assertEqual(cfg.get("fb_page_id"), "12345")
                self.assertEqual(cfg.get("fb_page_access_token"), "token_abc")

    @patch("urllib.request.urlopen")
    def test_meta_request_get(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps({"data": [{"id": "1", "name": "Test"}]}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        res = mp.meta_request("me", params={"fields": "id,name"}, access_token="test_tok")
        self.assertIn("data", res)
        self.assertEqual(res["data"][0]["name"], "Test")

    @patch("urllib.request.urlopen")
    def test_publish_facebook_post_scheduled(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps({"id": "post_123"}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        cfg = {"fb_page_id": "page_999", "fb_page_access_token": "token_xyz", "graph_api_version": "v22.0"}
        res = mp.publish_facebook_post(
            message="Hello World",
            scheduled_publish_time=1700000000,
            config=cfg,
        )
        self.assertEqual(res.get("id"), "post_123")

    @patch("meta_publisher.meta_request")
    def test_publish_instagram_reel_success(self, mock_req):
        # Step 1: container creation -> {"id": "container_123"}
        # Check container: status_code FINISHED
        # Step 2: publish container -> {"id": "media_published_999"}
        mock_req.side_effect = [
            {"id": "container_123"},
            {"status_code": "FINISHED"},
            {"id": "media_published_999"},
        ]
        cfg = {"ig_user_id": "ig_123", "fb_page_access_token": "token_abc"}
        res = mp.publish_instagram_reel(video_url="https://example.com/video.mp4", caption="Awesome reel", config=cfg)
        self.assertEqual(res.get("id"), "media_published_999")
        self.assertEqual(mock_req.call_count, 3)

    @patch("meta_publisher.meta_request")
    def test_publish_thread_success(self, mock_req):
        # Step 1: create thread container -> {"id": "th_cont_1"}
        # Step 2: publish container -> {"id": "th_pub_1"}
        mock_req.side_effect = [
            {"id": "th_cont_1"},
            {"id": "th_pub_1"},
        ]
        cfg = {"threads_user_id": "th_user", "threads_access_token": "th_tok"}
        res = mp.publish_thread(text="Hello Threads!", config=cfg)
        self.assertEqual(res.get("id"), "th_pub_1")
        self.assertEqual(mock_req.call_count, 2)

    @patch("meta_publisher.meta_request")
    def test_reply_instagram_comment(self, mock_req):
        mock_req.return_value = {"id": "reply_123"}
        cfg = {"fb_page_access_token": "tok"}
        res = mp.reply_instagram_comment("comment_99", "Obrigado!", config=cfg)
        self.assertEqual(res.get("id"), "reply_123")


if __name__ == "__main__":
    unittest.main()
