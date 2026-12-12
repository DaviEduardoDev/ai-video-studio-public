#!/usr/bin/env python3
"""
download_gta_audio_assets.py — Baixa e Normaliza 6 Trilhas BGM + 11 SFX do Episódio #05
Canal: Bear Pixel BR | Episódio #05: GTA San Andreas no PS2 (32 MB RAM / 4 MB VRAM)

Saídas:
  - remotion-studio/public/music/gta_sa_ps2/*.mp3 (6 BGMs copyright-safe, -16 LUFS, 48kHz, stereo, 256k)
  - remotion-studio/public/sfx/gta_sa_ps2/*.wav  (11 SFX, pcm_s16le, 44.1kHz, stereo, -1.0 dBFS peak)
"""
from __future__ import annotations

import json
import math
import random
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

TOOLKIT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOLKIT_DIR.parent
MUSIC_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "music" / "gta_sa_ps2"
SFX_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "sfx" / "gta_sa_ps2"
YTDLP_BIN = TOOLKIT_DIR / ".venv" / "bin" / "yt-dlp"

SFX_SR = 44100

BGM_SPECS: List[Dict[str, Any]] = [
    {
        "filename": "bgm_00_cold_open_loading_theme.mp3",
        "primary_id": "TllPuFVRKqc",
        "fallback_id": "-7HxZXaqkiI",
        "title": "Grand Theft Auto: San Andreas Loading Theme 1 (Cold Open)",
        "clip_start": 2.25,
        "clip_dur": 24.0,
        "min_dur": 20.0,
    },
    {
        "filename": "bgm_01_b1_los_santos_night_bass.mp3",
        "primary_id": "N5_6PO6zfls",
        "fallback_id": "L7EM2Wo7Y6g",
        "title": "Resonance Vault - Sunset Hydraulics (West Coast G-Funk No Copyright)",
    },
    {
        "filename": "bgm_02_b2_dvd_streaming_pulse.mp3",
        "primary_id": "aFITtvK64B4",
        "fallback_id": "37JcLr6EG-0",
        "title": "White Bat Audio - Severance (Royalty-Free)",
    },
    {
        "filename": "bgm_03_b3_los_santos_horizon_tech.mp3",
        "primary_id": "bgVfpydKoc0",
        "fallback_id": "7kFMKMThHtI",
        "title": "White Bat Audio - Black Rainbows (Royalty-Free)",
    },
    {
        "filename": "bgm_04_b4_traffic_groove_mystery.mp3",
        "primary_id": "4-c_XuJBn8g",
        "fallback_id": "C-0cBpa_NPo",
        "title": "Resonance Vault - Smoove Ride (West Coast G-Funk No Copyright)",
    },
    {
        "filename": "bgm_05_b5_orange_haze_synth_warm.mp3",
        "primary_id": "L7EM2Wo7Y6g",
        "fallback_id": "khFXNG4BW8M",
        "title": "Resonance Vault - California Slow Ride (West Coast G-Funk No Copyright)",
    },
    {
        "filename": "bgm_06_b6_legacy_emotional_synth.mp3",
        "primary_id": "Ny3nZpMH9qY",
        "fallback_id": "dFQGCoM-lTo",
        "title": "GlobalFreeTracks - G-Funk Legacy (West Coast No Copyright)",
    },
]


