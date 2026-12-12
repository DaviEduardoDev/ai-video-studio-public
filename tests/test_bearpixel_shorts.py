import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = REPO_ROOT / "faceless-toolkit"
if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

import build_bearpixel_shorts as bbs  # noqa: E402


def _make_fake_chapters(count: int, step_sec: float = 5.0) -> list[dict]:
    chapters = []
    for idx in range(count):
        s = round(idx * step_sec, 2)
        e = round(s + step_sec - 0.3, 2)
        chapters.append(
            {
                "id": idx + 1,
                "start_sec": s,
                "end_sec": e,
                "duration_sec": round(e - s, 2),
                "text": f"Capítulo técnico {idx + 1} usando 32 MB no N64 com sucesso.",
            }
        )
    return chapters


def _make_fake_catalog(n_videos: int = 8, n_images: int = 6) -> list[dict]:
    items = []
    for i in range(n_videos):
        items.append(
            {
                "id": f"vid_{i}",
                "path": f"/tmp/vid_{i}.mp4",
                "src": f"broll/vid_{i}.mp4",
                "media_type": "video",
                "duration_sec": 4.0,
                "clip_frames": 120,
                "description": f"Gameplay scene {i}",
                "ranges_sec": [(i * 8.0, i * 8.0 + 4.0)],
            }
        )
    for j in range(n_images):
        items.append(
            {
                "id": f"img_{j}",
                "path": f"/tmp/img_{j}.png",
                "src": f"broll/img_{j}.png",
                "media_type": "image",
                "duration_sec": 0.0,
                "clip_frames": 120,
                "description": f"Hardware diagram {j}",
                "ranges_sec": [(j * 10.0, j * 10.0 + 3.5)],
            }
        )
    return items


