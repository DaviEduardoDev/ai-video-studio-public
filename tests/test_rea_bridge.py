#!/usr/bin/env python3
"""Testes unitários e de integração para a ponte rea-video <-> ai-video-studio."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = REPO_ROOT / "faceless-toolkit"
REA_DIR = REPO_ROOT / "rea-video"

if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

import rea_bridge


def _assert_no_double_slashes(value: object, trace: str = "root") -> None:
    if isinstance(value, str):
        if "//" in value and not value.startswith(("http://", "https://")):
            raise AssertionError(f"Barra dupla encontrada em {trace}: {value!r}")
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _assert_no_double_slashes(item, f"{trace}[{idx}]")
    elif isinstance(value, dict):
        for key, val in value.items():
            _assert_no_double_slashes(val, f"{trace}.{key}")


class TestReaBridgeUnit(unittest.TestCase):
    def test_build_rea_env_bridges_openrouter_and_skips_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text(
                "OPENROUTER_API_KEY=sk-openrouter-real\nOPENROUTER_MODEL=anthropic/claude-sonnet-4.5\n",
                encoding="utf-8",
            )
            env = rea_bridge.build_rea_env(base_env={}, repo_root=root, enable_vlm_openrouter=True)
            self.assertEqual(env["REA_VLM_API_KEY"], "sk-openrouter-real")
            self.assertEqual(env["REA_VLM_BASE_URL"], "https://openrouter.ai/api/v1")
            self.assertEqual(env["REA_VLM_MEDIA"], "frames")
            self.assertEqual(env["REA_VLM_MODEL"], "google/gemini-2.5-flash")

            # Override explícito deve prevalecer
            custom = rea_bridge.build_rea_env(
                base_env={"REA_VLM_API_KEY": "explicit-key", "REA_VLM_MODEL": "qwen-vl-max"},
                repo_root=root,
                enable_vlm_openrouter=True,
            )
            self.assertEqual(custom["REA_VLM_API_KEY"], "explicit-key")
            self.assertEqual(custom["REA_VLM_MODEL"], "qwen-vl-max")

            # Placeholder não pode virar chave ativa
            (root / ".env").write_text("OPENROUTER_API_KEY=COLE_SUA_CHAVE_AQUI\n", encoding="utf-8")
            placeholder_env = rea_bridge.build_rea_env(base_env={}, repo_root=root, enable_vlm_openrouter=True)
            self.assertNotIn("REA_VLM_API_KEY", placeholder_env)

    def test_parse_srt_to_word_timings(self) -> None:
        srt = (
            "1\n"
            "00:00:00,500 --> 00:00:01,700\n"
            "Olá mundo Remotion\n\n"
            "2\n"
            "00:00:02,000 --> 00:00:03,000\n"
            "Corte perfeito\n"
        )
        words = rea_bridge.parse_srt_to_word_timings(srt)
        self.assertEqual([w["word"] for w in words], ["Olá", "mundo", "Remotion", "Corte", "perfeito"])
        self.assertAlmostEqual(words[0]["start"], 0.5, places=3)
        self.assertAlmostEqual(words[2]["end"], 1.7, places=3)
        for idx in range(len(words) - 1):
            self.assertLessEqual(words[idx]["end"], words[idx + 1]["start"] + 1e-6)

    def test_convert_breakdown_to_remotion_9x16_and_16x9(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "ref_out"
            pack_dir = out_dir / "packaging"
            stems_dir = out_dir / "stems"
            pub_ref = Path(tmp) / "public_ref"
            pack_dir.mkdir(parents=True)
            stems_dir.mkdir(parents=True)
            (stems_dir / "vocals.wav").write_bytes(b"RIFF0000WAVE")
            (stems_dir / "music.wav").write_bytes(b"RIFF0000WAVE")

            # Vídeo horizontal gravado em celular com rotation=90 -> exibido como 9:16
            breakdown = {
                "source": {
                    "filename": "ad_vertical.mp4",
                    "duration": 10.0,
                    "width": 1920,
                    "height": 1080,
                    "rotation": 90,
                    "has_audio": True,
                },
                "summary": {
                    "verdict": "mixed",
                    "duration": 10.0,
                    "shots": 3,
                    "avg_shot_s": 3.33,
                    "production_mix": [
                        {"label": "live_action", "seconds": 6.0, "ratio": 0.6},
                        {"label": "code_render", "seconds": 4.0, "ratio": 0.4},
                    ],
                },
                "shots": [
                    {
                        "id": "shot_001",
                        "index": 1,
                        "start": 0.0,
                        "end": 3.0,
                        "duration": 3.0,
                        "transition_in": "cut",
                        "base": {"label": "code_render"},
                        "features": {"camera": "zoom_in", "zoom_per_s": 0.08, "pan_px_per_s": 2.0},
                    },
                    {
                        "id": "shot_002",
                        "index": 2,
                        "start": 3.0,
                        "end": 6.5,
                        "duration": 3.5,
                        "transition": {"type": "dissolve"},
                        "base": {"label": "live_action"},
                        "features": {"camera": "pan", "zoom_per_s": 0.0, "pan_px_per_s": 42.0, "pan_dir_deg": 0.0},
                    },
                    {
                        "id": "shot_003",
                        "index": 3,
                        "start": 6.5,
                        "end": 10.0,
                        "duration": 3.5,
                        "transition_in": "wipe",
                        "base": {"label": "still"},
                        "features": {"camera": "zoom_out", "zoom_per_s": -0.05, "pan_px_per_s": 0.0},
                    },
                ],
                "audio": {
                    "has_audio": True,
                    "silence_ratio": 0.05,
                    "peak_dbfs": -1.5,
                    "beat_synced_edit": True,
                    "cuts_on_beat_ratio": 0.8,
                    "music": {
                        "tempo_bpm": 120.0,
                        "beats": [0.5, 1.0, 1.5, 2.0, 2.5, 3.0],
                        "key": {"tonic": "A", "mode": "minor"},
                    },
                },
            }
            timeline_pack = {
                "text": [
                    {"id": "t1", "kind": "title", "t0": 0.2, "t1": 2.5, "text": "GANCHO FORTE", "bbox": [0.1, 0.2, 0.8, 0.08]},
                    {"id": "s1", "kind": "subtitle", "t0": 0.5, "t1": 2.0, "text": "Teste rápido", "bbox": [0.1, 0.65, 0.8, 0.06]},
                ],
                "sfx": [{"t": 0.0, "type": "whoosh", "description": "entrada"}],
            }
            (out_dir / "breakdown.json").write_text(json.dumps(breakdown), encoding="utf-8")
            (pack_dir / "timeline.json").write_text(json.dumps(timeline_pack), encoding="utf-8")
            (pack_dir / "subtitles.srt").write_text(
                "1\n00:00:00,500 --> 00:00:02,000\nTeste rápido\n",
                encoding="utf-8",
            )

            res = rea_bridge.convert_breakdown_to_remotion(
                out_dir,
                fps=30,
                export_assets=True,
                public_ref_root=pub_ref,
            )
            clips = res["broll_timeline"]
            self.assertEqual(len(clips), 3)
            self.assertEqual(clips[0]["motion"], "zoom-in")
            self.assertEqual(clips[1]["motion"], "pan-right")
            self.assertEqual(clips[1]["transition"], "crossfade")
            self.assertEqual(clips[2]["motion"], "zoom-out")
            self.assertEqual(clips[2]["type"], "image")
            self.assertEqual(clips[2]["transition"], "wipe")
            self.assertEqual(clips[0]["caption_label"], "GANCHO FORTE")

            # Continuidade sem lacunas até o último frame
            cursor = 0
            for clip in clips:
                self.assertEqual(clip["startFrame"], cursor)
                cursor += clip["durationInFrames"]
            self.assertEqual(cursor, 300)

            self.assertEqual(res["video_meta"]["width"], 1080)
            self.assertEqual(res["video_meta"]["height"], 1920)
            self.assertEqual(res["video_meta"]["bpm"], 120.0)
            self.assertEqual(res["video_meta"]["musicalKey"], "A minor")
            self.assertEqual(res["editing_blueprint"]["recommendation"]["composition"], "FacelessShort")
            self.assertEqual(len(res["captions"]), 2)
            self.assertTrue((pub_ref / "ad_vertical" / "stems" / "vocals.wav").is_file())
            self.assertIn("# Remake Blueprint", res["blueprint_markdown"])
            _assert_no_double_slashes(res["broll_timeline"])

            # Garante detecção automática de BearPixelCountdown em 16:9 com stillness + CTA
            bd_16_9 = {
                "source": {"filename": "top5.mp4", "duration": 16.0, "width": 1920, "height": 1080, "has_audio": True},
                "summary": {
                    "duration": 16.0,
                    "shots": 2,
                    "avg_shot_s": 8.0,
                    "production_mix": [{"label": "still", "seconds": 16.0, "ratio": 1.0}],
                },
                "shots": [
                    {"id": "shot_001", "start": 0.0, "end": 8.0, "duration": 8.0, "base": {"label": "still"}},
                    {"id": "shot_002", "start": 8.0, "end": 16.0, "duration": 8.0, "base": {"label": "still"}},
                ],
                "audio": {"has_audio": True, "music": {}},
            }
            bd_dir = Path(tmp) / "bd16_9"
            bd_dir.mkdir()
            (bd_dir / "breakdown.json").write_text(json.dumps(bd_16_9), encoding="utf-8")
            res_16_9 = rea_bridge.convert_breakdown_to_remotion(bd_dir, fps=30)
            self.assertEqual(res_16_9["editing_blueprint"]["recommendation"]["composition"], "BearPixelCountdown")
            self.assertTrue(any(c.get("layer") == "cta_overlay" for c in res_16_9["broll_timeline"]))
            _assert_no_double_slashes(res_16_9["broll_timeline"])

    def test_audit_detects_safe_zones_and_passing_case(self) -> None:
        bad_breakdown = {
            "source": {"width": 1080, "height": 1920, "duration": 10.0, "has_audio": True},
            "summary": {"avg_shot_s": 10.0},
            "shots": [
                {"id": "shot_001", "start": 0.0, "end": 10.0, "duration": 10.0, "base": {"label": "still"}},
            ],
            "audio": {"has_audio": True, "silence_ratio": 0.35, "peak_dbfs": -0.1, "music": {}},
        }
        bad_pack = {
            "text": [
                {"id": "top", "kind": "title", "t0": 3.5, "t1": 5.0, "text": "Topo colado", "bbox": [0.1, 0.01, 0.6, 0.04]},
                {"id": "bot", "kind": "subtitle", "t0": 3.8, "t1": 6.0, "text": "Rodapé proibido", "bbox": [0.1, 0.85, 0.8, 0.06]},
                {"id": "rgt", "kind": "label", "t0": 4.0, "t1": 5.5, "text": "CTA", "bbox": [0.85, 0.60, 0.12, 0.06]},
            ]
        }
        bad_report = rea_bridge.audit_breakdown(bad_breakdown, bad_pack, profile="auto")
        self.assertEqual(bad_report["status"], "FAIL")
        self.assertEqual(bad_report["metrics"]["safe_zone_violations"], 3)
        codes = {issue["code"] for issue in bad_report["issues"]}
        self.assertIn("safe_zone_violation", codes)
        self.assertIn("long_static_hold", codes)
        self.assertIn("weak_3s_hook", codes)
        self.assertIn("excessive_silence", codes)
        self.assertIn("audio_clipping_risk", codes)

        good_breakdown = {
            "source": {"width": 1080, "height": 1920, "duration": 8.0, "has_audio": True},
            "summary": {"avg_shot_s": 2.67},
            "shots": [
                {"id": "shot_001", "start": 0.0, "end": 2.5, "duration": 2.5, "base": {"label": "code_render"}},
                {"id": "shot_002", "start": 2.5, "end": 5.5, "duration": 3.0, "base": {"label": "live_action"}},
                {"id": "shot_003", "start": 5.5, "end": 8.0, "duration": 2.5, "base": {"label": "still"}},
            ],
            "audio": {
                "has_audio": True,
                "silence_ratio": 0.04,
                "peak_dbfs": -2.0,
                "cuts_on_beat_ratio": 0.75,
                "music": {"tempo_bpm": 124.0},
            },
        }
        good_pack = {
            "text": [
                {"id": "ok", "kind": "title", "t0": 0.2, "t1": 2.2, "text": "Seguro", "bbox": [0.1, 0.25, 0.7, 0.1]},
            ]
        }
        good_report = rea_bridge.audit_breakdown(good_breakdown, good_pack, profile="auto")
        self.assertEqual(good_report["status"], "PASS")
        self.assertEqual(good_report["issues"], [])

    def test_snap_timeline_to_beats_preserves_continuity_and_total_frames(self) -> None:
        timeline = [
            {"id": "c1", "layer": "background", "startFrame": 0, "durationInFrames": 58},
            {"id": "c2", "layer": "background", "startFrame": 58, "durationInFrames": 62},
            {"id": "c3", "layer": "background", "startFrame": 120, "durationInFrames": 60},
            {"id": "cta", "layer": "cta_overlay", "startFrame": 150, "durationInFrames": 30},
        ]
        # Batidas em 2.0s (frame 60) e 4.0s (frame 120) -> primeiro corte (58) deve ir para 60
        snapped = rea_bridge.snap_timeline_to_beats(
            timeline,
            beats_sec=[2.0, 4.0],
            fps=30,
            tolerance_s=0.18,
            min_clip_frames=12,
        )
        self.assertEqual(len(snapped["snapped_cuts"]), 1)
        self.assertEqual(snapped["snapped_cuts"][0]["old_frame"], 58)
        self.assertEqual(snapped["snapped_cuts"][0]["new_frame"], 60)

        out = snapped["timeline"]
        self.assertEqual(out[0]["durationInFrames"], 60)
        self.assertEqual(out[1]["startFrame"], 60)
        self.assertEqual(out[1]["durationInFrames"], 60)
        self.assertEqual(out[2]["startFrame"], 120)
        self.assertEqual(out[3]["startFrame"], 150)  # overlay preservado
        self.assertEqual(snapped["total_frames"], 180)


class TestReaBridgeIntegration(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg obrigatório para teste de integração")
    def test_end_to_end_decompose_to_remotion_audit_and_beats(self) -> None:
        rea_python = rea_bridge.resolve_rea_python(REA_DIR)
        ffmpeg_bin = shutil.which("ffmpeg")
        assert ffmpeg_bin is not None

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            video_path = work / "sample_9x16.mp4"
            beat_wav = work / "beat_120bpm.wav"
            out_dir = work / "rea_out"
            remotion_out = work / "remotion_out"

            # Vídeo sintético 3s (540x960) com troca de cena aos 1.5s + tom senoidal de áudio
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=navy:s=540x960:r=30:d=1.5",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=crimson:s=540x960:r=30:d=1.5",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:sample_rate=44100:duration=3.0",
                    "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map",
                    "[v]",
                    "-map",
                    "2:a",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(video_path),
                ],
                check=True,
                capture_output=True,
            )

            # Pulso de 120 BPM (um pulso de 0.05s a cada 0.5s ao longo de 4s) para testar beat-snap real
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "aevalsrc='0.7*sin(2*PI*180*t)*lt(mod(t\\,0.5)\\,0.06)':s=22050:d=4.0",
                    str(beat_wav),
                ],
                check=True,
                capture_output=True,
            )

            # 1. rea-video probe
            probe = subprocess.run(
                rea_bridge.resolve_rea_cli(REA_DIR) + ["probe", str(video_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(probe.returncode, 0, probe.stderr)

            # 2. rea_bridge decompose (--no-stems --no-ocr para execução rápida e determinística em CI)
            rc_dec = rea_bridge.main([
                "decompose",
                str(video_path),
                "-o",
                str(out_dir),
                "--no-ocr",
                "--no-stems",
            ])
            self.assertEqual(rc_dec, 0)
            self.assertTrue((out_dir / "breakdown.json").is_file())
            self.assertTrue((out_dir / "VIDEO.md").is_file())

            # Valida conformidade VIDEO.md com o próprio verificador do rea-video
            chk = subprocess.run(
                [rea_python, "-m", "rea_video.cli", "videomd", str(out_dir), "--check"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # 3. rea_bridge to-remotion
            rc_rem = rea_bridge.main([
                "to-remotion",
                str(out_dir),
                "-o",
                str(remotion_out),
                "--fps",
                "30",
            ])
            self.assertEqual(rc_rem, 0)
            for fname in (
                "broll-timeline.json",
                "captions.json",
                "video-meta.json",
                "editing-blueprint.json",
                "REMAKE_BLUEPRINT.md",
            ):
                self.assertTrue((remotion_out / fname).is_file(), f"Faltando {fname}")

            # 4. rea_bridge audit em modo estrito (não deve quebrar nem ter erros críticos)
            rc_aud = rea_bridge.main([
                "audit",
                str(out_dir),
                "--profile",
                "9:16",
                "--strict",
            ])
            self.assertEqual(rc_aud, 0)
            self.assertTrue((out_dir / "audit_report.json").is_file())

            # 5. rea_bridge beat-snap no áudio pulsado real + timeline
            tl_path = remotion_out / "broll-timeline.json"
            snapped_path = remotion_out / "broll-timeline.snapped.json"
            rc_beat = rea_bridge.main([
                "beat-snap",
                str(beat_wav),
                "--timeline",
                str(tl_path),
                "-o",
                str(snapped_path),
            ])
            self.assertEqual(rc_beat, 0)
            self.assertTrue(snapped_path.is_file())
            snapped_items = json.loads(snapped_path.read_text(encoding="utf-8"))
            self.assertEqual(sum(c["durationInFrames"] for c in snapped_items), 90)
            self.assertEqual(snapped_items[0]["durationInFrames"] + snapped_items[1]["durationInFrames"], 90)
            self.assertEqual(snapped_items[1]["startFrame"], snapped_items[0]["durationInFrames"])


if __name__ == "__main__":
    unittest.main()
