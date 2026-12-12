#!/usr/bin/env python3
"""
prepare_gta_raw_cuts.py — Edição Refinada de Cortes Secos (Sem Tratamento de Áudio)
Episódio #05: GTA San Andreas no PlayStation 2 (32 MB RAM / 4 MB VRAM) + 3 Shorts + 2 TikToks

Princípios (Espelho estrito de `prepare_re2_raw_cuts.py`):
  - ZERO filtros destrutivos (sem EQ, de-noise, compressor, gate, normalização ou ganho).
  - Remove retakes, gaguejos, começos falsos, thumps sub-graves e ruídos de ponta.
  - Preserva integralmente fricativas iniciais/finais e vogais curtas (expansão ZCR/RMS).
  - Preenche pausas encurtadas com Room Tone real extraído da própria gravação (~-76 dBFS).
  - Crossfades suaves de 15ms nas junções para evitar cliques DC antes do Adobe Podcast Enhance v2.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "gta_ps2"
RAW_WAV = REC_DIR / "narracao_bruta.wav"
TRANSCRIPT_JSON = REC_DIR / "transcript_words.json"
SCRIPT_MD = TOOLKIT_DIR / "roteiros" / "05_gta_san_andreas_ps2.md"

OUT_WAV = REC_DIR / "gta_ps2_narracao_editada.wav"
OUT_MP3 = REC_DIR / "gta_ps2_narracao_editada.mp3"
OUT_MAP = REC_DIR / "gta_ps2_edit_map.json"

FRAME_MS = 10
ACTIVE_DB = -54.0
SIBILANT_DB = -61.0
SIBILANT_ZCR_HZ = 1800.0
TAIL_DB = -60.0
TAIL_ZCR_HZ = 250.0
TAIL_SIB_DB = -63.0
TAIL_SIB_ZCR_HZ = 1400.0
MERGE_GAP_MS = 600
PAUSE_CUT_MARGIN_MS = 260
OCLUSIVE_MERGE_MS = 220
XFADE_MS = 15
PRE_ROLL_MS = 160
POST_ROLL_MS = 190
FIRST_PRE_ROLL_MS = 160
LAST_POST_ROLL_MS = 220

# Amostra pura de room tone em `narracao_bruta.wav` (mean=-76.6 dBFS, max=-73.7 dBFS, sem thumps/respiração)
ROOM_TONE_RANGE_MS = (364410, 364910)

# Regiões explicitamente descartadas no `narracao_bruta.wav` (em ms, limites em silêncio verdadeiro < -60 dBFS)
BLACKLIST_STATIC_MS: List[Tuple[int, int, str]] = [
    (76050, 106150, "Retake #1: Take sem 'na locadora' + ruídos 93-105s + 'É este...' antes de 'Quem alugou o jogo na locadora em 2004'"),
    (194150, 194900, "Thump grave de mesa (-33 dBFS, 50 Hz) na pausa entre 'DVD lento.' e 'Para você ter noção'"),
    (288400, 298320, "Retake #2: Falso início 'Enquanto...' (290s) + Take 1 'Enquanto GTA Vice City já tinha estourado discos simples,'"),
    (380460, 382900, "Retake #3: Início falso 'em GTA...' (381.2s) antes de 'Em GTA 3 e Vice City'"),
    (521150, 528800, "Retake #4: Ruídos de cadeira/respiração (521.2-524.3s) + Take 1 'O funil ficava ainda mais apertado' antes do Take 2 limpo (528.9s)"),
    (565250, 571700, "Retake #5: Take 1 incompleto 'O jogo girava poucos moldes... roupas e cores' (565-570s) antes do Take 2 completo (571.8s)"),
    (579200, 589880, "Retake #6: Clique pós-'variada.' (579.3s) + Take 1 'sem nenhuma tela de load?' sem 'demorada' + ruído 589.1s"),
    (750500, 770980, "Retake #7: Take 1 abortado do outro final (751-768s) antes do Take 2 perfeito (771.1s)"),
]
RAW_TAIL_CUTOFF_MS = 788850  # Mantém cauda natural até 788.85s após 'pedir silêncio.' (788.60s)

# Regiões explicitamente protegidas contra qualquer corte/amputação (em ms)
WHITELIST_MS: List[Tuple[int, int, str]] = [
    (22900, 23200, "Conjunção 'e' entre '32 MB de' e '4 MB de memória de vídeo'"),
    (528860, 529200, "Artigo 'O' de 'O funil ficava' (Take 2)"),
    (577150, 577450, "Preposição 'para' de 'para parecer' (Take 2)"),
    (771020, 771350, "Conjunção 'Se' de 'Se você achou insano' (Take 2)"),
]

# Metas máximas de duração total da pausa acústica (do fim real da fala i ao início real da fala i+1)
PAUSE_TARGETS_MS = {
    "INTRA_PHRASE": 380,
    "INTER_SENTENCE": 480,
    "INTER_PARAGRAPH": 580,
    "BLOCK_PAUSA": 680,
}

VERTICAL_MID_PAUSE_MS = 500

# Cortes cirúrgicos em 2 partes ([Part A = Loop] + 500ms Room Tone + [Part B = Abertura])
VERTICAL_SPECS: List[Dict[str, Any]] = [
    {
        "id": "short1",
        "in_wav": "short1_abert_loop.wav",
        "out_wav": "short1_abert_loop_editado.wav",
        "out_mp3": "short1_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (2380, 3410),
        "part_b_ms": (3590, 9300),
        "rt_ms": (3350, 3650),
        "note": "Loop 'E é por isso que' + 500ms RT + Abertura 'os carros repetidos... PlayStation 2.'; remove cliques 1.67s e 9.55s",
    },
    {
        "id": "short2",
        "in_wav": "short2_abert_loop.wav",
        "out_wav": "short2_abert_loop_editado.wav",
        "out_mp3": "short2_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (540, 2720),
        "part_b_ms": (5270, 12100),
        "rt_ms": (4100, 4400),
        "note": "Loop 'Deixando para trás o plano em que' + 500ms RT + Abertura 'GTA San Andreas quase foi dividido... PlayStation 2.'; remove thump 0.03s e clique 12.12s",
    },
    {
        "id": "short3",
        "in_wav": "short3_abert_loop.wav",
        "out_wav": "short3_abert_loop_editado.wav",
        "out_mp3": "short3_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (660, 1720),
        "part_b_ms": (3480, 9365),
        "rt_ms": (3100, 3400),
        "note": "Loop 'Provando que' + 500ms RT + Abertura 'a neblina laranja... bonito.'; remove clique 9.38s",
    },
    {
        "id": "tiktok1",
        "in_wav": "tiktok1_abert_loop.wav",
        "out_wav": "tiktok1_abert_loop_editado.wav",
        "out_mp3": "tiktok1_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (680, 2750),
        "part_b_ms": (4960, 11560),
        "rt_ms": (2950, 3250),
        "note": "Loop 'Porque sem telas de loading,' + 500ms RT + Abertura 'o leitor de DVD do PS2... San Andreas.'",
    },
    {
        "id": "tiktok2",
        "in_wav": "tiktok2_abert_loop.wav",
        "out_wav": "tiktok2_abert_loop_editado.wav",
        "out_mp3": "tiktok2_abert_loop_editado.mp3",
        "part_a_role": "loop",
        "part_b_role": "abertura",
        "part_a_ms": (1460, 4130),
        "part_b_ms": (5550, 11980),
        "rt_ms": (900, 1200),
        "note": "Loop 'E é por causa desses 4 MB que' + 500ms RT + Abertura 'os arranha-céus distantes... bloco gigante.'",
    },
]


def norm_tok(text: str) -> List[str]:
    toks = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", text.lower())
    mapping = {
        "megabytes": "mb",
        "megabyte": "mb",
        "gigabytes": "gb",
        "gigabyte": "gb",
        "kilobytes": "kb",
        "kilobyte": "kb",
        "quilômetros": "km",
        "quilometro": "km",
        "quilometros": "km",
        "dois": "2",
        "duas": "2",
        "três": "3",
        "tres": "3",
        "quatro": "4",
        "cinco": "5",
        "sete": "7",
        "oito": "8",
        "onze": "11",
        "trinta": "30",
        "um": "1",
        "uma": "1",
        "ps2": "playstation",
        "ps1": "playstation",
        "vermeij": "obvermesh",
        "wermich": "obvermesh",
        "vermeige": "obvermesh",
        "vermes": "obvermesh",
        "norte": "north",
        "load": "loading",
        "timeseq": "timecyc",
        "ed": "edram",
        "vram": "ram",
        "verão": "vram",
        "renderware": "handlerware",
        "heaven": "riven",
        "groov": "grove",
        "groove": "grove",
        "infernos": "infernus",
        "naughty": "naury",
        "boogie": "bug",
    }
    return [mapping.get(t, t) for t in toks]


def parse_md_transitions(md_path: Path) -> Tuple[List[Tuple[List[str], List[str]]], List[Tuple[List[str], List[str]]]]:
    """
    Extrai os pares de tokens finais->iniciais que demarcam:
      - block_pausas: transições com [PAUSA] ou mudança de ### 🎙️ PARTE / BLOCO
      - para_triggers: transições de parágrafo (Locutor: -> Locutor:) sem [PAUSA]/PARTE
    """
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
    assert len(para_triggers) > 0, f"Nenhuma transição de parágrafo extraída de {md_path}"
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


def build_room_tone(raw: AudioSegment, target_ms: int, rt_range: Tuple[int, int] = ROOM_TONE_RANGE_MS) -> AudioSegment:
    """Constrói exatamente target_ms de room tone real sem degraus digitais."""
    rt_s, rt_e = rt_range
    sample = raw[rt_s:rt_e]
    if sample.max_dBFS >= -55.0:
        raise RuntimeError(
            f"Room tone em {rt_s}..{rt_e}ms excede -55 dBFS (max={sample.max_dBFS:.1f} dBFS)"
        )
    if target_ms <= len(sample):
        return sample[:target_ms]
    out = sample
    while len(out) < target_ms:
        xf = min(20, max(5, len(sample) // 4))
        out = out.append(sample, crossfade=xf)
    return out[:target_ms]


def mask_overlaps(a_ms: int, b_ms: int, intervals: List[Tuple[int, int, str]]) -> bool:
    return any(not (b_ms <= s or a_ms >= e) for s, e, _ in intervals)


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
    """Exporta WAV PCM seco e MP3 320 kbps 48 kHz mono sem absolutamente nenhum filtro."""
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
    raw = AudioSegment.from_file(str(RAW_WAV))
    len_ms = len(raw)
    blacklist = list(BLACKLIST_STATIC_MS) + [(RAW_TAIL_CUTOFF_MS, len_ms, "Cauda final pós-fala")]

    transcript = json.loads(TRANSCRIPT_JSON.read_text(encoding="utf-8"))
    words: List[Dict[str, Any]] = []
    for sg in transcript["segments"]:
        for w in sg.get("words", []):
            txt = w["word"].strip()
            if not txt:
                continue
            ws_ms = int(round(w["start"] * 1000))
            we_ms = int(round(w["end"] * 1000))
            # Mantém palavras que tenham ao menos uma ponta fora da blacklist (preserva palavras limítrofes de Take 2)
            fully_inside_bl = any(
                bs <= ws_ms and we_ms <= be
                for bs, be, _ in blacklist
            )
            if not fully_inside_bl:
                words.append({"word": txt, "start_ms": ws_ms, "end_ms": we_ms})

    block_triggers, para_triggers = parse_md_transitions(SCRIPT_MD)
    print(f"   Roteiro parseado: {len(block_triggers)} BLOCK_PAUSA + {len(para_triggers)} INTER_PARAGRAPH")
    print(f"   Bruto: {len_ms/1000:.2f}s | {raw.frame_rate}Hz | {raw.channels}ch | max={raw.max_dBFS:.2f} dBFS")

    db, zcr = compute_rms_zcr(raw, FRAME_MS)
    n_frames = len(db)

    in_black = np.zeros(n_frames, dtype=bool)
    for bs, be, _ in blacklist:
        in_black[max(0, bs // FRAME_MS) : min(n_frames, (be + FRAME_MS - 1) // FRAME_MS)] = True

    in_white = np.zeros(n_frames, dtype=bool)
    for ws, we, _ in WHITELIST_MS:
        in_white[max(0, ws // FRAME_MS) : min(n_frames, (we + FRAME_MS - 1) // FRAME_MS)] = True

    is_speech = (db > ACTIVE_DB) | ((db > SIBILANT_DB) & (zcr > SIBILANT_ZCR_HZ))
    active = (is_speech | in_white) & (~in_black)

    # 1) Extrair runs contíguos iniciais e fundir micro-quebras oclusivas <= 220ms (fora blacklist)
    runs: List[List[int]] = []
    in_r = False
    st_i = 0
    for i, val in enumerate(active):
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
        if (
            occl_merged
            and r[0] - occl_merged[-1][1] <= OCLUSIVE_MERGE_MS
            and not mask_overlaps(occl_merged[-1][1], r[0], blacklist)
        ):
            occl_merged[-1][1] = r[1]
        else:
            occl_merged.append(r)

    # 2) Filtrar ilhas isoladas de ruído em pausas (thumps sub-graves ou cliques tênues sem sobreposição Whisper)
    filtered: List[List[int]] = []
    removed_thumps: List[Tuple[int, int, float]] = []
    for s_ms, e_ms in occl_merged:
        dur = e_ms - s_ms
        i0, i1 = s_ms // FRAME_MS, max(s_ms // FRAME_MS + 1, e_ms // FRAME_MS)
        med_zcr = float(np.median(zcr[i0:i1]))
        pk_db = float(np.max(db[i0:i1]))
        has_whisper = any(not (w["end_ms"] <= s_ms - 50 or w["start_ms"] >= e_ms + 50) for w in words)
        in_wl = mask_overlaps(s_ms, e_ms, WHITELIST_MS)
        if not in_wl and not has_whisper and (
            (dur <= 500 and med_zcr < 160.0) or (dur <= 160 and pk_db < -46.5)
        ):
            removed_thumps.append((s_ms, e_ms, med_zcr))
            continue
        filtered.append([s_ms, e_ms])

    print(f"   Thumps sub-graves/ruídos isolados filtrados automaticamente: {len(removed_thumps)}")
    for ts, te, tz in removed_thumps:
        print(f"     - {ts/1000:7.2f}..{te/1000:7.2f}s (dur={te-ts}ms, med_zcr={tz:.0f}Hz)")

    # 3) Unir ilhas separadas por <= MERGE_GAP_MS (se não houver blacklist entre elas)
    speech_islands: List[List[int]] = []
    for r in filtered:
        if (
            speech_islands
            and r[0] - speech_islands[-1][1] <= MERGE_GAP_MS
            and not mask_overlaps(speech_islands[-1][1], r[0], blacklist)
        ):
            speech_islands[-1][1] = r[1]
        else:
            speech_islands.append(r)

    # 4) Expandir bordas com lookahead multi-frame (preserva solturas suaves e sibilantes finais/iniciais)
    expanded: List[List[int]] = []
    for s_ms, e_ms in speech_islands:
        i_s = s_ms // FRAME_MS
        i_e = e_ms // FRAME_MS
        steps_left = 0
        while i_s > 0 and steps_left < 40 and not in_black[i_s - 1]:
            win = range(max(0, i_s - 4), i_s)
            if any(
                not in_black[k]
                and (
                    (db[k] > TAIL_DB and zcr[k] > TAIL_ZCR_HZ)
                    or (db[k] > TAIL_SIB_DB and zcr[k] > TAIL_SIB_ZCR_HZ)
                )
                for k in win
            ):
                i_s -= 1
                steps_left += 1
            else:
                break
        steps_right = 0
        while i_e < n_frames and steps_right < 45 and not in_black[i_e]:
            win = range(i_e, min(n_frames, i_e + 5))
            if any(
                not in_black[k]
                and (
                    (db[k] > TAIL_DB and zcr[k] > TAIL_ZCR_HZ)
                    or (db[k] > TAIL_SIB_DB and zcr[k] > TAIL_SIB_ZCR_HZ)
                )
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
        has_bl = mask_overlaps(cur_end, nxt_start, blacklist)
        raw_gap = nxt_start - cur_end

        p_words, n_words = split_words_at_gap(cur_start, cur_end, nxt_start, nxt_end)
        ptype = classify_pause(p_words, n_words, block_triggers, para_triggers)
        target_ms = PAUSE_TARGETS_MS[ptype]

        if not has_bl and raw_gap <= target_ms + PAUSE_CUT_MARGIN_MS:
            cur_end = max(cur_end, nxt_end)
            continue

        post_limit = nxt_start - max(0, raw_gap // 2)
        pre_limit = cur_end + max(0, raw_gap // 2)
        for bs, be, _ in blacklist:
            if cur_end <= bs < nxt_start:
                post_limit = min(post_limit, bs)
            if cur_end < be <= nxt_start:
                pre_limit = max(pre_limit, be)

        seg_end_ms = min(cur_end + POST_ROLL_MS, max(cur_end, post_limit))
        next_seg_start_ms = max(nxt_start - PRE_ROLL_MS, min(nxt_start, pre_limit))

        post_kept = seg_end_ms - cur_end
        pre_kept = nxt_start - next_seg_start_ms
        room_fill_ms = max(40, target_ms - post_kept - pre_kept + 2 * XFADE_MS)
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
                "had_blacklist": has_bl,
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
                "raw_end_ms": min(RAW_TAIL_CUTOFF_MS, cur_end + LAST_POST_ROLL_MS),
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
                "raw_end_ms": min(RAW_TAIL_CUTOFF_MS, cur_end + LAST_POST_ROLL_MS),
                "speech_start_ms": cur_start,
                "speech_end_ms": cur_end,
                "pause_after_type": "END",
                "room_fill_ms": 0,
                "prev_tail": " ".join(w["word"] for w in words[-5:]),
                "next_head": "",
            }
        )

    # 5) Montagem final usando Room Tone real e crossfades de 15ms
    print(f"\n✂️ [LONGO] Montando {len(segments_to_assemble)} segmentos com Room Tone real ({ROOM_TONE_RANGE_MS[0]/1000:.2f}..{ROOM_TONE_RANGE_MS[1]/1000:.2f}s)...")
    assembled = AudioSegment.empty()
    edit_map: List[Dict[str, Any]] = []

    for idx, seg in enumerate(segments_to_assemble):
        s_ms = seg["raw_start_ms"]
        e_ms = seg["raw_end_ms"]
        clip = raw[s_ms:e_ms]
        ed_start = len(assembled)
        if idx == 0:
            clip = clip.fade_in(XFADE_MS)
            assembled = clip
        else:
            assembled = assembled.append(clip, crossfade=XFADE_MS)
        ed_end = len(assembled)

        edit_map.append(
            {
                "index": idx,
                "raw_start_ms": s_ms,
                "raw_end_ms": e_ms,
                "edited_start_ms": ed_start if idx == 0 else ed_start - XFADE_MS,
                "edited_end_ms": ed_end,
                "pause_after_type": seg["pause_after_type"],
                "pause_raw_ms": seg.get("pause_raw_ms", 0),
                "pause_target_ms": seg.get("pause_target_ms", 0),
                "room_fill_ms": seg.get("room_fill_ms", 0),
                "had_blacklist": seg.get("had_blacklist", False),
                "prev_tail": seg.get("prev_tail", ""),
                "next_head": seg.get("next_head", ""),
            }
        )

        fill_ms = seg.get("room_fill_ms", 0)
        if fill_ms > 0:
            rt = build_room_tone(raw, fill_ms, ROOM_TONE_RANGE_MS)
            assembled = assembled.append(rt, crossfade=XFADE_MS)

        if idx == len(segments_to_assemble) - 1:
            assembled = assembled.fade_out(20)

    print("\n=== TABELA DE PAUSAS REDUZIDAS / BLACKLIST CORRIGIDAS ===")
    for em in edit_map:
        if em["pause_after_type"] != "END":
            bl_tag = " [BLACKLIST]" if em["had_blacklist"] else ""
            mm, ss = divmod(em["edited_end_ms"] / 1000.0, 60)
            print(
                f"  #{em['index']:02d} @ {int(mm):02d}:{ss:05.2f} (raw {em['raw_end_ms']/1000:6.2f}s) "
                f"{em['pause_after_type']:15s} raw={em['pause_raw_ms']:4d}ms -> target={em['pause_target_ms']:3d}ms "
                f"(fill={em['room_fill_ms']:3d}ms){bl_tag} | '{em['prev_tail']}' || '{em['next_head']}'"
            )

    export_dry_wav_and_mp3(assembled, OUT_WAV, OUT_MP3)
    print(
        f"\n✅ [LONGO SALVO] {OUT_MP3.name}: {len(assembled)/1000:.2f}s ({int(len(assembled)//60000)}m{(len(assembled)%60000)/1000:05.2f}s) | "
        f"max={assembled.max_dBFS:.2f} dBFS (raw={raw.max_dBFS:.2f} dBFS)"
    )

    return {
        "raw_duration_ms": len_ms,
        "edited_duration_ms": len(assembled),
        "raw_max_dBFS": round(raw.max_dBFS, 3),
        "edited_max_dBFS": round(assembled.max_dBFS, 3),
        "removed_thumps_count": len(removed_thumps),
        "blacklist_ms": [
            {"start_ms": bs, "end_ms": be, "reason": rsn}
            for bs, be, rsn in BLACKLIST_STATIC_MS
        ],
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

        a0, a1 = sp["part_a_ms"]
        b0, b1 = sp["part_b_ms"]
        part_a = raw_s[a0:a1].fade_in(XFADE_MS)
        rt = build_room_tone(raw_s, VERTICAL_MID_PAUSE_MS, sp["rt_ms"])
        part_b = raw_s[b0:b1]

        joined = part_a.append(rt, crossfade=XFADE_MS).append(part_b, crossfade=XFADE_MS).fade_out(20)

        # Centro exato do vale de room tone no arquivo editado (ponto de split futuro no build_gta_project.py)
        part_a_len = len(part_a) - XFADE_MS
        rt_usable_len = len(rt) - XFADE_MS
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