class TestBearPixelShortsPipeline(unittest.TestCase):
    def test_clean_whisper_words_and_sentence_chapters(self):
        raw = [
            {"word": "no", "start": 0.0, "end": 0.2},
            {"word": "playstation", "start": 0.21, "end": 0.55},
            {"word": "32", "start": 0.56, "end": 0.72},
            {"word": "mb", "start": 0.73, "end": 0.90},
            {"word": "bastavam.", "start": 0.91, "end": 1.30},
            # Pausa >= 0.48s garante novo capítulo mesmo sem ponto antes, e capitalização
            {"word": "já", "start": 1.90, "end": 2.05},
            {"word": "no", "start": 2.06, "end": 2.20},
            {"word": "n64", "start": 2.21, "end": 2.60},
            {"word": "era", "start": 2.61, "end": 2.80},
            {"word": "midi.", "start": 2.81, "end": 3.20},
        ]
        cleaned = bbs.clean_whisper_words(raw)
        self.assertEqual(cleaned[0]["word"], "No")
        self.assertEqual(cleaned[1]["word"], "PlayStation")
        self.assertEqual(cleaned[3]["word"], "MB")
        self.assertEqual(cleaned[5]["word"], "Já")
        self.assertEqual(cleaned[7]["word"], "N64")
        self.assertEqual(cleaned[9]["word"], "MIDI.")

        chapters = bbs.build_sentence_chapters_from_words(cleaned)
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0]["text"], "No PlayStation 32 MB bastavam.")
        self.assertEqual(chapters[1]["text"], "Já no N64 era MIDI.")

    def test_curate_shorts_heuristic_non_overlapping_when_long(self):
        # Narração longa (~300s): 5 cortes não sobrepostos (3 YT Shorts + 2 TikTok Extras mais longos)
        chapters = _make_fake_chapters(60, step_sec=5.0)
        catalog = _make_fake_catalog(n_videos=18, n_images=8)
        curated = bbs.curate_shorts_heuristic(chapters, catalog, topic_hint="GTA San Andreas")
        self.assertEqual(len(curated), 5)

        prev_end = 0
        yt_items = [c for c in curated if c["slot_type"] == "youtube_short"]
        tt_items = [c for c in curated if c["slot_type"] == "tiktok_extra"]
        self.assertEqual(len(yt_items), 3)
        self.assertEqual(len(tt_items), 2)

        for item in curated:
            self.assertGreater(item["start_chapter_id"], prev_end)
            self.assertGreaterEqual(item["end_chapter_id"], item["start_chapter_id"])
            self.assertNotIn("//", item["hook_title"])
            self.assertEqual(item["hook_title"], item["hook_title"].upper())
            prev_end = item["end_chapter_id"]

        for yt in yt_items:
            self.assertEqual(yt["target_platforms"], ["youtube", "tiktok"])
        for tt in tt_items:
            self.assertEqual(tt["target_platforms"], ["tiktok"])
            raw_dur = (
                chapters[tt["end_chapter_id"] - 1]["end_sec"]
                - chapters[tt["start_chapter_id"] - 1]["start_sec"]
            )
            self.assertGreaterEqual(raw_dur, 60.0)

    def test_curate_shorts_heuristic_legacy_3_only_non_overlapping(self):
        chapters = _make_fake_chapters(32, step_sec=5.0)  # ~160s (>= 108s)
        catalog = _make_fake_catalog()
        curated = bbs.curate_shorts_heuristic(
            chapters, catalog, topic_hint="PS1 vs N64", yt_count=3, tiktok_extra_count=0
        )
        self.assertEqual(len(curated), 3)

        prev_end = 0
        for item in curated:
            self.assertEqual(item["slot_type"], "youtube_short")
            self.assertGreater(item["start_chapter_id"], prev_end)
            self.assertGreaterEqual(item["end_chapter_id"], item["start_chapter_id"])
            prev_end = item["end_chapter_id"]

    def test_curate_shorts_heuristic_fallback_when_short(self):
        chapters = _make_fake_chapters(10, step_sec=5.0)  # ~50s (< 140s)
        catalog = _make_fake_catalog()
        curated = bbs.curate_shorts_heuristic(chapters, catalog, topic_hint="Video Curto")
        self.assertEqual(len(curated), 5)
        for item in curated:
            self.assertGreaterEqual(item["end_chapter_id"], item["start_chapter_id"])
            self.assertNotIn("//", item["hook_title"])

    def test_build_timed_scenes_strict_contract_yt_and_tiktok_extra(self):
        catalog = _make_fake_catalog(n_videos=18, n_images=8)
        preferred = [(catalog[18], 3.5), (catalog[0], 3.8), (catalog[19], 3.6)]
        for total_frames, min_cuts in ((1260, 10), (2100, 16)):  # 42s YT Short & 70s TikTok Extra
            scenes = bbs.build_timed_scenes(total_frames, preferred, catalog)
            self.assertGreaterEqual(len(scenes), min_cuts)
            self.assertEqual(scenes[0]["media_type"], "video")
            self.assertEqual(scenes[0]["start_frame"], 0)
            self.assertEqual(scenes[-1]["end_frame"], total_frames)

            seen_srcs = set()
            cursor = 0
            for sc in scenes:
                self.assertEqual(sc["start_frame"], cursor)
                dur = sc["end_frame"] - sc["start_frame"]
                self.assertGreaterEqual(dur, 90)
                self.assertLessEqual(dur, 135)
                self.assertNotIn(sc["src"], seen_srcs)
                seen_srcs.add(sc["src"])
                if sc["media_type"] == "image":
                    self.assertTrue(sc["background_video"])
                    self.assertGreater(sc["background_clip_frames"], 0)
                cursor = sc["end_frame"]

    def test_end_to_end_main_with_synthetic_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            remotion_dir = tmp_dir / "remotion-studio"
            broll_dir = remotion_dir / "public/broll"
            src_dir = remotion_dir / "src"
            broll_dir.mkdir(parents=True, exist_ok=True)
            src_dir.mkdir(parents=True, exist_ok=True)

            # Gera áudio sintético de 18s
            audio_path = remotion_dir / "public/voiceover.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=18",
                    "-c:a", "libmp3lame", "-b:a", "128k", str(audio_path),
                ],
                check=True,
            )

            # Gera 2 vídeos longos sintéticos de 22s para validar auto-segmentação sem repetições
            for idx, color in enumerate(("blue", "red")):
                vid_path = broll_dir / f"gameplay_{idx}.mp4"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-i", f"color=c={color}:s=320x180:d=22",
                        "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid_path),
                    ],
                    check=True,
                )

            # Gera 2 imagens sintéticas PNG
            for idx, color in enumerate(("green", "gold")):
                img_path = broll_dir / f"diagram_{idx}.png"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-i", f"color=c={color}:s=320x180",
                        "-frames:v", "1", str(img_path),
                    ],
                    check=True,
                )

            # Gera captions.json cobrindo os 18s em frases completas
            captions = []
            t = 0.2
            for sent in range(6):
                for w_idx, tok in enumerate(["O", "cartucho", "de", "32", "MB", "funciona."]):
                    captions.append({"word": tok, "start": round(t, 2), "end": round(t + 0.35, 2)})
                    t += 0.40
                t += 0.55
            captions_path = src_dir / "captions.json"
            captions_path.write_text(json.dumps(captions, ensure_ascii=False), encoding="utf-8")

            rc = bbs.main(
                [
                    "--slug", "ep-teste-sintetico",
                    "--audio", str(audio_path),
                    "--captions", str(captions_path),
                    "--broll-dir", str(broll_dir),
                    "--timeline", str(src_dir / "missing-timeline.json"),
                    "--topic", "Teste Sintético",
                    "--no-ai",
                    "--allow-short-audio",
                    "--remotion-dir", str(remotion_dir),
                ]
            )
            self.assertEqual(rc, 0)

            main_json = remotion_dir / "src/shorts-data.json"
            archive_json = remotion_dir / "out/shorts/ep-teste-sintetico/shorts-data.json"
            manifest_json = remotion_dir / "out/shorts/ep-teste-sintetico/tiktok-buffer-manifest.json"
            self.assertTrue(main_json.exists())
            self.assertTrue(archive_json.exists())
            self.assertTrue(manifest_json.exists())

            data = json.loads(main_json.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 5)
            expected_comps = [
                "BearPixelShort01",
                "BearPixelShort02",
                "BearPixelShort03",
                "BearPixelTikTok01",
                "BearPixelTikTok02",
            ]
            self.assertEqual([e["compositionId"] for e in data], expected_comps)

            for idx, entry in enumerate(data):
                self.assertNotIn("//", entry["hook_title"])
                audio_out = remotion_dir / "public" / entry["audio_file"]
                self.assertTrue(audio_out.exists())
                self.assertGreater(audio_out.stat().st_size, 0)

                last_word_end = entry["words"][-1]["end_frame"] if entry["words"] else 0
                self.assertGreaterEqual(entry["total_frames"], last_word_end + 20)

                srcs = [sc["src"] for sc in entry["scenes"]]
                self.assertEqual(len(srcs), len(set(srcs)))
                self.assertEqual(entry["scenes"][0]["media_type"], "video")

                if idx < 3:
                    self.assertEqual(entry["slot_type"], "youtube_short")
                    self.assertEqual(entry["target_platforms"], ["youtube", "tiktok"])
                    self.assertFalse(entry["hide_cta_arrow"])
                    self.assertEqual(entry["cta_text"], bbs.DEFAULT_YT_CTA)
                else:
                    self.assertEqual(entry["slot_type"], "tiktok_extra")
                    self.assertEqual(entry["target_platforms"], ["tiktok"])
                    self.assertTrue(entry["hide_cta_arrow"])
                    self.assertEqual(entry["cta_text"], bbs.DEFAULT_TIKTOK_CTA)

            manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
            self.assertEqual(manifest["total_cuts"], 5)
            self.assertEqual(manifest["youtube_shorts_count"], 3)
            self.assertEqual(manifest["tiktok_extras_count"], 2)
            self.assertEqual(len(manifest["cuts"]), 5)

            # Verifica modo legado --tiktok-extras 0 gerando apenas os 3 YouTube Shorts
            rc_legacy = bbs.main(
                [
                    "--slug", "ep-teste-legado",
                    "--audio", str(audio_path),
                    "--captions", str(captions_path),
                    "--broll-dir", str(broll_dir),
                    "--timeline", str(src_dir / "missing-timeline.json"),
                    "--topic", "Teste Legado",
                    "--tiktok-extras", "0",
                    "--no-ai",
                    "--allow-short-audio",
                    "--remotion-dir", str(remotion_dir),
                ]
            )
            self.assertEqual(rc_legacy, 0)
            legacy_data = json.loads(main_json.read_text(encoding="utf-8"))
            self.assertEqual(len(legacy_data), 3)
            self.assertEqual(
                [e["compositionId"] for e in legacy_data],
                ["BearPixelShort01", "BearPixelShort02", "BearPixelShort03"],
            )

    def test_shell_scripts_syntax_and_executable(self):
        scripts = [
            TOOLKIT_DIR / "make_bearpixel_shorts.sh",
            TOOLKIT_DIR / "make_bearpixel_video.sh",
            TOOLKIT_DIR / "render_custom_video.sh",
        ]
        for script in scripts:
            self.assertTrue(script.exists(), f"Missing {script}")
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((TOOLKIT_DIR / "make_bearpixel_shorts.sh").stat().st_mode & 0o111)


if __name__ == "__main__":
    unittest.main()
