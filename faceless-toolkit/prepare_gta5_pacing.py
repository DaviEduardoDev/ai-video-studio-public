#!/usr/bin/env python3
"""
prepare_gta5_pacing.py — Normalização -15.5 LUFS + Aceleração 1.10x + Vinheta pós-Cold Open + 6 Respiros (2.2s)
Canal: Bear Pixel BR | Episódio #06: GTA 5 no PS3: Como Rodou em Apenas 256 MB de RAM?!

Entrada aprimorada e limpa de respirações/cliques:
  - faceless-toolkit/recordings/gta5_ps3/gta5_ps3_narracao_editada-aprimorado-v2-limpo.mp3

Gera artefatos isolados para o episódio de GTA V (sem alterar GTA SA/RE2/Crash/GBA/Zelda):
  - remotion-studio/public/gta5_ps3_voiceover.mp3
  - remotion-studio/public/gta5_ps3_voiceover.captions.json
  - remotion-studio/public/gta5_ps3_voiceover.srt
  - remotion-studio/src/gta5-captions.json
  - remotion-studio/src/gta5-video-meta.json
  - faceless-toolkit/recordings/gta5_ps3/gta5_pacing_meta.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from faster_whisper import WhisperModel
from pydub import AudioSegment

from prepare_gta_pacing import (
    BREATHER_FRAMES,
    BREATHER_SEC,
    FPS,
    INTRO_BUMPER_FRAMES,
    INTRO_PAUSE_FRAMES,
    INTRO_PAUSE_SEC,
    INTRO_PRE_ROLL_FRAMES,
    SPEED_FACTOR,
    TAIL_FRAMES,
    TARGET_LRA,
    TARGET_LUFS,
    TARGET_TP,
    _norm_tok,
    _preserve_punct,
    ffprobe_duration,
    format_srt_ts,
    loudnorm_two_pass_to_wav,
    verify_and_snap_splits,
)

INTRO_SPLIT_FRAME_110X = 2110

BREATHER_SPECS: List[Dict[str, Any]] = [
    {
        "block": 1,
        "split_frame_110x": 2116,
        "subtitle": "CAPÍTULO 01",
        "title": "512 MB DIVIDIDOS VS. XBOX 360",
    },
    {
        "block": 2,
        "split_frame_110x": 3294,
        "subtitle": "CAPÍTULO 02",
        "title": "LEITURA DUPLA: BLU-RAY + HD",
    },
    {
        "block": 3,
        "split_frame_110x": 7189,
        "subtitle": "CAPÍTULO 03",
        "title": "VINEWOOD E O ZOOM DE SATÉLITE",
    },
    {
        "block": 4,
        "split_frame_110x": 10181,
        "subtitle": "CAPÍTULO 04",
        "title": "HDR, REFLEXOS E ÁGUA 240×120",
    },
    {
        "block": 5,
        "split_frame_110x": 13462,
        "subtitle": "CAPÍTULO 05",
        "title": "CARROS REPETIDOS E PS3 VS. 360",
    },
    {
        "block": 6,
        "split_frame_110x": 16698,
        "subtitle": "CAPÍTULO 06",
        "title": "O LEGADO NO LIMITE DA GERAÇÃO",
    },
]

GTA5_WHISPER_PROMPT = (
    "GTA V no PlayStation 3 e Xbox 360. Rockstar North, Aaron Garbut, Thomas Morgan, "
    "Digital Foundry, Adrian Courrèges, Alastair MacGregor, GDC 2014, motor RAGE, "
    "RAGE Audio, Los Santos, Vinewood Hills, Cuban 800, Michael, Franklin, Trevor, "
    "O'Neil, Chop, Euphoria, Z-buffer invertido, cubemap, tone mapping, HDR, "
    "Uncharted 2, FXAA, 720p, 1080p, 240 por 120 pixels, 2048 por 512, 32 por 32, "
    "Blu-ray 2x, DVD 12x, XDR, GDDR3, RSX, Cell, SPUs, eDRAM, PSN, Memory Card, "
    "Bloco 1, Bear Pixel BR, GTA San Andreas, GTA IV, 17,4 GB, 256 MB, 512 MB."
)

SINGLE_WORD_REPLACEMENTS: Dict[str, str] = {
    "playstation": "PlayStation",
    "rockstar": "Rockstar",
    "rockstar.": "Rockstar.",
    "vinerude": "Vinewood",
    "vinewood": "Vinewood",
    "fontre": "Foundry",
    "foundry": "Foundry",
    "goldridge": "Courrèges",
    "courreges": "Courrèges",
    "eidran": "Adrian",
    "adrian": "Adrian",
    "corbett": "Garbut",
    "garbut": "Garbut",
    "aran": "Aaron",
    "shope": "Chop",
    "chop": "Chop",
    "euforia": "Euphoria",
    "euphoria": "Euphoria",
    "zonio": "O'Neil",
    "zonios": "O'Neil",
    "oneil": "O'Neil",
    "cubon": "Cuban",
    "cubemap": "cubemap",
    "rage": "RAGE",
    "rsx": "RSX",
    "xdr": "XDR",
    "gddr3": "GDDR3",
    "fxaa": "FXAA",
    "hdr": "HDR",
    "ps3": "PS3",
    "ps4": "PS4",
    "ps2": "PS2",
    "gta": "GTA",
    "ram": "RAM",
    "vram": "VRAM",
    "edram": "eDRAM",
    "mb": "MB",
    "gb": "GB",
    "ghz": "GHz",
    "fps": "FPS",
    "hd": "HD",
    "usb": "USB",
    "psn": "PSN",
    "gdc": "GDC",
    "spus": "SPUs",
    "blu-ray": "Blu-ray",
    "cell": "Cell",
}


def clean_gta5_text(text: str) -> str:
    """Normaliza termos técnicos de GTA V / PS3 no texto completo de legenda e SRT."""
    out = text
    subs = [
        (r"\bVinerude\s+Reels\b", "Vinewood Hills"),
        (r"\bdigital\s+fontre\b", "Digital Foundry"),
        (r"\bAdrian\s+Goldridge\b", "Adrian Courrèges"),
        (r"\bAran\s+Corbett\b", "Aaron Garbut"),
        (r"\bAaron\s+Corbett\b", "Aaron Garbut"),
        (r"\bCachorro\s+Shope\b", "cachorro Chop"),
        (r"\bfazenda\s+do[s]?\s+Z[oô]nios?\b", "fazenda dos O'Neil"),
        (r"\bmotor\s+Rage\b", "motor RAGE"),
        (r"\bRage[- ]Out\b", "RAGE Audio"),
        (r"\bTony\s+Mapping\b", "tone mapping"),
        (r"\bCubon\s+800\b", "Cuban 800"),
        (r"\bFX\s+duplo\s+A\b", "FXAA"),
        (r"\bPlaystation\b", "PlayStation"),
        (r"\bRockstar\s+Notch\b", "Rockstar North"),
        (r"\bRockstar\s+Norte\b", "Rockstar North"),
        (r"\bLó\s+Santos\b", "Los Santos"),
        (r"\bZ[- ]Buffer\b", "Z-buffer"),
        (r"\bmemória\s+errando\b", "memória RAM do"),
        (r"\bmegabytes\b", "MB"),
        (r"\bgigabytes\b", "GB"),
    ]
    for pat, repl in subs:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    return out


def clean_gta5_words(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Corrige termos técnicos (simples e compostos) preservando timestamps exatos."""
    out: List[Dict[str, Any]] = []
    n = len(raw_words)
    i = 0

    def _tok(idx: int) -> str:
        return _norm_tok(str(raw_words[idx]["word"]).strip())

    def _emit(word: str, idx: int) -> None:
        out.append({
            "word": word,
            "start": round(float(raw_words[idx]["start"]), 3),
            "end": round(float(raw_words[idx]["end"]), 3),
        })

    while i < n:
        w = str(raw_words[i]["word"]).strip()
        if not w:
            i += 1
            continue
        lw = _tok(i)

        # Correções multi-palavra preservando timestamps exatos
        if i + 2 < n:
            lw1, lw2 = _tok(i + 1), _tok(i + 2)
            if lw in ("e", "esse") and lw1 in ("se", "si") and lw2 in ("avisou", "aviso"):
                _emit("esse", i)
                _emit(_preserve_punct("aviso", str(raw_words[i + 2]["word"])), i + 2)
                i += 3
                continue
            if lw in ("corrimão", "corimão") and lw1 == "do" and lw2 in ("pia", "pía", "pier", "píer"):
                _emit("corrimão", i)
                _emit("do", i + 1)
                _emit(_preserve_punct("píer", str(raw_words[i + 2]["word"])), i + 2)
                i += 3
                continue
            if lw in ("memória", "memoria") and lw1 in ("errando", "rando") and lw2 in ("o", "do"):
                _emit("memória", i)
                _emit("RAM", i + 1)
                _emit("do", i + 2)
                i += 3
                continue
            if lw in ("voce", "você", "voa") and lw1 in ("dá", "da", "cidade") and lw2 in ("de", "sumir"):
                _emit("viu", i)
                _emit("a", i)
                _emit("cidade", i + 1)
                _emit(_preserve_punct("sumir", str(raw_words[i + 2]["word"])), i + 2)
                i += 3
                continue

        if i + 1 < n:
            nw = str(raw_words[i + 1]["word"]).strip()
            lnw = _tok(i + 1)
            if lw == "240" and lnw == "e":
                # caso '240 % e 20' -> '240×120'
                if i + 3 < n and _tok(i + 2) in ("e", "20", "120") and _tok(i + 3) in ("20", "120"):
                    _emit("240×120", i)
                    i += 4
                    continue
            if lw == "com" and lnw == "pra":
                _emit("comprar", i)
                if i + 2 < n and _tok(i + 2) == "a":
                    i += 3
                else:
                    i += 2
                continue
            if lw == "blu" and lnw in ("a", "ray"):
                _emit("Blu-ray", i)
                i += 2
                continue
            if lw in ("olhar", "olhado") and lnw == "alto":
                _emit("Olhar", i)
                _emit("do", i)
                _emit("alto", i + 1)
                i += 2
                continue
            if lw == "que" and lnw == "eles" and i + 2 < n and _tok(i + 2) in ("só", "so"):
                _emit("que", i)
                i += 2
                continue
            if lw == "ou" and lnw == "outra":
                _emit("outra", i + 1)
                i += 2
                continue
            if lw in ("e", "que") and i == 0 and lnw in ("olha", "a"):
                i += 1
                continue
            if lw == "e" and lnw == "a" and i + 2 < n and _tok(i + 2) in ("polícia", "policia"):
                _emit("e", i)
                _emit("é", i + 1)
                _emit("por", i + 2)
                _emit("isso", i + 2)
                _emit("que...", i + 2)
                i += 3
                continue
            if lw in ("vinerude", "vinewood") and lnw == "reels":
                _emit("Vinewood", i)
                _emit(_preserve_punct("Hills", nw), i + 1)
                i += 2
                continue
            if lw == "passagem" and lnw == "vertida":
                _emit("passagem", i)
                _emit(_preserve_punct("invertida", nw), i + 1)
                i += 2
                continue
            if lw == "book" and lnw == "chato":
                _emit("bug", i)
                _emit("chato", i + 1)
                i += 2
                continue
            if lw == "direção" and lnw in ("física", "fisica"):
                _emit("edição", i)
                _emit(_preserve_punct("física", nw), i + 1)
                i += 2
                continue
            if lw == "loss" and lnw == "santos":
                _emit("Los", i)
                _emit(_preserve_punct("Santos", nw), i + 1)
                i += 2
                continue
            if lw == "502" and lnw == "mb":
                _emit("512", i)
                _emit(_preserve_punct("MB", nw), i + 1)
                i += 2
                continue
            if lw == "no" and lnw in ("a", "ar") and w.lower() == "no" and nw.rstrip(".,!?") == "A":
                _emit("no", i)
                _emit(_preserve_punct("ar", nw), i + 1)
                i += 2
                continue
            if lw == "rockstar" and lnw in ("nord", "notch", "norte"):
                _emit("Rockstar", i)
                _emit(_preserve_punct("North", nw), i + 1)
                i += 2
                continue
            if lw == "custe" and lnw == "descobrir":
                _emit("curte", i)
                _emit("descobrir", i + 1)
                i += 2
                continue
            if lw == "apalpar" and lnw in ("o", "ao"):
                _emit("poupar", i)
                _emit("o", i + 1)
                i += 2
                continue
            if lw == "o" and lnw == "todo":
                _emit("toda", i + 1)
                i += 2
                continue
            if lw == "eu" and i == 0 and lnw == "olha":
                # Eco inicial descartado antes da palavra real 'olha'
                i += 1
                continue

        extra_single = {
            "flux": "fluxos",
            "flúgo": "fluxos",
            "flugo": "fluxos",
            "rígio": "rígido",
            "rigio": "rígido",
            "desface": "disfarce",
            "desfácio": "disfarce",
            "bocchato": "bug chato",
            "serviria": "servia",
            "adran": "Adrian",
            "tomas": "Thomas",
            "fountry": "Foundry",
            "shop": "Chop",
            "rando": "RAM",
            "olhado": "Olhar",
            "chacis": "chassis",
            "pesexões": "perseguições",
            "exprimeu": "espremeu",
            "céu": "Cell" if (i > 0 and _tok(i - 1) == "o" and i + 1 < n and _tok(i + 1) == "de") else "céu",
        }
        repl = extra_single.get(lw) or SINGLE_WORD_REPLACEMENTS.get(lw)
        if repl:
            w = _preserve_punct(repl, w)
        _emit(w, i)
        i += 1
    return out


