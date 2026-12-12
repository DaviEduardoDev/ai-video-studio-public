#!/usr/bin/env python3
"""
prepare_gta_pacing.py — Normalização -15.5 LUFS + Aceleração 1.10x + Vinheta pós-Cold Open + 6 Respiros (2.2s)
Canal: Bear Pixel BR | Episódio #05: Como GTA San Andreas Coube em 32 MB no PlayStation 2

Entrada aprimorada e limpa de respirações/cliques:
  - faceless-toolkit/recordings/gta_ps2/gta_ps2_narracao_editada-aprimorado-v2-limpo.mp3

Gera artefatos isolados para o episódio de GTA San Andreas (sem alterar RE2/Crash/GBA/Zelda):
  - remotion-studio/public/gta_sa_ps2_voiceover.mp3
  - remotion-studio/public/gta_sa_ps2_voiceover.captions.json
  - remotion-studio/public/gta_sa_ps2_voiceover.srt
  - remotion-studio/src/gta-captions.json
  - remotion-studio/src/gta-video-meta.json
  - faceless-toolkit/recordings/gta_ps2/gta_pacing_meta.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from faster_whisper import WhisperModel
from pydub import AudioSegment

FPS = 30
SPEED_FACTOR = 1.10
TARGET_LUFS = -15.5
TARGET_TP = -1.5
TARGET_LRA = 11.0

BREATHER_SEC = 2.2
BREATHER_FRAMES = 66          # 2.2s * 30fps
INTRO_PAUSE_SEC = 4.6
INTRO_PAUSE_FRAMES = 138      # 4.6s * 30fps
INTRO_BUMPER_FRAMES = 150     # 5.0s * 30fps (<BearPixelIntro />)
INTRO_PRE_ROLL_FRAMES = 6     # Encaixe contínuo entre fim de BearPixelIntro e início de Breather #1
TAIL_FRAMES = 84              # 2.8s de respiro final pós-fala para channel_outro limpo após ponte Crash PS1

# Pontos de corte alinhados a frames inteiros @ 1.10x em silêncio digital verificado (< -55 dBFS) no MP3 limpo:
#   Hook -> Intro+B1 : f_110x=1968 (ed=72.160s @ 1.0x, 65.6s @ 1.10x -> Cold Open > 60s!) + B1 em 1974 (gap 71.945..72.620s)
#   B1 -> B2         : f_110x=4185 (ed=153.450s @ 1.0x, gap 153.110..153.790s)
#   B2 -> B3         : f_110x=7938 (ed=291.060s @ 1.0x, gap 290.720..291.370s)
#   B3 -> B4         : f_110x=11087 (ed=406.523s @ 1.0x, gap 405.720..407.300s)
#   B4 -> B5         : f_110x=13647 (ed=500.390s @ 1.0x, gap 500.065..500.730s)
#   B5 -> B6         : f_110x=16112 (ed=590.773s @ 1.0x, gap 590.315..591.245s)
INTRO_SPLIT_FRAME_110X = 1968

BREATHER_SPECS: List[Dict[str, Any]] = [
    {
        "block": 1,
        "split_frame_110x": 1974,
        "subtitle": "CAPÍTULO 01",
        "title": "A APOSTA DOS 3 MAPAS",
    },
    {
        "block": 2,
        "split_frame_110x": 4185,
        "subtitle": "CAPÍTULO 02",
        "title": "O DVD VIROU MEMÓRIA RAM",
    },
    {
        "block": 3,
        "split_frame_110x": 7938,
        "subtitle": "CAPÍTULO 03",
        "title": "4 MB DE VRAM E PRÉDIOS FUNDIDOS",
    },
    {
        "block": 4,
        "split_frame_110x": 11087,
        "subtitle": "CAPÍTULO 04",
        "title": "O MISTÉRIO DOS CARROS REPETIDOS",
    },
    {
        "block": 5,
        "split_frame_110x": 13647,
        "subtitle": "CAPÍTULO 05",
        "title": "CÉU FLUTUANTE E NEBLINA TIMECYC",
    },
    {
        "block": 6,
        "split_frame_110x": 16112,
        "subtitle": "CAPÍTULO 06",
        "title": "O ÁPICE DO PLAYSTATION 2",
    },
]

GTA_WHISPER_PROMPT = (
    "GTA San Andreas no PlayStation 2. Rockstar North, Obbe Vermeij, Leslie Benzies, "
    "Aaron Garbut, Adam Fowler, Sandy Roger, RenderWare, Los Santos, San Fierro, "
    "Las Venturas, Grove Street, CJ, Infernus, Hydra, Graphics Synthesizer, "
    "eDRAM, VRAM, RAM, DVD5, timecyc, SkyGfx, Heaven, GTA 1, GTA 2, GTA 3, Vice City, "
    "Crash Bandicoot, Naughty Dog, Sony, PS1, PS2, Memory Card, Bloco 1, Bear Pixel BR, "
    "32 MB, 4 MB, 300 MHz, 38 km², 4,7 GB, 2 KB, 4 KB, 11 estações de rádio, 150 músicas, "
    "4 e 8 bits, TVs de tubo, Tetris, loading."
)

SINGLE_WORD_REPLACEMENTS: Dict[str, str] = {
    "boogie": "bug",
    "buggy": "bug",
    "playstation": "PlayStation",
    "groove": "Grove",
    "vermeige": "Vermeij",
    "wermich": "Vermeij",
    "vermesh": "Vermeij",
    "vermisch": "Vermeij",
    "vermez": "Vermeij",
    "aub": "Obbe",
    "obvermesh": "Obbe Vermeij",
    "obvermeij": "Obbe Vermeij",
    "benzes": "Benzies",
    "benzies": "Benzies",
    "lesley": "Leslie",
    "courbet": "Garbut",
    "kerbott": "Garbut",
    "garbut": "Garbut",
    "handlerware": "RenderWare",
    "renderware": "RenderWare",
    "tétris": "Tetris",
    "tetris": "Tetris",
    "infernos": "Infernus",
    "infernus": "Infernus",
    "riven": "Heaven",
    "heaven": "Heaven",
    "timeseq": "timecyc",
    "timesec": "timecyc",
    "timesick": "timecyc",
    "timecyc": "timecyc",
    "skygfx": "SkyGfx",
    "foneu": "funil",
    "neva": "névoa",
    "megabytes": "MB",
    "megabyte": "MB",
    "gigabytes": "GB",
    "gigabyte": "GB",
    "kilobytes": "KB",
    "kilobyte": "KB",
    "mhz": "MHz",
    "ram": "RAM",
    "vram": "VRAM",
    "edram": "eDRAM",
    "dvd5": "DVD5",
    "ps2": "PS2",
    "ps1": "PS1",
    "gta": "GTA",
    "cj": "CJ",
    "load": "loading",
    "loadinging": "loading",
    "rockstar": "Rockstar",
    "fowler": "Fowler",
    "hydra": "Hydra",
    "naughty": "Naughty",
    "naury": "Naughty",
    "nauth": "Naughty",
}


def ffprobe_duration(path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
        timeout=15,
    )
    return float(res.stdout.strip())


def format_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    hh = ms_total // 3_600_000
    mm = (ms_total % 3_600_000) // 60_000
    ss = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def _parse_loudnorm_stats(stderr_text: str) -> Dict[str, str]:
    m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", stderr_text)
    if not m:
        raise RuntimeError(f"Falha ao ler JSON de loudnorm:\n{stderr_text[-800:]}")
    return json.loads(m.group(0))


def loudnorm_two_pass_to_wav(
    src_path: Path,
    dst_wav: Path,
    target_i: float = TARGET_LUFS,
    target_tp: float = TARGET_TP,
    target_lra: float = TARGET_LRA,
    atempo: Optional[float] = None,
    sample_rate: int = 48000,
    channels: int = 2,
) -> Dict[str, str]:
    """Normaliza áudio via ffmpeg 2-pass loudnorm (+ atempo opcional) para WAV stereo 48kHz."""
    base_filter = f"loudnorm=I={target_i:.1f}:TP={target_tp:.1f}:LRA={target_lra:.1f}"
    p1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(src_path),
            "-af", f"{base_filter}:print_format=json",
            "-f", "null", "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    stats = _parse_loudnorm_stats(p1.stderr)

    filters = [
        (
            f"{base_filter}:"
            f"measured_I={stats['input_i']}:"
            f"measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:"
            f"measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:"
            f"linear=true"
        )
    ]
    if atempo is not None and abs(atempo - 1.0) > 1e-4:
        filters.append(f"atempo={atempo:.4f}")
    if channels == 2:
        filters.append("aformat=sample_rates=48000:channel_layouts=mono|stereo")

    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src_path),
            "-af", ",".join(filters),
            "-c:a", "pcm_s16le", "-ar", str(sample_rate), "-ac", str(channels),
            str(dst_wav),
        ],
        check=True,
    )
    return stats


def _preserve_punct(core_new: str, orig: str) -> str:
    m = re.match(r"^([\"'(\[]*)(.*?)([.,!?;:\"'\)\]]*)$", orig.strip())
    if not m:
        return core_new
    return f"{m.group(1)}{core_new}{m.group(3)}"


def _norm_tok(tok: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", tok.lower())


def clean_gta_words(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Corrige erros pontuais de transcrição PT-BR no roteiro GTA San Andreas preservando timestamps."""
    expanded: List[Dict[str, Any]] = []
    n = len(raw_words)
    i = 0

    while i < n:
        cur = raw_words[i]
        w = str(cur["word"]).strip()
        if not w:
            i += 1
            continue
        lw = _norm_tok(w)

        if i + 2 < n:
            w1_raw = str(raw_words[i + 1]["word"]).strip()
            w2_raw = str(raw_words[i + 2]["word"]).strip()
            lw1 = _norm_tok(w1_raw)
            lw2 = _norm_tok(w2_raw)
            if lw == "a" and lw1 in ("neve", "neva") and lw2 == "em":
                expanded.append({"word": w, "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("névoa", w1_raw), "start": round(float(raw_words[i + 1]["start"]), 3), "end": round(float(raw_words[i + 1]["end"]), 3)})
                i += 2
                continue
            if lw == "tvs" and lw1 == "de" and lw2 == "turbo":
                expanded.append({"word": "TVs", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": w1_raw, "start": round(float(raw_words[i + 1]["start"]), 3), "end": round(float(raw_words[i + 1]["end"]), 3)})
                expanded.append({"word": _preserve_punct("tubo", w2_raw), "start": round(float(raw_words[i + 2]["start"]), 3), "end": round(float(raw_words[i + 2]["end"]), 3)})
                i += 3
                continue
            if lw == "trava" and lw1 == "ao" and lw2 == "ps2":
                expanded.append({"word": "travar", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": "o", "start": round(float(raw_words[i + 1]["start"]), 3), "end": round(float(raw_words[i + 1]["end"]), 3)})
                expanded.append({"word": _preserve_punct("PS2", w2_raw), "start": round(float(raw_words[i + 2]["start"]), 3), "end": round(float(raw_words[i + 2]["end"]), 3)})
                i += 3
                continue
            if lw == "8" and lw1 == "bit" and lw2 == "de":
                expanded.append({"word": "8", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("bits", w1_raw), "start": round(float(raw_words[i + 1]["start"]), 3), "end": round(float(raw_words[i + 1]["end"]), 3)})
                i += 2
                continue

        if i + 1 < n:
            nxt = raw_words[i + 1]
            nw = str(nxt["word"]).strip()
            lnw = _norm_tok(nw)
            prev_lw = _norm_tok(str(raw_words[i - 1]["word"])) if i > 0 else ""

            if lw in ("oby", "ob", "obbe", "obi", "aub") and lnw in ("wermich", "vermeige", "vermeij", "vermesh", "vermige", "vermisch", "vermez"):
                expanded.append({"word": "Obbe", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("Vermeij", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "aaron" and lnw in ("courbet", "kerbott", "garbut"):
                expanded.append({"word": "Aaron", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("Garbut", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "de" and lnw == "defender" and i + 2 < n and _norm_tok(str(raw_words[i + 2]["word"])) == "o":
                expanded.append({"word": "defendeu", "start": round(float(cur["start"]), 3), "end": round(float(raw_words[i + 2]["end"]), 3)})
                i += 3
                continue
            if lw == "dirigisse" and lnw == "em" and i + 2 < n and _norm_tok(str(raw_words[i + 2]["word"])) == "cortes":
                expanded.append({"word": "dirigir", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": "sem", "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "rockstar" and lnw == "norte":
                expanded.append({"word": "Rockstar", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("North", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw in ("obvermesh", "obvermeij"):
                mid = (float(cur["start"]) + float(cur["end"])) / 2.0
                expanded.append({"word": "Obbe", "start": round(float(cur["start"]), 3), "end": round(mid, 3)})
                expanded.append({"word": _preserve_punct("Vermeij", w), "start": round(mid, 3), "end": round(float(cur["end"]), 3)})
                i += 1
                continue
            if lw == "nem" and lnw == "estético":
                expanded.append({"word": w, "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("estética", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "de" and lnw == "o" and i + 2 < n and _norm_tok(str(raw_words[i + 2]["word"])) == "mesmo":
                expanded.append({"word": "de", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": "um", "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "de" and lnw == "seu" and i + 2 < n and _norm_tok(str(raw_words[i + 2]["word"])) == "lado":
                expanded.append({"word": "do", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": "seu", "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "telas" and lnw == "venturas":
                mid = (float(cur["start"]) + float(cur["end"])) / 2.0
                expanded.append({"word": "até", "start": round(float(cur["start"]), 3), "end": round(mid, 3)})
                expanded.append({"word": "Las", "start": round(mid, 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("Venturas", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "ed" and lnw == "ram":
                expanded.append({"word": _preserve_punct("eDRAM", nw), "start": round(float(cur["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "de" and lnw == "verão" and prev_lw == "mb":
                expanded.append({"word": w, "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("VRAM", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw in ("naury", "nauth", "naughty", "nauthdog") and lnw == "dog":
                expanded.append({"word": "Naughty", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("Dog", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "memory" and lnw.startswith("card"):
                expanded.append({"word": "Memory", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("Card", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "load" and lnw == "em":
                expanded.append({"word": _preserve_punct("loading", nw), "start": round(float(cur["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "dvd" and lnw == "5":
                expanded.append({"word": _preserve_punct("DVD5", nw), "start": round(float(cur["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "4" and lnw == "x":
                expanded.append({"word": _preserve_punct("4x", nw), "start": round(float(cur["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue
            if lw == "se" and lnw == "escrevendo":
                expanded.append({"word": "se", "start": round(float(cur["start"]), 3), "end": round(float(cur["end"]), 3)})
                expanded.append({"word": _preserve_punct("inscrevendo", nw), "start": round(float(nxt["start"]), 3), "end": round(float(nxt["end"]), 3)})
                i += 2
                continue

        if lw in ("obvermesh", "obvermeij"):
            mid = (float(cur["start"]) + float(cur["end"])) / 2.0
            expanded.append({"word": "Obbe", "start": round(float(cur["start"]), 3), "end": round(mid, 3)})
            expanded.append({"word": _preserve_punct("Vermeij", w), "start": round(mid, 3), "end": round(float(cur["end"]), 3)})
            i += 1
            continue

        if lw == "nauthdog":
            mid = (float(cur["start"]) + float(cur["end"])) / 2.0
            expanded.append({"word": "Naughty", "start": round(float(cur["start"]), 3), "end": round(mid, 3)})
            expanded.append({"word": _preserve_punct("Dog", w), "start": round(mid, 3), "end": round(float(cur["end"]), 3)})
            i += 1
            continue

        if lw in SINGLE_WORD_REPLACEMENTS:
            fixed = _preserve_punct(SINGLE_WORD_REPLACEMENTS[lw], w)
        else:
            fixed = w

        expanded.append({
            "word": fixed,
            "start": round(float(cur["start"]), 3),
            "end": round(float(cur["end"]), 3),
        })
        i += 1

    # Funde tokens separados por hífen (-céus, -diretor, -do, -sol) ou decimal (,7 após 4)
    merged: List[Dict[str, Any]] = []
    for item in expanded:
        tok = item["word"]
        if merged and (tok.startswith("-") or re.match(r"^,\d+", tok)):
            merged[-1]["word"] = merged[-1]["word"] + tok
            merged[-1]["end"] = item["end"]
        else:
            merged.append(item)
    return merged


def clean_gta_text(text: str) -> str:
    rep_pairs = [
        ("Playstation", "PlayStation"),
        ("boogie", "bug"),
        ("Boogie", "bug"),
        ("buggy", "bug"),
        ("nem estético", "nem estética"),
        ("Groove Street", "Grove Street"),
        ("telas venturas", "até Las Venturas"),
        ("telas-venturas", "até Las Venturas"),
        ("Aub Vermisch", "Obbe Vermeij"),
        ("Obvermesh", "Obbe Vermeij"),
        ("obvermesh", "Obbe Vermeij"),
        ("Oby Wermich", "Obbe Vermeij"),
        ("Oby Vermeij", "Obbe Vermeij"),
        ("Obbe Wermich", "Obbe Vermeij"),
        ("Vermisch", "Vermeij"),
        ("Vermeige", "Vermeij"),
        ("Wermich", "Vermeij"),
        ("Vermesh", "Vermeij"),
        ("Rockstar Norte", "Rockstar North"),
        ("Leslie Benzes", "Leslie Benzies"),
        ("Aaron Courbet", "Aaron Garbut"),
        ("Handlerware", "RenderWare"),
        ("de tétris", "de Tetris"),
        ("tétris", "Tetris"),
        ("Infernos", "Infernus"),
        ("infernos", "Infernus"),
        ("de Riven", "de Heaven"),
        ("TimeSeq", "timecyc"),
        ("TimeSec", "timecyc"),
        ("TimeSick", "timecyc"),
        ("timeseq", "timecyc"),
        ("O foneu", "O funil"),
        ("o foneu", "o funil"),
        ("a neve em San Fierro", "a névoa em San Fierro"),
        ("a neva em San Fierro", "a névoa em San Fierro"),
        ("sem trava ao PS2", "sem travar o PS2"),
        ("de o mesmo bairro", "de um mesmo bairro"),
        ("passando de seu lado", "passando do seu lado"),
        ("4 e 8-bit", "4 e 8 bits"),
        ("MB de verão", "MB de VRAM"),
        ("TVs de turbo", "TVs de tubo"),
        ("SkyGFX", "SkyGfx"),
        ("skyGFX", "SkyGfx"),
        ("ED RAM", "eDRAM"),
        ("ed ram", "eDRAM"),
        ("tela de load em", "tela de loading"),
        ("DVD 5", "DVD5"),
        ("leitor 4X", "leitor 4x"),
        ("Naury Dog", "Naughty Dog"),
        ("NauthDog", "Naughty Dog"),
        ("Nauth Dog", "Naughty Dog"),
        ("memory card", "Memory Card"),
        ("megabytes", "MB"),
        ("megabyte", "MB"),
        ("gigabytes", "GB"),
        ("gigabyte", "GB"),
        ("kilobytes", "KB"),
        ("kilobyte", "KB"),
        ("se escrevendo", "se inscrevendo"),
    ]
    out = text
    for old, new in rep_pairs:
        out = out.replace(old, new)
    out = re.sub(r"\bloadinging\b", "loading", out)
    out = re.sub(r"\btela de load(?!ing)\b", "tela de loading", out)
    return out


def verify_and_snap_splits(wav_110x: Path, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Para cada ponto de corte previsto (em frames @ 1.10x), busca o vale mínimo de RMS
    em ±12 frames e valida que está estritamente abaixo de -50 dBFS.
    Preserva gap mínimo de 6 frames entre intro_pause e breather B1.
    """
    aud = AudioSegment.from_wav(wav_110x)
    resolved: List[Dict[str, Any]] = []
    search_radius_ms = round((12 / FPS) * 1000)

    for ev in events:
        target_ms = round((ev["split_frame_110x"] / FPS) * 1000)
        lo = max(30, target_ms - search_radius_ms)
        hi = min(len(aud) - 30, target_ms + search_radius_ms)

        best_ms = target_ms
        best_db = 0.0
        for ms in range(lo, hi + 1, 10):
            db = aud[ms - 15: ms + 15].dBFS
            if db < best_db:
                best_db = db
                best_ms = ms

        target_db = aud[target_ms - 15: target_ms + 15].dBFS
        if target_db < -50.0:
            chosen_frame = ev["split_frame_110x"]
            chosen_db = target_db
        else:
            chosen_frame = round((best_ms / 1000.0) * FPS)
            chosen_db = best_db

        if chosen_db >= -50.0:
            raise RuntimeError(
                f"Corte {ev['kind']} B{ev['block']} ({ev['split_frame_110x']}f) "
                f"não encontrou silêncio < -50 dBFS em ±12f (melhor={chosen_db:.1f} dBFS)"
            )

        ev_copy = dict(ev)
        ev_copy["split_frame_110x"] = chosen_frame
        ev_copy["split_sec_110x"] = round(chosen_frame / FPS, 4)
        ev_copy["verified_gap_dbfs"] = round(chosen_db, 1)
        resolved.append(ev_copy)

    intro_ev = next(e for e in resolved if e["kind"] == "intro_pause")
    b1_ev = next(e for e in resolved if e["kind"] == "breather" and e["block"] == 1)
    if b1_ev["split_frame_110x"] - intro_ev["split_frame_110x"] != INTRO_PRE_ROLL_FRAMES:
        b1_candidate = intro_ev["split_frame_110x"] + INTRO_PRE_ROLL_FRAMES
        b1_ms = round((b1_candidate / FPS) * 1000)
        if aud[b1_ms - 15: b1_ms + 15].dBFS < -50.0:
            b1_ev["split_frame_110x"] = b1_candidate
            b1_ev["split_sec_110x"] = round(b1_candidate / FPS, 4)

    return sorted(resolved, key=lambda e: e["split_frame_110x"])


def prepare_gta_pacing(rebuild_audio: bool = True, whisper_model_name: str = "medium") -> Dict[str, Any]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gta_ps2"
    project_root = toolkit_dir.parent
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    enhanced_mp3 = rec_dir / "gta_ps2_narracao_editada-aprimorado-v2-limpo.mp3"
    if not enhanced_mp3.exists():
        raise FileNotFoundError(f"Áudio aprimorado limpo ausente: {enhanced_mp3}")

    public_mp3 = public_dir / "gta_sa_ps2_voiceover.mp3"
    public_captions_path = public_dir / "gta_sa_ps2_voiceover.captions.json"
    srt_path = public_dir / "gta_sa_ps2_voiceover.srt"
    src_captions_path = src_dir / "gta-captions.json"
    src_meta_path = src_dir / "gta-video-meta.json"
    pacing_meta_path = rec_dir / "gta_pacing_meta.json"

    dur_100x = ffprobe_duration(enhanced_mp3)
    print(f"🎙️ Narração aprimorada limpa GTA (1.00x): {dur_100x:.3f}s")

    pause_events_raw: List[Dict[str, Any]] = sorted(
        [
            *[
                {
                    "kind": "breather",
                    "block": spec["block"],
                    "split_frame_110x": spec["split_frame_110x"],
                    "split_sec_110x": spec["split_frame_110x"] / FPS,
                    "pause_sec": BREATHER_SEC,
                    "pause_frames": BREATHER_FRAMES,
                    "subtitle": spec["subtitle"],
                    "title": spec["title"],
                }
                for spec in BREATHER_SPECS
            ],
            {
                "kind": "intro_pause",
                "block": 1,
                "split_frame_110x": INTRO_SPLIT_FRAME_110X,
                "split_sec_110x": INTRO_SPLIT_FRAME_110X / FPS,
                "pause_sec": INTRO_PAUSE_SEC,
                "pause_frames": INTRO_PAUSE_FRAMES,
                "subtitle": "BEAR PIXEL BR",
                "title": "INTRO 16-BIT",
            },
        ],
        key=lambda ev: ev["split_frame_110x"],
    )

    if rebuild_audio or not public_mp3.exists():
        with tempfile.TemporaryDirectory(prefix="gta_pace_") as tmpdir:
            tmp = Path(tmpdir)
            wav_110x = tmp / "gta_110x_norm.wav"
            wav_final = tmp / "gta_110x_paced.wav"

            ln_stats = loudnorm_two_pass_to_wav(
                enhanced_mp3,
                wav_110x,
                target_i=TARGET_LUFS,
                target_tp=TARGET_TP,
                target_lra=TARGET_LRA,
                atempo=SPEED_FACTOR,
                sample_rate=48000,
                channels=2,
            )
            print(
                f"🎚️ Loudnorm 2-pass aplicado (I={ln_stats['input_i']} -> {TARGET_LUFS:.1f} LUFS, "
                f"TP={TARGET_TP:.1f} dBFS, atempo={SPEED_FACTOR:.2f}x)"
            )

            pause_events = verify_and_snap_splits(wav_110x, pause_events_raw)

            aud = AudioSegment.from_wav(wav_110x)
            total_ms = len(aud)
            split_ms_list = [round((ev["split_frame_110x"] / FPS) * 1000) for ev in pause_events]
            bounds = [0] + split_ms_list + [total_ms]

            assembled = AudioSegment.empty()
            hook_chunk = aud[bounds[0]:bounds[1]]
            if len(hook_chunk) > 20:
                hook_chunk = hook_chunk.fade_out(6)
            assembled += hook_chunk

            cum_pause_frames = 0
            for i, ev in enumerate(pause_events):
                s_ms = bounds[i + 1]
                e_ms = bounds[i + 2]
                pause_ms = int(round(ev["pause_frames"] / FPS * 1000))
                silence_seg = (
                    AudioSegment.silent(duration=pause_ms, frame_rate=aud.frame_rate)
                    .set_channels(aud.channels)
                    .set_sample_width(aud.sample_width)
                )
                chunk = aud[s_ms:e_ms]
                if len(chunk) > 20:
                    chunk = chunk.fade_in(6).fade_out(6)
                assembled += silence_seg + chunk

                final_start = ev["split_frame_110x"] + cum_pause_frames
                cum_pause_frames += ev["pause_frames"]
                label = "Intro 16-bit" if ev["kind"] == "intro_pause" else f"Respiro B{ev['block']}"
                print(
                    f"   ⏸️ {label:12s} ({ev['title']}): "
                    f"+{ev['pause_frames']/FPS:.1f}s em {ev['split_frame_110x']}f ({ev['verified_gap_dbfs']} dBFS) -> frame {final_start}"
                )

            assembled.export(wav_final, format="wav")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-i", str(wav_final),
                    "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    str(public_mp3),
                ],
                check=True,
            )
    else:
        pause_events = pause_events_raw

    out_aud = AudioSegment.from_file(str(public_mp3))
    final_dur_sec = ffprobe_duration(public_mp3)
    total_frames = math.ceil(final_dur_sec * FPS) + TAIL_FRAMES
    print(
        f"✅ [gta_sa_ps2_voiceover.mp3] {final_dur_sec:.3f}s -> {total_frames} frames ({total_frames/FPS:.2f}s) | "
        f"dBFS={out_aud.dBFS:.2f} | max={out_aud.max_dBFS:.2f}"
    )

    breather_windows: List[Dict[str, Any]] = []
    cum_pause_frames = 0
    intro_split_110x = 0
    for ev in pause_events:
        if ev["kind"] == "breather":
            start_frame = ev["split_frame_110x"] + cum_pause_frames
            breather_windows.append({
                "block": ev["block"],
                "startFrame": start_frame,
                "durationInFrames": ev["pause_frames"],
                "endFrame": start_frame + ev["pause_frames"],
                "subtitle": ev["subtitle"],
                "title": ev["title"],
            })
        elif ev["kind"] == "intro_pause":
            intro_split_110x = ev["split_frame_110x"]
        cum_pause_frames += ev["pause_frames"]

    prior_intro_pause = sum(
        ev["pause_frames"] for ev in pause_events if ev["split_frame_110x"] < intro_split_110x
    )
    intro_start = prior_intro_pause + intro_split_110x - INTRO_PRE_ROLL_FRAMES
    if intro_start < 1800:
        raise RuntimeError(f"Cold Open violado! Intro iniciaria em {intro_start}f (< 1800f / 60s)")
    intro_window = {
        "startFrame": intro_start,
        "durationInFrames": INTRO_BUMPER_FRAMES,
        "endFrame": intro_start + INTRO_BUMPER_FRAMES,
        "splitFrame110x": intro_split_110x,
        "silenceFrames": INTRO_PAUSE_FRAMES,
    }

    print("🔇 Verificando silêncio de Intro (pós-Cold Open) e Breathers no MP3 final...")
    chk_windows = [("Intro", intro_window["startFrame"] + 8, intro_window["startFrame"] + INTRO_PAUSE_FRAMES - 2)]
    for bw in breather_windows:
        chk_windows.append((f"B{bw['block']}", bw["startFrame"] + 2, bw["endFrame"] - 2))
    for label, f0, f1 in chk_windows:
        seg = out_aud[int(f0 / FPS * 1000):int(f1 / FPS * 1000)]
        print(f"   • {label:5s} [f{f0:5d}..{f1:5d} ({f0/FPS:6.2f}s)]: dBFS={seg.dBFS:.1f}, max={seg.max_dBFS:.1f}")
        if seg.dBFS > -50.0:
            raise RuntimeError(f"Janela {label} contém áudio inesperado (dBFS={seg.dBFS:.1f})")

    print(f"📝 Transcrevendo gta_sa_ps2_voiceover.mp3 com Faster-Whisper ('{whisper_model_name}')...")
    model = WhisperModel(whisper_model_name, device="cpu", compute_type="int8", cpu_threads=8)
    raw_segs, _ = model.transcribe(
        str(public_mp3),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=GTA_WHISPER_PROMPT,
    )

    mapped_segments: List[Dict[str, Any]] = []
    mapped_words: List[Dict[str, Any]] = []
    srt_lines: List[str] = []

    for seg in raw_segs:
        seg_words_raw = [
            {"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
            for w in (seg.words or [])
            if w.word.strip()
        ]
        cleaned_text = clean_gta_text(seg.text.strip())
        cleaned_words = clean_gta_words(seg_words_raw)

        s_sec = round(float(seg.start), 3)
        e_sec = round(max(s_sec + 0.08, float(seg.end)), 3)
        seg_words_mapped: List[Dict[str, Any]] = []
        for w in cleaned_words:
            ws = round(float(w["start"]), 3)
            we = round(max(ws + 0.04, float(w["end"])), 3)
            entry = {"word": w["word"], "start": ws, "end": we}
            seg_words_mapped.append(entry)
            mapped_words.append(entry)

        mapped_segments.append({
            "id": seg.id,
            "text": cleaned_text,
            "start_sec": s_sec,
            "end_sec": e_sec,
            "start_frame": round(s_sec * FPS),
            "end_frame": max(round(s_sec * FPS) + 1, round(e_sec * FPS)),
            "words": seg_words_mapped,
        })
        srt_lines.append(
            f"{seg.id}\n{format_srt_ts(s_sec)} --> {format_srt_ts(e_sec)}\n{cleaned_text}\n"
        )

    src_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    public_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    meta = {
        "episodeCode": "EP. 05",
        "mainTitle": "COMO GTA SAN ANDREAS COUBE NO PS2?",
        "consoleSpecs": "PLAYSTATION 2 • 32 MB RAM • 4 MB VRAM",
        "audioFile": "gta_sa_ps2_voiceover.mp3",
        "durationInSeconds": round(final_dur_sec, 3),
        "durationInFrames": total_frames,
        "fps": FPS,
    }
    src_meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    block_ranges: List[Dict[str, Any]] = [
        {
            "block": 0,
            "name": "HOOK",
            "startFrame": 0,
            "endFrame": intro_window["startFrame"],
        }
    ]
    for idx, bw in enumerate(breather_windows):
        nxt_start = breather_windows[idx + 1]["startFrame"] if idx + 1 < len(breather_windows) else total_frames
        block_ranges.append({
            "block": bw["block"],
            "name": bw["subtitle"],
            "title": bw["title"],
            "breatherStartFrame": bw["startFrame"],
            "breatherEndFrame": bw["endFrame"],
            "contentStartFrame": bw["endFrame"],
            "endFrame": nxt_start,
        })

    pacing_summary = {
        "speed_factor": SPEED_FACTOR,
        "target_lufs": TARGET_LUFS,
        "fps": FPS,
        "orig_duration_sec": round(dur_100x, 3),
        "final_duration_sec": round(final_dur_sec, 3),
        "total_frames": total_frames,
        "tail_frames": TAIL_FRAMES,
        "word_count": len(mapped_words),
        "segment_count": len(mapped_segments),
        "intro_bumper": intro_window,
        "breathers": breather_windows,
        "pause_events": pause_events,
        "block_ranges": block_ranges,
        "segments": mapped_segments,
        "words": mapped_words,
    }
    pacing_meta_path.write_text(json.dumps(pacing_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"📝 Metadados salvos: {pacing_meta_path} "
        f"({len(mapped_words)} palavras, {len(mapped_segments)} segmentos, total={total_frames}f)"
    )
    return pacing_summary


def reclean_existing_pacing() -> Dict[str, Any]:
    """Reaplica clean_gta_text e clean_gta_words direto sobre gta_pacing_meta.json sem re-rodar Whisper."""
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gta_ps2"
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    pacing_meta_path = rec_dir / "gta_pacing_meta.json"
    summary = json.loads(pacing_meta_path.read_text(encoding="utf-8"))

    new_segments: List[Dict[str, Any]] = []
    new_words: List[Dict[str, Any]] = []
    srt_lines: List[str] = []

    for seg in summary["segments"]:
        cleaned_text = clean_gta_text(seg["text"])
        cleaned_words = clean_gta_words(seg["words"])
        seg_copy = dict(seg)
        seg_copy["text"] = cleaned_text
        seg_copy["words"] = cleaned_words
        new_segments.append(seg_copy)
        new_words.extend(cleaned_words)
        srt_lines.append(
            f"{seg['id']}\n{format_srt_ts(float(seg['start_sec']))} --> {format_srt_ts(float(seg['end_sec']))}\n{cleaned_text}\n"
        )

    summary["segments"] = new_segments
    summary["words"] = new_words
    summary["word_count"] = len(new_words)

    (src_dir / "gta-captions.json").write_text(json.dumps(new_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "gta_sa_ps2_voiceover.captions.json").write_text(json.dumps(new_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "gta_sa_ps2_voiceover.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    pacing_meta_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"🧹 Re-limpeza aplicada em <1s ({len(new_words)} palavras, {len(new_segments)} segmentos).")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--reclean-only", action="store_true")
    parser.add_argument("--whisper-model", default="medium")
    args = parser.parse_args()
    if args.reclean_only:
        reclean_existing_pacing()
    else:
        prepare_gta_pacing(rebuild_audio=not args.no_audio, whisper_model_name=args.whisper_model)
