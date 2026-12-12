#!/usr/bin/env python3
"""
prepare_gba_pacing.py — Aceleração Vocal 1.10x (Pitch-Preserved) + Loudnorm -14 LUFS + Vinheta + 7 Respiros (2.2s)
Canal: Bear Pixel BR | Episódio #02: Como Enfiaram Jogos 3D Num Portátil Sem Placa 3D? (Game Boy Advance)

Gera artefatos isolados para o episódio do GBA (sem alterar Crash PS1 / Zelda):
  - remotion-studio/public/gba_3d_voiceover.mp3
  - remotion-studio/public/gba_3d_voiceover.captions.json
  - remotion-studio/public/gba_3d_voiceover.srt
  - remotion-studio/src/gba-captions.json
  - remotion-studio/src/gba-video-meta.json
  - recordings/gba_3d_sem_cpu/gba_pacing_meta.json
"""
import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple
from pydub import AudioSegment

FPS = 30
SPEED_FACTOR = 1.10
BREATHER_SEC = 2.2
BREATHER_FRAMES = 66          # 2.2s * 30fps
INTRO_PAUSE_SEC = 4.6
INTRO_PAUSE_FRAMES = 138      # 4.6s * 30fps
INTRO_BUMPER_FRAMES = 150     # 5.0s * 30fps (<BearPixelIntro />)
INTRO_PRE_ROLL_FRAMES = 6     # Entra suavemente na cauda do Hook -> encontra Breather #1
TAIL_FRAMES = 45              # 1.5s de respiro final pós-fala

# Pontos de corte alinhados a frames inteiros @ 1.10x em silêncio digital verificado em
# narracao_mastered-aprimorado-v2.mp3 (< -72 dBFS):
#   Hook -> Intro + B1 : f_110x=602   (22.073s @ 1.0x, -76.3 dBFS) + B1 em f_110x=608
#   B1 -> B2 (#05)     : f_110x=3673  (134.677s @ 1.0x, -78.3 dBFS)
#   B2 -> B3 (#04)     : f_110x=6120  (224.400s @ 1.0x, -80.8 dBFS)
#   B3 -> B4 (#03)     : f_110x=8443  (309.577s @ 1.0x, -80.8 dBFS)
#   B4 -> B5 (#02)     : f_110x=10630 (389.767s @ 1.0x, -80.8 dBFS)
#   B5 -> B6 (#01)     : f_110x=12869 (471.863s @ 1.0x, -76.3 dBFS)
#   B6 -> B7 (Legado)  : f_110x=15571 (570.937s @ 1.0x, -78.3 dBFS)
INTRO_SPLIT_FRAME_110X = 602

BREATHER_SPECS: List[Dict[str, Any]] = [
    {
        "block": 1,
        "split_frame_110x": 608,
        "subtitle": "",
        "title": "O PARADOXO DO HARDWARE",
    },
    {
        "block": 2,
        "split_frame_110x": 3673,
        "subtitle": "",
        "title": "#05 • TONY HAWK'S PRO SKATER 2",
    },
    {
        "block": 3,
        "split_frame_110x": 6120,
        "subtitle": "",
        "title": "#04 • DRIVER 2 ADVANCE",
    },
    {
        "block": 4,
        "split_frame_110x": 8443,
        "subtitle": "",
        "title": "#03 • V-RALLY 3",
    },
    {
        "block": 5,
        "split_frame_110x": 10630,
        "subtitle": "",
        "title": "#02 • ASTERIX & OBELIX XXL",
    },
    {
        "block": 6,
        "split_frame_110x": 12869,
        "subtitle": "",
        "title": "#01 • WING COMMANDER PROPHECY",
    },
    {
        "block": 7,
        "split_frame_110x": 15571,
        "subtitle": "",
        "title": "A ENGENHARIA DE SILÍCIO PURO",
    },
]

