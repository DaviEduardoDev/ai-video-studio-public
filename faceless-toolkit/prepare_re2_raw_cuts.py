#!/usr/bin/env python3
"""
prepare_re2_raw_cuts.py — Edição Refinada de Cortes Secos (Sem Tratamento de Áudio)
Episódio #04: Resident Evil 2 (Nintendo 64) + 3 Shorts

Princípios:
  - ZERO filtros destrutivos (sem EQ, de-noise, compressor, normalização ou ganho).
  - Remove gaguejos, thumps sub-graves, cliques de sala e ruídos de ponta.
  - Preserva integralmente fricativas iniciais/finais e vogais curtas (expansão ZCR/RMS).
  - Preenche pausas encurtadas com Room Tone real extraído da própria gravação (-67 dBFS).
  - Crossfades suaves de 15ms nas junções para evitar cliques DC antes do Adobe Podcast Enhance.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "re2_n64"
RAW_WAV = REC_DIR / "narracao_bruta.wav"
TRANSCRIPT_JSON = REC_DIR / "transcript_words.json"
SCRIPT_MD = TOOLKIT_DIR / "roteiros" / "04_resident_evil_2_n64.md"

OUT_WAV = REC_DIR / "re2_n64_narracao_editada.wav"
OUT_MP3 = REC_DIR / "re2_n64_narracao_editada.mp3"
OUT_MAP = REC_DIR / "re2_n64_edit_map.json"

FRAME_MS = 10
ACTIVE_DB = -44.0
TAIL_DB = -56.0
TAIL_ZCR_HZ = 150.0
MERGE_GAP_MS = 450
OCLUSIVE_MERGE_MS = 80
XFADE_MS = 15
PRE_ROLL_MS = 70
POST_ROLL_MS = 75
FIRST_PRE_ROLL_MS = 120
LAST_POST_ROLL_MS = 180

# Amostra pura de room tone na própria gravação (~ -67 dBFS, ZCR neutro, sem respiração/thumps)
ROOM_TONE_RANGE_MS = (687220, 687720)

# Regiões explicitamente descartadas no narracao_bruta.wav (em ms)
BLACKLIST_STATIC_MS: List[Tuple[int, int, str]] = [
    (206400, 207320, "Thump sub-grave 25 Hz + respiração entre 'material único.' e 'Como o jogador'"),
    (325880, 326400, "Thump sub-grave 25 Hz pós 'mesmo assim.'"),
    (665000, 665500, "Estalo/respiração isolada entre 'extras inéditos.' e 'O cartucho ganhou'"),
    (688500, 689350, "Gaguejo vocal 'Tu-' entre 'Resident Evil 0.' e 'O cartucho' (antigo 10:08)"),
    (699690, 700960, "Duplo thump sub-grave 25-75 Hz + ruído pós 'Guest para Nemesis.'"),
    (744350, 745600, "Thump sub-grave 25 Hz + respiração pós 'Red Dead Redemption.'"),
]
RAW_TAIL_CUTOFF_MS = 782400  # Ruído de parada de gravação após 'memória de textura.'

# Regiões explicitamente protegidas contra qualquer corte/amputação (em ms)
WHITELIST_MS: List[Tuple[int, int, str]] = [
    (327100, 327350, "Artigo 'O' + oclusão de 'tamanho' em 'O tamanho do problema assustava.'"),
]

# Metas máximas de duração total da pausa acústica (do fim real da fala i ao início real da fala i+1)
PAUSE_TARGETS_MS = {
    "INTRA_PHRASE": 330,
    "INTER_SENTENCE": 440,
    "INTER_PARAGRAPH": 540,
    "BLOCK_PAUSA": 660,
}

# Cortes exatos auditados dos 3 Shorts (sem efeitos, mantendo pontas limpas e fricativas)
SHORTS_SPECS: List[Dict[str, Any]] = [
    {
        "id": "short1",
        "in_wav": "short1_abertura_e_loop.wav",
        "out_wav": "short1_abertura_e_loop_editado.wav",
        "out_mp3": "short1_abertura_e_loop_editado.mp3",
        "start_ms": 280,
        "end_ms": 7220,
        "note": "Preserva 'S' de 'Só' (0.36s) e 's' final de '2.' (7.08s); remove silêncio inicial e clique 7.66..8.02s",
    },
    {
        "id": "short2",
        "in_wav": "short2_abertura_e_loop.wav",
        "out_wav": "short2_abertura_e_loop_editado.wav",
        "out_mp3": "short2_abertura_e_loop_editado.mp3",
        "start_ms": 520,
        "end_ms": 8120,
        "note": "Remove thump 0.00s e silêncio morto; preserva 'F' de 'Foi' (0.62s) e fim de 'vídeo.' (7.98s); remove ruído 8.46..8.72s",
    },
    {
        "id": "short3",
        "in_wav": "short3_abertura_e_loop.wav",
        "out_wav": "short3_abertura_e_loop_editado.wav",
        "out_mp3": "short3_abertura_e_loop_editado.mp3",
        "start_ms": 910,
        "end_ms": 7900,
        "note": "Remove ruído 0.25s e silêncio inicial; preserva 'T' de 'Tudo' (1.01s), 'ma-tar' (2.61..2.92s) e soltura de '64.' (7.63..7.79s)",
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
        "dois": "2",
        "duas": "2",
        "três": "3",
        "tres": "3",
        "nove": "9",
        "um": "1",
        "uma": "1",
        "zero": "0",
        "guest": "quest",
        "meynink": "manick",
        "hülsbeck": "husebeck",
        "hulsbeck": "husebeck",
        "musyx": "moose",
        "briant": "bryant",
        "fodor": "fodder",
        "n64": "nintendo",
    }
    out = []
    for t in toks:
        out.append(mapping.get(t, t))
    return out


def parse_md_transitions(md_path: Path) -> Tuple[List[Tuple[List[str], List[str]]], List[Tuple[List[str], List[str]]]]:
    """
    Extrai os pares de tokens finais->iniciais que demarcam:
      - block_pausas: transições com [PAUSA] ou mudança de ### BLOCO
      - paragraphs: transições de parágrafo (Locutor: -> Locutor:) sem [PAUSA]/### BLOCO
    """
    lines = md_path.read_text(encoding="utf-8").splitlines()
    block_triggers: List[Tuple[List[str], List[str]]] = []
    para_triggers: List[Tuple[List[str], List[str]]] = []

    last_locutor_tail = ""
    pending_block_pausa = False
    in_body = False

    for line in lines:
        s = line.strip()
        if s.startswith("### 🎙️ BLOCO"):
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
            body = re.sub(r"[*_]", "", body)
            if last_locutor_tail:
                prev_tail = norm_tok(last_locutor_tail)[-7:]
                curr_head = norm_tok(body)[:7]
                if pending_block_pausa:
                    block_triggers.append((prev_tail, curr_head))
                else:
                    para_triggers.append((prev_tail, curr_head))
            last_locutor_tail = body
            pending_block_pausa = False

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


def build_room_tone(raw: AudioSegment, target_ms: int) -> AudioSegment:
    """Constrói exatamente target_ms de room tone real sem degraus digitais."""
    rt_s, rt_e = ROOM_TONE_RANGE_MS
    sample = raw[rt_s:rt_e]
    if sample.max_dBFS >= -55.0:
        raise RuntimeError(
            f"Room tone em {rt_s}..{rt_e}ms excede -55 dBFS (max={sample.max_dBFS:.1f} dBFS)"
        )
    if target_ms <= len(sample):
        return sample[:target_ms]
    out = sample
    while len(out) < target_ms:
        out = out.append(sample, crossfade=20)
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

    # Checa BLOCK_PAUSA primeiro (transições explícitas [PAUSA] ou ### BLOCO no .md)
    for bt_tail_t, bt_head_t in block_triggers:
        ts = tokens_overlap_score(prev_toks[-6:], bt_tail_t[-6:])
        hs = tokens_overlap_score(next_toks[:6], bt_head_t[:6])
        if (ts >= 0.45 and hs >= 0.45) or (ts >= 0.65 and hs >= 0.30) or (hs >= 0.65 and ts >= 0.30):
            return "BLOCK_PAUSA"

    if not is_sentence_end:
        return "INTRA_PHRASE"

    # Checa INTER_PARAGRAPH (mudança de parágrafo Locutor: sem [PAUSA]/BLOCO)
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


def process_long_narration() -> None:
    print("🎙️ [LONGO] Carregando narracao_bruta.wav e metadados...")
    raw = AudioSegment.from_file(str(RAW_WAV))
    len_ms = len(raw)
    blacklist = list(BLACKLIST_STATIC_MS) + [(RAW_TAIL_CUTOFF_MS, len_ms, "Ruído de parada final")]

    transcript = json.loads(TRANSCRIPT_JSON.read_text(encoding="utf-8"))
    words: List[Dict[str, Any]] = []
    for sg in transcript["segments"]:
        for w in sg.get("words", []):
            txt = w["word"].strip()
            if txt:
                words.append(
                    {
                        "word": txt,
                        "start_ms": int(round(w["start"] * 1000)),
                        "end_ms": int(round(w["end"] * 1000)),
                    }
                )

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

    active = ((db > ACTIVE_DB) | in_white) & (~in_black)

    # 1) Extrair runs contíguos iniciais e fundir micro-quebras oclusivas <= 80ms (fora blacklist)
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

    # 2) Filtrar ilhas isoladas que são thumps sub-graves puros (dur <= 220ms, median_zcr < 120 Hz, sem Whisper)
    filtered: List[List[int]] = []
    removed_thumps: List[Tuple[int, int, float]] = []
    for s_ms, e_ms in occl_merged:
        dur = e_ms - s_ms
        i0, i1 = s_ms // FRAME_MS, max(s_ms // FRAME_MS + 1, e_ms // FRAME_MS)
        med_zcr = float(np.median(zcr[i0:i1]))
        has_whisper = any(not (w["end_ms"] <= s_ms - 30 or w["start_ms"] >= e_ms + 30) for w in words)
        in_wl = mask_overlaps(s_ms, e_ms, WHITELIST_MS)
        if not in_wl and not has_whisper and dur <= 220 and med_zcr < 120.0:
            removed_thumps.append((s_ms, e_ms, med_zcr))
            continue
        filtered.append([s_ms, e_ms])

    print(f"   Thumps sub-graves isolados filtrados automaticamente: {len(removed_thumps)}")
    for ts, te, tz in removed_thumps:
        print(f"     - {ts/1000:7.2f}..{te/1000:7.2f}s (dur={te-ts}ms, med_zcr={tz:.0f}Hz)")

    # 3) Unir ilhas separadas por <= 450ms (se não houver blacklist entre elas)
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

    # 4) Expandir bordas com critério fino (db > -56 e zcr > 150) preservando fricativas suaves
    expanded: List[List[int]] = []
    for idx, (s_ms, e_ms) in enumerate(speech_islands):
        i_s = s_ms // FRAME_MS
        i_e = e_ms // FRAME_MS
        steps_left = 0
        while (
            i_s > 0
            and steps_left < 35
            and not in_black[i_s - 1]
            and db[i_s - 1] > TAIL_DB
            and zcr[i_s - 1] > TAIL_ZCR_HZ
        ):
            i_s -= 1
            steps_left += 1
        steps_right = 0
        while (
            i_e < n_frames
            and steps_right < 35
            and not in_black[i_e]
            and db[i_e] > TAIL_DB
            and zcr[i_e] > TAIL_ZCR_HZ
        ):
            i_e += 1
            steps_right += 1
        expanded.append([i_s * FRAME_MS, i_e * FRAME_MS])

    # Resolver eventuais sobreposições pós-expansão e preparar cortes/pausas finais
    # Se duas ilhas expandidas estiverem separadas por gap <= target_pause_ms e SEM blacklist no meio, fundimos!
    segments_to_assemble: List[Dict[str, Any]] = []
    cur_start, cur_end = expanded[0]

    gap_decisions: List[Dict[str, Any]] = []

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
                # Palavra inteira dentro do gap [left_end, right_start]
                mid_w = (ws + we) / 2.0
                if abs(mid_w - left_end) <= abs(right_start - mid_w):
                    p_w.append(w)
                else:
                    n_w.append(w)
        return p_w, n_w

    for idx_ex, (nxt_start, nxt_end) in enumerate(expanded[1:], 1):
        has_bl = mask_overlaps(cur_end, nxt_start, blacklist)
        raw_gap = nxt_start - cur_end

        p_words, n_words = split_words_at_gap(cur_start, cur_end, nxt_start, nxt_end)
        ptype = classify_pause(p_words, n_words, block_triggers, para_triggers)
        target_ms = PAUSE_TARGETS_MS[ptype]

        if not has_bl and raw_gap <= target_ms:
            # Manter contínuo sem corte
            cur_end = max(cur_end, nxt_end)
            continue

        # Precisamos cortar essa pausa e reconstruir exatamente target_ms com Room Tone
        # Determinar teto de saída após cur_end e piso de entrada antes de nxt_start (respeitando blacklist!)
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
        # Compensa os dois crossfades de 15ms (seg -> room_tone e room_tone -> next_seg)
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

    # Último segmento + pré-roll inicial
    if not segments_to_assemble:
        segments_to_assemble.append(
            {
                "raw_start_ms": max(0, cur_start - FIRST_PRE_ROLL_MS),
                "raw_end_ms": min(RAW_TAIL_CUTOFF_MS - 60, cur_end + LAST_POST_ROLL_MS),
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
                "raw_end_ms": min(RAW_TAIL_CUTOFF_MS - 60, cur_end + LAST_POST_ROLL_MS),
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
            # Já houve room_tone + xfade no passo anterior?
            assembled = assembled.append(clip, crossfade=XFADE_MS)
        ed_end = len(assembled) if idx == len(segments_to_assemble) - 1 else len(assembled)

        entry = {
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
        edit_map.append(entry)

        fill_ms = seg.get("room_fill_ms", 0)
        if fill_ms > 0:
            rt = build_room_tone(raw, fill_ms)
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
    OUT_MAP.write_text(
        json.dumps(
            {
                "raw_duration_ms": len_ms,
                "edited_duration_ms": len(assembled),
                "raw_max_dBFS": round(raw.max_dBFS, 3),
                "edited_max_dBFS": round(assembled.max_dBFS, 3),
                "segments": edit_map,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        f"\n✅ [LONGO SALVO] {OUT_MP3.name}: {len(assembled)/1000:.2f}s ({int(len(assembled)//60000)}m{(len(assembled)%60000)/1000:05.2f}s) | "
        f"max={assembled.max_dBFS:.2f} dBFS (raw={raw.max_dBFS:.2f} dBFS)"
    )


def process_shorts() -> None:
    print("\n📱 [SHORTS] Processando aberturas/loops sem efeitos...")
    for sp in SHORTS_SPECS:
        in_path = REC_DIR / sp["in_wav"]
        out_wav = REC_DIR / sp["out_wav"]
        out_mp3 = REC_DIR / sp["out_mp3"]
        raw_s = AudioSegment.from_file(str(in_path))
        cut = raw_s[sp["start_ms"] : sp["end_ms"]].fade_in(15).fade_out(20)
        export_dry_wav_and_mp3(cut, out_wav, out_mp3)
        print(
            f"   ✅ {out_mp3.name}: {len(raw_s)/1000:.3f}s -> {len(cut)/1000:.3f}s | "
            f"max={cut.max_dBFS:.2f} dBFS (raw={raw_s.max_dBFS:.2f} dBFS) | {sp['note']}"
        )


def main() -> None:
    process_long_narration()
    process_shorts()


if __name__ == "__main__":
    main()