def _yt_download_audio(video_id: str, out_base: Path) -> Path:
    cmd = [
        str(YTDLP_BIN),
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


def _ffprobe_audio(path: Path) -> Dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,sample_rate,channels,bit_rate:format=duration",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    st = data["streams"][0]
    dur = float(data["format"]["duration"])
    return {
        "codec": st["codec_name"],
        "sample_rate": int(st["sample_rate"]),
        "channels": int(st["channels"]),
        "bit_rate": int(st.get("bit_rate") or 0),
        "duration": dur,
    }


def _find_leading_silence_sec(wav_path: Path) -> float:
    """Encontra primeiro instante acima de -45 dBFS para aparar silêncio inicial de trilha."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        n = wf.getnframes()
        raw = wf.readframes(min(n, sr * 15))
    dtype = np.int16 if sw == 2 else np.int32
    scale = 32768.0 if sw == 2 else 2147483648.0
    arr = np.frombuffer(raw, dtype=dtype).astype(np.float64) / scale
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    sps = max(1, sr // 50)
    nf = len(arr) // sps
    xf = arr[: nf * sps].reshape(nf, sps)
    db = 20.0 * np.log10(np.sqrt(np.mean(xf * xf, axis=1)) + 1e-12)
    idx = np.where(db > -45.0)[0]
    if len(idx) == 0:
        return 0.0
    return max(0.0, idx[0] * 0.02 - 0.05)


def process_bgm(spec: Dict[str, Any]) -> Dict[str, Any]:
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    dst = MUSIC_DIR / spec["filename"]
    used_id = None
    with tempfile.TemporaryDirectory(prefix="gta_bgm_") as td:
        tmp = Path(td)
        raw_path: Optional[Path] = None
        for vid in (spec["primary_id"], spec["fallback_id"]):
            try:
                cand = _yt_download_audio(vid, tmp / "raw")
                info = _ffprobe_audio(cand)
                min_dur = float(spec.get("min_dur", 140.0))
                if info["duration"] >= min_dur:
                    raw_path = cand
                    used_id = vid
                    break
            except Exception as exc:
                print(f"   ⚠️ BGM {spec['filename']} ({vid}) falhou: {exc}")
        if raw_path is None:
            raise RuntimeError(f"Não foi possível baixar {spec['filename']} (primário e fallback falharam)")

        # Reamostra para WAV 48k stereo e apara eventual silêncio inicial (ou janela explícita)
        pcm_wav = tmp / "pcm.wav"
        slice_args: List[str] = []
        if spec.get("clip_start") is not None:
            slice_args.extend(["-ss", f"{float(spec['clip_start']):.3f}"])
        if spec.get("clip_dur") is not None:
            slice_args.extend(["-t", f"{float(spec['clip_dur']):.3f}"])
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *slice_args, "-i", str(raw_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pcm_wav)],
            check=True,
        )
        trim_s = 0.0 if spec.get("clip_start") is not None else _find_leading_silence_sec(pcm_wav)

        # Loudnorm 2-pass (-16.0 LUFS, TP -1.5 dBFS) igual Episodeos #03/#04
        ss_args = ["-ss", f"{trim_s:.3f}"] if trim_s > 0.1 else []
        p1 = subprocess.run(
            ["ffmpeg", "-y", *ss_args, "-i", str(pcm_wav), "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=11.0:print_format=json", "-f", "null", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", p1.stderr)
        stats = json.loads(m.group(0))
        af = (
            f"loudnorm=I=-16.0:TP=-1.5:LRA=11.0:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                *ss_args,
                "-i",
                str(pcm_wav),
                "-af",
                af,
                "-c:a",
                "libmp3lame",
                "-b:a",
                "256k",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(dst),
            ],
            check=True,
        )

    out_info = _ffprobe_audio(dst)
    print(f"🎵 BGM salvo: {dst.name} | yt={used_id} | dur={out_info['duration']:.2f}s | {out_info['sample_rate']}Hz {out_info['channels']}ch")
    return {"filename": dst.name, "yt_id": used_id, **out_info}


def _save_stereo_wav(samples_lr: List[Tuple[float, float]], out_wav: Path, sr: int = SFX_SR) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(samples_lr, dtype=np.float64)
    pk = float(np.max(np.abs(arr))) + 1e-12
    target_pk = 10 ** (-1.0 / 20.0)  # -1.0 dBFS
    arr = np.clip(arr * (target_pk / pk), -0.999, 0.999)
    fade_in = min(int(0.010 * sr), len(arr) // 6)
    fade_out = min(int(0.035 * sr), len(arr) // 3)
    if fade_in > 0:
        arr[:fade_in] *= np.linspace(0.0, 1.0, fade_in)[:, None]
    if fade_out > 0:
        arr[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)[:, None]
    pcm = np.round(arr * 32767.0).astype("<i2")
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def make_hardware_chip_ping(out_wav: Path) -> None:
    """Ping duplo cristalino estilo telemetria de hardware PS2 (0.28s)."""
    dur = 0.28
    n = int(SFX_SR * dur)
    samples: List[Tuple[float, float]] = []
    for i in range(n):
        t = i / SFX_SR
        if t < 0.085:
            f = 1318.51  # E6
            env = math.exp(-t * 36.0) * min(1.0, t / 0.002)
            sig = (math.sin(2 * math.pi * f * t) + 0.18 * math.sin(4 * math.pi * f * t)) * env * 0.65
        else:
            t2 = t - 0.085
            f = 1975.53  # B6
            env = math.exp(-t2 * 22.0) * min(1.0, t2 / 0.002)
            sig = (math.sin(2 * math.pi * f * t2) + 0.14 * math.sin(4 * math.pi * f * t2)) * env * 0.72
        samples.append((sig * 0.96, sig))
    _save_stereo_wav(samples, out_wav)


def make_data_sector_snap(out_wav: Path) -> None:
    """Snap tátil mecânico de bloco 2KB/4KB encaixando no setor (0.42s)."""
    dur = 0.42
    n = int(SFX_SR * dur)
    random.seed(2004)
    samples: List[Tuple[float, float]] = []
    lp_l, lp_r = 0.0, 0.0
    for i in range(n):
        t = i / SFX_SR
        sub_f = 135.0 * math.exp(-t * 28.0) + 52.0
        sub = math.sin(2 * math.pi * sub_f * t) * math.exp(-t * 16.0) * min(1.0, t / 0.002) * 0.62
        click_env = math.exp(-t * 75.0) * min(1.0, t / 0.001)
        nl = random.random() * 2 - 1
        nr = random.random() * 2 - 1
        lp_l += 0.28 * (nl - lp_l)
        lp_r += 0.28 * (nr - lp_r)
        click_l = lp_l * click_env * 0.45
        click_r = lp_r * click_env * 0.45
        t2 = max(0.0, t - 0.045)
        lock = (
            (math.sin(2 * math.pi * 880.0 * t2) + 0.4 * math.sin(2 * math.pi * 1320.0 * t2))
            * math.exp(-t2 * 22.0)
            * (1.0 if t >= 0.045 else 0.0)
            * 0.34
        )
        samples.append((math.tanh(sub + click_l + lock), math.tanh(sub + click_r + lock)))
    _save_stereo_wav(samples, out_wav)


def make_film_split_whoosh(out_wav: Path) -> None:
    """Whoosh cinematográfico estéreo para revelação em tela dividida (0.52s)."""
    dur = 0.52
    n = int(SFX_SR * dur)
    random.seed(905)
    samples: List[Tuple[float, float]] = []
    lp_l, lp_r = 0.0, 0.0
    phase = 0.0
    for i in range(n):
        u = i / n
        env = math.sin(math.pi * (u ** 0.72)) ** 1.7
        cutoff = 0.04 + 0.30 * math.sin(math.pi * u)
        nl = random.random() * 2 - 1
        nr = random.random() * 2 - 1
        lp_l += cutoff * (nl - lp_l)
        lp_r += cutoff * (nr - lp_r)
        freq = 110.0 + 320.0 * (u ** 0.85)
        phase += 2 * math.pi * freq / SFX_SR
        tone = math.sin(phase) * 0.30
        samples.append(((lp_l * 0.65 + tone) * env, (lp_r * 0.65 + tone) * env))
    _save_stereo_wav(samples, out_wav)


def make_gfunk_respect_stinger(out_wav: Path) -> None:
    """Stinger original West Coast G-Funk em 3 notas (estética Respect+, 0% copyright, 1.85s)."""
    dur = 1.85
    n = int(SFX_SR * dur)
    samples: List[Tuple[float, float]] = []
    # Acorde/arpejo West Coast (Bb minor9 -> C minor9 -> Eb major9)
    notes = [
        (0.00, 116.54, [233.08, 349.23, 554.37]),  # Bb2 bass + Rhodes Bb3 F4 Db5
        (0.26, 130.81, [261.63, 392.00, 622.25]),  # C3 bass  + Rhodes C4 G4 Eb5
        (0.54, 155.56, [311.13, 466.16, 698.46]),  # Eb3 bass + Rhodes Eb4 Bb4 F5
    ]
    for i in range(n):
        t = i / SFX_SR
        sig_l = 0.0
        sig_r = 0.0
        for onset, bass_f, chord_fs in notes:
            if t < onset:
                continue
            dt = t - onset
            is_last = onset > 0.50
            bass_env = math.exp(-dt * (2.2 if is_last else 7.5)) * min(1.0, dt / 0.008)
            bass = (
                math.sin(2 * math.pi * bass_f * dt) * 0.72
                + math.sin(4 * math.pi * bass_f * dt) * 0.24
                + math.sin(6 * math.pi * bass_f * dt) * 0.08
            ) * bass_env * 0.44
            chord_env = math.exp(-dt * (1.75 if is_last else 6.0)) * min(1.0, dt / 0.010)
            ch_l = 0.0
            ch_r = 0.0
            for idx_n, cf in enumerate(chord_fs):
                tone = (math.sin(2 * math.pi * cf * dt) + 0.22 * math.sin(4 * math.pi * cf * dt)) * chord_env * 0.16
                pan = 0.35 + 0.15 * idx_n
                ch_l += tone * (1.2 - pan * 0.4)
                ch_r += tone * (0.8 + pan * 0.4)
            sig_l += bass + ch_l
            sig_r += bass + ch_r
        # Sino West Coast agudo sutil sobre a última nota
        if t >= 0.54:
            dt3 = t - 0.54
            bell_env = math.exp(-dt3 * 2.8) * min(1.0, dt3 / 0.005)
            bell = math.sin(2 * math.pi * 1396.91 * dt3) * bell_env * 0.11
            sig_l += bell * 0.92
            sig_r += bell * 1.05
        samples.append((math.tanh(sig_l), math.tanh(sig_r)))
    _save_stereo_wav(samples, out_wav)


YT_SFX_SPECS: List[Dict[str, Any]] = [
    {
        "filename": "sfx_ps2_disc_spin_boot.wav",
        "primary_id": "dcCwDVX_ZtY",
        "fallback_id": "y9Ln-qyvX_I",
        "mode": "peak_window",
        "target_dur": 5.5,
        "rel_thresh_db": -28.0,
    },
    {
        "filename": "sfx_retro_document_flip.wav",
        "primary_id": "-9lky-djA7w",
        "fallback_id": "tAADqtTtT7k",
        "mode": "first_burst",
        "target_dur": 0.80,
        "rel_thresh_db": -22.0,
    },
    {
        "filename": "sfx_radio_static_click.wav",
        "primary_id": "mYFX5AwLNrY",
        "fallback_id": "jmZIjDJeWYE",
        "mode": "first_burst",
        "target_dur": 1.25,
        "rel_thresh_db": -24.0,
    },
    {
        "filename": "sfx_jet_flyby_whoosh.wav",
        "primary_id": "PywJqMfvRNY",
        "fallback_id": "PYDskj2yGiA",
        "mode": "peak_window",
        "target_dur": 2.8,
        "rel_thresh_db": -24.0,
    },
    {
        "filename": "sfx_camera_punchin_click.wav",
        "primary_id": "iMI6yys_yKo",
        "fallback_id": "R24UqkKj90w",
        "mode": "first_burst",
        "target_dur": 0.48,
        "rel_thresh_db": -20.0,
    },
    {
        "filename": "sfx_car_door_lock_alert.wav",
        "primary_id": "4Z24BUxizcY",
        "fallback_id": "QoWlVMLjaJs",
        "mode": "first_burst",
        "target_dur": 0.85,
        "rel_thresh_db": -22.0,
    },
    {
        "filename": "sfx_door_teleport_chime.wav",
        "primary_id": "Rxz-jH2EoDc",
        "fallback_id": "ChkgsU7HMZI",
        "mode": "first_burst",
        "target_dur": 1.10,
        "rel_thresh_db": -22.0,
    },
    {
        "filename": "sfx_memory_card_save_beep.wav",
        "primary_id": "K5hJotObJeA",
        "fallback_id": "ChkgsU7HMZI",
        "mode": "first_burst",
        "target_dur": 0.75,
        "rel_thresh_db": -20.0,
    },
    {
        "filename": "sfx_gta_sa_menu_select.wav",
        "primary_id": "ChkgsU7HMZI",
        "fallback_id": "yQDO2bMd66g",
        "mode": "slice",
        "clip_start": 6.56,
        "clip_dur": 0.56,
        "fade_out": 0.06,
    },
    {
        "filename": "sfx_gta_sa_menu_hover_back.wav",
        "primary_id": "K5hJotObJeA",
        "fallback_id": "ChkgsU7HMZI",
        "mode": "slice",
        "clip_start": 5.36,
        "clip_dur": 0.30,
        "fade_out": 0.04,
    },
    {
        "filename": "sfx_gta_sa_cheat_activated.wav",
        "primary_id": "I1mKVrGa0a0",
        "fallback_id": "Rxz-jH2EoDc",
        "mode": "slice",
        "clip_start": 1.88,
        "clip_dur": 1.05,
        "fade_out": 0.12,
    },
    {
        "filename": "sfx_gta_sa_radio_dial.wav",
        "primary_id": "mYFX5AwLNrY",
        "fallback_id": "jmZIjDJeWYE",
        "mode": "slice",
        "clip_start": 0.00,
        "clip_dur": 0.85,
        "fade_out": 0.12,
    },
    {
        "filename": "sfx_gta_sa_police_siren_blip.wav",
        "primary_id": "uEh1wSIR6iE",
        "fallback_id": "ZicUcVA_dko",
        "mode": "slice",
        "clip_start": 0.16,
        "clip_dur": 0.30,
        "extra_af": "highpass=f=220,lowpass=f=3000",
        "fade_in": 0.015,
        "fade_out": 0.06,
    },
    {
        "filename": "sfx_gta_sa_camera_shutter.wav",
        "primary_id": "n66sigF5u5c",
        "fallback_id": "iMI6yys_yKo",
        "mode": "slice",
        "clip_start": 1.90,
        "clip_dur": 0.65,
        "fade_out": 0.05,
    },
    {
        "filename": "sfx_gta_sa_respect_stinger.wav",
        "primary_id": "-lFnxI3DB9U",
        "fallback_id": "hjY2BxCmflE",
        "mode": "slice",
        "clip_start": 0.38,
        "clip_dur": 2.85,
        "fade_in": 0.015,
        "fade_out": 0.45,
    },
]

SYNTH_SFX_SPECS: List[Tuple[str, Callable[[Path], None]]] = [
    ("sfx_hardware_chip_ping.wav", make_hardware_chip_ping),
    ("sfx_data_sector_snap.wav", make_data_sector_snap),
    ("sfx_film_split_whoosh.wav", make_film_split_whoosh),
]


def _extract_sfx_window(src_wav: Path, dst_wav: Path, mode: str, target_dur: float, rel_thresh_db: float) -> None:
    with wave.open(str(src_wav), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        n = wf.getnframes()
        raw = wf.readframes(n)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if ch == 1:
        arr = np.column_stack([arr, arr])
    else:
        arr = arr.reshape(-1, ch)[:, :2]
    mono = arr.mean(axis=1)
    sps = sr // 100  # 10ms
    nf = len(mono) // sps
    xf = mono[: nf * sps].reshape(nf, sps)
    db = 20.0 * np.log10(np.sqrt(np.mean(xf * xf, axis=1)) + 1e-12)
    pk_db = float(np.max(db))

    if mode == "first_burst":
        hits = np.where(db > pk_db + rel_thresh_db)[0]
        start_f = max(0, int(hits[0]) - 2) if len(hits) else 0
        max_end_f = min(nf, start_f + int(round(target_dur * 100)))
        # Evita pegar um segundo clique se houver > 220ms de silêncio interno antes de target_dur
        quiet = db[start_f:max_end_f] < (pk_db - 30.0)
        end_f = max_end_f
        run_q = 0
        for rel_i, is_q in enumerate(quiet):
            if rel_i > 12 and is_q:
                run_q += 1
                if run_q >= 22:
                    end_f = min(max_end_f, start_f + rel_i - 12)
                    break
            else:
                run_q = 0
        if end_f - start_f < 22:
            end_f = min(nf, start_f + 35)
    else:
        win_f = min(nf, int(round(target_dur * 100)))
        energy = 10 ** (db / 10.0)
        if len(energy) <= win_f:
            start_f, end_f = 0, nf
        else:
            csum = np.cumsum(np.insert(energy, 0, 0.0))
            win_e = csum[win_f:] - csum[:-win_f]
            best_i = int(np.argmax(win_e))
            start_f = best_i
            end_f = best_i + win_f

    s0 = max(0, start_f * sps)
    s1 = min(len(arr), end_f * sps)
    seg = arr[s0:s1].copy()
    pk = float(np.max(np.abs(seg))) + 1e-12
    target_pk = 10 ** (-1.0 / 20.0)
    seg = np.clip(seg * (target_pk / pk), -0.999, 0.999)
    fade_in = min(int(0.010 * sr), len(seg) // 6)
    fade_out = min(int(0.035 * sr), len(seg) // 3)
    if fade_in > 0:
        seg[:fade_in] *= np.linspace(0.0, 1.0, fade_in)[:, None]
    if fade_out > 0:
        seg[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)[:, None]

    pcm = np.round(seg * 32767.0).astype("<i2")
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dst_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def process_yt_sfx(spec: Dict[str, Any]) -> Dict[str, Any]:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    dst = SFX_DIR / spec["filename"]
    used_id = None
    with tempfile.TemporaryDirectory(prefix="gta_sfx_") as td:
        tmp = Path(td)
        raw_path: Optional[Path] = None
        for vid in (spec["primary_id"], spec["fallback_id"]):
            try:
                cand = _yt_download_audio(vid, tmp / "raw")
                info = _ffprobe_audio(cand)
                if info["duration"] >= 0.3:
                    raw_path = cand
                    used_id = vid
                    break
            except Exception as exc:
                print(f"   ⚠️ SFX {spec['filename']} ({vid}) falhou: {exc}")
        if raw_path is None:
            raise RuntimeError(f"Download de SFX falhou: {spec['filename']}")

        norm_wav = tmp / "44k.wav"
        slice_args: List[str] = []
        if spec.get("mode") == "slice":
            slice_args.extend(["-ss", f"{float(spec['clip_start']):.3f}", "-t", f"{float(spec['clip_dur']):.3f}"])
        af = f"aresample={SFX_SR},aformat=sample_fmts=s16:channel_layouts=stereo"
        if spec.get("extra_af"):
            af = f"{spec['extra_af']},{af}"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *slice_args, "-i", str(raw_path), "-af", af, "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)],
            check=True,
        )
        if spec.get("mode") == "slice":
            with wave.open(str(norm_wav), "rb") as wf:
                sr, ch, n = wf.getframerate(), wf.getnchannels(), wf.getnframes()
                raw = wf.readframes(n)
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
            arr = arr.reshape(-1, ch)
            pk = float(np.max(np.abs(arr))) + 1e-12
            arr = np.clip(arr * ((10 ** (-1.0 / 20.0)) / pk), -0.999, 0.999)
            fi = min(int(float(spec.get("fade_in", 0.010)) * sr), len(arr) // 6)
            fo = min(int(float(spec.get("fade_out", 0.045)) * sr), len(arr) // 2)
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
        else:
            _extract_sfx_window(norm_wav, dst, spec["mode"], spec["target_dur"], spec["rel_thresh_db"])

    out_info = _ffprobe_audio(dst)
    print(f"🔊 SFX salvo: {dst.name} | yt={used_id} | dur={out_info['duration']:.2f}s | {out_info['sample_rate']}Hz {out_info['channels']}ch")
    return {"filename": dst.name, "yt_id": used_id, **out_info}


def main() -> None:
    print("🎧 Baixando e preparando 6 BGMs + 11 SFX para Episode #05 (GTA San Andreas PS2)...")
    bgm_results = [process_bgm(sp) for sp in BGM_SPECS]
    sfx_results = [process_yt_sfx(sp) for sp in YT_SFX_SPECS]
    for fn, builder in SYNTH_SFX_SPECS:
        out_p = SFX_DIR / fn
        builder(out_p)
        info = _ffprobe_audio(out_p)
        print(f"🔊 SFX salvo: {fn} | synth=studio | dur={info['duration']:.2f}s | {info['sample_rate']}Hz {info['channels']}ch")
        sfx_results.append({"filename": fn, "yt_id": "synth_studio", **info})

    manifest = {
        "episode": "05_gta_san_andreas_ps2",
        "bgm_dir": str(MUSIC_DIR),
        "sfx_dir": str(SFX_DIR),
        "bgm": bgm_results,
        "sfx": sfx_results,
    }
    manifest_path = PROJECT_ROOT / "faceless-toolkit" / "recordings" / "gta_ps2" / "gta_ps2_audio_assets_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"📝 Manifesto BGM/SFX salvo em: {manifest_path}")


if __name__ == "__main__":
    main()
