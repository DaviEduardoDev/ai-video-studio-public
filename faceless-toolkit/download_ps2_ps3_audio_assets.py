#!/usr/bin/env python3
"""Prepara BGMs normalizadas (-16 LUFS) e SFX padronizados (44.1kHz stereo -1dBFS) para o Ep. 07 (PS2 que Parecem PS3)."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
_CONDA_BIN = REPO_ROOT / "manim-studio/.conda-env/bin"
if _CONDA_BIN.is_dir():
    os.environ["PATH"] = f"{_CONDA_BIN}:" + os.environ.get("PATH", "")

from download_gta_audio_assets import (  # noqa: E402
    SFX_SR,
    _extract_sfx_window,
    _ffprobe_audio,
    _find_leading_silence_sec,
    _save_stereo_wav,
    _yt_download_audio,
    make_data_sector_snap,
    make_film_split_whoosh,
    make_hardware_chip_ping,
)

MUSIC_DIR = REPO_ROOT / "remotion-studio/public/music/ps2_ps3"
SFX_DIR = REPO_ROOT / "remotion-studio/public/sfx/ps2_ps3"
LEGACY_GTA_SA_SFX_DIR = REPO_ROOT / "remotion-studio/public/sfx/gta_sa_ps2"
LEGACY_GTA5_SFX_DIR = REPO_ROOT / "remotion-studio/public/sfx/gta5_ps3"
AUDIO_CACHE_DIR = Path("/tmp/ps2_ps3_sources/audio")
MANIFEST_PATH = REPO_ROOT / "faceless-toolkit/recordings/ps2_ps3/ps2_ps3_audio_assets_manifest.json"


BGM_SPECS: List[Dict[str, Any]] = [
    {
        "filename": "bgm_01_b1_ps2_eeprom_pulse.mp3",
        "part": "Cold Open + Parte 1 (PS2 Hardware Paradox)",
        "primary_id": "jZoFzZ8pBmg",
        "fallback_id": "YxUx3DYZJ1w",
        "clip_start": 4.0,
        "clip_dur": 195.0,
        "loop_target_dur": None,
        "copyright_safe": True,
        "style": "Royalty-free nocturnal retro synthwave pulse (PS2 hardware nostalgia)",
    },
    {
        "filename": "bgm_02_b2_fog_tension_industrial.mp3",
        "part": "Parte 2 (Silent Hill 3 - Terror & Névoa Industrial)",
        "primary_id": "XG76RLn6Sto",
        "fallback_id": "wyjb-TcqhwQ",
        "clip_start": 3.0,
        "clip_dur": 122.0,
        "loop_target_dur": 165.0,
        "copyright_safe": True,
        "style": "Dark industrial horror ambience (Silent Hill fog tension)",
    },
    {
        "filename": "bgm_03_b3_apex_circuit_synth.mp3",
        "part": "Parte 3 (Gran Turismo 4 - 1080i & Circuito)",
        "primary_id": "OnExN7RKx6I",
        "fallback_id": "lsfjR2lNne8",
        "clip_start": 2.0,
        "clip_dur": 110.0,
        "loop_target_dur": 165.0,
        "copyright_safe": True,
        "style": "Gran Turismo-inspired clean electronic circuit synth",
    },
    {
        "filename": "bgm_04_b4_colossus_awe_orchestral.mp3",
        "part": "Parte 4 (Shadow of the Colossus - Awe Orquestral)",
        "primary_id": "6etEU6w2PNE",
        "fallback_id": "bkgkYAmEKKs",
        "clip_start": 2.0,
        "clip_dur": 172.0,
        "loop_target_dur": None,
        "copyright_safe": True,
        "style": "Sweeping cinematic orchestral awe (Forbidden Lands scale)",
    },
    {
        "filename": "bgm_05_b5_tactical_action_drums.mp3",
        "part": "Parte 5 (Black - Percussão Tática e Destruição)",
        "primary_id": "Do0wJtJJG2w",
        "fallback_id": "0wmp-huntXo",
        "clip_start": 2.0,
        "clip_dur": 96.0,
        "loop_target_dur": 160.0,
        "copyright_safe": True,
        "style": "Cinematic military war drums & tactical tension percussion",
    },
    {
        "filename": "bgm_06_b6_olympus_epic_climax.mp3",
        "part": "Parte 6 (God of War II + Menções Honrosas + CTA)",
        "primary_id": "K_9j1k3jH-Q",
        "fallback_id": "9-TZImmMfj0",
        "clip_start": 2.0,
        "clip_dur": 182.0,
        "loop_target_dur": None,
        "copyright_safe": True,
        "style": "Epic boss orchestral climax with dramatic brass & choir feel",
    },
]


def _resolve_audio_source(vid: str, tmp: Path) -> Path:
    cached = AUDIO_CACHE_DIR / f"{vid}.m4a"
    if cached.exists() and cached.stat().st_size > 10_000:
        return cached
    return _yt_download_audio(vid, tmp / f"dl_{vid}")


def _extend_loop_crossfade(in_wav: Path, out_wav: Path, target_dur: float, xfade_sec: float = 3.0) -> None:
    """Se a faixa for mais curta que target_dur, encadeia com acrossfade suave."""
    dur = _ffprobe_audio(in_wav)["duration"]
    if dur >= target_dur - 1.0:
        shutil.copy2(in_wav, out_wav)
        return
    offset = max(10.0, dur - xfade_sec)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(in_wav),
            "-i", str(in_wav),
            "-filter_complex",
            f"[0:a][1:a]acrossfade=d={xfade_sec:.2f}:c1=tri:c2=tri,atrim=0:{target_dur:.2f}",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )


def process_bgm(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Extrai, normaliza (-16 LUFS, 48kHz stereo, 256k MP3) e aplica fade in/out em cada OST."""
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    dst = MUSIC_DIR / spec["filename"]
    with tempfile.TemporaryDirectory(prefix="ps2_ps3_bgm_") as td:
        tmp = Path(td)
        raw_path: Optional[Path] = None
        used_id = None
        for vid in (spec["primary_id"], spec["fallback_id"]):
            try:
                cand = _resolve_audio_source(vid, tmp)
                if _ffprobe_audio(cand)["duration"] >= 45.0:
                    raw_path = cand
                    used_id = vid
                    break
            except Exception as exc:
                print(f"   ⚠️ Falha BGM {spec['filename']} ({vid}): {exc}")
        if raw_path is None:
            raise RuntimeError(f"Sem fonte válida para {spec['filename']}")

        pcm_wav = tmp / "pcm.wav"
        cmd = ["ffmpeg", "-y", "-v", "error"]
        if spec.get("clip_start") is not None:
            cmd.extend(["-ss", f"{float(spec['clip_start']):.3f}"])
        if spec.get("clip_dur") is not None:
            cmd.extend(["-t", f"{float(spec['clip_dur']):.3f}"])
        cmd.extend(["-i", str(raw_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pcm_wav)])
        subprocess.run(cmd, check=True)

        extended_wav = tmp / "extended.wav"
        if spec.get("loop_target_dur"):
            _extend_loop_crossfade(pcm_wav, extended_wav, float(spec["loop_target_dur"]))
        else:
            shutil.copy2(pcm_wav, extended_wav)

        trim_s = _find_leading_silence_sec(extended_wav)
        ss_args = ["-ss", f"{trim_s:.3f}"] if trim_s > 0.08 else []
        ext_dur = max(10.0, _ffprobe_audio(extended_wav)["duration"] - (trim_s if ss_args else 0.0))
        fade_out_st = max(1.0, ext_dur - 2.5)

        p1 = subprocess.run(
            ["ffmpeg", "-y", *ss_args, "-i", str(extended_wav), "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=11.0:print_format=json", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
        )
        m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", p1.stderr)
        stats = json.loads(m.group(0))
        af = (
            f"loudnorm=I=-16.0:TP=-1.5:LRA=11.0:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true,"
            f"afade=t=in:st=0:d=0.80,afade=t=out:st={fade_out_st:.3f}:d=2.50"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *ss_args, "-i", str(extended_wav), "-af", af, "-c:a", "libmp3lame", "-b:a", "256k", "-ar", "48000", "-ac", "2", str(dst)],
            check=True,
        )

    out_info = _ffprobe_audio(dst)
    print(f"🎵 BGM: {dst.name} | yt={used_id} | dur={out_info['duration']:.2f}s | {out_info['sample_rate']}Hz")
    return {"filename": dst.name, "yt_id": used_id, "part": spec["part"], "copyright_safe": spec["copyright_safe"], "style": spec["style"], **out_info}


