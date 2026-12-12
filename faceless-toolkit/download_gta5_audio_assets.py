#!/usr/bin/env python3
"""
download_gta5_audio_assets.py — Atualiza BGMs e SFX do Episódio #06 para Áudios Autênticos de GTA V
Canal: Bear Pixel BR | Episódio #06: GTA V no PS3 (2013 — 256 MB XDR + 256 MB GDDR3)

Saídas:
  - remotion-studio/public/music/gta5_ps3/*.mp3 (7 BGMs oficiais/OST GTA V, -16 LUFS, 48kHz, stereo, 256k)
  - remotion-studio/public/music/gta5_ps3/copyright_safe_fallback/*.mp3 (backup 100% Content-ID-free)
  - remotion-studio/public/sfx/gta5_ps3/*.wav   (15 SFX autênticos GTA V + hardware, pcm_s16le, 44.1kHz, stereo, -1.0 dBFS peak)
"""
from __future__ import annotations

import json
import math
import random
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from download_gta_audio_assets import (
    SFX_SR,
    _extract_sfx_window,
    _ffprobe_audio,
    _find_leading_silence_sec,
    _save_stereo_wav,
    make_data_sector_snap,
    make_film_split_whoosh,
    make_hardware_chip_ping,
)


def make_glitch_popin_buzz(out_wav: Path) -> None:
    """Micro-glitch digital de pop-in / falha de streaming (0.38s)."""
    dur = 0.38
    n = int(SFX_SR * dur)
    random.seed(2013)
    samples: List[Tuple[float, float]] = []
    hold_l, hold_r = 0.0, 0.0
    for i in range(n):
        t = i / SFX_SR
        u = t / dur
        env = math.sin(math.pi * min(1.0, u / 0.12)) if u < 0.12 else math.exp(-(u - 0.12) * 5.2)
        if i % 44 == 0:
            hold_l = (random.random() * 2 - 1) * 0.65
            hold_r = (random.random() * 2 - 1) * 0.65
        tone = math.sin(2 * math.pi * (240.0 + 90.0 * math.sin(t * 90.0)) * t) * 0.35
        samples.append(((hold_l * 0.55 + tone) * env, (hold_r * 0.55 + tone) * env))
    _save_stereo_wav(samples, out_wav)

TOOLKIT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOLKIT_DIR.parent
MUSIC_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "music" / "gta5_ps3"
FALLBACK_MUSIC_DIR = MUSIC_DIR / "copyright_safe_fallback"
SFX_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "sfx" / "gta5_ps3"
EP05_SFX_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "sfx" / "gta_sa_ps2"
YTDLP_BIN = TOOLKIT_DIR / ".venv" / "bin" / "yt-dlp"
CONDA_FFMPEG_DIR = str(PROJECT_ROOT / "manim-studio" / ".conda-env" / "bin")

# ATENÇÃO MONETIZAÇÃO (Content ID):
# Trilhas oficiais do score de GTA V (Tangerine Dream / Woody Jackson / Oh No) podem disparar
# reivindicação de Content ID no YouTube Studio. O backup 100% copyright-safe (White Bat / Dapat)
# permanece preservado em remotion-studio/public/music/gta5_ps3/copyright_safe_fallback/.
BGM_SPECS: List[Dict[str, Any]] = [
    {
        "filename": "bgm_00_cold_open_gta5_loading.mp3",
        "primary_id": "eBxF1ghnZE0",
        "fallback_id": "e0h09RpeMSY",
        "title": "GTA V Official Loading Screen Music Theme (Cold Open)",
        "clip_start": 1.2,
        "clip_dur": 24.0,
        "min_dur": 20.0,
    },
    {
        "filename": "bgm_01_b1_vinewood_pulse_night.mp3",
        "primary_id": "e0h09RpeMSY",
        "fallback_id": "J33gfg91Et4",
        "title": "GTA V Official Pause Menu Music Theme (OST)",
        "clip_start": 1.0,
        "clip_dur": 210.0,
        "min_dur": 120.0,
    },
    {
        "filename": "bgm_02_b2_streaming_data_drive.mp3",
        "primary_id": "aok_pGacAGw",
        "fallback_id": "cETBCvKnu0Q",
        "title": "GTA V Score — Tangerine Dream: We Were Set Up",
        "min_dur": 140.0,
    },
    {
        "filename": "bgm_03_b3_aerial_horizon_glide.mp3",
        "primary_id": "SC3LYJQvp0s",
        "fallback_id": "EPmwmMWxG38",
        "title": "GTA V Score — Tangerine Dream: A Legitimate Business Man",
        "min_dur": 120.0,
    },
    {
        "filename": "bgm_04_b4_neon_reflections_groove.mp3",
        "primary_id": "EFHOotadoto",
        "fallback_id": "E_iq249cdug",
        "title": "GTA V Ambient / Cut Pause Menu Theme (OST)",
        "clip_start": 1.0,
        "clip_dur": 210.0,
        "min_dur": 140.0,
    },
    {
        "filename": "bgm_05_b5_traffic_battle_tech.mp3",
        "primary_id": "s6F4eL4NyxQ",
        "fallback_id": "aok_pGacAGw",
        "title": "GTA V Score — Tangerine Dream: Mr. Trevor Philips",
        "min_dur": 140.0,
    },
    {
        "filename": "bgm_06_b6_legacy_sunset_outro.mp3",
        "primary_id": "EcfPedfJNDQ",
        "fallback_id": "ArA3bkumvoI",
        "title": "GTA V Score — Tangerine Dream: No Happy Endings",
        "min_dur": 140.0,
    },
]