PAUSE_EVENTS: List[Dict[str, Any]] = sorted(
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

SINGLE_WORD_REPLACEMENTS: Dict[str, str] = {
    "2021": "2001",
    "2022": "2002",
    "playstation": "PlayStation",
    "trabalhia": "travaria",
    "esquetista": "skatista",
    "distos": "discos",
    "façãs": "façanhas",
    "postágio": "portátil",
    "pueira": "poeira",
    "assemble": "Assembly",
    "silêncio": "silício",
    "suprêmio": "supremo",
    "vilareios": "vilarejos",
    "profit": "Prophecy",
    "ingênie": "Engine",
    "ingenie": "Engine",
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


def map_100x_time_to_final(t_orig_sec: float, speed: float = SPEED_FACTOR) -> float:
    t_accel = t_orig_sec / speed
    extra_pause_sec = sum(
        ev["pause_sec"] for ev in PAUSE_EVENTS if t_accel >= ev["split_sec_110x"] - 1e-6
    )
    return round(t_accel + extra_pause_sec, 3)


def get_breather_timeline_windows() -> List[Dict[str, Any]]:
    windows: List[Dict[str, Any]] = []
    cum_pause_frames = 0
    for ev in PAUSE_EVENTS:
        if ev["kind"] == "breather":
            start_frame = ev["split_frame_110x"] + cum_pause_frames
            windows.append({
                "block": ev["block"],
                "startFrame": start_frame,
                "durationInFrames": ev["pause_frames"],
                "endFrame": start_frame + ev["pause_frames"],
                "subtitle": ev["subtitle"],
                "title": ev["title"],
            })
        cum_pause_frames += ev["pause_frames"]
    return windows


def get_intro_bumper_window() -> Dict[str, Any]:
    prior_pause_frames = sum(
        ev["pause_frames"]
        for ev in PAUSE_EVENTS
        if ev["split_frame_110x"] < INTRO_SPLIT_FRAME_110X
    )
    start_frame = prior_pause_frames + INTRO_SPLIT_FRAME_110X - INTRO_PRE_ROLL_FRAMES
    return {
        "startFrame": start_frame,
        "durationInFrames": INTRO_BUMPER_FRAMES,
        "endFrame": start_frame + INTRO_BUMPER_FRAMES,
        "splitFrame110x": INTRO_SPLIT_FRAME_110X,
        "silenceFrames": INTRO_PAUSE_FRAMES,
    }


def _preserve_punct(core_new: str, orig: str) -> str:
    m = re.match(r"^([\"'(\[]*)(.*?)([.,!?;:\"'\)\]]*)$", orig.strip())
    if not m:
        return core_new
    return f"{m.group(1)}{core_new}{m.group(3)}"


def _norm_tok(word: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúâêôãõç%]", "", word.lower())


def clean_whisper_words(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Corrige erros pontuais de transcrição PT-BR (nomes técnicos/estúdios) preservando timestamps."""
    expanded: List[Dict[str, Any]] = []
    i = 0
    n = len(raw_words)
    while i < n:
        def tok(offset: int) -> str:
            return _norm_tok(raw_words[i + offset]["word"]) if i + offset < n else ""

        def orig(offset: int) -> str:
            return raw_words[i + offset]["word"].strip()

        def w_start(offset: int) -> float:
            return float(raw_words[i + offset]["start"])

        def w_end(offset: int) -> float:
            return float(raw_words[i + offset]["end"])

        w = orig(0)
        lw = tok(0)

        # Casos 5-tokens: "240 % e 60 pixels" -> "240x160 pixels"
        if i + 4 < n and lw == "240" and tok(1) == "%" and tok(2) == "e" and tok(3) == "60":
            expanded.append({"word": "240x160", "start": w_start(0), "end": w_end(3)})
            expanded.append({"word": orig(4), "start": w_start(4), "end": w_end(4)})
            i += 5
            continue

        # Casos 4-tokens
        if i + 3 < n:
            # "com o polígon dos" -> "com polígonos"
            if lw == "com" and tok(1) == "o" and tok(2) == "polígon" and tok(3) == "dos":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": _preserve_punct("polígonos", orig(3)), "start": w_start(2), "end": w_end(3)})
                i += 4
                continue
            # "modesto de 16 ,78" -> "modestos 16,78"
            if lw == "modesto" and tok(1) == "de" and tok(2) == "16" and tok(3) == "78":
                expanded.append({"word": "modestos", "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": "16,78", "start": w_start(2), "end": w_end(3)})
                i += 4
                continue
            # "Asterisk e Obelisk GXL" -> "Asterix & Obelix XXL"
            if lw in ("asterisk", "asterix") and tok(1) == "e" and tok(2) in ("obelisk", "obelix") and tok(3) in ("gxl", "xxl"):
                expanded.append({"word": "Asterix", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "&", "start": w_start(1), "end": w_end(1)})
                expanded.append({"word": "Obelix", "start": w_start(2), "end": w_end(2)})
                expanded.append({"word": _preserve_punct("XXL", orig(3)), "start": w_start(3), "end": w_end(3)})
                i += 4
                continue

        # Casos 3-tokens
        if i + 2 < n:
            if lw == "placa" and tok(1) == "de" and tok(2) == "bididimensional":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("tridimensional", orig(2)), "start": w_start(1), "end": w_end(2)})
                i += 3
                continue
            if lw == "para" and tok(1) == "o" and tok(2) == "software":
                expanded.append({"word": "por", "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue
            if lw == "figuras" and tok(1) == "e" and tok(2) == "planas":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue
            if lw == "os" and tok(1) == "mais" and tok(2) == "objetos":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue
            if lw == "parabrisa" and tok(1) == "e" and tok(2) == "movimento":
                expanded.append({"word": "para-brisa", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "em", "start": w_start(1), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue
            if lw == "go" and tok(1) == "round" and tok(2) == "shading":
                expanded.append({"word": "Gouraud", "start": w_start(0), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue
            if lw == "a" and tok(1) == "mão" and tok(2) == "dos":
                expanded.append({"word": "mundos", "start": w_start(0), "end": w_end(2)})
                i += 3
                continue
            if lw == "console" and tok(1) == "isso" and tok(2) == "servia":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "só", "start": w_start(1), "end": w_end(1)})
                expanded.append({"word": orig(2), "start": w_start(2), "end": w_end(2)})
                i += 3
                continue

        # Casos 2-tokens
        if i + 1 < n:
            if lw == "a" and tok(1) == "rm7":
                expanded.append({"word": _preserve_punct("ARM7", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "cpu" and tok(1) == "rm7":
                expanded.append({"word": "CPU", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("ARM7", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "polígon" and tok(1) == "dos":
                expanded.append({"word": _preserve_punct("polígonos", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "estudos" and tok(1) == "de":
                expanded.append({"word": "estúdios", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": orig(1), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "tony" and tok(1) == "halki":
                expanded.append({"word": "Tony", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("Hawk", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "todd" and tok(1) == "seoff":
                expanded.append({"word": "Todd", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("Cioffi", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "scenario" and tok(1) == "interactive":
                expanded.append({"word": "Sennari", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": orig(1), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "realizou" and tok(1) == "impossível":
                mid = round((w_start(1) + w_end(1)) * 0.5, 3)
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "o", "start": w_start(1), "end": mid})
                expanded.append({"word": orig(1), "start": mid, "end": w_end(1)})
                i += 2
                continue
            if lw == "detetive" and tok(1) == "tunner":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("Tanner", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "z" and tok(1) == "buff":
                expanded.append({"word": _preserve_punct("Z-Buffer", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "ponto" and tok(1) == "físico":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("fixo", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "fernando" and tok(1) == "verles":
                expanded.append({"word": "Fernando", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("Velez", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "guilame" and tok(1) == "dubaio":
                expanded.append({"word": "Guillaume", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("Dubail", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "vt" and tok(1) == "dev":
                expanded.append({"word": _preserve_punct("VD-Dev", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "vrali" and tok(1) == "3":
                expanded.append({"word": _preserve_punct("V-Rally 3", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "visão" and tok(1) == "inteira":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("interna", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "iw" and tok(1) == "hun":
                expanded.append({"word": _preserve_punct("IWRAM", orig(1)), "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "jurável" and tok(1) == "está":
                expanded.append({"word": "jurava", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "estar", "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "primeiro" and tok(1) == "geração":
                expanded.append({"word": "primeira", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": orig(1), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "as" and tok(1) == "lojas":
                expanded.append({"word": "às", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": orig(1), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "geométrico" and tok(1) == "agressivo":
                expanded.append({"word": orig(0), "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": _preserve_punct("agressivo", orig(1)), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "ocultavam" and tok(1) == "uma":
                expanded.append({"word": "executavam", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": orig(1), "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "o" and tok(1) == "acreditável":
                expanded.append({"word": "ou", "start": w_start(0), "end": w_end(0)})
                expanded.append({"word": "acreditava", "start": w_start(1), "end": w_end(1)})
                i += 2
                continue
            if lw == "bem" and tok(1) == "vindas":
                expanded.append({"word": "bem-vindas", "start": w_start(0), "end": w_end(1)})
                i += 2
                continue
            if lw == "pré" and tok(1) == "calcularam":
                expanded.append({"word": "pré-calcularam", "start": w_start(0), "end": w_end(1)})
                i += 2
                continue

        # 1-para-1 com preservação de pontuação
        if lw == "localizado" and i > 0 and _norm_tok(orig(-1)) == "kilobytes":
            fixed = _preserve_punct("localizada", w)
        elif lw in SINGLE_WORD_REPLACEMENTS:
            fixed = _preserve_punct(SINGLE_WORD_REPLACEMENTS[lw], w)
        else:
            fixed = w

        expanded.append({
            "word": fixed,
            "start": w_start(0),
            "end": w_end(0),
        })
        i += 1

    return expanded


def clean_segment_text(text: str) -> str:
    rep_pairs = [
        (r"Playstation", "PlayStation"),
        (r"placa de bididimensional", "placa tridimensional"),
        (r"lá em 2021,", "lá em 2001,"),
        (r"Em 2021 transferir", "Em 2001, transferir"),
        (r"em 2022,", "em 2002,"),
        (r"a RM7,", "a ARM7,"),
        (r"CPU-RM7", "CPU ARM7"),
        (r"a modesto de 16,78 MHz", "a modestos 16,78 MHz"),
        (r"com o polígon dos", "com polígonos"),
        (r"polígon dos", "polígonos"),
        (r"estudos de desenvolvimento", "estúdios de desenvolvimento"),
        (r"para o software", "por software"),
        (r"trabalhia", "travaria"),
        (r"esquetista", "skatista"),
        (r"figuras e planas", "figuras planas"),
        (r"Tony Halki", "Tony Hawk"),
        (r"dois distos", "dois discos"),
        (r"Todd Seoff", "Todd Cioffi"),
        (r"Scenario Interactive", "Sennari Interactive"),
        (r"realizou impossível", "realizou o impossível"),
        (r"Detetive Tunner", "Detetive Tanner"),
        (r"\bZ-Buff\b", "Z-Buffer"),
        (r"quais os mais objetos", "quais os objetos"),
        (r"ponto físico", "ponto fixo"),
        (r"façãs", "façanhas"),
        (r"toda geração do postágio", "toda a geração do portátil"),
        (r"Fernando Verles", "Fernando Velez"),
        (r"Guilame Dubaio", "Guillaume Dubail"),
        (r"VT-DEV", "VD-Dev"),
        (r"VRali 3", "V-Rally 3"),
        (r"pueira", "poeira"),
        (r"visão inteira", "visão interna"),
        (r"parabrisa e movimento", "para-brisa em movimento"),
        (r"linguagem assemble", "linguagem Assembly"),
        (r"IW-HUN", "IWRAM"),
        (r"kilobytes localizado", "kilobytes localizada"),
        (r"máximo do silêncio", "máximo do silício"),
        (r"suprêmio", "supremo"),
        (r"as lojas Asterisk e", "às lojas Asterix &"),
        (r"Asterisk", "Asterix"),
        (r"Obelisk GXL", "Obelix XXL"),
        (r"jurável está", "jurava estar"),
        (r"primeiro geração", "primeira geração"),
        (r"vilareios", "vilarejos"),
        (r"geométrico-agressivo", "geométrico agressivo"),
        (r"240% e 60 pixels", "240x160 pixels"),
        (r"Wing Commander Profit", "Wing Commander Prophecy"),
        (r"Ingenie Blue Roses", "Engine Blue Roses"),
        (r"ocultavam uma técnica", "executavam uma técnica"),
        (r"Go Round Shading", "Gouraud Shading"),
        (r"para renderizar a mão dos virtuais", "para renderizar mundos virtuais"),
        (r"o acreditável que o console isso", "ou acreditava que o console só"),
    ]
    out = text
    for pat, new in rep_pairs:
        out = re.sub(pat, new, out)
    return out


def _two_pass_loudnorm_speed(src_mp3: Path, out_wav: Path, speed: float = SPEED_FACTOR) -> None:
    """Acelera 1.10x com ajuste fino (+0.8dB; +3dB vem do dual-mono stereo -> ~-14.5 LUFS, TP <= -1.1dBFS)."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src_mp3),
            "-filter:a", f"atempo={speed:.2f},volume=0.8dB,alimiter=limit=0.881:attack=5:release=60",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1",
            str(out_wav),
        ],
        check=True,
    )


def _split_segments_at_pauses(raw_segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Divide segmentos que cruzam um ponto de pausa (intro/respiro) na lacuna silenciosa exata."""
    split_secs_1x = [ev["split_sec_110x"] * SPEED_FACTOR for ev in PAUSE_EVENTS]
    out: List[Dict[str, Any]] = []
    for seg in raw_segments:
        words = seg.get("words", [])
        if not words:
            out.append(seg)
            continue
        crossing = [t for t in split_secs_1x if float(seg["start"]) + 0.15 < t < float(seg["end"]) - 0.15]
        if not crossing:
            out.append(seg)
            continue
        cut_t = crossing[0]
        left_w = [w for w in words if float(w["end"]) <= cut_t + 0.12]
        right_w = [w for w in words if float(w["start"]) >= cut_t - 0.12]
        if left_w and right_w:
            out.append({
                "id": seg.get("id", len(out)),
                "start": float(left_w[0]["start"]),
                "end": float(left_w[-1]["end"]),
                "text": " ".join(w["word"].strip() for w in left_w),
                "words": left_w,
            })
            out.append({
                "id": seg.get("id", len(out)),
                "start": float(right_w[0]["start"]),
                "end": float(right_w[-1]["end"]),
                "text": " ".join(w["word"].strip() for w in right_w),
                "words": right_w,
            })
        else:
            out.append(seg)
    return out


def prepare_gba_pacing(rebuild_audio: bool = True) -> Dict[str, Any]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gba_3d_sem_cpu"
    project_root = toolkit_dir.parent
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    mastered_mp3 = rec_dir / "narracao_mastered-aprimorado-v2.mp3"
    raw_seg_path = rec_dir / "narracao_mastered.raw_segments.json"

    if not mastered_mp3.exists() or not raw_seg_path.exists():
        raise FileNotFoundError(f"Arquivos ausentes em {rec_dir}")

    public_mp3 = public_dir / "gba_3d_voiceover.mp3"
    public_captions_path = public_dir / "gba_3d_voiceover.captions.json"
    srt_path = public_dir / "gba_3d_voiceover.srt"
    src_captions_path = src_dir / "gba-captions.json"
    src_meta_path = src_dir / "gba-video-meta.json"
    pacing_meta_path = rec_dir / "gba_pacing_meta.json"

    dur_100x = ffprobe_duration(mastered_mp3)
    print(f"🎙️ Narração aprimorada v2 (1.00x): {dur_100x:.3f}s")

    if rebuild_audio or not public_mp3.exists():
        with tempfile.TemporaryDirectory(prefix="gba_pace_") as tmpdir:
            tmp = Path(tmpdir)
            wav_110x = tmp / "gba_110x_norm.wav"
            wav_final = tmp / "gba_110x_paced.wav"

            # Acelera 1.10x + normaliza fala linearmente para -14.0 LUFS (-1.5 dBTP) antes dos silêncios
            _two_pass_loudnorm_speed(mastered_mp3, wav_110x, SPEED_FACTOR)

            aud = AudioSegment.from_wav(wav_110x)
            total_ms = len(aud)
            split_ms_list = [round(ev["split_sec_110x"] * 1000) for ev in PAUSE_EVENTS]
            bounds = [0] + split_ms_list + [total_ms]

            assembled = AudioSegment.empty()
            # Chunk 0: Hook inicial [0 .. intro_split]
            hook_chunk = aud[bounds[0]:bounds[1]]
            if len(hook_chunk) > 20:
                hook_chunk = hook_chunk.fade_out(6)
            assembled += hook_chunk

            cum_pause_frames = 0
            for i, ev in enumerate(PAUSE_EVENTS):
                s_ms = bounds[i + 1]
                e_ms = bounds[i + 2]
                pause_ms = int(round(ev["pause_sec"] * 1000))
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
                    f"+{ev['pause_sec']:.1f}s em {s_ms/1000:.3f}s (1.10x) -> frame {final_start}"
                )

            assembled.export(wav_final, format="wav")
            channel_args = ["-af", "pan=stereo|c0=c0|c1=c0"] if aud.channels == 1 else ["-ac", "2"]
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-i", str(wav_final),
                    *channel_args,
                    "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100",
                    str(public_mp3),
                ],
                check=True,
            )

    final_dur_sec = ffprobe_duration(public_mp3)
    total_frames = math.ceil(final_dur_sec * FPS) + TAIL_FRAMES
    print(f"✅ [gba_3d_voiceover.mp3] Duração ffprobe: {final_dur_sec:.3f}s -> {total_frames} frames ({total_frames/FPS:.2f}s)")

    raw_data = json.loads(raw_seg_path.read_text(encoding="utf-8"))
    raw_segments = raw_data["segments"] if isinstance(raw_data, dict) else raw_data
    split_segments = _split_segments_at_pauses(raw_segments)

    # Limpeza global no fluxo de palavras (captura expressões que cruzam fronteira de segmento, ex: Asterix & Obelix XXL, console só servia)
    flat_words_raw: List[Dict[str, Any]] = []
    for seg_idx, seg in enumerate(split_segments):
        for w in seg.get("words", []):
            flat_words_raw.append({**w, "_seg_idx": seg_idx})

    # Limpa o fluxo global preservando mapeamento para _seg_idx
    seg_ranges: List[Tuple[int, float, float]] = [
        (i, float(s["start"]), float(s["end"])) for i, s in enumerate(split_segments)
    ]
    cleaned_global_words = clean_whisper_words(flat_words_raw)

    mapped_segments: List[Dict[str, Any]] = []
    mapped_words: List[Dict[str, Any]] = []
    srt_lines: List[str] = []

    w_cursor = 0
    total_cw = len(cleaned_global_words)
    for idx, seg in enumerate(split_segments, 1):
        seg_orig_start = float(seg["start"])
        seg_orig_end = float(seg["end"])
        s_new = map_100x_time_to_final(seg_orig_start)
        e_new = max(s_new + 0.08, map_100x_time_to_final(seg_orig_end))

        next_start = float(split_segments[idx]["start"]) if idx < len(split_segments) else 1e9
        boundary = (seg_orig_end + next_start) * 0.5 if next_start < 1e9 else 1e9

        seg_cleaned_words: List[Dict[str, Any]] = []
        while w_cursor < total_cw:
            cw = cleaned_global_words[w_cursor]
            # Avança palavras pertencentes a este segmento (centro antes da fronteira)
            mid_t = (float(cw["start"]) + float(cw["end"])) * 0.5
            if mid_t <= boundary or idx == len(split_segments):
                seg_cleaned_words.append(cw)
                w_cursor += 1
            else:
                break

        cleaned_text = clean_segment_text(" ".join(w["word"] for w in seg_cleaned_words)) if seg_cleaned_words else clean_segment_text(seg["text"])
        cleaned_text = re.sub(r"Asterisk\s+e$", "Asterix &", cleaned_text)
        cleaned_text = re.sub(r"console\s+isso$", "console só", cleaned_text)

        seg_words_mapped: List[Dict[str, Any]] = []
        for w in seg_cleaned_words:
            ws = map_100x_time_to_final(float(w["start"]))
            we = max(ws + 0.04, map_100x_time_to_final(float(w["end"])))
            entry = {
                "word": w["word"],
                "start": round(ws, 3),
                "end": round(we, 3),
            }
            seg_words_mapped.append(entry)
            mapped_words.append(entry)

        mapped_segments.append({
            "id": idx,
            "orig_id": seg.get("id", idx),
            "text": cleaned_text,
            "orig_start_sec": round(float(seg["start"]), 3),
            "orig_end_sec": round(float(seg["end"]), 3),
            "start_sec": round(s_new, 3),
            "end_sec": round(e_new, 3),
            "start_frame": round(s_new * FPS),
            "end_frame": max(round(s_new * FPS) + 1, round(e_new * FPS)),
            "words": seg_words_mapped,
        })
        srt_lines.append(
            f"{idx}\n{format_srt_ts(s_new)} --> {format_srt_ts(e_new)}\n{cleaned_text}\n"
        )

    src_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    public_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    meta = {
        "episodeCode": "ARQUIVO 32-BITS • EPISÓDIO #02",
        "mainTitle": "COMO ENFIARAM JOGOS 3D NUM PORTÁTIL SEM PLACA 3D?",
        "consoleSpecs": "GBA • ARM7TDMI 16.78MHz • 256KB RAM • 96KB VRAM",
        "audioFile": "gba_3d_voiceover.mp3",
        "durationInSeconds": round(final_dur_sec, 3),
        "durationInFrames": total_frames,
        "fps": FPS,
    }
    src_meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    breather_windows = get_breather_timeline_windows()
    intro_window = get_intro_bumper_window()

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
            "name": f"BLOCO {bw['block']:02d}",
            "title": bw["title"],
            "breatherStartFrame": bw["startFrame"],
            "breatherEndFrame": bw["endFrame"],
            "contentStartFrame": bw["endFrame"],
            "endFrame": nxt_start,
        })

    pacing_summary = {
        "speed_factor": SPEED_FACTOR,
        "fps": FPS,
        "orig_duration_sec": round(dur_100x, 3),
        "final_duration_sec": round(final_dur_sec, 3),
        "total_frames": total_frames,
        "tail_frames": TAIL_FRAMES,
        "word_count": len(mapped_words),
        "segment_count": len(mapped_segments),
        "intro_bumper": intro_window,
        "breathers": breather_windows,
        "pause_events": PAUSE_EVENTS,
        "block_ranges": block_ranges,
        "segments": mapped_segments,
        "words": mapped_words,
    }
    pacing_meta_path.write_text(json.dumps(pacing_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"📝 Pacing GBA salvo: {pacing_meta_path} ({len(mapped_words)} palavras, {len(mapped_segments)} segmentos)")
    return pacing_summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepara voz 1.10x (-14 LUFS) + vinheta + 7 respiros GBA.")
    parser.add_argument("--no-audio", action="store_true")
    args = parser.parse_args()
    prepare_gba_pacing(rebuild_audio=not args.no_audio)