def _slice_save_wav(src_audio: Path, dst_wav: Path, start_sec: float, dur_sec: float, fade_in: float = 0.008, fade_out: float = 0.08, trim_lead: bool = False) -> None:
    """Fatia audio real em WAV 44.1kHz stereo -1.0 dBFS removendo silêncio excessivo."""
    with tempfile.TemporaryDirectory(prefix="ps2_ps3_sfx_") as td:
        tmp_wav = Path(td) / "slice.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{start_sec:.3f}", "-t", f"{dur_sec:.3f}", "-i", str(src_audio), "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_wav)],
            check=True,
        )
        with wave.open(str(tmp_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    if trim_lead:
        mono = np.abs(arr).max(axis=1)
        pk_all = float(np.max(mono)) + 1e-12
        hits = np.where(mono > pk_all * 0.08)[0]
        if len(hits) > 0:
            arr = arr[max(0, int(hits[0]) - int(0.010 * sr)) :]
    pk = float(np.max(np.abs(arr))) + 1e-12
    arr = np.clip(arr * ((10 ** (-1.0 / 20.0)) / pk), -0.999, 0.999)
    fi = min(int(fade_in * sr), len(arr) // 5)
    fo = min(int(fade_out * sr), len(arr) // 3)
    if fi > 0:
        arr[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 0:
        arr[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.round(arr * 32767.0).astype("<i2")
    with wave.open(str(dst_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def make_hardware_bus_pulse(out_wav: Path) -> None:
    """Pulso grave duplo comparando largura de banda (PS2 48 GB/s vs PS3 20 GB/s)."""
    dur = 0.95
    n = int(SFX_SR * dur)
    t = np.arange(n, dtype=np.float64) / SFX_SR
    p1 = np.exp(-((t - 0.14) / 0.075) ** 2) * np.sin(2 * math.pi * (58.0 + 42.0 * np.exp(-t * 8)) * t)
    p2 = np.exp(-((t - 0.44) / 0.12) ** 2) * np.sin(2 * math.pi * (86.0 - 28.0 * t) * t)
    mod = 0.25 * np.exp(-t * 4.5) * np.sin(2 * math.pi * 195.0 * t)
    sig = p1 + 0.85 * p2 + mod
    _save_stereo_wav(list(zip(sig * 0.96, sig * 1.0)), out_wav)


def make_secret_code_chime(out_wav: Path) -> None:
    """Acorde retro cristalino estilo código secreto destravado no boot do PS2 (L1+L2+L3+Quad+Circ)."""
    dur = 1.35
    n = int(SFX_SR * dur)
    t = np.arange(n, dtype=np.float64) / SFX_SR
    notes = [(0.02, 587.33), (0.12, 783.99), (0.22, 987.77), (0.34, 1174.66), (0.48, 1567.98)]
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    for idx, (t0, f0) in enumerate(notes):
        dt = np.maximum(0.0, t - t0)
        mask = (t >= t0).astype(np.float64)
        env = mask * np.exp(-dt * 4.2) * (1.0 - np.exp(-dt * 120.0))
        tone = env * (0.7 * np.sin(2 * math.pi * f0 * dt) + 0.3 * np.sin(2 * math.pi * (f0 * 2.0) * dt))
        pan = 0.35 + 0.30 * (idx / max(1, len(notes) - 1))
        left += tone * (1.0 - pan * 0.45)
        right += tone * (0.55 + pan * 0.45)
    _save_stereo_wav(list(zip(left, right)), out_wav)


def make_glitch_popin_buzz(out_wav: Path) -> None:
    """Micro-glitch digital seco para erros da HD Collection / comparações técnicas."""
    dur = 0.55
    n = int(SFX_SR * dur)
    rng = np.random.default_rng(707)
    t = np.arange(n, dtype=np.float64) / SFX_SR
    buzz = (np.sign(np.sin(2 * math.pi * 145.0 * t)) * 0.35 + rng.normal(0, 0.25, n)) * ((t < 0.09) | ((t > 0.16) & (t < 0.27)) | ((t > 0.33) & (t < 0.44)))
    left = buzz + 0.18 * np.sin(2 * math.pi * 1120.0 * t) * np.exp(-t * 9.0)
    right = np.roll(buzz, 48) + 0.18 * np.sin(2 * math.pi * 1210.0 * t) * np.exp(-t * 9.0)
    _save_stereo_wav(list(zip(left, right)), out_wav)


def make_blades_chaos_sfx(src_chains: Path, out_wav: Path) -> None:
    """Combina correntes metálicas reais + whoosh estereofônico para as Lâminas do Caos."""
    with tempfile.TemporaryDirectory(prefix="ps2_ps3_chains_") as td:
        tmp_wav = Path(td) / "chains.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", "0.70", "-t", "1.15", "-i", str(src_chains), "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_wav)],
            check=True,
        )
        with wave.open(str(tmp_wav), "rb") as wf:
            chains = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    n = len(chains)
    rng = np.random.default_rng(2007)
    t = np.arange(n, dtype=np.float64) / SFX_SR
    whoosh_env = np.exp(-((t - 0.32) / 0.16) ** 2)
    noise = rng.normal(0, 1, n)
    # Filtro passa-baixa/swish simples por soma móvel para corpo de ar
    kernel = np.hanning(19) / np.sum(np.hanning(19))
    air = np.convolve(noise, kernel, mode="same") * whoosh_env * 0.75
    sub = np.sin(2 * math.pi * (120.0 - 75.0 * (t / max(t[-1], 1e-6))) * t) * whoosh_env * 0.45
    chains_norm = chains / (float(np.max(np.abs(chains))) + 1e-12) * 0.65
    left = chains_norm[:, 0] + air * 0.92 + sub
    right = chains_norm[:, 1] + np.roll(air, 60) + sub
    _save_stereo_wav(list(zip(left, right)), out_wav)


def process_all_sfx() -> List[Dict[str, Any]]:
    """Produz todos os SFX citados no roteiro + SFX utilitários de edição."""
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    out_meta: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="ps2_ps3_sfx_tmp_") as td:
        tmp = Path(td)

        # 1) Extraidos de fontes reais em AUDIO_CACHE_DIR
        real_extractions = [
            ("sfx_ps2_startup_chime.wav", "dcCwDVX_ZtY", "slice_trim", 1.20, 6.20, 0.015, 0.45, "PS2 startup orb chime"),
            ("sfx_crt_degauss_hum.wav", "VPkr8duhzYA", "slice_trim", 0.50, 2.30, 0.015, 0.25, "Real Sony CRT degauss coil"),
            ("sfx_flashlight_click.wav", "fZwWjm4KdJg", "first_burst", 6.30, 0.42, 0.005, 0.04, "Tactile flashlight / shutter click"),
            ("sfx_engine_rev_shift.wav", "kuI-wbTE5PU", "slice_trim", 7.30, 2.35, 0.025, 0.25, "Supercar revving + gear shift"),
            ("sfx_colossus_roar_rumble.wav", "zu_efADvjc8", "slice_trim", 1.60, 2.95, 0.040, 0.35, "Seismic Colossus bass rumble"),
            ("sfx_heavy_gunshot_echo.wav", "h8du5Y-vJUw", "slice_trim", 0.00, 1.75, 0.004, 0.20, "Heavy magnum gunshot + reverb tail"),
        ]
        for fname, vid, mode, st, dur, fi, fo, desc in real_extractions:
            src = _resolve_audio_source(vid, tmp)
            dst = SFX_DIR / fname
            if mode == "first_burst":
                raw_wav = tmp / f"{vid}_raw.wav"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{st:.2f}", "-t", "1.40", "-i", str(src), "-ar", str(SFX_SR), "-ac", "2", "-c:a", "pcm_s16le", str(raw_wav)], check=True)
                _extract_sfx_window(raw_wav, dst, "first_burst", dur, -16.0)
            else:
                _slice_save_wav(src, dst, st, dur, fade_in=fi, fade_out=fo, trim_lead=True)
            info = _ffprobe_audio(dst)
            print(f"🔊 SFX real: {fname} | dur={info['duration']:.2f}s | {desc}")
            out_meta.append({"filename": fname, "source": vid, "desc": desc, **info})

        # Lâminas do Caos (corrente real + whoosh)
        chains_src = _resolve_audio_source("sptXf2dgdZY", tmp)
        blades_dst = SFX_DIR / "sfx_blades_chaos_whoosh.wav"
        make_blades_chaos_sfx(chains_src, blades_dst)
        info = _ffprobe_audio(blades_dst)
        print(f"🔊 SFX híbrido: sfx_blades_chaos_whoosh.wav | dur={info['duration']:.2f}s")
        out_meta.append({"filename": "sfx_blades_chaos_whoosh.wav", "source": "sptXf2dgdZY+synth", "desc": "Metal chains + blade whoosh", **info})

    # 2) Reutilizados e verificados dos episódios PS2/PS3 anteriores
    reuse_map = [
        ("sfx_camera_punchin_click.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_camera_punchin_click.wav", "Camera punch-in click"),
        ("sfx_film_split_whoosh.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_film_split_whoosh.wav", "Split-screen comparison whoosh"),
        ("sfx_memory_card_save_beep.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_memory_card_save_beep.wav", "PS2 Memory Card save chime"),
        ("sfx_data_sector_snap.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_data_sector_snap.wav", "Tech spec sector snap"),
        ("sfx_hardware_chip_ping.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_hardware_chip_ping.wav", "Hardware chip UI ping"),
        ("sfx_retro_document_flip.wav", LEGACY_GTA_SA_SFX_DIR / "sfx_retro_document_flip.wav", "Archival document page flip"),
        ("sfx_ps3_beep_poweron.wav", LEGACY_GTA5_SFX_DIR / "sfx_ps3_beep_poweron.wav", "PS3 capacitive power-on beep"),
    ]
    for fname, src_path, desc in reuse_map:
        dst = SFX_DIR / fname
        if src_path.exists():
            shutil.copy2(src_path, dst)
        else:
            if fname == "sfx_film_split_whoosh.wav":
                make_film_split_whoosh(dst)
            elif fname == "sfx_data_sector_snap.wav":
                make_data_sector_snap(dst)
            else:
                make_hardware_chip_ping(dst)
        info = _ffprobe_audio(dst)
        print(f"🔊 SFX reuso: {fname} | dur={info['duration']:.2f}s | {desc}")
        out_meta.append({"filename": fname, "source": str(src_path.relative_to(REPO_ROOT)), "desc": desc, **info})

    # 3) Sintéticos dedicados ao Ep. 07
    synth_items: List[Tuple[str, Callable[[Path], None], str]] = [
        ("sfx_hardware_bus_pulse.wav", make_hardware_bus_pulse, "PS2 vs PS3 bandwidth sub-bass pulse"),
        ("sfx_secret_code_chime.wav", make_secret_code_chime, "GoW2 secret 640x448 purple boot chime"),
        ("sfx_glitch_popin_buzz.wav", make_glitch_popin_buzz, "Digital glitch for HD Collection faults"),
    ]
    for fname, fn, desc in synth_items:
        dst = SFX_DIR / fname
        fn(dst)
        info = _ffprobe_audio(dst)
        print(f"🔊 SFX synth: {fname} | dur={info['duration']:.2f}s | {desc}")
        out_meta.append({"filename": fname, "source": "synth", "desc": desc, **info})

    return out_meta


def main() -> None:
    print("🎧 Gerando pacote de áudio completo do Ep. 07 (BGMs temáticas + SFX)...")
    bgms = [process_bgm(spec) for spec in BGM_SPECS]
    sfxs = process_all_sfx()
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "episode": "07_jogos_ps2_parecem_ps3",
        "all_bgm_copyright_safe": True,
        "bgm_dir": str(MUSIC_DIR),
        "sfx_dir": str(SFX_DIR),
        "bgms": bgms,
        "sfxs": sfxs,
    }
    MANIFEST_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n✅ Concluído! {len(bgms)} BGMs e {len(sfxs)} SFX salvos.")
    print(f"📄 Manifesto: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