def prepare_gta5_pacing(rebuild_audio: bool = True, whisper_model_name: str = "small") -> Dict[str, Any]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gta5_ps3"
    project_root = toolkit_dir.parent
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    enhanced_mp3 = rec_dir / "gta5_ps3_narracao_editada-aprimorado-v2-limpo.mp3"
    if not enhanced_mp3.exists():
        raise FileNotFoundError(f"Áudio aprimorado limpo ausente: {enhanced_mp3}")

    public_mp3 = public_dir / "gta5_ps3_voiceover.mp3"
    public_captions_path = public_dir / "gta5_ps3_voiceover.captions.json"
    srt_path = public_dir / "gta5_ps3_voiceover.srt"
    src_captions_path = src_dir / "gta5-captions.json"
    src_meta_path = src_dir / "gta5-video-meta.json"
    pacing_meta_path = rec_dir / "gta5_pacing_meta.json"

    dur_100x = ffprobe_duration(enhanced_mp3)
    print(f"🎙️ Narração aprimorada limpa GTA V (1.00x): {dur_100x:.3f}s")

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
        with tempfile.TemporaryDirectory(prefix="gta5_pace_") as tmpdir:
            tmp = Path(tmpdir)
            wav_110x = tmp / "gta5_110x_norm.wav"
            wav_final = tmp / "gta5_110x_paced.wav"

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
            hook_chunk = aud[bounds[0] : bounds[1]]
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
        f"✅ [gta5_ps3_voiceover.mp3] {final_dur_sec:.3f}s -> {total_frames} frames ({total_frames/FPS:.2f}s) | "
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

    print("🔇 Verificando silêncio de Intro e Breathers no MP3 final...")
    chk_windows = [("Intro", intro_window["startFrame"] + 8, intro_window["startFrame"] + INTRO_PAUSE_FRAMES - 2)]
    for bw in breather_windows:
        chk_windows.append((f"B{bw['block']}", bw["startFrame"] + 2, bw["endFrame"] - 2))
    for label, f0, f1 in chk_windows:
        seg = out_aud[int(f0 / FPS * 1000) : int(f1 / FPS * 1000)]
        print(f"   • {label:5s} [f{f0:5d}..{f1:5d} ({f0/FPS:6.2f}s)]: dBFS={seg.dBFS:.1f}, max={seg.max_dBFS:.1f}")
        if seg.dBFS > -50.0:
            raise RuntimeError(f"Janela {label} contém áudio inesperado (dBFS={seg.dBFS:.1f})")

    print(f"📝 Transcrevendo gta5_ps3_voiceover.mp3 com Faster-Whisper ('{whisper_model_name}')...")
    model = WhisperModel(whisper_model_name, device="cpu", compute_type="int8", cpu_threads=8)
    raw_segs, _ = model.transcribe(
        str(public_mp3),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=GTA5_WHISPER_PROMPT,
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
        cleaned_text = clean_gta5_text(seg.text.strip())
        cleaned_words = clean_gta5_words(seg_words_raw)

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
        "episodeCode": "EP. 06",
        "mainTitle": "GTA 5 NO PS3: COMO RODOU EM 256 MB?!",
        "consoleSpecs": "PLAYSTATION 3 • 256 MB RAM • 256 MB VRAM",
        "audioFile": "gta5_ps3_voiceover.mp3",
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--whisper-model", default="small")
    args = parser.parse_args()
    prepare_gta5_pacing(rebuild_audio=not args.no_audio, whisper_model_name=args.whisper_model)
