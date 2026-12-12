#!/usr/bin/env python3
"""
prepare_re2_pacing.py — Normalização -15.5 LUFS + Aceleração 1.10x + Vinheta + 6 Respiros (2.2s)
Canal: Bear Pixel BR | Episódio #04: Como Resident Evil 2 Coube em 64 MB no Nintendo 64

Entrada aprimorada (Adobe Podcast Enhance):
  - faceless-toolkit/recordings/re2_n64/re2_n64_narracao_editada-aprimorado-v2.mp3

Gera artefatos isolados para o episódio de Resident Evil 2 (sem alterar Crash/GBA/Zelda):
  - remotion-studio/public/re2_n64_voiceover.mp3
  - remotion-studio/public/re2_n64_voiceover.captions.json
  - remotion-studio/public/re2_n64_voiceover.srt
  - remotion-studio/src/re2-captions.json
  - remotion-studio/src/re2-video-meta.json
  - faceless-toolkit/recordings/re2_n64/re2_pacing_meta.json
"""
import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
TAIL_FRAMES = 84              # 2.8s de respiro final pós-fala para channel_outro limpo após ponte Zelda

# Pontos de corte alinhados a frames inteiros @ 1.10x em silêncio digital verificado (-80 a -90 dBFS):
#   Hook -> Intro+B1 : f_110x=955 (ed=35.017s @ 1.0x) + B1 em 961 (ed=35.237s @ 1.0x) dentro de 34.875..35.390s
#   B1 -> B2         : f_110x=4231 (ed=155.152s @ 1.0x, gap 154.895..155.410s)
#   B2 -> B3         : f_110x=6954 (ed=254.962s @ 1.0x, gap 254.705..255.220s)
#   B3 -> B4         : f_110x=10317 (ed=378.272s @ 1.0x, gap 378.015..378.530s)
#   B4 -> B5         : f_110x=12690 (ed=465.302s @ 1.0x, gap 465.045..465.560s)
#   B5 -> B6         : f_110x=16221 (ed=594.755s @ 1.0x, gap 594.470..595.040s)
INTRO_SPLIT_FRAME_110X = 955

BREATHER_SPECS: List[Dict[str, Any]] = [
    {
        "block": 1,
        "split_frame_110x": 961,
        "subtitle": "CAPÍTULO 01",
        "title": "A APOSTA DE 64 MB",
    },
    {
        "block": 2,
        "split_frame_110x": 4231,
        "subtitle": "CAPÍTULO 02",
        "title": "O ERRO DOS 2 CDS",
    },
    {
        "block": 3,
        "split_frame_110x": 6954,
        "subtitle": "CAPÍTULO 03",
        "title": "4 GB DE VÍDEO EM 64 MB",
    },
    {
        "block": 4,
        "split_frame_110x": 10317,
        "subtitle": "CAPÍTULO 04",
        "title": "ÁUDIO SEM CHIP DEDICADO",
    },
    {
        "block": 5,
        "split_frame_110x": 12690,
        "subtitle": "CAPÍTULO 05",
        "title": "ZUMBIS E RESOLUÇÃO DINÂMICA",
    },
    {
        "block": 6,
        "split_frame_110x": 16221,
        "subtitle": "CAPÍTULO 06",
        "title": "O LEGADO DO CARTUCHO",
    },
]

RE2_WHISPER_PROMPT = (
    "Resident Evil 2 no Nintendo 64 e PlayStation 1. Capcom, Angel Studios, "
    "Rockstar San Diego, Take-Two, Chris Fodor, Jamie Briant, Todd Meynink, "
    "Factor 5, Chris Hülsbeck, MusyX, Dolby Surround, Expansion Pak, "
    "Conker's Bad Fur Day, Pokémon Stadium 2, Super Mario 64, "
    "Zelda: Ocarina of Time, Hyrule, Raccoon City, Leon, Claire, "
    "DualShock, YCbCr, JPEG, Z-buffer, EX Files, Code Veronica, "
    "Resident Evil Zero, GUEST, NEMESIS, Midnight Club, Red Dead Redemption, "
    "Memory Card, Bloco 1, Bear Pixel BR, 64 MB, 32 MB, 4,15 GB, 240p, 480i, 4 KB."
)