def _yt_dl_wav(video_id: str, out_base: Path) -> Path:
    cmd = [
        str(YTDLP_BIN),
        "--ffmpeg-location",
        CONDA_FFMPEG_DIR,
        "-f",
        "bestaudio/best",
        "--no-playlist",
        "--no-warnings",
        "-x",
        "--audio-format",
        "wav",
        "-o",
        str(out_base) + ".%(ext)s",
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wav_path = out_base.with_suffix(".wav")
    if not wav_path.exists():
        matches = list(out_base.parent.glob(f"{out_base.name}.*"))
        if not matches:
            raise FileNotFoundError(f"Download falhou para {video_id}")
        wav_path = matches[0]
    return wav_path


def _process_bgm_to_dir(spec: Dict[str, Any]) -> Dict[str, Any]:
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    dst = MUSIC_DIR / spec["filename"]

    used_id = None
    with tempfile.TemporaryDirectory(prefix="gta5_bgm_") as td:
        tmp = Path(td)
        raw_path: Optional[Path] = None
        for vid in (spec["primary_id"], spec["fallback_id"]):
            try:
                cand = _yt_dl_wav(vid, tmp / "raw")
                info = _ffprobe_audio(cand)
                if info["duration"] >= float(spec.get("min_dur", 120.0)):
                    raw_path = cand
                    used_id = vid
                    break
            except Exception as exc:
                print(f"   ⚠️ BGM {spec['filename']} ({vid}) falhou: {exc}")
        if raw_path is None:
            raise RuntimeError(f"Não foi possível baixar {spec['filename']}")

        pcm_wav = tmp / "pcm.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(raw_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pcm_wav)],
            check=True,
        )
        full_info = _ffprobe_audio(pcm_wav)
        if "clip_start" in spec or "clip_dur" in spec:
            ss = float(spec.get("clip_start", 0.0))
            dur = min(float(spec.get("clip_dur", full_info["duration"])), max(5.0, full_info["duration"] - ss))
        else:
            ss = _find_leading_silence_sec(pcm_wav)
            dur = min(240.0, max(10.0, full_info["duration"] - ss))

        io_args = ["-ss", f"{ss:.3f}", "-t", f"{dur:.3f}"]
        fade_filter = f"afade=t=in:st=0:d=0.05,afade=t=out:st={max(0.5, dur - 3.5):.3f}:d=3.5,"

        p1 = subprocess.run(
            ["ffmpeg", "-y", *io_args, "-i", str(pcm_wav), "-af", f"{fade_filter}loudnorm=I=-16.0:TP=-1.5:LRA=11.0:print_format=json", "-f", "null", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", p1.stderr)
        stats = json.loads(m.group(0))
        af = (
            f"{fade_filter}"
            f"loudnorm=I=-16.0:TP=-1.5:LRA=11.0:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *io_args, "-i", str(pcm_wav), "-af", af, "-c:a", "libmp3lame", "-b:a", "256k", "-ar", "48000", "-ac", "2", str(dst)],
            check=True,
        )

    out_info = _ffprobe_audio(dst)
    print(f"🎵 BGM GTA V salvo: {dst.name} | yt={used_id} | dur={out_info['duration']:.2f}s | {out_info['sample_rate']}Hz")
    return {"filename": dst.name, "title": spec["title"], "yt_id": used_id, **out_info}


def _slice_save_wav(src_wav: Path, dst: Path, start_s: float, dur_s: float) -> None:
    with tempfile.TemporaryDirectory(prefix="gta5_slice_") as td:
        norm_wav = Path(td) / "44k.wav"
        af = f"aresample={SFX_SR},aformat=sample_fmts=s16:channel_layouts=stereo"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{dur_s:.3f}", "-i", str(src_wav), "-af", af, "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)],
            check=True,
        )
        with wave.open(str(norm_wav), "rb") as wf:
            sr, ch, n = wf.getframerate(), wf.getnchannels(), wf.getnframes()
            raw = wf.readframes(n)
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
        arr = arr.reshape(-1, ch)
        pk = float(np.max(np.abs(arr))) + 1e-12
        arr = np.clip(arr * ((10 ** (-1.0 / 20.0)) / pk), -0.999, 0.999)
        fi = min(int(0.008 * sr), max(1, len(arr) // 8))
        fo = min(int(0.055 * sr), max(1, len(arr) // 3))
        if fi > 0:
            arr[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
        if fo > 0:
            arr[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
        pcm = np.round(arr * 32767.0).astype("<i2")
        with wave.open(str(dst), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())


def _build_sfx(spec: Dict[str, Any]) -> Dict[str, Any]:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    dst = SFX_DIR / spec["filename"]

    if spec.get("reuse_ep05"):
        ep05_cand = EP05_SFX_DIR / spec["filename"]
        if ep05_cand.is_file() and ep05_cand.stat().st_size > 1000:
            shutil.copy2(ep05_cand, dst)
            info = _ffprobe_audio(dst)
            print(f"🔊 SFX reusado do Ep.05: {dst.name} | dur={info['duration']:.2f}s")
            return {"filename": dst.name, "yt_id": "reused_ep05", **info}

    raw_cache = Path("/tmp/gta5_sfx_raw")
    raw_cache.mkdir(parents=True, exist_ok=True)
    vid = spec["primary_id"]
    cached_wav = raw_cache / f"{vid}.wav"
    if not cached_wav.is_file():
        cached_wav = _yt_dl_wav(vid, raw_cache / vid)

    if spec.get("mode") == "slice":
        _slice_save_wav(cached_wav, dst, float(spec["clip_start"]), float(spec["clip_dur"]))
    else:
        with tempfile.TemporaryDirectory(prefix="gta5_norm_") as td:
            norm_wav = Path(td) / "44k.wav"
            af = f"aresample={SFX_SR},aformat=sample_fmts=s16:channel_layouts=stereo"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(cached_wav), "-af", af, "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)],
                check=True,
            )
            _extract_sfx_window(norm_wav, dst, spec["mode"], spec["target_dur"], spec["rel_thresh_db"])

    info = _ffprobe_audio(dst)
    print(f"🔊 SFX GTA V salvo: {dst.name} | yt={vid} | dur={info['duration']:.2f}s")
    return {"filename": dst.name, "label": spec["label"], "yt_id": vid, **info}


SFX_SPECS: List[Dict[str, Any]] = [
    {"filename": "sfx_ps3_beep_poweron.wav", "label": "PS3 boot beep autêntico", "primary_id": "aZO8Yi0-RDg", "mode": "first_burst", "target_dur": 0.95, "rel_thresh_db": -22.0},
    {"filename": "sfx_alert_disc_warning.wav", "label": "GTA V Text/Phone alert tone", "primary_id": "1xw-nrmupoI", "mode": "slice", "clip_start": 1.56, "clip_dur": 0.42},
    {"filename": "sfx_hardware_chip_ping.wav", "label": "GTA V UI UI-Blip menu select", "primary_id": "FGiO0Lo-560", "mode": "slice", "clip_start": 0.00, "clip_dur": 0.42},
    {"filename": "sfx_data_sector_snap.wav", "label": "GTA V Weapon/Wheel select click", "primary_id": "JDbztmYS7RI", "mode": "slice", "clip_start": 0.16, "clip_dur": 0.72},
    {"filename": "sfx_gta5_ui_confirm.wav", "label": "GTA V Select & Click UI confirm", "primary_id": "hw3s27fWdWc", "mode": "slice", "clip_start": 2.48, "clip_dur": 0.36},
    {"filename": "sfx_satellite_zoom_pulse.wav", "label": "GTA V Character Switch satellite pulse", "primary_id": "5996DeeAgpQ", "mode": "peak_window", "target_dur": 1.60, "rel_thresh_db": -24.0},
    {"filename": "sfx_explosion_heavy_bass.wav", "label": "GTA V Sticky Bomb detonation", "primary_id": "3q3kZ1e3phA", "mode": "slice", "clip_start": 5.72, "clip_dur": 1.35},
    {"filename": "sfx_gta5_mission_passed.wav", "label": "GTA V Mission Passed stinger", "primary_id": "maZQ3vURGVs", "mode": "slice", "clip_start": 0.15, "clip_dur": 3.15},
    {"filename": "sfx_gta5_character_reveal.wav", "label": "GTA V Character reveal bass hit", "primary_id": "pp-XAGEU0PE", "mode": "slice", "clip_start": 5.18, "clip_dur": 2.55},
    {"filename": "sfx_retro_document_flip.wav", "label": "Virada tátil de documento", "primary_id": "-9lky-djA7w", "reuse_ep05": True},
    {"filename": "sfx_camera_punchin_click.wav", "label": "GTA V Snapmatic / Camera click", "primary_id": "FGiO0Lo-560", "mode": "slice", "clip_start": 11.08, "clip_dur": 0.50},
    {"filename": "sfx_jet_flyby_whoosh.wav", "label": "Passagem de jato em voo", "primary_id": "PywJqMfvRNY", "reuse_ep05": True},
    {"filename": "sfx_memory_card_save_beep.wav", "label": "Chime CTA Memory Card Bloco 1", "primary_id": "K5hJotObJeA", "reuse_ep05": True},
]

SYNTH_SFX: List[Tuple[str, Callable[[Path], None]]] = [
    ("sfx_glitch_popin_buzz.wav", make_glitch_popin_buzz),
    ("sfx_film_split_whoosh.wav", make_film_split_whoosh),
]


def main() -> None:
    print("🎧 Atualizando Ep. 06 com 7 BGMs GTA V OST + 15 SFX GTA V autênticos...")
    bgm_results = [_process_bgm_to_dir(sp) for sp in BGM_SPECS]
    sfx_results = [_build_sfx(sp) for sp in SFX_SPECS]
    for fn, builder in SYNTH_SFX:
        out_p = SFX_DIR / fn
        builder(out_p)
        info = _ffprobe_audio(out_p)
        print(f"🔊 SFX synth salvo: {fn} | dur={info['duration']:.2f}s | {info['sample_rate']}Hz")
        sfx_results.append({"filename": fn, "yt_id": "synth_studio", **info})

    manifest_path = PROJECT_ROOT / "faceless-toolkit" / "recordings" / "gta5_ps3" / "gta5_ps3_audio_assets_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "episode": "06_gta_v_ps3",
                "bgm_dir": str(MUSIC_DIR),
                "copyright_safe_fallback_dir": str(FALLBACK_MUSIC_DIR),
                "content_id_warning": (
                    "As 7 trilhas ativas em music/gta5_ps3/*.mp3 usam áudio oficial/score de GTA V "
                    "(Pause Menu / Loading Theme / Tangerine Dream Score) e podem gerar reivindicação "
                    "de Content ID no YouTube. As 6 trilhas 100% copyright-safe originais foram preservadas "
                    "em music/gta5_ps3/copyright_safe_fallback/ caso deseje monetização sem risco."
                ),
                "sfx_dir": str(SFX_DIR),
                "bgm": bgm_results,
                "sfx": sfx_results,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"📝 Manifesto BGM/SFX atualizado em: {manifest_path}")


if __name__ == "__main__":
    main()
