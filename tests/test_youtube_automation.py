import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = REPO_ROOT / "faceless-toolkit"
if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

import youtube_analytics as yta  # noqa: E402
import youtube_auth as ytauth  # noqa: E402
import youtube_publisher as ytp  # noqa: E402


class TestYouTubeAuth(unittest.TestCase):
    def test_find_client_secret_prefers_explicit_then_secrets_then_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secrets_dir = root / "faceless-toolkit" / ".secrets"
            secrets_dir.mkdir(parents=True)

            root_secret = root / "client_secret_root.json"
            root_secret.write_text('{"installed": {}}', encoding="utf-8")
            self.assertEqual(ytauth.find_client_secret_file(repo_root=root), root_secret)

            inner_secret = secrets_dir / "client_secret_inner.json"
            inner_secret.write_text('{"installed": {}}', encoding="utf-8")
            self.assertEqual(ytauth.find_client_secret_file(repo_root=root), inner_secret)

            explicit = root / "custom.json"
            explicit.write_text('{"installed": {}}', encoding="utf-8")
            self.assertEqual(
                ytauth.find_client_secret_file(explicit_path=explicit, repo_root=root),
                explicit,
            )

    def test_find_client_secret_raises_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                ytauth.find_client_secret_file(repo_root=Path(tmp))

    def test_save_token_sets_restricted_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / "secrets" / "youtube_token.json"
            creds = MagicMock()
            creds.to_json.return_value = '{"token": "fake-token", "refresh_token": "fake-refresh"}'

            ytauth.save_token_file(creds, token_path)
            self.assertTrue(token_path.exists())
            mode = stat.S_IMODE(os.stat(token_path).st_mode)
            self.assertEqual(mode, 0o600)