SINGLE_WORD_REPLACEMENTS: Dict[str, str] = {
    "playstation": "PlayStation",
    "capicon": "Capcom",
    "sedismo": "ceticismo",
    "fodder": "Fodor",
    "folder": "Fodor",
    "bryant": "Briant",
    "manick": "Meynink",
    "manik": "Meynink",
    "menick": "Meynink",
    "husebeck": "Hülsbeck",
    "husbeck": "Hülsbeck",
    "hulsbeck": "Hülsbeck",
    "cerrilhado": "serrilhado",
    "serrilhados": "serrilhado",
    "compreensão": "compressão",
    "nintendu": "Nintendo",
    "dualshock": "DualShock",
    "musyx": "MusyX",
    "ex": "EX",
    "veronica": "Veronica",
    "hyrule": "Hyrule",
    "ocarina": "Ocarina",
    "zelda": "Zelda",
    "pokemon": "Pokémon",
    "pokémon": "Pokémon",
    "conker": "Conker",
    "racoon": "Raccoon",
    "racon": "Raccoon",
    "mega": "mega",
    "megabytes": "MB",
    "megabyte": "MB",
    "gigabytes": "GB",
    "gigabyte": "GB",
    "kilobytes": "KB",
    "kilobyte": "KB",
    "partidura": "partitura",
    "inocouleu": "incluiu",
    "sublimite": "sob limite",
    "serrilhada": "serrilhado",
    "relúria": "Hyrule",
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


def clean_re2_words(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Corrige erros pontuais de transcrição PT-BR preservando timestamps exatos."""
    expanded: List[Dict[str, Any]] = []
    n = len(raw_words)
    i = 0

    while i < n:
        cur = raw_words[i]
        w = cur["word"].strip()
        if not w:
            i += 1
            continue
        lw = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", w.lower())

        # Trigramas / bigramas conhecidos do roteiro RE2
        if i + 2 < n:
            w1 = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", raw_words[i + 1]["word"].lower())
            w2_raw = raw_words[i + 2]["word"].strip()
            w2 = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", w2_raw.lower())

            if lw == "bed" and w1 == "full" and w2 == "day":
                expanded.append({"word": "Bad", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": "Fur", "start": raw_words[i + 1]["start"], "end": raw_words[i + 1]["end"]})
                expanded.append({"word": _preserve_punct("Day", w2_raw), "start": raw_words[i + 2]["start"], "end": raw_words[i + 2]["end"]})
                i += 3
                continue
            if lw in ("um", "de") and w1 in ("jogo", "esporte") and w2 == "esporte":
                expanded.append({"word": "desse", "start": raw_words[i + 1]["start"], "end": raw_words[i + 1]["end"]})
                expanded.append({"word": _preserve_punct("porte", w2_raw), "start": raw_words[i + 2]["start"], "end": raw_words[i + 2]["end"]})
                i += 3
                continue

        if i + 1 < n:
            nxt = raw_words[i + 1]
            nw = nxt["word"].strip()
            lnw = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", nw.lower())

            if lw in ("moose", "muse", "music") and lnw == "x":
                expanded.append({"word": _preserve_punct("MusyX", nw), "start": cur["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "factor" and lnw == "v":
                expanded.append({"word": "Factor", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("5", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "memory" and lnw.startswith("card"):
                expanded.append({"word": "Memory", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Card", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "angel" and lnw == "studio":
                expanded.append({"word": "Angel", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Studios", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "a" and lnw == "pagar":
                expanded.append({"word": _preserve_punct("apagar", nw), "start": cur["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw in ("de", "em") and lnw in ("excedismo", "sedismo"):
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("ceticismo", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "do" and lnw in ("excedismo", "sedismo"):
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("ceticismo", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "por" and lnw == "engenharia":
                expanded.append({"word": "pura", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": nw, "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "programadores" and lnw == "físicos":
                expanded.append({"word": w, "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("fixos", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw in ("expansion", "expansão") and lnw in ("pack", "pak"):
                expanded.append({"word": "Expansion", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Pak", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "ex" and lnw in ("files", "file"):
                expanded.append({"word": "EX", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Files", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw in ("quest", "guest") and i + 2 < n:
                nnw_raw = raw_words[i + 2]["word"].strip()
                lnnw = re.sub(r"[^a-z0-9áéíóúâêôãõç]", "", nnw_raw.lower())
                if lnw == "para" and "nemesis" in lnnw:
                    expanded.append({"word": "GUEST", "start": cur["start"], "end": cur["end"]})
                    expanded.append({"word": "para", "start": nxt["start"], "end": nxt["end"]})
                    expanded.append({"word": _preserve_punct("NEMESIS", nnw_raw), "start": raw_words[i + 2]["start"], "end": raw_words[i + 2]["end"]})
                    i += 3
                    continue
            if lw in ("chris",) and lnw in ("fodder", "folder"):
                expanded.append({"word": "Chris", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Fodor", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "todd" and lnw in ("manick", "manik", "menick", "meynink"):
                expanded.append({"word": "Todd", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Meynink", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "jamie" and lnw in ("bryant", "briant"):
                expanded.append({"word": "Jamie", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("Briant", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "se" and lnw == "escrevendo":
                expanded.append({"word": "se", "start": cur["start"], "end": cur["end"]})
                expanded.append({"word": _preserve_punct("inscrevendo", nw), "start": nxt["start"], "end": nxt["end"]})
                i += 2
                continue
            if lw == "em" and lnw == "comum" and i > 0:
                prev_lw = re.sub(r"[^a-záéíóúâêôãõç]", "", raw_words[i - 1]["word"].lower())
                if "fisic" in prev_lw:
                    expanded.append({"word": _preserve_punct("incomum", nw), "start": cur["start"], "end": nxt["end"]})
                    i += 2
                    continue
            if lw in ("compreensão", "compreensao") and i > 0:
                prev_lw = re.sub(r"[^a-záéíóúâêôãõç]", "", raw_words[i - 1]["word"].lower())
                if prev_lw in ("sem", "de", "e"):
                    expanded.append({"word": _preserve_punct("compressão", w), "start": cur["start"], "end": cur["end"]})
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

    return expanded


def clean_re2_text(text: str) -> str:
    rep_pairs = [
        ("Playstation", "PlayStation"),
        ("Moose X", "MusyX"),
        ("Muse X", "MusyX"),
        ("Music X", "MusyX"),
        ("Factor V", "Factor 5"),
        ("Chris Fodder", "Chris Fodor"),
        ("Chris Folder", "Chris Fodor"),
        ("Jamie Bryant", "Jamie Briant"),
        ("Todd Manick", "Todd Meynink"),
        ("Todd Manik", "Todd Meynink"),
        ("Todd Menick", "Todd Meynink"),
        ("Chris Husebeck", "Chris Hülsbeck"),
        ("Chris Husbeck", "Chris Hülsbeck"),
        ("Chris Hussbeck", "Chris Hülsbeck"),
        ("Conker's Bed Full Day", "Conker's Bad Fur Day"),
        ("Conker's Bed", "Conker's Bad"),
        ("expansion pack", "Expansion Pak"),
        ("Expansion Pack", "Expansion Pak"),
        ("EX files", "EX Files"),
        ("Quest para Nemesis", "GUEST para NEMESIS"),
        ("Guest para Nemesis", "GUEST para NEMESIS"),
        ("excedismo", "ceticismo"),
        ("sedismo", "ceticismo"),
        ("a pagar todos", "apagar todos"),
        ("por engenharia", "pura engenharia"),
        ("programadores físicos", "programadores fixos"),
        ("comentários japonês", "comentários em japonês"),
        ("setolo bastante", "ser tolo o bastante"),
        ("YCBCR", "YCbCr"),
        ("processado o próprio", "processador próprio"),
        ("um jogo de esporte", "um jogo desse porte"),
        ("um orquestra", "uma orquestra"),
        ("partidura", "partitura"),
        ("pagaram preço", "pagaram o preço"),
        ("serrilhada", "serrilhado"),
        ("só parecia com o", "só aparecia com o"),
        ("inoculeu", "incluiu"),
        ("como a aula definitiva", "como uma aula definitiva"),
        ("sublimite extremo", "sob limite extremo"),
        ("Angel Studio ", "Angel Studios "),
        ("Angel Studio,", "Angel Studios,"),
        ("memory card", "Memory Card"),
        ("a relúria inteira", "Hyrule inteira"),
        ("a relúria", "Hyrule"),
        ("Clique agora", "Clica agora"),
        ("Sem compreensão", "Sem compressão"),
        ("blocos de compreensão", "blocos de compressão"),
        ("cerrilhado", "serrilhado"),
        ("peso físico em comum", "peso físico incomum"),
        ("se escrevendo", "se inscrevendo"),
        ("dois cds inteiro", "dois CDs inteiros"),
        ("Dois CDs inteiro", "dois CDs inteiros"),
        ("coberam", "couberam"),
        ("megabytes", "MB"),
        ("megabyte", "MB"),
        ("gigabytes", "GB"),
        ("gigabyte", "GB"),
        ("kilobytes", "KB"),
        ("kilobyte", "KB"),
    ]
    out = text
    for old, new in rep_pairs:
        out = out.replace(old, new)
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

        # Para intro_pause + B1, mantém exatamente os frames configurados se já estiverem em silêncio < -50 dBFS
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

    # Garante separação exata de INTRO_PRE_ROLL_FRAMES entre intro_pause e breather B1
    intro_ev = next(e for e in resolved if e["kind"] == "intro_pause")
    b1_ev = next(e for e in resolved if e["kind"] == "breather" and e["block"] == 1)
    if b1_ev["split_frame_110x"] - intro_ev["split_frame_110x"] != INTRO_PRE_ROLL_FRAMES:
        b1_candidate = intro_ev["split_frame_110x"] + INTRO_PRE_ROLL_FRAMES
        b1_ms = round((b1_candidate / FPS) * 1000)
        if aud[b1_ms - 15: b1_ms + 15].dBFS < -50.0:
            b1_ev["split_frame_110x"] = b1_candidate
            b1_ev["split_sec_110x"] = round(b1_candidate / FPS, 4)

    return sorted(resolved, key=lambda e: e["split_frame_110x"])


def prepare_re2_pacing(rebuild_audio: bool = True, whisper_model_name: str = "medium") -> Dict[str, Any]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "re2_n64"
    project_root = toolkit_dir.parent
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    enhanced_mp3 = rec_dir / "re2_n64_narracao_editada-aprimorado-v2.mp3"
    if not enhanced_mp3.exists():
        raise FileNotFoundError(f"Áudio aprimorado ausente: {enhanced_mp3}")

    public_mp3 = public_dir / "re2_n64_voiceover.mp3"
    public_captions_path = public_dir / "re2_n64_voiceover.captions.json"
    srt_path = public_dir / "re2_n64_voiceover.srt"
    src_captions_path = src_dir / "re2-captions.json"
    src_meta_path = src_dir / "re2-video-meta.json"
    pacing_meta_path = rec_dir / "re2_pacing_meta.json"

    dur_100x = ffprobe_duration(enhanced_mp3)
    print(f"🎙️ Narração aprimorada RE2 (1.00x): {dur_100x:.3f}s")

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
        with tempfile.TemporaryDirectory(prefix="re2_pace_") as tmpdir:
            tmp = Path(tmpdir)
            wav_110x = tmp / "re2_110x_norm.wav"
            wav_final = tmp / "re2_110x_paced.wav"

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
        f"✅ [re2_n64_voiceover.mp3] {final_dur_sec:.3f}s -> {total_frames} frames ({total_frames/FPS:.2f}s) | "
        f"dBFS={out_aud.dBFS:.2f} | max={out_aud.max_dBFS:.2f}"
    )

    # Calcula janelas finais de Intro e 6 Breathers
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
    intro_window = {
        "startFrame": intro_start,
        "durationInFrames": INTRO_BUMPER_FRAMES,
        "endFrame": intro_start + INTRO_BUMPER_FRAMES,
        "splitFrame110x": intro_split_110x,
        "silenceFrames": INTRO_PAUSE_FRAMES,
    }

    # Verifica que todas as janelas inseridas estão em silêncio digital real no MP3 final
    print("🔇 Verificando silêncio de Intro e Breathers no MP3 final...")
    chk_windows = [("Intro", intro_window["startFrame"] + 8, intro_window["startFrame"] + INTRO_PAUSE_FRAMES - 2)]
    for bw in breather_windows:
        chk_windows.append((f"B{bw['block']}", bw["startFrame"] + 2, bw["endFrame"] - 2))
    for label, f0, f1 in chk_windows:
        seg = out_aud[int(f0 / FPS * 1000):int(f1 / FPS * 1000)]
        print(f"   • {label:5s} [f{f0:5d}..{f1:5d} ({f0/FPS:6.2f}s)]: dBFS={seg.dBFS:.1f}, max={seg.max_dBFS:.1f}")
        if seg.dBFS > -50.0:
            raise RuntimeError(f"Janela {label} contém áudio inesperado (dBFS={seg.dBFS:.1f})")

    # Transcrição Faster-Whisper local no MP3 final já acelerado e pausado
    print(f"📝 Transcrevendo re2_n64_voiceover.mp3 com Faster-Whisper ('{whisper_model_name}')...")
    model = WhisperModel(whisper_model_name, device="cpu", compute_type="int8", cpu_threads=8)
    raw_segs, _ = model.transcribe(
        str(public_mp3),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=RE2_WHISPER_PROMPT,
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
        cleaned_text = clean_re2_text(seg.text.strip())
        cleaned_words = clean_re2_words(seg_words_raw)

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
        "episodeCode": "ARQUIVO 64-BITS • EPISÓDIO #04",
        "mainTitle": "COMO RESIDENT EVIL 2 COUBE EM 64 MB NO NINTENDO 64",
        "consoleSpecs": "N64 • MIPS R4300i 93.75MHz • 4MB/8MB RAM • 64MB ROM",
        "audioFile": "re2_n64_voiceover.mp3",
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
    """Reaplica clean_re2_text e clean_re2_words direto sobre re2_pacing_meta.json sem re-rodar Whisper."""
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "re2_n64"
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    pacing_meta_path = rec_dir / "re2_pacing_meta.json"
    summary = json.loads(pacing_meta_path.read_text(encoding="utf-8"))

    new_segments: List[Dict[str, Any]] = []
    new_words: List[Dict[str, Any]] = []
    srt_lines: List[str] = []

    for seg in summary["segments"]:
        cleaned_text = clean_re2_text(seg["text"])
        cleaned_words = clean_re2_words(seg["words"])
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

    (src_dir / "re2-captions.json").write_text(json.dumps(new_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "re2_n64_voiceover.captions.json").write_text(json.dumps(new_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "re2_n64_voiceover.srt").write_text("\n".join(srt_lines), encoding="utf-8")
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
        prepare_re2_pacing(rebuild_audio=not args.no_audio, whisper_model_name=args.whisper_model)
