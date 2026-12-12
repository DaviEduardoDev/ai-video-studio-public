#!/usr/bin/env python3
"""
prepare_crash_pacing.py — Aceleração Vocal 1.10x (Pitch-Preserved) + Vinheta + 6 Respiros (2.2s)
Canal: Bear Pixel BR | Episódio #03: Como Crash Bandicoot Enganou a Memória do PlayStation 1

Gera artefatos isolados para o episódio de Crash PS1 (sem alterar os arquivos do GBA/Zelda):
  - remotion-studio/public/crash_ps1_voiceover.mp3
  - remotion-studio/public/crash_ps1_voiceover.captions.json
  - remotion-studio/public/crash_ps1_voiceover.srt
  - remotion-studio/src/crash-captions.json
  - remotion-studio/src/crash-video-meta.json
  - recordings/crash_ps1/crash_pacing_meta.json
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
INTRO_PRE_ROLL_FRAMES = 6     # Encaixe contínuo entre fim de BearPixelIntro e início de Breather #1
TAIL_FRAMES = 45              # 1.5s de respiro final pós-fala

# Pontos de corte alinhados a frames inteiros @ 1.10x em silêncio digital verificado (AM8 V2 + Cold Open):
#   Hook -> Intro+B1 : f_110x=910 (33.367s @ 1.0x, pós "SONY." 33.22s / pré "No" 33.54s) + B1 em 916
#   B1 -> B2         : f_110x=3117 (114.290s @ 1.0x, -50.8 dBFS)
#   B2 -> B3         : f_110x=7622 (279.473s @ 1.0x, -54.4 dBFS)
#   B3 -> B4         : f_110x=10042 (368.207s @ 1.0x, -54.1 dBFS)
#   B4 -> B5         : f_110x=13286 (487.153s @ 1.0x, -56.9 dBFS)
#   B5 -> B6         : f_110x=16015 (587.217s @ 1.0x, -47.7 dBFS)
INTRO_SPLIT_FRAME_110X = 910

BREATHER_SPECS: List[Dict[str, Any]] = [
    {
        "block": 1,
        "split_frame_110x": 916,
        "subtitle": "",
        "title": "A BARREIRA DOS DOIS MEGABYTES",
    },
    {
        "block": 2,
        "split_frame_110x": 3117,
        "subtitle": "",
        "title": "O CD-ROM COMO MEMÓRIA VIRTUAL",
    },
    {
        "block": 3,
        "split_frame_110x": 7622,
        "subtitle": "",
        "title": "PRÉ-CÁLCULO DE VISIBILIDADE",
    },
    {
        "block": 4,
        "split_frame_110x": 10042,
        "subtitle": "",
        "title": "532 TRIÂNGULOS E MODO 512x240",
    },
    {
        "block": 5,
        "split_frame_110x": 13286,
        "subtitle": "",
        "title": "LINGUAGEM GOOL E REGISTRADORES",
    },
    {
        "block": 6,
        "split_frame_110x": 16015,
        "subtitle": "",
        "title": "ENGENHARIA DE PRECISÃO",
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
    "playstation": "PlayStation",
    "sonda": "Sony",
    "manticult": "Bandicoot",
    "naury": "Naughty",
    "nori": "Naughty",
    "geve": "Gavin",
    "gevin": "Gavin",
    "ruby": "Rubin",
    "baget": "Baggett",
    "beggit": "Baggett",
    "floch": "Flock",
    "dirran": "RAM",
    "dram": "RAM",
    "estriângulos": "triângulos",
    "estriangulos": "triângulos",
    "catálico": "catálogo",
    "catalico": "catálogo",
    "orientate": "Oriented",
    "genalidade": "genialidade",
    "veridito": "veredito",
    "espremei": "espremer",
    "leito": "leitor",
    "leitou": "leitor",
    "leitô": "leitor",
    "feche": "feixe",
    "perdi": "perdia",
    "pausos": "pausas",
    "assinamentos": "acionamentos",
    "continuos": "contínuo",
    "domestico": "doméstico",
    "despertissava": "desperdiçava",
    "estante": "instante",
    "quebraves": "quebráveis",
    "gol": "GOOL",
    "goal": "GOOL",
    "goa": "GOOL",
    "end": "Andy",
    "citer": "se",
    "impacotava": "empacotava",
    "ruinas": "ruínas",
    "lisp": "Lisp",
    "estudos": "estúdios",
    "kilobite": "kilobyte",
    "quartucho": "cartucho",
    "rotava": "rodava",
    "concluiu": "concluir",
    "crash": "Crash",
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


def clean_whisper_words(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Corrige erros pontuais de transcrição PT-BR preservando timestamps."""
    valid_words = [
        cur for idx, cur in enumerate(raw_words)
        if cur["word"].strip() and not (
            float(cur["end"]) <= float(cur["start"])
            and re.sub(r"[^a-z]", "", cur["word"].lower()) in ("memria", "memoria", "para")
            and idx > 0
            and abs(float(cur["start"]) - float(raw_words[idx - 1]["end"])) < 0.02
        )
    ]
    # Remove explicit Whisper 0-duration hallucination pair ("memória para" @ same ts)
    filtered: List[Dict[str, Any]] = []
    for k, cur in enumerate(raw_words):
        if not cur["word"].strip():
            continue
        lw_raw = cur["word"].strip().lower()
        if float(cur["end"]) <= float(cur["start"]) and lw_raw in ("memória", "para") and float(cur["start"]) > 500:
            continue
        filtered.append(cur)
    valid_words = filtered
    expanded: List[Dict[str, Any]] = []
    i = 0
    n = len(valid_words)
    split_two_map = {
        "nauridog": ("Naughty", "Dog"),
        "noridog": ("Naughty", "Dog"),
        "leitofaria": ("leitor", "faria"),
        "destrajeto": ("desse", "trajeto"),
        "fatesato": ("fato", "exato"),
        "wendgave": ("Andy", "Gavin"),
        "citer": ("se", "ter"),
    }
    while i < n:
        cur = valid_words[i]
        w = cur["word"].strip()
        lw = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", w.lower())

        # Token 3-palavras "Boy de vence" -> "Boy Advance"
        if i + 2 < n and lw == "boy":
            nw = valid_words[i + 1]["word"].strip()
            nnw = valid_words[i + 2]["word"].strip()
            if nw.lower() == "de" and re.sub(r"[^a-z]", "", nnw.lower()) == "vence":
                expanded.append({"word": "Boy", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Advance", nnw), "start": valid_words[i + 1]["start"], "end": valid_words[i + 2]["end"]})
                i += 3
                continue

        # Tokens fundidos em 1 palavra Whisper -> 2 palavras corretas
        if lw in split_two_map:
            first_w, second_w = split_two_map[lw]
            mid = round((float(cur["start"]) + float(cur["end"])) / 2.0, 3)
            expanded.append({"word": first_w, "start": float(cur["start"]), "end": mid})
            expanded.append({"word": _preserve_punct(second_w, w), "start": mid, "end": float(cur["end"])})
            i += 1
            continue

        # Casos bigram
        if i + 1 < n:
            nxt = valid_words[i + 1]
            nw = nxt["word"].strip()
            lnw = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", nw.lower())

            if lw == "em" and lnw == "xerfases":
                expanded.append({"word": "Encher", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("fases", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "se" and lnw == "escrevendo":
                expanded.append({"word": "se", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("inscrevendo", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "neblina" and lnw in ("espécie", "especie"):
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("espessa", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "em" and lnw == "paz":
                expanded.append({"word": _preserve_punct("impasse", nw), "start": cur["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "goal" and lnw == "road":
                expanded.append({"word": _preserve_punct("Gouraud", nw), "start": cur["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "sombreamento" and lnw in ("guru", "goal"):
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Gouraud", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "a" and lnw == "goal":
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("GOOL", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "verde" and lnw == "se":
                expanded.append({"word": _preserve_punct("vértice", nw), "start": cur["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "zero" and lnw == "crash":
                expanded.append({"word": "zerar", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Crash", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "cheirou" and lnw == "um":
                expanded.append({"word": "gerou", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": nw, "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "pelo" and lnw in ("superfície", "superficie"):
                expanded.append({"word": "pela", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": nw, "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "compilado" and i > 0:
                prev_lw = re.sub(r"[^a-z]", "", valid_words[i - 1]["word"].lower())
                if prev_lw == "e":
                    expanded.append({"word": _preserve_punct("compilada", w), "start": cur["start"], "end": cur["end"]})
                    i += 1
                    continue

        if lw == "a" and i > 0 and i + 1 < n:
            prev_lw = re.sub(r"[^a-záéíóúâêôãõç]", "", valid_words[i - 1]["word"].lower())
            next_lw = re.sub(r"[^a-záéíóúâêôãõç]", "", valid_words[i + 1]["word"].lower())
            if prev_lw == "no" and next_lw == "e":
                expanded.append({"word": "ar", "start": float(cur["start"]), "end": float(cur["end"])})
                i += 1
                continue

        # Correção 1-para-1 preservando pontuação
        if lw in SINGLE_WORD_REPLACEMENTS:
            fixed = _preserve_punct(SINGLE_WORD_REPLACEMENTS[lw], w)
        else:
            fixed = w

        expanded.append({
            "word": fixed,
            "start": float(cur["start"]),
            "end": float(cur["end"]),
        })
        i += 1

    return expanded


def clean_segment_text(text: str) -> str:
    rep_pairs = [
        ("Playstation", "PlayStation"),
        ("sonda", "Sony"),
        ("SONY", "Sony"),
        ("Naury Dog", "Naughty Dog"),
        ("NauriDog", "Naughty Dog"),
        ("Nauridog", "Naughty Dog"),
        ("Nori Dog", "Naughty Dog"),
        ("NoriDog", "Naughty Dog"),
        ("A Goal", "A GOOL"),
        ("A Goa", "A GOOL"),
        ("a Goa", "a GOOL"),
        ("impacotava", "empacotava"),
        ("ruinas", "ruínas"),
        ("Para citer", "Para se ter"),
        ("Andy Geve", "Andy Gavin"),
        ("Andy Gevin", "Andy Gavin"),
        ("Jason Ruby", "Jason Rubin"),
        ("Dave Baget", "Dave Baggett"),
        ("Dave Beggit", "Dave Baggett"),
        ("Kelly Floch", "Kelly Flock"),
        ("WendGave", "Andy Gavin"),
        ("dirran", "RAM"),
        ("dram", "RAM"),
        ("estriângulos", "triângulos"),
        ("catálico", "catálogo"),
        ("leitou", "leitor"),
        ("leitô", "leitor"),
        ("leitofaria", "leitor faria"),
        ("destrajeto", "desse trajeto"),
        ("cada verde se", "cada vértice"),
        ("sombreamento Guru", "sombreamento Gouraud"),
        ("sombreamento goal road", "sombreamento Gouraud"),
        ("A goal", "A GOOL"),
        ("a goal", "a GOOL"),
        ("Game Orientate", "Game Oriented"),
        ("FATESATO", "fato exato"),
        ("fatesato", "fato exato"),
        ("generalidade", "genialidade"),
        ("genalidade", "genialidade"),
        ("cheirou um boato", "gerou um boato"),
        ("Zero Crash", "zerar Crash"),
        ("Game Boy de vence", "Game Boy Advance"),
        ("Em xerfases", "Encher fases"),
        ("se escrevendo", "se inscrevendo"),
        ("esticava no A ", "esticava no ar "),
        ("espremei", "espremer"),
        ("neblina espécie", "neblina espessa"),
        ("esse em paz", "esse impasse"),
        ("pelo superfície", "pela superfície"),
        ("leito óptico", "leitor óptico"),
        ("caso feche de laser", "caso o feixe de laser"),
        ("ainda perdi alguns", "ainda perdia alguns"),
        ("sem pausos", "sem pausas"),
        ("assinamentos", "acionamentos"),
        ("fluxo continuos", "fluxo contínuo"),
        ("o crash", "o Crash"),
        ("rotava", "rodava"),
        ("Domestico", "doméstico"),
        ("despertissava", "desperdiçava"),
        ("naquele estante", "naquele instante"),
        ("quebraves", "quebráveis"),
        ("seria Gol,", "seria GOOL,"),
        ("base de lisp", "base de Lisp"),
        ("compilado", "compilada"),
        ("outros estudos", "outros estúdios"),
        ("kilobite", "kilobyte"),
        ("quartucho", "cartucho"),
        ("concluiu o jogo", "concluir o jogo"),
    ]
    out = text
    for old, new in rep_pairs:
        out = out.replace(old, new)
    return out


def prepare_crash_pacing(rebuild_audio: bool = True) -> Dict[str, Any]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "crash_ps1"
    project_root = toolkit_dir.parent
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    mastered_wav = rec_dir / "narracao_mastered.wav"
    raw_seg_path = rec_dir / "narracao_mastered.raw_segments.json"

    if not mastered_wav.exists() or not raw_seg_path.exists():
        raise FileNotFoundError(f"Arquivos ausentes em {rec_dir}")

    public_mp3 = public_dir / "crash_ps1_voiceover.mp3"
    public_captions_path = public_dir / "crash_ps1_voiceover.captions.json"
    srt_path = public_dir / "crash_ps1_voiceover.srt"
    src_captions_path = src_dir / "crash-captions.json"
    src_meta_path = src_dir / "crash-video-meta.json"
    pacing_meta_path = rec_dir / "crash_pacing_meta.json"

    dur_100x = ffprobe_duration(mastered_wav)
    print(f"🎙️ Narração masterizada (1.00x): {dur_100x:.3f}s")

    if rebuild_audio or not public_mp3.exists():
        with tempfile.TemporaryDirectory(prefix="crash_pace_") as tmpdir:
            tmp = Path(tmpdir)
            wav_110x = tmp / "crash_110x.wav"
            wav_final = tmp / "crash_110x_paced.wav"

            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-i", str(mastered_wav),
                    "-filter:a", f"atempo={SPEED_FACTOR:.2f}",
                    "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1",
                    str(wav_110x),
                ],
                check=True,
            )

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
    print(f"✅ [crash_ps1_voiceover.mp3] Duração ffprobe: {final_dur_sec:.3f}s -> {total_frames} frames ({total_frames/FPS:.2f}s)")

    raw_data = json.loads(raw_seg_path.read_text(encoding="utf-8"))
    mapped_segments: List[Dict[str, Any]] = []
    mapped_words: List[Dict[str, Any]] = []
    srt_lines: List[str] = []

    for seg in raw_data["segments"]:
        s_new = map_100x_time_to_final(float(seg["start"]))
        e_new = max(s_new + 0.08, map_100x_time_to_final(float(seg["end"])))
        cleaned_text = clean_segment_text(seg["text"])
        cleaned_words = clean_whisper_words(seg.get("words", []))

        seg_words_mapped: List[Dict[str, Any]] = []
        for w in cleaned_words:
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
            "id": seg["id"],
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
            f"{seg['id']}\n{format_srt_ts(s_new)} --> {format_srt_ts(e_new)}\n{cleaned_text}\n"
        )

    src_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    public_captions_path.write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    meta = {
        "episodeCode": "ARQUIVO 32-BITS • EPISÓDIO #03",
        "mainTitle": "COMO CRASH BANDICOOT ENGANOU A MEMÓRIA DO PLAYSTATION 1",
        "consoleSpecs": "PS1 • MIPS R3000A 33.8MHz • 2MB RAM • 1MB VRAM",
        "audioFile": "crash_ps1_voiceover.mp3",
        "durationInSeconds": round(final_dur_sec, 3),
        "durationInFrames": total_frames,
        "fps": FPS,
    }
    src_meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    breather_windows = get_breather_timeline_windows()
    intro_window = get_intro_bumper_window()

    # Faixas exatas de cada bloco em frames finais [startFrame .. endFrame)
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
    print(f"📝 Pacing salvo: {pacing_meta_path} ({len(mapped_words)} palavras, {len(mapped_segments)} segmentos)")
    return pacing_summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-audio", action="store_true")
    args = parser.parse_args()
    prepare_crash_pacing(rebuild_audio=not args.no_audio)