class TestYouTubePublisher(unittest.TestCase):
    def test_parse_tags_dedupes_and_respects_500_char_budget(self) -> None:
        tags = ytp.parse_tags("zelda, n64, Zelda, retro gaming, " + ", ".join(f"tag{i:03d}" for i in range(120)))
        self.assertEqual(tags[:3], ["zelda", "n64", "retro gaming"])
        total_len = sum(len(t) for t in tags) + max(0, len(tags) - 1)
        self.assertLessEqual(total_len, 500)

    def test_build_video_metadata_rejects_publish_at_when_not_private(self) -> None:
        with self.assertRaises(ValueError):
            ytp.build_video_metadata(
                title="Teste",
                description="Desc",
                privacy_status="public",
                publish_at="2026-12-01T18:00:00Z",
            )

    def test_upload_video_detects_unverified_private_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            video_file = Path(tmp) / "video.mp4"
            video_file.write_bytes(b"\x00\x00\x00\x18ftypmp42")

            mock_yt = MagicMock()
            insert_req = MagicMock()
            status_prog = MagicMock()
            status_prog.progress.return_value = 0.5
            insert_req.next_chunk.side_effect = [
                (status_prog, None),
                (None, {"id": "abc123", "status": {"privacyStatus": "private"}}),
            ]
            mock_yt.videos.return_value.insert.return_value = insert_req

            seen_progress = []
            res = ytp.upload_video(
                mock_yt,
                video_file,
                title="Como Zelda Coube em 32 MB",
                description="Resumo técnico",
                tags=["zelda", "n64"],
                privacy_status="public",
                progress_cb=seen_progress.append,
            )

            self.assertEqual(res["video_id"], "abc123")
            self.assertEqual(res["actual_privacy"], "private")
            self.assertTrue(res["private_locked_warning"])
            self.assertEqual(seen_progress, [0.5, 1.0])

    def test_upload_caption_updates_existing_or_inserts_new(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            srt_file = Path(tmp) / "subs.srt"
            srt_file.write_text("1\n00:00:00,000 --> 00:00:02,000\nOlá\n", encoding="utf-8")

            mock_yt = MagicMock()
            # Existing track matches language + name -> should call update
            mock_yt.captions.return_value.list.return_value.execute.return_value = {
                "items": [{"id": "cap_1", "snippet": {"language": "pt-BR", "name": "Português (Brasil)"}}]
            }
            mock_yt.captions.return_value.update.return_value.execute.return_value = {"id": "cap_1"}

            res_upd = ytp.upload_caption(mock_yt, "vid1", srt_file)
            self.assertEqual(res_upd["action"], "updated")
            mock_yt.captions.return_value.update.assert_called_once()

            # Different language -> should call insert
            mock_yt.captions.return_value.insert.return_value.execute.return_value = {"id": "cap_2"}
            res_ins = ytp.upload_caption(mock_yt, "vid1", srt_file, language="en", name="English")
            self.assertEqual(res_ins["action"], "inserted")
            mock_yt.captions.return_value.insert.assert_called_once()

    def test_update_video_preserves_existing_snippet_fields(self) -> None:
        mock_yt = MagicMock()
        mock_yt.videos.return_value.list.return_value.execute.return_value = {
            "items": [
                {
                    "id": "vid_9",
                    "snippet": {
                        "title": "Old Title",
                        "description": "Old Desc",
                        "categoryId": "20",
                        "tags": ["n64"],
                    },
                    "status": {"privacyStatus": "private"},
                }
            ]
        }
        mock_yt.videos.return_value.update.return_value.execute.return_value = {
            "id": "vid_9",
            "snippet": {"title": "New Title"},
            "status": {"privacyStatus": "public"},
        }

        ytp.update_video(mock_yt, "vid_9", title="New Title", privacy_status="public")
        kwargs = mock_yt.videos.return_value.update.call_args.kwargs
        body = kwargs["body"]
        self.assertEqual(body["snippet"]["title"], "New Title")
        self.assertEqual(body["snippet"]["description"], "Old Desc")
        self.assertEqual(body["snippet"]["categoryId"], "20")
        self.assertEqual(body["status"]["privacyStatus"], "public")

    def test_update_video_publish_at_updates_only_writable_status_fields(self) -> None:
        mock_yt = MagicMock()
        mock_yt.videos.return_value.list.return_value.execute.return_value = {
            "items": [
                {
                    "id": "vid_sched",
                    "snippet": {"title": "Scheduled Title"},
                    "status": {
                        "uploadStatus": "processed",
                        "madeForKids": False,
                        "selfDeclaredMadeForKids": False,
                        "embeddable": True,
                        "license": "youtube",
                        "publicStatsViewable": True,
                        "privacyStatus": "private",
                        "publishAt": "2026-11-25T21:00:00Z",
                    },
                }
            ]
        }
        mock_yt.videos.return_value.update.return_value.execute.return_value = {
            "id": "vid_sched",
            "status": {
                "privacyStatus": "private",
                "publishAt": "2026-11-25T20:00:00Z",
            },
        }

        res = ytp.update_video(mock_yt, "vid_sched", publish_at="2026-11-25T20:00:00Z")
        kwargs = mock_yt.videos.return_value.update.call_args.kwargs
        self.assertEqual(kwargs["part"], "status")
        body = kwargs["body"]
        self.assertNotIn("snippet", body)
        status_body = body["status"]
        self.assertNotIn("uploadStatus", status_body)
        self.assertNotIn("madeForKids", status_body)
        self.assertEqual(status_body["selfDeclaredMadeForKids"], False)
        self.assertEqual(status_body["embeddable"], True)
        self.assertEqual(status_body["license"], "youtube")
        self.assertEqual(status_body["publicStatsViewable"], True)
        self.assertEqual(status_body["privacyStatus"], "private")
        self.assertEqual(status_body["publishAt"], "2026-11-25T20:00:00Z")
        self.assertEqual(res["publish_at"], "2026-11-25T20:00:00Z")

        with self.assertRaises(ValueError):
            ytp.update_video(
                mock_yt,
                "vid_sched",
                privacy_status="public",
                publish_at="2026-11-25T20:00:00Z",
            )


class TestYouTubeAnalyticsAndReporting(unittest.TestCase):
    def test_parse_reach_csv_aggregates_impressions_and_weighted_ctr(self) -> None:
        csv_data = (
            "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
            "20261115,CH1,VID_A,100,0.05\n"
            "20261116,CH1,VID_A,300,0.09\n"
            "20261116,CH1,VID_B,200,0.04\n"
        )
        agg = yta.aggregate_reach_rows(yta.parse_reach_csv(csv_data))
        self.assertEqual(agg["VID_A"]["impressions"], 400)
        # (100*0.05 + 300*0.09) / 400 = (5 + 27)/400 = 0.08
        self.assertAlmostEqual(agg["VID_A"]["ctr"], 0.08, places=6)
        self.assertEqual(agg["VID_A"]["estimated_clicks"], 32.0)
        self.assertEqual(agg["VID_B"]["impressions"], 200)
        self.assertAlmostEqual(agg["VID_B"]["ctr"], 0.04, places=6)

    def test_ensure_reach_jobs_creates_only_missing_report_types(self) -> None:
        mock_rep = MagicMock()
        mock_rep.jobs.return_value.list.return_value.execute.return_value = {
            "jobs": [{"id": "job_1", "reportTypeId": "channel_reach_basic_a1", "name": "BearPixel Basic"}]
        }
        mock_rep.jobs.return_value.create.return_value.execute.return_value = {
            "id": "job_2",
            "reportTypeId": "channel_reach_combined_a1",
        }

        jobs = yta.ensure_reach_jobs(mock_rep)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["status"], "existing")
        self.assertEqual(jobs[1]["status"], "created")
        mock_rep.jobs.return_value.create.assert_called_once()

    def test_fetch_video_breakdown_combines_summary_traffic_and_retention(self) -> None:
        mock_analytics = MagicMock()
        mock_analytics.reports.return_value.query.return_value.execute.side_effect = [
            {
                "columnHeaders": [
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                    {"name": "averageViewDuration"},
                    {"name": "averageViewPercentage"},
                ],
                "rows": [[157, 293, 112, 36.1]],
            },
            {
                "columnHeaders": [
                    {"name": "insightTrafficSourceType"},
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                ],
                "rows": [["BROWSE_FEATURES", 137, 250], ["YT_SEARCH", 6, 12]],
            },
            {
                "columnHeaders": [
                    {"name": "elapsedVideoTimeRatio"},
                    {"name": "audienceWatchRatio"},
                    {"name": "relativeRetentionPerformance"},
                ],
                "rows": [[0.1, 0.72, 0.55], [0.5, 0.39, 0.51]],
            },
        ]

        data = yta.fetch_video_breakdown(mock_analytics, "e6yl0ZfmaOg", "2026-11-11", "2026-11-17")
        self.assertEqual(data["summary"]["views"], 157)
        self.assertEqual(data["traffic_sources"][0]["insightTrafficSourceType"], "BROWSE_FEATURES")
        self.assertEqual(len(data["retention_curve"]), 2)

    def test_reply_to_comment_rejects_blank_text(self) -> None:
        mock_yt = MagicMock()
        with self.assertRaises(ValueError):
            yta.reply_to_comment(mock_yt, "thread_1", "   ")

    def test_deduplicate_reports_keeps_latest_backfill_per_window(self) -> None:
        reports = [
            {
                "id": "old_day15",
                "startTime": "2026-11-15T08:00:00Z",
                "endTime": "2026-11-16T08:00:00Z",
                "createTime": "2026-11-18T06:50:55Z",
            },
            {
                "id": "new_day15",
                "startTime": "2026-11-15T08:00:00Z",
                "endTime": "2026-11-16T08:00:00Z",
                "createTime": "2026-11-21T12:58:26Z",
            },
            {
                "id": "day14",
                "startTime": "2026-11-14T08:00:00Z",
                "endTime": "2026-11-15T08:00:00Z",
                "createTime": "2026-11-17T06:00:00Z",
            },
            {"id": "missing_a", "createTime": "2026-11-10T00:00:00Z"},
            {"id": "missing_b", "createTime": "2026-11-11T00:00:00Z"},
        ]
        deduped = yta.deduplicate_reports(reports)
        self.assertEqual([r["id"] for r in deduped], ["new_day15", "day14", "missing_b", "missing_a"])

    def test_fetch_reach_summary_deduplicates_backfill_reports_and_paginates(self) -> None:
        mock_rep = MagicMock()
        mock_rep.jobs.return_value.list.return_value.execute.return_value = {
            "jobs": [{"id": "job_basic", "reportTypeId": "channel_reach_basic_a1"}]
        }
        mock_rep.jobs.return_value.reports.return_value.list.return_value.execute.side_effect = [
            {
                "reports": [
                    {
                        "id": "d20_old",
                        "startTime": "2026-11-20T08:00:00Z",
                        "endTime": "2026-11-21T08:00:00Z",
                        "createTime": "2026-11-22T07:34:03Z",
                        "downloadUrl": "https://example.test/d20_old.csv",
                    },
                    {
                        "id": "d19_old",
                        "startTime": "2026-11-19T08:00:00Z",
                        "endTime": "2026-11-20T08:00:00Z",
                        "createTime": "2026-11-21T00:44:51Z",
                        "downloadUrl": "https://example.test/d19_old.csv",
                    },
                    {
                        "id": "d18_only",
                        "startTime": "2026-11-18T08:00:00Z",
                        "endTime": "2026-11-19T08:00:00Z",
                        "createTime": "2026-11-20T03:00:00Z",
                        "downloadUrl": "https://example.test/d18_only.csv",
                    },
                ],
                "nextPageToken": "page_2",
            },
            {
                "reports": [
                    {
                        "id": "d20_new",
                        "startTime": "2026-11-20T08:00:00Z",
                        "endTime": "2026-11-21T08:00:00Z",
                        "createTime": "2026-11-24T14:08:06Z",
                        "downloadUrl": "https://example.test/d20_new.csv",
                    },
                    {
                        "id": "d19_new",
                        "startTime": "2026-11-19T08:00:00Z",
                        "endTime": "2026-11-20T08:00:00Z",
                        "createTime": "2026-11-23T13:54:40Z",
                        "downloadUrl": "https://example.test/d19_new.csv",
                    },
                ]
            },
        ]

        csv_by_url = {
            "https://example.test/d20_new.csv": (
                "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
                "20261120,CH1,VID_GBA,1744,0.0568\n"
            ),
            "https://example.test/d19_new.csv": (
                "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
                "20261119,CH1,VID_GBA,802,0.0686\n"
            ),
        }

        def fake_get(url: str, timeout: int = 60) -> MagicMock:
            resp = MagicMock()
            resp.text = csv_by_url[url]
            return resp

        with patch.object(yta, "AuthorizedSession") as mock_session_cls:
            mock_session = mock_session_cls.return_value
            mock_session.get.side_effect = fake_get

            summary = yta.fetch_reach_summary(
                mock_rep,
                MagicMock(),
                max_reports=2,
            )

        self.assertEqual(
            mock_rep.jobs.return_value.reports.return_value.list.call_args_list[0].kwargs,
            {"jobId": "job_basic"},
        )
        self.assertEqual(
            mock_rep.jobs.return_value.reports.return_value.list.call_args_list[1].kwargs,
            {"jobId": "job_basic", "pageToken": "page_2"},
        )
        fetched_urls = [call.args[0] for call in mock_session.get.call_args_list]
        self.assertEqual(
            fetched_urls,
            ["https://example.test/d20_new.csv", "https://example.test/d19_new.csv"],
        )
        self.assertEqual(summary["reports_found"], 5)
        self.assertEqual(summary["unique_reports"], 3)
        self.assertEqual(summary["duplicates_skipped"], 2)
        self.assertEqual(summary["reports_parsed"], 2)
        self.assertEqual(summary["videos"]["VID_GBA"]["impressions"], 2546)

    def test_aggregate_reach_rows_preserves_multi_row_same_date_for_combined_reports(self) -> None:
        csv_data = (
            "date,channel_id,video_id,device_type,traffic_source_type,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
            "20261120,CH1,VID_A,DESKTOP,3,100,0.06\n"
            "20261120,CH1,VID_A,MOBILE,3,200,0.03\n"
            "20261120,CH1,VID_A,MOBILE,7,50,0.10\n"
        )
        agg = yta.aggregate_reach_rows(yta.parse_reach_csv(csv_data))
        self.assertEqual(agg["VID_A"]["impressions"], 350)
        # (100*0.06 + 200*0.03 + 50*0.10) / 350 = (6 + 6 + 5) / 350 = 17/350
        self.assertAlmostEqual(agg["VID_A"]["estimated_clicks"], 17.0, places=2)
        self.assertAlmostEqual(agg["VID_A"]["ctr"], 17.0 / 350.0, places=6)


if __name__ == "__main__":
    unittest.main()
