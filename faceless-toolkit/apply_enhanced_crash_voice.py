#!/usr/bin/env python3
"""
apply_enhanced_crash_voice.py — Aplica áudio aprimorado v2 sem compressão/clipping,
remove a gagueira dupla de 'Andy' em ~2:27 (146450..149383ms = -88 frames),
aplica apenas ganho linear limpo (+4.0 dB) e gera transcrição/metadados exatos.
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from faster_whisper import WhisperModel
from pydub import AudioSegment

from prepare_crash_pacing import (
    BREATHER_SPECS,
    FPS,
    INTRO_BUMPER_FRAMES,
    INTRO_PAUSE_FRAMES,
    INTRO_PRE_ROLL_FRAMES,
    INTRO_SPLIT_FRAME_110X,
    TAIL_FRAMES,
    clean_segment_text,
    clean_whisper_words,
    ffprobe_duration,
    format_srt_ts,
)

CUT_START_MS = 146450
CUT_END_MS = 149383
CUT_FRAMES = 88  # round((149383 - 146450) / 1000 * 30) = 88 frames

CUT2_START_MS = 557550  # silêncio -56..-64 dB (250ms pós "aperta.")
CUT2_END_MS = 560950    # silêncio -57..-62 dB (100ms pré "A Naughty Dog não tinha...")
CUT2_FRAMES = 102       # round((560950 - 557550) / 1000 * 30) = 102 frames
LINEAR_GAIN_DB = 4.0


def main() -> None:
    toolkit_dir = Path(__file__).resolve().parent
    project_root = toolkit_dir.parent
    rec_dir = toolkit_dir / "recordings" / "crash_ps1"
    remotion_dir = project_root / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    enhanced_mp3 = public_dir / "crash_ps1_voiceover-aprimorado-v2.mp3"
    output_mp3 = public_dir / "crash_ps1_voiceover.mp3"
    if not enhanced_mp3.exists():
        raise FileNotFoundError(f"Áudio aprimorado ausente: {enhanced_mp3}")

    print(f"🎙️ [1/4] Lendo {enhanced_mp3.name}...")
    raw = AudioSegment.from_file(str(enhanced_mp3))
    print(f"   Original: {len(raw)/1000:.3f}s | dBFS={raw.dBFS:.2f} | max={raw.max_dBFS:.2f}")

    # Cortes cirúrgicos em silêncio digital:
    # 1) 'Andy' duplicado ~2:27 (146450..149383ms -> -88f)
    # 2) 'A Naughty Dog não tinha...' duplicado ~9:15 (557550..560950ms -> -102f, pós-B6)
    part1 = raw[:CUT_START_MS].fade_out(12)
    part2 = raw[CUT_END_MS:CUT2_START_MS].fade_in(12).fade_out(12)
    part3 = raw[CUT2_END_MS:].fade_in(12)
    edited = part1 + part2 + part3
    cut_sec = ((CUT_END_MS - CUT_START_MS) + (CUT2_END_MS - CUT2_START_MS)) / 1000.0
    print(
        f"✂️ [2/4] Cortes aplicados: 2:27 ({CUT_START_MS}..{CUT_END_MS}ms, -{CUT_FRAMES}f) + "
        f"9:15 ({CUT2_START_MS}..{CUT2_END_MS}ms, -{CUT2_FRAMES}f) | total -{cut_sec:.3f}s"
    )

    with tempfile.TemporaryDirectory(prefix="crash_enh_") as tmpdir:
        tmp_wav = Path(tmpdir) / "edited.wav"
        edited.export(str(tmp_wav), format="wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(tmp_wav),
                "-af", f"volume={LINEAR_GAIN_DB:.1f}dB",
                "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                str(output_mp3),
            ],
            check=True,
        )

    out_aud = AudioSegment.from_file(str(output_mp3))
    final_dur_sec = ffprobe_duration(output_mp3)
    total_frames = math.ceil(final_dur_sec * FPS) + TAIL_FRAMES
    print(
        f"✅ [crash_ps1_voiceover.mp3] {final_dur_sec:.3f}s ({total_frames}f) | "
        f"dBFS={out_aud.dBFS:.2f} | max={out_aud.max_dBFS:.2f}"
    )

    # Calcula janelas finais da vinheta e dos 6 respiros (B3..B6 deslocados em -88 frames)
    intro_start = INTRO_SPLIT_FRAME_110X - INTRO_PRE_ROLL_FRAMES  # 904
    intro_window = {
        "startFrame": intro_start,
        "durationInFrames": INTRO_BUMPER_FRAMES,
        "endFrame": intro_start + INTRO_BUMPER_FRAMES,
        "splitFrame110x": INTRO_SPLIT_FRAME_110X,
        "silenceFrames": INTRO_PAUSE_FRAMES,
    }

    # Baselines exatos antes do corte de -88f:
    # B1: 1054..1120 | B2: 3321..3387 | B3: 7892..7958 | B4: 10378..10444 | B5: 13688..13754 | B6: 16483..16549
    base_breather_starts = {
        1: 1054,
        2: 3321,
        3: 7892 - CUT_FRAMES,   # 7804
        4: 10378 - CUT_FRAMES,  # 10290
        5: 13688 - CUT_FRAMES,  # 13600
        6: 16483 - CUT_FRAMES,  # 16395
    }
    breather_windows: List[Dict[str, Any]] = []
    for spec in BREATHER_SPECS:
        blk = spec["block"]
        sf = base_breather_starts[blk]
        dur_f = 66
        breather_windows.append({
            "block": blk,
            "startFrame": sf,
            "durationInFrames": dur_f,
            "endFrame": sf + dur_f,
            "subtitle": spec["subtitle"],
            "title": spec["title"],
        })

    # Verifica que todas as janelas de intro e respiro estão em silêncio real no MP3 final
    print("🔇 [3/4] Verificando silêncio dos respiros e intro no MP3 final...")
    chk_windows = [("Intro", intro_window["startFrame"] + 4, intro_window["startFrame"] + INTRO_PAUSE_FRAMES - 4)]
    for bw in breather_windows:
        chk_windows.append((f"B{bw['block']}", bw["startFrame"] + 2, bw["endFrame"] - 2))
    for label, f0, f1 in chk_windows:
        seg = out_aud[int(f0 / FPS * 1000):int(f1 / FPS * 1000)]
        print(f"   • {label:5s} [f{f0:5d}..{f1:5d} ({f0/FPS:6.2f}s)]: dBFS={seg.dBFS:.1f}, max={seg.max_dBFS:.1f}")
        if seg.dBFS > -55.0:
            raise RuntimeError(f"Janela de silêncio {label} contém áudio inesperado (dBFS={seg.dBFS:.1f})")

    print("📝 [4/4] Transcrevendo crash_ps1_voiceover.mp3 com Faster-Whisper ('small')...")
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8)
    raw_segs, _ = model.transcribe(
        str(output_mp3),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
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
        cleaned_text = clean_segment_text(seg.text.strip())
        cleaned_words = clean_whisper_words(seg_words_raw)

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
            "orig_start_sec": s_sec,
            "orig_end_sec": e_sec,
            "start_sec": s_sec,
            "end_sec": e_sec,
            "start_frame": round(s_sec * FPS),
            "end_frame": max(round(s_sec * FPS) + 1, round(e_sec * FPS)),
            "words": seg_words_mapped,
        })
        srt_lines.append(
            f"{seg.id}\n{format_srt_ts(s_sec)} --> {format_srt_ts(e_sec)}\n{cleaned_text}\n"
        )

    (src_dir / "crash-captions.json").write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "crash_ps1_voiceover.captions.json").write_text(json.dumps(mapped_words, ensure_ascii=False, indent=2), encoding="utf-8")
    (public_dir / "crash_ps1_voiceover.srt").write_text("\n".join(srt_lines), encoding="utf-8")

    meta = {
        "episodeCode": "ARQUIVO 32-BITS • EPISÓDIO #03",
        "mainTitle": "COMO CRASH BANDICOOT ENGANOU A MEMÓRIA DO PLAYSTATION 1",
        "consoleSpecs": "PS1 • MIPS R3000A 33.8MHz • 2MB RAM • 1MB VRAM",
        "audioFile": "crash_ps1_voiceover.mp3",
        "durationInSeconds": round(final_dur_sec, 3),
        "durationInFrames": total_frames,
        "fps": FPS,
    }
    (src_dir / "crash-video-meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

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
        "speed_factor": 1.10,
        "fps": FPS,
        "orig_duration_sec": round(final_dur_sec, 3),
        "final_duration_sec": round(final_dur_sec, 3),
        "total_frames": total_frames,
        "tail_frames": TAIL_FRAMES,
        "cut_227_frames": CUT_FRAMES,
        "word_count": len(mapped_words),
        "segment_count": len(mapped_segments),
        "intro_bumper": intro_window,
        "breathers": breather_windows,
        "block_ranges": block_ranges,
        "segments": mapped_segments,
        "words": mapped_words,
    }
    pacing_meta_path = rec_dir / "crash_pacing_meta.json"
    pacing_meta_path.write_text(json.dumps(pacing_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"📝 Metadados salvos: {pacing_meta_path} ({len(mapped_words)} palavras, {len(mapped_segments)} segs, total={total_frames}f)")


if __name__ == "__main__":
    main()
