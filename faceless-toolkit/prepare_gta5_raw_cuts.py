#!/usr/bin/env python3
"""
prepare_gta5_raw_cuts.py — Decupagem Milimétrica com Silero VAD + Zero-Crossing + Envelope Suave
Episódio #06: GTA V no PS3 (256 MB RAM / 256 MB VRAM) + 3 Shorts + 2 TikToks

Arquitetura sem micro-remendos (zero "furinhos" / zero estalos):
  1. Máscara híbrida de fala: união entre Silero VAD neural (ONNX), energia acústica
     (RMS + ZCR para fricativas/sibilantes) e palavras do Whisper com energia real (> -44 dBFS).
  2. Atenuação contínua suave (-20 dB com rampas cossenoidais de 35 ms, SEM recortar amostras)
     apenas no miolo de pausas reais (>= 260 ms) fora da fala, suavizando "ar puxando".
  3. Encurtamento de pausas longas conforme hierarquia do roteiro com encaixe exatamente em
     zero-crossing (±12 ms) + Room Tone real (~-74.9 dBFS) e crossfades de 25 ms.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "gta5_ps3"
RAW_WAV = REC_DIR / "narracao_bruta.wav"
TRANSCRIPT_JSON = REC_DIR / "transcript_words.json"
SCRIPT_MD = TOOLKIT_DIR / "roteiros" / "06_gta_v_ps3.md"

OUT_WAV = REC_DIR / "gta5_ps3_narracao_editada.wav"
OUT_MP3 = REC_DIR / "gta5_ps3_narracao_editada.mp3"
OUT_MAP = REC_DIR / "gta5_ps3_edit_map.json"

FRAME_MS = 10
ACTIVE_DB = -52.0
SIBILANT_DB = -59.0
SIBILANT_ZCR_HZ = 1800.0
TAIL_DB = -58.0
TAIL_ZCR_HZ = 250.0
TAIL_SIB_DB = -61.0
TAIL_SIB_ZCR_HZ = 1400.0
MERGE_GAP_MS = 480
PAUSE_CUT_MARGIN_MS = 200
OCLUSIVE_MERGE_MS = 220
XFADE_MS = 25
PRE_ROLL_MS = 130
POST_ROLL_MS = 160
FIRST_PRE_ROLL_MS = 140
LAST_POST_ROLL_MS = 200

# Atenuação suave contínua no miolo das pausas (sem recortar nem gerar "furinhos")
PAUSE_ATTENUATION_GAIN = 0.10  # -20 dB
PAUSE_RAMP_MS = 35
PAUSE_MIN_GAP_MS = 260
PAUSE_SPEECH_MARGIN_LEFT_MS = 95
PAUSE_SPEECH_MARGIN_RIGHT_MS = 75

# Amostra natural de room tone em `narracao_bruta.wav` (mean=-74.9 dBFS, max=-71.6 dBFS)
ROOM_TONE_RANGE_MS = (698500, 699000)

PAUSE_TARGETS_MS = {
    "INTRA_PHRASE": 380,
    "INTER_SENTENCE": 480,
    "INTER_PARAGRAPH": 580,
    "BLOCK_PAUSA": 680,
}

VERTICAL_MID_PAUSE_MS = 500

VERTICAL_SPECS: List[Dict[str, Any]] = [
    {
        "id": "short1",
        "in_wav": "short1_abert_loop.wav",
        "out_wav": "short1_abert_loop_editado.wav",
        "out_mp3": "short1_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (550, 1275),
        "part_b_ms": (1275, 7100),
        "rt_source": "short1_abert_loop.wav",
        "rt_ms": (7200, 7500),
        "note": "Loop 'Provando por que' + 500ms RT + Abertura 'muita gente quebrou GTA 5... Rockstar.'",
    },
    {
        "id": "short2",
        "in_wav": "short2_abert_loop.wav",
        "out_wav": "short2_abert_loop_editado.wav",
        "out_mp3": "short2_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (0, 1175),
        "part_b_ms": (1175, 7250),
        "rt_source": "short2_abert_loop.wav",
        "rt_ms": (7250, 7550),
        "note": "Loop 'E é por isso que quando você' + 500ms RT + Abertura 'olha bem na pintura de qualquer carro... faltando ali.'",
    },
    {
        "id": "short3",
        "in_wav": "short3_abert_loop.wav",
        "out_wav": "short3_abert_loop_editado.wav",
        "out_mp3": "short3_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (0, 845),
        "part_b_ms": (845, 7152),
        "rt_source": "short1_abert_loop.wav",
        "rt_ms": (7200, 7500),
        "note": "Loop 'E é por isso que' + 500ms RT + Abertura 'a briga sobre qual console rodava GTA 5 melhor... até hoje.'",
    },
    {
        "id": "tiktok1",
        "in_wav": "tiktok1_abert_loop.wav",
        "out_wav": "tiktok1_abert_loop_editado.wav",
        "out_mp3": "tiktok1_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (0, 825),
        "part_b_ms": (825, 7420),
        "rt_source": "short1_abert_loop.wav",
        "rt_ms": (7200, 7500),
        "note": "Loop 'Mostrando como' + 500ms RT + Abertura 'o PlayStation 3 tinha menos memória... GTA 5 inteiro.'",
    },
    {
        "id": "tiktok2",
        "in_wav": "tiktok2_abert_loop.wav",
        "out_wav": "tiktok2_abert_loop_editado.wav",
        "out_mp3": "tiktok2_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (0, 635),
        "part_b_ms": (635, 7830),
        "rt_source": "short1_abert_loop.wav",
        "rt_ms": (7200, 7500),
        "note": "Loop 'Provando que' + 500ms RT + Abertura 'trocar de personagem em GTA 5... genial de memória.'",
    },
]


def norm_tok(text: str) -> List[str]:
    toks = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", text.lower())
    mapping = {
        "megabytes": "mb",
        "megabyte": "mb",
        "gigabytes": "gb",
        "gigabyte": "gb",
        "dois": "2",
        "duas": "2",
        "três": "3",
        "tres": "3",
        "quatro": "4",
        "cinco": "5",
        "nove": "9",
        "ps3": "playstation",
        "ps4": "playstation",
        "ps2": "playstation",
        "vinerude": "vinewood",
        "reels": "hills",
        "fontre": "foundry",
        "goldridge": "courreges",
        "eidran": "adrian",
        "corbett": "garbut",
        "shope": "chop",
        "euforia": "euphoria",
        "zonios": "oneil",
        "zonio": "oneil",
        "load": "loading",
    }
    return [mapping.get(t, t) for t in toks]


def parse_md_transitions(md_path: Path) -> Tuple[List[Tuple[List[str], List[str]]], List[Tuple[List[str], List[str]]]]:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    block_triggers: List[Tuple[List[str], List[str]]] = []
    para_triggers: List[Tuple[List[str], List[str]]] = []

    last_locutor_tail = ""
    pending_block_pausa = False
    in_body = False

    for line in lines:
        s = line.strip()
        if s.startswith(("### 🎙️ PARTE", "### 🎙️ BLOCO")):
            in_body = True
            pending_block_pausa = True
            continue
        if not in_body:
            continue
        if s.startswith("## 📱 PRODUÇÃO"):
            break
        if s == "[PAUSA]":
            pending_block_pausa = True
            continue
        if s.startswith("Locutor:"):
            body = s[len("Locutor:"):].strip()
            body = re.sub(r"[*_`]", "", body)
            if last_locutor_tail:
                prev_tail = norm_tok(last_locutor_tail)[-7:]
                curr_head = norm_tok(body)[:7]
                if pending_block_pausa:
                    block_triggers.append((prev_tail, curr_head))
                else:
                    para_triggers.append((prev_tail, curr_head))
            last_locutor_tail = body
            pending_block_pausa = False

    assert len(block_triggers) > 0, f"Nenhuma transição [PAUSA]/PARTE extraída de {md_path}"
    return block_triggers, para_triggers


def tokens_overlap_score(tail_a: List[str], tail_b: List[str]) -> float:
    sa, sb = set(tail_a), set(tail_b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, min(len(sa), len(sb)))


def compute_rms_zcr(aud: AudioSegment, frame_ms: int = FRAME_MS) -> Tuple[np.ndarray, np.ndarray]:
    samples = np.array(aud.get_array_of_samples(), dtype=np.float64)
    if aud.channels > 1:
        samples = samples.reshape(-1, aud.channels).mean(axis=1)
    samples /= float(2 ** (8 * aud.sample_width - 1))
    sr = aud.frame_rate
    sps = int(sr * frame_ms / 1000)
    n = len(samples) // sps
    frames = samples[: n * sps].reshape(n, sps)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms)
    zcr = np.mean(np.abs(np.diff(np.sign(frames), axis=1)) > 0, axis=1) * sr / 2.0
    return db, zcr


def snap_ms_to_zero_crossing(samples: np.ndarray, sr: int, target_ms: int, window_ms: int = 12) -> int:
    """Ajusta o ponto de corte (em amostras) para o cruzamento por zero mais próximo."""
    center = int(round(target_ms / 1000.0 * sr))
    radius = int(round(window_ms / 1000.0 * sr))
    lo = max(1, center - radius)
    hi = min(len(samples) - 1, center + radius)
    if hi <= lo:
        return max(0, min(len(samples), center))
    seg = samples[lo : hi + 1]
    crossings = np.where((seg[:-1] <= 0.0) & (seg[1:] >= 0.0) | (seg[:-1] >= 0.0) & (seg[1:] <= 0.0))[0]
    if len(crossings) > 0:
        abs_idx = lo + crossings
        best = abs_idx[int(np.argmin(np.abs(abs_idx - center)))]
        return int(best)
    return int(lo + int(np.argmin(np.abs(seg))))


def extract_speech_array(aud: AudioSegment) -> Tuple[np.ndarray, int]:
    samples = np.array(aud.get_array_of_samples(), dtype=np.float64)
    if aud.channels > 1:
        samples = samples.reshape(-1, aud.channels).mean(axis=1)
    return samples, aud.frame_rate


def array_to_audiosegment(arr: np.ndarray, template: AudioSegment) -> AudioSegment:
    dtype_map = {1: np.int8, 2: np.int16, 4: np.int32}
    if template.sample_width not in dtype_map:
        raise ValueError(f"Unsupported sample_width: {template.sample_width}")
    out_dtype = dtype_map[template.sample_width]
    max_val = float(2 ** (8 * template.sample_width - 1) - 1)
    min_val = -float(2 ** (8 * template.sample_width - 1))
    typed = np.clip(np.round(arr), min_val, max_val).astype(out_dtype)
    return template._spawn(typed.tobytes())


def compute_silero_mask(raw: AudioSegment, n_frames: int) -> np.ndarray:
    raw_16k = raw.set_frame_rate(16000).set_channels(1)
    arr16 = np.array(raw_16k.get_array_of_samples(), dtype=np.float32) / float(2 ** (8 * raw_16k.sample_width - 1))
    opts = VadOptions(
        threshold=0.20,
        neg_threshold=0.10,
        min_speech_duration_ms=60,
        min_silence_duration_ms=220,
        speech_pad_ms=130,
    )
    chunks = get_speech_timestamps(arr16, vad_options=opts, sampling_rate=16000)
    mask = np.zeros(n_frames, dtype=bool)
    for c in chunks:
        i0 = max(0, int(round(c["start"] / 16.0)) // FRAME_MS)
        i1 = min(n_frames, (int(round(c["end"] / 16.0)) + FRAME_MS - 1) // FRAME_MS)
        mask[i0:i1] = True
    return mask


def apply_smooth_pause_attenuation(
    raw: AudioSegment,
    words: List[Dict[str, Any]],
    db: np.ndarray,
    zcr: np.ndarray,
) -> Tuple[AudioSegment, int]:
    """
    Atenua suavemente (-20 dB com rampa cossenoidal de 35 ms, SEM recortar amostras)
    exclusivamente no interior de pausas confirmadas em conjunto por Silero VAD + RMS + Whisper.
    """
    n_frames = len(db)
    silero_mask = compute_silero_mask(raw, n_frames)

    # Proteção extra de fala para ataques suaves e finais consonantais/números
    whisper_active_mask = np.zeros(n_frames, dtype=bool)
    for w in words:
        pre = 50
        post = 550 if re.search(r"\d|PS|RSX|FXAA|HDR|GHz|MB|GB", w["word"], re.I) else 100
        i0 = max(0, (w["start_ms"] - pre) // FRAME_MS)
        i1 = min(n_frames, (w["end_ms"] + post + FRAME_MS - 1) // FRAME_MS)
        for k in range(i0, i1):
            if db[k] > -44.0 or (db[k] > -53.0 and zcr[k] > 1600.0):
                whisper_active_mask[k] = True

    acoustic_speech = (db > -40.0) | ((db > -52.0) & (zcr > 1700.0))
    speech_union = silero_mask | whisper_active_mask | acoustic_speech

    # Fecha micro-buracos <= 180ms dentro de frases (ex: oclusivas 'p', 't', 'k' em 'truque')
    s_runs: List[List[int]] = []
    in_r = False
    st = 0
    for i, val in enumerate(speech_union):
        if val and not in_r:
            st = i
            in_r = True
        elif not val and in_r:
            s_runs.append([st * FRAME_MS, i * FRAME_MS])
            in_r = False
    if in_r:
        s_runs.append([st * FRAME_MS, n_frames * FRAME_MS])

    merged_speech: List[List[int]] = []
    for r in s_runs:
        if merged_speech and r[0] - merged_speech[-1][1] <= 180:
            merged_speech[-1][1] = r[1]
        else:
            merged_speech.append(r)

    samples, sr = extract_speech_array(raw)
    n_samp = len(samples)
    gain = np.ones(n_samp, dtype=np.float64)
    ramp_samp = int(round(PAUSE_RAMP_MS / 1000.0 * sr))

    attenuated_count = 0
    for idx in range(len(merged_speech) - 1):
        gap_s = merged_speech[idx][1]
        gap_e = merged_speech[idx + 1][0]
        if gap_e - gap_s < PAUSE_MIN_GAP_MS:
            continue
        att_s = gap_s + PAUSE_SPEECH_MARGIN_LEFT_MS
        att_e = gap_e - PAUSE_SPEECH_MARGIN_RIGHT_MS
        if att_e - att_s < 80:
            continue
        s_idx = max(0, int(round(att_s / 1000.0 * sr)))
        e_idx = min(n_samp, int(round(att_e / 1000.0 * sr)))
        span = e_idx - s_idx
        fade = min(ramp_samp, span // 3)
        if fade <= 4:
            continue
        t = np.linspace(0.0, np.pi, fade, endpoint=True)
        ramp_dn = 1.0 - (1.0 - PAUSE_ATTENUATION_GAIN) * (0.5 * (1.0 - np.cos(t)))
        ramp_up = PAUSE_ATTENUATION_GAIN + (1.0 - PAUSE_ATTENUATION_GAIN) * (0.5 * (1.0 - np.cos(t)))
        gain[s_idx : s_idx + fade] = np.minimum(gain[s_idx : s_idx + fade], ramp_dn)
        if s_idx + fade < e_idx - fade:
            gain[s_idx + fade : e_idx - fade] = PAUSE_ATTENUATION_GAIN
        gain[e_idx - fade : e_idx] = np.minimum(gain[e_idx - fade : e_idx], ramp_up)
        attenuated_count += 1

    return array_to_audiosegment(samples * gain, raw), attenuated_count


def build_room_tone_array(raw: AudioSegment, target_samples: int, rt_range: Tuple[int, int] = ROOM_TONE_RANGE_MS) -> np.ndarray:
    rt_s, rt_e = rt_range
    sample_seg = raw[rt_s:rt_e]
    if sample_seg.max_dBFS >= -55.0:
        raise RuntimeError(f"Room tone em {rt_s}..{rt_e}ms excede -55 dBFS (max={sample_seg.max_dBFS:.1f} dBFS)")
    rt_arr, sr = extract_speech_array(sample_seg)
    if target_samples <= len(rt_arr):
        return rt_arr[:target_samples]
    xf = min(int(round(0.020 * sr)), len(rt_arr) // 4)
    out = rt_arr.copy()
    while len(out) < target_samples:
        fade_out = np.linspace(1.0, 0.0, xf)
        fade_in = np.linspace(0.0, 1.0, xf)
        blended = out[-xf:] * fade_out + rt_arr[:xf] * fade_in
        out = np.concatenate([out[:-xf], blended, rt_arr[xf:]])
    return out[:target_samples]


def crossfade_concat_arrays(a: np.ndarray, b: np.ndarray, xf_samples: int) -> np.ndarray:
    xf = min(xf_samples, len(a) // 3, len(b) // 3)
    if xf <= 0:
        return np.concatenate([a, b])
    t = np.linspace(0.0, np.pi, xf, endpoint=True)
    w_in = 0.5 * (1.0 - np.cos(t))
    w_out = 1.0 - w_in
    overlap = a[-xf:] * w_out + b[:xf] * w_in
    return np.concatenate([a[:-xf], overlap, b[xf:]])


def build_room_tone(raw: AudioSegment, target_ms: int, rt_range: Tuple[int, int] = ROOM_TONE_RANGE_MS) -> AudioSegment:
    sr = raw.frame_rate
    arr = build_room_tone_array(raw, int(round(target_ms / 1000.0 * sr)), rt_range)
    return array_to_audiosegment(arr, raw)


def classify_pause(
    prev_words: List[Dict[str, Any]],
    next_words: List[Dict[str, Any]],
    block_triggers: List[Tuple[List[str], List[str]]],
    para_triggers: List[Tuple[List[str], List[str]]],
) -> str:
    if not prev_words or not next_words:
        return "INTER_SENTENCE"

    last_word_raw = prev_words[-1]["word"].strip()
    is_sentence_end = bool(re.search(r"[.!?]$", last_word_raw))

    prev_toks = norm_tok(" ".join(w["word"] for w in prev_words[-8:]))
    next_toks = norm_tok(" ".join(w["word"] for w in next_words[:8]))

    for bt_tail_t, bt_head_t in block_triggers:
        ts = tokens_overlap_score(prev_toks[-6:], bt_tail_t[-6:])
        hs = tokens_overlap_score(next_toks[:6], bt_head_t[:6])
        if (ts >= 0.45 and hs >= 0.45) or (ts >= 0.65 and hs >= 0.30) or (hs >= 0.65 and ts >= 0.30):
            return "BLOCK_PAUSA"

    if not is_sentence_end:
        return "INTRA_PHRASE"

    for pt_tail_t, pt_head_t in para_triggers:
        ts = tokens_overlap_score(prev_toks[-6:], pt_tail_t[-6:])
        hs = tokens_overlap_score(next_toks[:6], pt_head_t[:6])
        if (ts >= 0.45 and hs >= 0.45) or (ts >= 0.65 and hs >= 0.30) or (hs >= 0.65 and ts >= 0.30) or (hs >= 0.70 and len(next_toks) >= 5):
            return "INTER_PARAGRAPH"

    return "INTER_SENTENCE"


def export_dry_wav_and_mp3(seg: AudioSegment, wav_path: Path, mp3_path: Path) -> None:
    seg.export(str(wav_path), format="wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(wav_path),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "320k",
            "-ar",
            "48000",
            "-ac",
            "1",
            str(mp3_path),
        ],
        check=True,
    )


def process_long_narration() -> Dict[str, Any]:
    print("🎙️ [LONGO] Carregando narracao_bruta.wav e metadados...")
    raw_orig = AudioSegment.from_file(str(RAW_WAV))
    len_ms = len(raw_orig)

    transcript = json.loads(TRANSCRIPT_JSON.read_text(encoding="utf-8"))
    words: List[Dict[str, Any]] = []
    for sg in transcript["segments"]:
        for w in sg.get("words", []):
            txt = w["word"].strip()
            if not txt:
                continue
            words.append({
                "word": txt,
                "start_ms": int(round(w["start"] * 1000)),
                "end_ms": int(round(w["end"] * 1000)),
            })

    block_triggers, para_triggers = parse_md_transitions(SCRIPT_MD)
    print(f"   Roteiro parseado: {len(block_triggers)} BLOCK_PAUSA + {len(para_triggers)} INTER_PARAGRAPH")
    print(f"   Bruto: {len_ms/1000:.2f}s | {raw_orig.frame_rate}Hz | {raw_orig.channels}ch | max={raw_orig.max_dBFS:.2f} dBFS")

    db, zcr = compute_rms_zcr(raw_orig, FRAME_MS)
    n_frames = len(db)

    # Passo 1: Atenuação contínua suave (-20 dB com rampa de 35 ms) apenas no miolo de pausas Silero+RMS+Whisper
    raw, attenuated_pauses = apply_smooth_pause_attenuation(raw_orig, words, db, zcr)
    print(f"   Pausas suavizadas com rampa contínua (-20 dB, 35 ms, zero remendos): {attenuated_pauses}")

    # Passo 2: Detectar ilhas de fala após suavização das pausas para cortes limpos em zero-crossing
    db2, zcr2 = compute_rms_zcr(raw, FRAME_MS)
    is_speech = (db2 > ACTIVE_DB) | ((db2 > SIBILANT_DB) & (zcr2 > SIBILANT_ZCR_HZ))

    runs: List[List[int]] = []
    in_r = False
    st_i = 0
    for i, val in enumerate(is_speech):
        if val and not in_r:
            st_i = i
            in_r = True
        elif not val and in_r:
            runs.append([st_i * FRAME_MS, i * FRAME_MS])
            in_r = False
    if in_r:
        runs.append([st_i * FRAME_MS, n_frames * FRAME_MS])

    occl_merged: List[List[int]] = []
    for r in runs:
        if occl_merged and r[0] - occl_merged[-1][1] <= OCLUSIVE_MERGE_MS:
            occl_merged[-1][1] = r[1]
        else:
            occl_merged.append(r)

    filtered: List[List[int]] = []
    removed_thumps: List[Tuple[int, int, float]] = []
    for s_ms, e_ms in occl_merged:
        dur = e_ms - s_ms
        i0, i1 = s_ms // FRAME_MS, max(s_ms // FRAME_MS + 1, e_ms // FRAME_MS)
        med_zcr = float(np.median(zcr2[i0:i1]))
        pk_db = float(np.max(db2[i0:i1]))
        has_whisper = any(not (w["end_ms"] <= s_ms - 50 or w["start_ms"] >= e_ms + 50) for w in words)
        if not has_whisper and ((dur <= 500 and med_zcr < 160.0) or (dur <= 160 and pk_db < -46.5)):
            removed_thumps.append((s_ms, e_ms, med_zcr))
            continue
        filtered.append([s_ms, e_ms])

    print(f"   Thumps sub-graves/ruídos isolados filtrados: {len(removed_thumps)}")

    speech_islands: List[List[int]] = []
    for r in filtered:
        if speech_islands and r[0] - speech_islands[-1][1] <= MERGE_GAP_MS:
            speech_islands[-1][1] = r[1]
        else:
            speech_islands.append(r)

    expanded: List[List[int]] = []
    for s_ms, e_ms in speech_islands:
        i_s = s_ms // FRAME_MS
        i_e = e_ms // FRAME_MS
        steps_left = 0
        while i_s > 0 and steps_left < 40:
            win = range(max(0, i_s - 4), i_s)
            if any(
                (db2[k] > TAIL_DB and zcr2[k] > TAIL_ZCR_HZ)
                or (db2[k] > TAIL_SIB_DB and zcr2[k] > TAIL_SIB_ZCR_HZ)
                for k in win
            ):
                i_s -= 1
                steps_left += 1
            else:
                break
        steps_right = 0
        while i_e < n_frames and steps_right < 45:
            win = range(i_e, min(n_frames, i_e + 5))
            if any(
                (db2[k] > TAIL_DB and zcr2[k] > TAIL_ZCR_HZ)
                or (db2[k] > TAIL_SIB_DB and zcr2[k] > TAIL_SIB_ZCR_HZ)
                for k in win
            ):
                i_e += 1
                steps_right += 1
            else:
                break
        expanded.append([i_s * FRAME_MS, i_e * FRAME_MS])

    segments_to_assemble: List[Dict[str, Any]] = []
    cur_start, cur_end = expanded[0]

    def split_words_at_gap(
        left_start: int, left_end: int, right_start: int, right_end: int
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        p_w: List[Dict[str, Any]] = []
        n_w: List[Dict[str, Any]] = []
        for w in words:
            ws, we = w["start_ms"], w["end_ms"]
            if we < left_start or ws > right_end:
                continue
            ov_l = max(0, min(we, left_end) - max(ws, left_start))
            ov_r = max(0, min(we, right_end) - max(ws, right_start))
            if ov_l > ov_r:
                p_w.append(w)
            elif ov_r > ov_l:
                n_w.append(w)
            elif ov_l > 0 and ov_r > 0:
                p_w.append(w)
            else:
                mid_w = (ws + we) / 2.0
                if abs(mid_w - left_end) <= abs(right_start - mid_w):
                    p_w.append(w)
                else:
                    n_w.append(w)
        return p_w, n_w

    for nxt_start, nxt_end in expanded[1:]:
        raw_gap = nxt_start - cur_end
        p_words, n_words = split_words_at_gap(cur_start, cur_end, nxt_start, nxt_end)
        ptype = classify_pause(p_words, n_words, block_triggers, para_triggers)
        target_ms = PAUSE_TARGETS_MS[ptype]

        if raw_gap <= target_ms + PAUSE_CUT_MARGIN_MS:
            cur_end = max(cur_end, nxt_end)
            continue

        post_limit = nxt_start - max(0, raw_gap // 2)
        pre_limit = cur_end + max(0, raw_gap // 2)
        seg_end_ms = min(cur_end + POST_ROLL_MS, max(cur_end, post_limit))
        next_seg_start_ms = max(nxt_start - PRE_ROLL_MS, min(nxt_start, pre_limit))

        post_kept = seg_end_ms - cur_end
        pre_kept = nxt_start - next_seg_start_ms
        room_fill_ms = max(60, target_ms - post_kept - pre_kept + 2 * XFADE_MS)
        resulting_gap = post_kept + room_fill_ms + pre_kept - 2 * XFADE_MS

        segments_to_assemble.append(
            {
                "raw_start_ms": cur_start,
                "raw_end_ms": seg_end_ms,
                "speech_start_ms": cur_start,
                "speech_end_ms": cur_end,
                "pause_after_type": ptype,
                "pause_target_ms": target_ms,
                "pause_raw_ms": raw_gap,
                "had_blacklist": False,
                "room_fill_ms": room_fill_ms,
                "resulting_gap_ms": resulting_gap,
                "prev_tail": " ".join(w["word"] for w in p_words[-5:]),
                "next_head": " ".join(w["word"] for w in n_words[:5]),
            }
        )
        cur_start, cur_end = next_seg_start_ms, nxt_end

    if not segments_to_assemble:
        segments_to_assemble.append(
            {
                "raw_start_ms": max(0, cur_start - FIRST_PRE_ROLL_MS),
                "raw_end_ms": min(len_ms, cur_end + LAST_POST_ROLL_MS),
                "speech_start_ms": cur_start,
                "speech_end_ms": cur_end,
                "pause_after_type": "END",
                "room_fill_ms": 0,
            }
        )
    else:
        segments_to_assemble[0]["raw_start_ms"] = max(0, segments_to_assemble[0]["speech_start_ms"] - FIRST_PRE_ROLL_MS)
        segments_to_assemble.append(
            {
                "raw_start_ms": cur_start,
                "raw_end_ms": min(len_ms, cur_end + LAST_POST_ROLL_MS),
                "speech_start_ms": cur_start,
                "speech_end_ms": cur_end,
                "pause_after_type": "END",
                "room_fill_ms": 0,
                "prev_tail": " ".join(w["word"] for w in words[-5:]),
                "next_head": "",
            }
        )

    print(f"\n✂️ [LONGO] Montando {len(segments_to_assemble)} segmentos em zero-crossing + Room Tone ({ROOM_TONE_RANGE_MS[0]/1000:.2f}..{ROOM_TONE_RANGE_MS[1]/1000:.2f}s)...")
    raw_arr, sr = extract_speech_array(raw)
    xf_samples = int(round(XFADE_MS / 1000.0 * sr))
    assembled_arr = np.empty(0, dtype=np.float64)
    edit_map: List[Dict[str, Any]] = []

    for idx, seg in enumerate(segments_to_assemble):
        s_idx = snap_ms_to_zero_crossing(raw_arr, sr, seg["raw_start_ms"], window_ms=12)
        e_idx = snap_ms_to_zero_crossing(raw_arr, sr, seg["raw_end_ms"], window_ms=12)
        clip_arr = raw_arr[s_idx:e_idx].copy()

        if idx == 0:
            fi = min(xf_samples, len(clip_arr) // 4)
            if fi > 0:
                t = np.linspace(0.0, np.pi, fi, endpoint=True)
                clip_arr[:fi] *= 0.5 * (1.0 - np.cos(t))
            ed_start_ms = 0
            assembled_arr = clip_arr
        else:
            ed_start_ms = int(round((len(assembled_arr) - xf_samples) / sr * 1000.0))
            assembled_arr = crossfade_concat_arrays(assembled_arr, clip_arr, xf_samples)

        ed_end_ms = int(round(len(assembled_arr) / sr * 1000.0))
        edit_map.append(
            {
                "index": idx,
                "raw_start_ms": int(round(s_idx / sr * 1000.0)),
                "raw_end_ms": int(round(e_idx / sr * 1000.0)),
                "edited_start_ms": ed_start_ms,
                "edited_end_ms": ed_end_ms,
                "pause_after_type": seg["pause_after_type"],
                "pause_raw_ms": seg.get("pause_raw_ms", 0),
                "pause_target_ms": seg.get("pause_target_ms", 0),
                "room_fill_ms": seg.get("room_fill_ms", 0),
                "had_blacklist": False,
                "prev_tail": seg.get("prev_tail", ""),
                "next_head": seg.get("next_head", ""),
            }
        )

        fill_ms = seg.get("room_fill_ms", 0)
        if fill_ms > 0:
            rt_arr = build_room_tone_array(raw, int(round(fill_ms / 1000.0 * sr)), ROOM_TONE_RANGE_MS)
            assembled_arr = crossfade_concat_arrays(assembled_arr, rt_arr, xf_samples)

        if idx == len(segments_to_assemble) - 1:
            fo = min(int(round(0.020 * sr)), len(assembled_arr) // 4)
            if fo > 0:
                t = np.linspace(0.0, np.pi, fo, endpoint=True)
                assembled_arr[-fo:] *= 0.5 * (1.0 + np.cos(t))

    assembled = array_to_audiosegment(assembled_arr, raw)

    print("\n=== TABELA DE PAUSAS REDUZIDAS ===")
    for em in edit_map:
        if em["pause_after_type"] != "END":
            mm, ss = divmod(em["edited_end_ms"] / 1000.0, 60)
            print(
                f"  #{em['index']:02d} @ {int(mm):02d}:{ss:05.2f} (raw {em['raw_end_ms']/1000:6.2f}s) "
                f"{em['pause_after_type']:15s} raw={em['pause_raw_ms']:4d}ms -> target={em['pause_target_ms']:3d}ms "
                f"(fill={em['room_fill_ms']:3d}ms) | '{em['prev_tail']}' || '{em['next_head']}'"
            )

    export_dry_wav_and_mp3(assembled, OUT_WAV, OUT_MP3)
    print(
        f"\n✅ [LONGO SALVO] {OUT_MP3.name}: {len(assembled)/1000:.2f}s ({int(len(assembled)//60000)}m{(len(assembled)%60000)/1000:05.2f}s) | "
        f"max={assembled.max_dBFS:.2f} dBFS (raw={raw_orig.max_dBFS:.2f} dBFS)"
    )

    return {
        "raw_duration_ms": len_ms,
        "edited_duration_ms": len(assembled),
        "raw_max_dBFS": round(raw_orig.max_dBFS, 3),
        "edited_max_dBFS": round(assembled.max_dBFS, 3),
        "removed_thumps_count": len(removed_thumps),
        "attenuated_pauses_count": attenuated_pauses,
        "blacklist_ms": [],
        "segments": edit_map,
    }


def process_verticals() -> List[Dict[str, Any]]:
    print("\n📱 [SHORTS & TIKTOKS] Processando 5 aberturas/loops em 2 partes com Room Tone (sem efeitos)...")
    vertical_meta: List[Dict[str, Any]] = []
    for sp in VERTICAL_SPECS:
        in_path = REC_DIR / sp["in_wav"]
        out_wav = REC_DIR / sp["out_wav"]
        out_mp3 = REC_DIR / sp["out_mp3"]
        raw_s = AudioSegment.from_file(str(in_path))
        rt_src = AudioSegment.from_file(str(REC_DIR / sp["rt_source"]))

        a0, a1 = sp["part_a_ms"]
        b0, b1 = sp["part_b_ms"]
        part_a = raw_s[a0:a1].fade_in(15)
        rt = build_room_tone(rt_src, VERTICAL_MID_PAUSE_MS, sp["rt_ms"])
        part_b = raw_s[b0:b1]

        joined = part_a.append(rt, crossfade=15).append(part_b, crossfade=15).fade_out(20)

        part_a_len = len(part_a) - 15
        rt_usable_len = len(rt) - 15
        valley_start_ms = part_a_len + 40
        valley_end_ms = part_a_len + rt_usable_len - 40
        split_valley_ms = (valley_start_ms + valley_end_ms) // 2
        valley_db = joined[valley_start_ms:valley_end_ms].max_dBFS

        if valley_db >= -55.0:
            raise RuntimeError(
                f"Vale intermediário em {out_mp3.name} ({valley_start_ms}..{valley_end_ms}ms) acima de -55 dBFS: {valley_db:.1f} dBFS"
            )

        export_dry_wav_and_mp3(joined, out_wav, out_mp3)
        print(
            f"   ✅ {out_mp3.name}: {len(raw_s)/1000:.3f}s -> {len(joined)/1000:.3f}s | "
            f"split_valley={split_valley_ms}ms (max={valley_db:.1f} dBFS) | "
            f"max={joined.max_dBFS:.2f} dBFS (raw={raw_s.max_dBFS:.2f} dBFS)"
        )
        vertical_meta.append(
            {
                "id": sp["id"],
                "in_wav": sp["in_wav"],
                "out_wav": sp["out_wav"],
                "out_mp3": sp["out_mp3"],
                "part_a_role": sp["part_a_role"],
                "part_b_role": sp["part_b_role"],
                "raw_part_a_ms": [a0, a1],
                "raw_part_b_ms": [b0, b1],
                "mid_pause_ms": VERTICAL_MID_PAUSE_MS,
                "split_valley_ms": split_valley_ms,
                "valley_window_ms": [valley_start_ms, valley_end_ms],
                "valley_max_dBFS": round(valley_db, 2),
                "raw_duration_ms": len(raw_s),
                "edited_duration_ms": len(joined),
                "raw_max_dBFS": round(raw_s.max_dBFS, 3),
                "edited_max_dBFS": round(joined.max_dBFS, 3),
                "note": sp["note"],
            }
        )
    return vertical_meta


def main() -> None:
    long_meta = process_long_narration()
    vertical_meta = process_verticals()
    OUT_MAP.write_text(
        json.dumps(
            {
                **long_meta,
                "verticals": vertical_meta,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n📝 Mapa completo salvo em: {OUT_MAP}")


if __name__ == "__main__":
    main()
