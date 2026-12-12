#!/usr/bin/env python3
"""
clean_gta_enhanced_breaths.py — Limpeza Não-Destrutiva de Respirações e Estalos de Saliva
Episódio #05: GTA San Andreas no PS2 + 5 Cortes Verticais

Processa os 6 arquivos `*-aprimorado-v2.mp3` vindos do Adobe Podcast Enhance v2
preservando 100% da duração e dos timestamps originais (zero drift / zero corte de sílabas):
  - Detecta estalos isolados de saliva e respirações pré-frase (< -31 dBFS / espectro amplo)
    com guardas rígidos (nunca apaga nada dentro de 200ms após fala nem >= -31 dBFS).
  - Expande ilhas de fala mantendo ataques/solturas consonantais e fricativas.
  - Atenua suavemente apenas as lacunas de pausa/respiração para -68 dBFS com rampas
    cossenoidais de 18ms.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "gta_ps2"

TARGET_SR = 48000
FRAME_MS = 10
ATTENUATION_GAIN = 0.0004  # ~ -68 dB
COSINE_FADE_MS = 18

INPUT_FILES = [
    "gta_ps2_narracao_editada-aprimorado-v2.mp3",
    "short1_abert_loop_editado-aprimorado-v2.mp3",
    "short2_abert_loop_editado-aprimorado-v2.mp3",
    "short3_abert_loop_editado-aprimorado-v2.mp3",
    "tiktok1_abert_loop_editado-aprimorado-v2.mp3",
    "tiktok2_abert_loop_editado-aprimorado-v2.mp3",
]


def _compute_frame_features(samples: np.ndarray, sr: int) -> Tuple[np.ndarray, np.ndarray]:
    """Calcula RMS dBFS e razão de energia em alta frequência (3.5-12 kHz) por frame de 10ms."""
    sps = int(sr * FRAME_MS / 1000)
    nf = len(samples) // sps
    xf = samples[: nf * sps].reshape(nf, sps)
    db = 20.0 * np.log10(np.sqrt(np.mean(xf * xf, axis=1)) + 1e-12)

    freqs = np.fft.rfftfreq(sps, d=1.0 / sr)
    spec = np.abs(np.fft.rfft(xf * np.hanning(sps), axis=1)) ** 2
    low_e = np.sum(spec[:, (freqs >= 80) & (freqs <= 1200)], axis=1) + 1e-15
    mid_e = np.sum(spec[:, (freqs > 1200) & (freqs <= 3500)], axis=1) + 1e-15
    hi_e = np.sum(spec[:, (freqs > 3500) & (freqs <= 12000)], axis=1) + 1e-15
    hi_ratio = hi_e / (low_e + mid_e + hi_e)
    return db, hi_ratio


def _extract_core_runs(core: np.ndarray, total_ms: int) -> List[List[int]]:
    runs: List[List[int]] = []
    in_r = False
    st = 0
    for i, val in enumerate(core):
        if val and not in_r:
            st = i
            in_r = True
        elif not val and in_r:
            runs.append([st * FRAME_MS, i * FRAME_MS])
            in_r = False
    if in_r:
        runs.append([st * FRAME_MS, total_ms])
    return runs


def _detect_mute_intervals(
    samples: np.ndarray, sr: int
) -> Tuple[List[Tuple[int, int, float]], List[Dict[str, Any]]]:
    """Identifica lacunas com respirações/saliva preservando rigorosamente todas as palavras."""
    db, hi_ratio = _compute_frame_features(samples, sr)
    nf = len(db)
    total_ms = int(round(len(samples) / sr * 1000.0))

    core = (db > -36.5) | ((db > -41.5) & (hi_ratio > 0.50))
    runs = _extract_core_runs(core, nf * FRAME_MS)

    speech_runs: List[List[int]] = []
    dropped_bursts: List[Dict[str, Any]] = []

    for idx, (s, e) in enumerate(runs):
        prev_gap = s - (runs[idx - 1][1] if idx > 0 else 0)
        next_gap = (runs[idx + 1][0] if idx + 1 < len(runs) else total_ms) - e
        at_eof = (total_ms - e) <= 250
        dur = e - s
        i0 = s // FRAME_MS
        i1 = max(i0 + 1, e // FRAME_MS)
        pk_db = float(np.max(db[i0:i1]))
        med_hi = float(np.median(hi_ratio[i0:i1]))

        is_saliva_click = dur <= 50 and pk_db < -31.0 and med_hi < 0.50
        is_isolated_inhale = dur <= 300 and pk_db < -34.0 and med_hi < 0.45

        if (
            prev_gap >= 200
            and (next_gap >= 30 or at_eof)
            and pk_db < -31.0
            and (is_saliva_click or is_isolated_inhale)
        ):
            dropped_bursts.append(
                {
                    "start_ms": s,
                    "end_ms": e,
                    "dur_ms": dur,
                    "peak_db": round(pk_db, 2),
                    "med_hi_ratio": round(med_hi, 3),
                    "kind": "saliva_click" if is_saliva_click else "isolated_inhale",
                }
            )
            continue
        speech_runs.append([s, e])

    if not speech_runs:
        return [], dropped_bursts

    merged: List[List[int]] = []
    for r in speech_runs:
        if merged and r[0] - merged[-1][1] <= 180:
            merged[-1][1] = r[1]
        else:
            merged.append(r)

    # Expande suavemente para incluir ataques e caudas consonantais antes do mute
    expanded_islands: List[List[int]] = []
    for idx, (s0, e0) in enumerate(merged):
        nxt_s = merged[idx + 1][0] if idx + 1 < len(merged) else total_ms
        i_head = max(0, s0 // FRAME_MS)
        steps_l = 0
        while (
            i_head > 0
            and steps_l < 8
            and (db[i_head - 1] > -41.0 or (db[i_head - 1] > -47.0 and hi_ratio[i_head - 1] > 0.50))
        ):
            i_head -= 1
            steps_l += 1

        i_tail = min(nf, e0 // FRAME_MS)
        steps_r = 0
        while (
            i_tail < nf
            and steps_r < 14
            and (db[i_tail] > -44.0 or (db[i_tail] > -50.0 and hi_ratio[i_tail] > 0.45))
        ):
            i_tail += 1
            steps_r += 1

        # Lookahead sobre oclusões articulatórias (50-150ms) para preservar sílabas finais átonas
        # (-ca, -tro, -de, -to, -d, -que) sem absorver respirações logo antes da próxima frase
        max_look = min(
            nf,
            i_tail + 16,
            (e0 + 250) // FRAME_MS,
            max(i_tail, (nxt_s - 90) // FRAME_MS),
        )
        burst_hits = [k for k in range(i_tail, max_look) if db[k] > -43.5]
        if burst_hits:
            k_end = burst_hits[-1] + 1
            lim1 = min(nf, burst_hits[0] + 16, (e0 + 300) // FRAME_MS, max(i_tail, (nxt_s - 80) // FRAME_MS))
            while k_end < lim1 and db[k_end] > -50.0:
                k_end += 1
            k_sub_lim = min(nf, k_end + 8, (e0 + 310) // FRAME_MS, max(i_tail, (nxt_s - 80) // FRAME_MS))
            sub_hits = [k for k in range(k_end, k_sub_lim) if db[k] > -43.5]
            if sub_hits:
                k_end = sub_hits[-1] + 1
                lim2 = min(nf, (e0 + 330) // FRAME_MS, max(i_tail, (nxt_s - 80) // FRAME_MS))
                while k_end < lim2 and db[k_end] > -50.0:
                    k_end += 1
            i_tail = max(i_tail, k_end)

        head_ms = max(0, i_head * FRAME_MS - 35)
        tail_ms = min(total_ms, i_tail * FRAME_MS + 55)
        if expanded_islands and head_ms - expanded_islands[-1][1] < 50:
            expanded_islands[-1][1] = max(expanded_islands[-1][1], tail_ms)
        else:
            expanded_islands.append([head_ms, tail_ms])

    mute_intervals: List[Tuple[int, int, float]] = []

    def _maybe_add(ms_a: int, ms_b: int, min_dur: int) -> None:
        if ms_b - ms_a < min_dur:
            return
        i0 = max(0, ms_a // FRAME_MS)
        i1 = min(nf, max(i0 + 1, ms_b // FRAME_MS))
        pk = float(np.max(db[i0:i1])) if i0 < i1 else -90.0
        mute_intervals.append((ms_a, ms_b, pk))

    _maybe_add(0, expanded_islands[0][0], 40)
    for idx in range(len(expanded_islands) - 1):
        _maybe_add(expanded_islands[idx][1], expanded_islands[idx + 1][0], 50)
    _maybe_add(expanded_islands[-1][1], total_ms, 40)

    return mute_intervals, dropped_bursts


def _apply_smooth_gain_gating(
    samples: np.ndarray, sr: int, mute_intervals: List[Tuple[int, int, float]]
) -> np.ndarray:
    """Aplica atenuação cossenoidal de 18ms para -68 dB mantendo 100% da temporização."""
    n = len(samples)
    gain = np.ones(n, dtype=np.float64)
    fade_base = int(round(COSINE_FADE_MS / 1000.0 * sr))

    for ms_a, ms_b, _ in mute_intervals:
        s_idx = max(0, int(round(ms_a / 1000.0 * sr)))
        e_idx = min(n, int(round(ms_b / 1000.0 * sr)))
        span = e_idx - s_idx
        if span <= 4:
            continue
        fade = min(fade_base, span // 2)
        if fade > 0:
            t_dn = np.linspace(0.0, np.pi, fade, endpoint=True)
            ramp_dn = 1.0 - (1.0 - ATTENUATION_GAIN) * (0.5 * (1.0 - np.cos(t_dn)))
            ramp_up = ATTENUATION_GAIN + (1.0 - ATTENUATION_GAIN) * (0.5 * (1.0 - np.cos(t_dn)))
            gain[s_idx : s_idx + fade] = np.minimum(gain[s_idx : s_idx + fade], ramp_dn)
            if s_idx + fade < e_idx - fade:
                gain[s_idx + fade : e_idx - fade] = ATTENUATION_GAIN
            gain[e_idx - fade : e_idx] = np.minimum(gain[e_idx - fade : e_idx], ramp_up)
        else:
            gain[s_idx:e_idx] = ATTENUATION_GAIN

    return samples * gain


def _export_mono_mp3(samples: np.ndarray, sr: int, out_mp3: Path) -> None:
    """Salva float64 [-1, 1] como WAV int32 temporário e codifica MP3 192k 48kHz mono."""
    pcm32 = np.clip(np.round(samples * 2147483647.0), -2147483648, 2147483647).astype("<i4")
    with tempfile.TemporaryDirectory(prefix="gta_debreath_") as td:
        tmp_wav = Path(td) / "cleaned.wav"
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(4)
            wf.setframerate(sr)
            wf.writeframes(pcm32.tobytes())
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(tmp_wav),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-ar",
                str(TARGET_SR),
                "-ac",
                "1",
                str(out_mp3),
            ],
            check=True,
        )


def process_file(src_name: str) -> Dict[str, Any]:
    src = REC_DIR / src_name
    if not src.exists():
        raise FileNotFoundError(f"Arquivo aprimorado não encontrado: {src}")

    dst = REC_DIR / src_name.replace("-aprimorado-v2.mp3", "-aprimorado-v2-limpo.mp3")
    aud = AudioSegment.from_file(str(src))
    if aud.frame_rate != TARGET_SR:
        aud = aud.set_frame_rate(TARGET_SR)
    if aud.channels > 1:
        aud = aud.set_channels(1)

    scale = float(2 ** (8 * aud.sample_width - 1))
    samples = np.array(aud.get_array_of_samples(), dtype=np.float64) / scale

    mute_intervals, dropped_bursts = _detect_mute_intervals(samples, TARGET_SR)
    cleaned = _apply_smooth_gain_gating(samples, TARGET_SR, mute_intervals)
    _export_mono_mp3(cleaned, TARGET_SR, dst)

    out_aud = AudioSegment.from_file(str(dst))
    audible_muted = [m for m in mute_intervals if m[2] > -58.0]
    info = {
        "input": src.name,
        "output": dst.name,
        "orig_duration_s": round(len(aud) / 1000.0, 3),
        "cleaned_duration_s": round(len(out_aud) / 1000.0, 3),
        "orig_max_dBFS": round(aud.max_dBFS, 2),
        "cleaned_max_dBFS": round(out_aud.max_dBFS, 2),
        "dropped_bursts_count": len(dropped_bursts),
        "dropped_bursts": dropped_bursts[:30],
        "muted_gaps_total": len(mute_intervals),
        "muted_gaps_with_noise": len(audible_muted),
        "muted_ms_total": sum(b - a for a, b, _ in mute_intervals),
    }
    print(
        f"✅ {dst.name}: dur={info['orig_duration_s']:.3f}s -> {info['cleaned_duration_s']:.3f}s | "
        f"drops={info['dropped_bursts_count']} | lacunas_limpas={info['muted_gaps_with_noise']}/{info['muted_gaps_total']} "
        f"({info['muted_ms_total']/1000:.2f}s) | max={info['cleaned_max_dBFS']:.2f} dBFS"
    )
    return info


def main() -> None:
    print("🧹 Limpando respirações e estalos de saliva nos 6 áudios aprimorados (Adobe v2)...")
    results = [process_file(fn) for fn in INPUT_FILES]
    report_path = REC_DIR / "gta_ps2_debreath_report.json"
    report_path.write_text(json.dumps({"files": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"📝 Relatório salvo em: {report_path}")


if __name__ == "__main__":
    main()
