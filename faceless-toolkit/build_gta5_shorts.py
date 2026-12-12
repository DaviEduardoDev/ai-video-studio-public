#!/usr/bin/env python3
"""
build_gta5_shorts.py — Versão Refinada dos 5 Cortes Verticais 9:16 de GTA V PS3
Canal: Bear Pixel BR | Episódio #06

Refinamentos de áudio e cena:
  1. Corte exato nos limites reais dos vales (zero palavras mordidas ou ecos iniciais como 'Porque'/'Eu').
  2. Trim automático de silêncio nas pontas de cada bloco + compactação de pausas internas (> 280 ms -> 200 ms)
     com crossfade suave de 15 ms (sem vácuos digitais).
  3. Respiro final compacto (6 frames = 0.20s) para loop sem costura entre fechamento e abertura.
  4. Ritmo visual ágil (2.4s–4.6s por cena, 11–18 cenas únicas por vídeo, zero repetição de background_video)
     e SFX sincronizados exatamente com frames-âncora das palavras e entradas de diagramas.
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from faster_whisper import WhisperModel
from pydub import AudioSegment

from build_gta_project import (
    SHORT_ATEMPO,
    TIKTOK_ATEMPO,
    _find_short_word_frame,
    _resolve_anchored_short_scenes,
    build_short_scenes,
)
from prepare_gta5_pacing import GTA5_WHISPER_PROMPT, clean_gta5_words
from prepare_gta_pacing import FPS, TARGET_LRA, TARGET_LUFS, TARGET_TP, ffprobe_duration, loudnorm_two_pass_to_wav

# Loop turnaround justo (0.20s) para emendar o fechamento direto na abertura
SHORT_LOOP_END_FRAMES = 6


def _trim_silence_edges(seg: AudioSegment, thresh_db: float = -46.0, pad_ms: int = 35) -> AudioSegment:
    """Remove excesso de silêncio nas extremidades mantendo `pad_ms` natural."""
    arr = np.array(seg.get_array_of_samples(), dtype=np.float64)
    if seg.channels > 1:
        arr = arr.reshape(-1, seg.channels).mean(axis=1)
    arr /= float(2 ** (8 * seg.sample_width - 1))
    sps = int(seg.frame_rate * 10 / 1000)
    n = len(arr) // sps
    if n == 0:
        return seg
    fr = arr[: n * sps].reshape(n, sps)
    db = 20.0 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-12)
    act = np.where(db > thresh_db)[0]
    if len(act) == 0:
        return seg
    s_ms = max(0, int(act[0]) * 10 - pad_ms)
    e_ms = min(len(seg), int(act[-1] + 1) * 10 + pad_ms)
    return seg[s_ms:e_ms]


def _tighten_internal_pauses(seg: AudioSegment, max_pause_ms: int = 270, target_pause_ms: int = 190) -> AudioSegment:
    """Encurta pausas internas longas (> max_pause_ms) para ritmo dinâmico de Shorts/TikTok."""
    arr = np.array(seg.get_array_of_samples(), dtype=np.float64)
    if seg.channels > 1:
        arr = arr.reshape(-1, seg.channels).mean(axis=1)
    arr /= float(2 ** (8 * seg.sample_width - 1))
    sps = int(seg.frame_rate * 10 / 1000)
    n = len(arr) // sps
    if n < 10:
        return seg
    fr = arr[: n * sps].reshape(n, sps)
    db = 20.0 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-12)
    sil = db < -48.0

    gaps: List[Tuple[int, int]] = []
    in_g = False
    gs = 0
    for i, val in enumerate(sil):
        if val and not in_g:
            gs = i
            in_g = True
        elif not val and in_g:
            dur = (i - gs) * 10
            if gs > 2 and i < n - 2 and dur > max_pause_ms:
                gaps.append((gs * 10, i * 10))
            in_g = False

    if not gaps:
        return seg

    out = AudioSegment.empty()
    cursor = 0
    for g0, g1 in gaps:
        keep_half = target_pause_ms // 2
        cut_s = min(g1, g0 + keep_half)
        cut_e = max(cut_s, g1 - keep_half)
        if cut_e - cut_s < 40:
            continue
        left_chunk = seg[cursor:cut_s]
        if len(out) == 0:
            out = left_chunk
        else:
            out = out.append(left_chunk, crossfade=15)
        cursor = cut_e

    tail_chunk = seg[cursor:]
    if len(out) == 0:
        return seg
    if len(tail_chunk) > 20:
        out = out.append(tail_chunk, crossfade=15)
    else:
        out += tail_chunk
    return out


def _assemble_refined_short_audio(
    parts: List[Tuple[AudioSegment, int, int, int]],
    out_mp3: Path,
    atempo: float,
) -> float:
    """
    Junta [Abertura] + [Miolo] + [Loop] com crossfades suaves e aparo de pontas,
    compacta pausas longas (>270ms -> 190ms) e aplica `atempo`.
    """
    joined = AudioSegment.empty()
    for idx, (seg_aud, s_ms, e_ms, gap_ms) in enumerate(parts):
        piece = seg_aud[max(0, s_ms) : min(len(seg_aud), e_ms)]
        piece = _trim_silence_edges(piece, thresh_db=-46.0, pad_ms=30 if idx == 0 else 40)
        if idx == 0:
            joined = piece
        elif gap_ms > 0:
            bridge = (
                AudioSegment.silent(duration=gap_ms, frame_rate=piece.frame_rate)
                .set_channels(piece.channels)
                .set_sample_width(piece.sample_width)
            )
            joined = joined.append(bridge, crossfade=10).append(piece, crossfade=10)
        else:
            joined = joined.append(piece, crossfade=10)

    joined = _tighten_internal_pauses(joined, max_pause_ms=270, target_pause_ms=190)
    if len(joined) > 40:
        joined = joined.fade_in(8).fade_out(10)

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gta5_short_ref_") as tmpdir:
        tmp = Path(tmpdir)
        raw_wav = tmp / "short_1x.wav"
        joined.export(raw_wav, format="wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_wav),
                "-af", f"atempo={atempo:.4f},aformat=sample_rates=48000:channel_layouts=stereo",
                "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                str(out_mp3),
            ],
            check=True,
        )
    return ffprobe_duration(out_mp3)


def _transcribe_gta5_short_words(mp3_path: Path, model: WhisperModel) -> List[Dict[str, Any]]:
    raw_segs, _ = model.transcribe(
        str(mp3_path),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt=GTA5_WHISPER_PROMPT,
    )
    raw_words: List[Dict[str, Any]] = []
    for seg in raw_segs:
        for w in (seg.words or []):
            if w.word.strip():
                raw_words.append({
                    "word": w.word.strip(),
                    "start": float(w.start),
                    "end": float(w.end),
                })
    cleaned = clean_gta5_words(raw_words)
    aud = AudioSegment.from_file(str(mp3_path))
    while len(cleaned) > 1:
        last = cleaned[-1]
        s_ms = max(0, int(float(last["start"]) * 1000))
        e_ms = min(len(aud), max(s_ms + 15, int(float(last["end"]) * 1000)))
        if (e_ms - s_ms) <= 400 and aud[s_ms:e_ms].dBFS < -48.0:
            cleaned.pop()
        else:
            break

    mapped: List[Dict[str, Any]] = []
    for idx, w in enumerate(cleaned):
        word_text = w["word"]
        if (idx == 0 or (mapped and mapped[-1]["word"].endswith((".", "!", "?")))) and word_text[:1].islower():
            word_text = word_text[0].upper() + word_text[1:]
        sf = max(0, round(float(w["start"]) * FPS))
        ef = max(sf + 1, round(float(w["end"]) * FPS))
        mapped.append({
            "word": word_text,
            "start_frame": sf,
            "end_frame": ef,
        })
    return mapped


def _find_word_exact(words: List[Dict[str, Any]], token: str, after: int = 0) -> int | None:
    target = token.lower().strip(".,!?;:")
    for w in words:
        sf = int(w["start_frame"])
        clean = str(w["word"]).lower().strip(".,!?;:")
        if sf >= after and clean == target:
            return sf
    return None


def _resolve_tight_short_scenes(
    scene_specs: List[Dict[str, Any]],
    total_frames: int,
    min_frames: int = 42,
    min_last_frames: int = 24,
) -> List[Dict[str, Any]]:
    resolved: List[Dict[str, Any]] = []
    prev_end = 0
    n = len(scene_specs)
    for idx, s in enumerate(scene_specs):
        rem_after = n - 1 - idx
        if rem_after == 0:
            end_f = total_frames
        else:
            raw_end = int(s["end_frame"])
            min_end = prev_end + min_frames
            tail_reserve = (rem_after - 1) * min_frames + min_last_frames
            max_end = total_frames - tail_reserve
            end_f = max(min_end, min(max_end, raw_end))
            src_name = Path(s["src"]).name
            if src_name.startswith("hf_diagram_") and end_f - prev_end > 192:
                end_f = prev_end + 190
        item = {k: v for k, v in s.items()}
        item["end_frame"] = end_f
        resolved.append(item)
        prev_end = end_f
    return resolved


def _enforce_no_long_scenes(
    specs: List[Dict[str, Any]],
    total_f: int,
    max_scene_frames: int = 148,
    min_last_frames: int = 24,
) -> List[Dict[str, Any]]:
    """Resolve âncoras preservando frases inteiras e alerta caso alguma cena passe de ~6.1s."""
    resolved = _resolve_tight_short_scenes(specs, total_f, min_frames=42, min_last_frames=min_last_frames)
    for idx, sc in enumerate(resolved):
        prev = 0 if idx == 0 else resolved[idx - 1]["end_frame"]
        dur = sc["end_frame"] - prev
        if dur > max_scene_frames + 35:
            print(f"     ⚠️ Cena longa ({dur}f / {dur/30:.2f}s): {Path(sc['src']).name}")
    return resolved


def build_s1_scenes(words: List[Dict[str, Any]], total_f: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    f_no = (_find_word_exact(words, "no", 130) or 149) - 3
    f_inst = (_find_word_exact(words, "instalava", f_no + 40) or 226) - 4
    f_disc2 = (_find_word_exact(words, "e", f_inst + 50) or 325) - 2
    f_qdo = (_find_word_exact(words, "quando", f_disc2 + 60) or 464) - 5
    f_disp = (_find_short_word_frame(words, "fluxos", f_qdo + 90) or 602) - 10
    f_tom = (_find_word_exact(words, "nos", f_disp + 50) or 692) - 3
    f_praia = (_find_word_exact(words, "a", f_tom + 80) or 816) - 3
    f_pier = (_find_word_exact(words, "corrimão", f_praia + 30) or 859) - 3
    f_df2 = (_find_word_exact(words, "e", f_pier + 90) or 998) - 3
    f_psn = (_find_word_exact(words, "comprar", f_df2 + 45) or 1093) - 3
    f_blu = (_find_word_exact(words, "porque", f_psn + 60) or 1187) - 3
    f_prov = (_find_word_exact(words, "provando", f_blu + 60) or total_f - 37) - 2

    scenes = _enforce_no_long_scenes([
        {"src": "broll/gta5_ps3/rockstar_hd_warning_2013.png", "bg": "broll/gta5_ps3/16_b4_gta5_ps3_clouds_sun_shadows.mp4", "end_frame": f_no, "label": "ROCKSTAR SUPPORT • 16 SET 2013"},
        {"src": "broll/gta5_ps3/01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "bg": None, "end_frame": f_inst, "label": "XBOX 360 • DOIS DISCOS DE JOGO"},
        {"src": "broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4", "bg": None, "end_frame": f_disc2, "label": "DISCO 1 • 7,7 GB NO HD"},
        {"src": "broll/gta5_ps3/13_b3_gta5_ps3_jet_high_speed_flight.mp4", "bg": None, "end_frame": f_qdo, "label": "DISCO 2 RODAVA DIRETO NO DVD"},
        {"src": "broll/gta5_ps3/15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "bg": None, "end_frame": f_disp, "label": "SE INSTALAR O DISCO 2 NO HD..."},
        {"src": "broll/gta5_ps3/hf_diagram_gta5_dual_streaming.mp4", "bg": "broll/gta5_ps3/19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "end_frame": f_tom, "label": "DIAGRAMA • AGULHA EM CONFLITO"},
        {"src": "broll/gta5_ps3/doc_thomas_morgan_digital_foundry.mp4", "bg": None, "end_frame": f_praia, "label": "THOMAS MORGAN • DIGITAL FOUNDRY"},
        {"src": "broll/gta5_ps3/02_b1_gta5_360_popin_pier_glitch_preview.mp4", "bg": None, "end_frame": f_pier, "label": "PRAIA DE ABERTURA • POP-IN (360)"},
        {"src": "broll/gta5_ps3/08_b2_gta5_360_missing_pier_ferris_wheel_popin.mp4", "bg": None, "end_frame": f_df2, "label": "PÍER E RODA-GIGANTE SUMIAM"},
        {"src": "broll/gta5_ps3/thomas_morgan_digital_foundry.jpg", "bg": "broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4", "end_frame": f_psn, "label": "VEREDITO DIGITAL FOUNDRY"},
        {"src": "broll/gta5_ps3/09_b2_gta5_ps3_usb_and_psn_warning.mp4", "bg": None, "end_frame": f_blu, "label": "PS3 DISC VS PS3 DIGITAL (PSN)"},
        {"src": "broll/gta5_ps3/24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "bg": None, "end_frame": f_prov, "label": "SEM BLU-RAY • TUDO NO MESMO HD"},
        {"src": "broll/gta5_ps3/11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "bg": None, "end_frame": total_f, "label": "LEITURA PARALELA SALVAVA O MAPA"},
    ], total_f)

    sfx = [
        {"src": "sfx/gta5_ps3/sfx_alert_disc_warning.wav", "start_frame": 4, "duration_in_frames": 13, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_data_sector_snap.wav", "start_frame": f_disp, "duration_in_frames": 20, "volume": 0.15},
        {"src": "sfx/gta5_ps3/sfx_glitch_popin_buzz.wav", "start_frame": f_praia, "duration_in_frames": 11, "volume": 0.14},
    ]
    return scenes, sfx


def build_s2_scenes(words: List[Dict[str, Any]], total_f: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    f_pred = (_find_short_word_frame(words, "prédios", 100) or 160) - 6
    f_car = (_find_short_word_frame(words, "carros", f_pred + 60) or 260) - 6
    f_adr = (_find_short_word_frame(words, "Adrian", f_car + 50) or 350) - 6
    f_cube = (_find_short_word_frame(words, "cenário", f_adr + 45) or 460) - 6
    f_draw = (_find_short_word_frame(words, "30", f_cube + 60) or 565) - 6
    f_agua = (_find_short_word_frame(words, "água", f_draw + 70) or 690) - 10
    f_res = (_find_short_word_frame(words, "vez", f_agua + 60) or 800) - 6
    f_diag = (_find_short_word_frame(words, "240", f_res + 50) or 920) - 15
    diag_end = min(f_diag + 170, (_find_short_word_frame(words, "suficiente", f_diag + 90) or f_diag + 165) - 6)
    f_ond = (_find_short_word_frame(words, "ondas", diag_end + 30) or diag_end + 80) - 6
    f_loop = (_find_short_word_frame(words, "isso", f_ond + 40) or total_f - 45) - 10

    scenes = _enforce_no_long_scenes([
        {"src": "broll/gta5_ps3/17_b4_intervention_3_freeze_punchin_reflections.mp4", "bg": None, "end_frame": f_pred, "label": "REFLEXO NA PINTURA NO PS3"},
        {"src": "broll/gta5_ps3/courreges_cubemap_static.png", "bg": "broll/gta5_ps3/24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "end_frame": f_car, "label": "PRÉDIOS E ÁRVORES REFLETIDOS"},
        {"src": "broll/gta5_ps3/19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "bg": None, "end_frame": f_adr, "label": "CARROS E PEDESTRES SOMEM"},
        {"src": "broll/gta5_ps3/adrian_courreges_github_avatar.png", "bg": "broll/gta5_ps3/15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "end_frame": f_cube, "label": "ADRIAN COURRÈGES • GRAPHICS STUDY"},
        {"src": "broll/gta5_ps3/courreges_cubemap_box.png", "bg": "broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4", "end_frame": f_draw, "label": "CUBEMAP SÓ COM CENÁRIO ESTÁTICO"},
        {"src": "broll/gta5_ps3/01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "bg": None, "end_frame": f_agua, "label": "~30 DRAW CALLS POR FACE"},
        {"src": "broll/gta5_ps3/18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4", "bg": None, "end_frame": f_res, "label": "ÁGUA DAS PISCINAS E DO MAR"},
        {"src": "broll/gta5_ps3/courreges_pool_final.jpg", "bg": "broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4", "end_frame": f_diag, "label": "SEM REFLEXO EM ALTA RESOLUÇÃO"},
        {"src": "broll/gta5_ps3/hf_diagram_gta5_reflexos_240x120.mp4", "bg": "broll/gta5_ps3/16_b4_gta5_ps3_clouds_sun_shadows.mp4", "end_frame": diag_end, "label": "DIAGRAMA • ÁGUA EM 240×120 PX"},
        {"src": "broll/gta5_ps3/courreges_water_240x120.png", "bg": "broll/gta5_ps3/11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "end_frame": f_ond, "label": "3,1% DOS PIXELS • 256 MB VRAM"},
        {"src": "broll/gta5_ps3/09_b2_gta5_ps3_usb_and_psn_warning.mp4", "bg": None, "end_frame": f_loop, "label": "ONDAS SIMULADAS FISICAMENTE"},
        {"src": "broll/gta5_ps3/22_b5_gta5_ps3_sharp_sidewalk_victory.mp4", "bg": None, "end_frame": total_f, "label": "TRUQUE INVISÍVEL NO PS3"},
    ], total_f, min_last_frames=45)

    sfx = [
        {"src": "sfx/gta5_ps3/sfx_camera_punchin_click.wav", "start_frame": 6, "duration_in_frames": 15, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_hardware_chip_ping.wav", "start_frame": f_diag, "duration_in_frames": 13, "volume": 0.15},
    ]
    return scenes, sfx


def build_s3_scenes(words: List[Dict[str, Any]], total_f: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    f_resp = (_find_word_exact(words, "tem", 60) or 94) - 2
    f_os = (_find_word_exact(words, "os", f_resp + 50) or 179) - 4
    f_640 = (_find_word_exact(words, "nada", f_os + 50) or 266) - 3
    f_720 = (_find_word_exact(words, "os", f_640 + 60) or 373) - 3
    f_fxaa = (_find_word_exact(words, "com", f_720 + 60) or 505) - 3
    f_x360 = (_find_word_exact(words, "o", f_fxaa + 80) or 660) - 4
    f_esp = (_find_word_exact(words, "palmeiras", f_x360 + 80) or 803) - 3
    f_bug = (_find_word_exact(words, "porém", f_esp + 45) or 868) - 2
    f_asf = (_find_word_exact(words, "do", f_bug + 80) or 990) - 3
    f_nit = (_find_word_exact(words, "por", f_asf + 80) or 1139) - 2
    f_qued = (_find_word_exact(words, "quedas", f_nit + 50) or 1221) - 8
    f_df = (_find_word_exact(words, "a", f_qued + 45) or 1289) - 2
    f_ps3 = (_find_word_exact(words, "a", f_df + 40) or 1369) - 2
    f_loop = (_find_word_exact(words, "e", f_ps3 + 70) or total_f - 29) - 2

    scenes = _enforce_no_long_scenes([
        {"src": "broll/gta5_ps3/13_b3_gta5_ps3_jet_high_speed_flight.mp4", "bg": None, "end_frame": f_resp, "label": "PS3 VS XBOX 360 • QUEM VENCEU?"},
        {"src": "broll/gta5_ps3/19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "bg": None, "end_frame": f_os, "label": "RESPOSTA QUE MUITA GENTE ERRA"},
        {"src": "broll/gta5_ps3/doc_thomas_morgan_digital_foundry.mp4", "bg": None, "end_frame": f_640, "label": "DIGITAL FOUNDRY • TESTE DE 2013"},
        {"src": "broll/gta5_ps3/04_b1_xbox_360_vs_ps3_gta4_comparison.mp4", "bg": None, "end_frame": f_720, "label": "MITO DOS 640P DE GTA IV DERRUBADO"},
        {"src": "broll/gta5_ps3/01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "bg": None, "end_frame": f_fxaa, "label": "1280×720 NATIVOS NOS DOIS"},
        {"src": "broll/gta5_ps3/15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "bg": None, "end_frame": f_x360, "label": "FXAA + MESMA DISTÂNCIA DE SOMBRAS"},
        {"src": "broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4", "bg": None, "end_frame": f_esp, "label": "XBOX 360: +2 FPS EM CUTSCENES"},
        {"src": "broll/gta5_ps3/courreges_franklin_mirror.jpg", "bg": "broll/gta5_ps3/16_b4_gta5_ps3_clouds_sun_shadows.mp4", "end_frame": f_bug, "label": "PALMEIRAS E ESPELHOS NO 360"},
        {"src": "broll/gta5_ps3/21_b5_intervention_4_split_ps3_vs_360_ground.mp4", "bg": None, "end_frame": f_asf, "label": "BUG DE FILTRAGEM NO XBOX 360"},
        {"src": "broll/gta5_ps3/22_b5_gta5_ps3_sharp_sidewalk_victory.mp4", "bg": None, "end_frame": f_nit, "label": "CHÃO BORRADO A 1 METRO NO 360"},
        {"src": "broll/gta5_ps3/24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "bg": None, "end_frame": f_qued, "label": "NITIDEZ CONSTANTE NO SOLO DO PS3"},
        {"src": "broll/gta5_ps3/20_b5_gta5_ps3_oneil_farm_explosion_20fps.mp4", "bg": None, "end_frame": f_df, "label": "QUEDAS PARECIDAS A ~20 FPS"},
        {"src": "broll/gta5_ps3/thomas_morgan_digital_foundry.jpg", "bg": "broll/gta5_ps3/18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4", "end_frame": f_ps3, "label": "VEREDITO DIGITAL FOUNDRY"},
        {"src": "broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4", "bg": None, "end_frame": f_loop, "label": "PS3 VENCEU NA EDIÇÃO FÍSICA"},
        {"src": "broll/gta5_ps3/11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "bg": None, "end_frame": total_f, "label": "ÁPICE VISUAL DA GERAÇÃO"},
    ], total_f)

    sfx = [
        {"src": "sfx/gta5_ps3/sfx_film_split_whoosh.wav", "start_frame": 6, "duration_in_frames": 16, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_glitch_popin_buzz.wav", "start_frame": f_bug, "duration_in_frames": 11, "volume": 0.14},
        {"src": "sfx/gta5_ps3/sfx_gta5_ui_confirm.wav", "start_frame": f_ps3, "duration_in_frames": 12, "volume": 0.15},
    ]
    return scenes, sfx


def build_tt1_scenes(words: List[Dict[str, Any]], total_f: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    f_mesmo = (_find_word_exact(words, "mesmo", 90) or 122) - 2
    f_mas = (_find_word_exact(words, "mas", f_mesmo + 30) or 179) - 2
    f_diag = (_find_word_exact(words, "256", f_mas + 80) or 334) - 4
    f_rsx = (_find_word_exact(words, "256", f_diag + 80) or 454) - 2
    f_menu = (_find_word_exact(words, "descontando", f_rsx + 80) or 631) - 3
    f_sobr = (_find_word_exact(words, "sobravam", f_menu + 50) or 718) - 4
    f_gta = (_find_word_exact(words, "gta", f_sobr + 80) or 887) - 4
    f_blu = (_find_word_exact(words, "o", f_gta + 80) or 1062) - 3
    f_rage = (_find_word_exact(words, "saída", f_blu + 80) or 1213) - 6
    f_ps3 = (_find_word_exact(words, "no", f_rage + 70) or 1346) - 2
    f_dual = (_find_word_exact(words, "cerca", f_ps3 + 70) or 1514) - 4
    f_enq = (_find_word_exact(words, "enquanto", f_dual + 70) or 1625) - 2
    f_mag = (_find_word_exact(words, "isso", f_enq + 70) or 1786) - 4
    f_agulha = (_find_word_exact(words, "eliminava", f_mag + 50) or 1918) - 4
    f_most = (_find_word_exact(words, "mostrando", f_agulha + 60) or 2039) - 4

    scenes = _enforce_no_long_scenes([
        {"src": "broll/gta5_ps3/01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "bg": None, "end_frame": f_mesmo, "label": "PS3 (2006) • MENOS RAM QUE 1 ABA"},
        {"src": "broll/gta5_ps3/19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "bg": None, "end_frame": f_mas, "label": "RODOU 17,4 GB DE GTA V INTEIRO"},
        {"src": "broll/gta5_ps3/03_b1_ps3_fat_motherboard_xdr_gddr3_blur.jpg", "bg": "broll/gta5_ps3/24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "end_frame": f_diag, "label": "CELL/B.E. • 512 MB EM 2 BLOCOS"},
        {"src": "broll/gta5_ps3/hf_diagram_gta5_mem_split.mp4", "bg": "broll/gta5_ps3/16_b4_gta5_ps3_clouds_sun_shadows.mp4", "end_frame": f_rsx, "label": "DIAGRAMA • 256 MB XDR (SISTEMA)"},
        {"src": "broll/gta5_ps3/07_b2_intervention_1_dual_streaming_blur.jpg", "bg": "broll/gta5_ps3/21_b5_intervention_4_split_ps3_vs_360_ground.mp4", "end_frame": f_menu, "label": "CHIP GRÁFICO RSX • 256 MB GDDR3"},
        {"src": "broll/gta5_ps3/doc_rockstar_north_studio_archive.mp4", "bg": None, "end_frame": f_sobr, "label": "MENU DO CONSOLE RESERVAVA RAM"},
        {"src": "broll/gta5_ps3/15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "bg": None, "end_frame": f_gta, "label": "SOBRAVAM 432 A 480 MB ÚTEIS"},
        {"src": "broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4", "bg": None, "end_frame": f_blu, "label": "JOGO 37X A 41X MAIOR QUE A RAM"},
        {"src": "broll/gta5_ps3/doc_alastair_macgregor_gdc2014.mp4", "bg": None, "end_frame": f_rage, "label": "LEITOR BLU-RAY 2X: SÓ 9 MB/S"},
        {"src": "broll/gta5_ps3/10_b2_aaron_garbut_rockstar_north_blur.jpg", "bg": "broll/gta5_ps3/22_b5_gta5_ps3_sharp_sidewalk_victory.mp4", "end_frame": f_ps3, "label": "MOTOR RAGE DIVIDIU A LEITURA"},
        {"src": "broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4", "bg": None, "end_frame": f_dual, "label": "INSTALAÇÃO OBRIGATÓRIA DE 8,3 GB"},
        {"src": "broll/gta5_ps3/hf_diagram_gta5_dual_streaming.mp4", "bg": "broll/gta5_ps3/09_b2_gta5_ps3_usb_and_psn_warning.mp4", "end_frame": f_enq, "label": "DIAGRAMA • 8,3 GB NO HD INTERNO"},
        {"src": "broll/gta5_ps3/13_b3_gta5_ps3_jet_high_speed_flight.mp4", "bg": None, "end_frame": f_mag, "label": "RESTO DOS 17,4 GB VINHA DO DISCO"},
        {"src": "broll/gta5_ps3/17_b4_intervention_3_freeze_punchin_reflections.mp4", "bg": None, "end_frame": f_agulha, "label": "DUAS FONTES LENDO AO VIVO"},
        {"src": "broll/gta5_ps3/11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "bg": None, "end_frame": f_most, "label": "SEM BRIGA DA AGULHA NO MESMO HD"},
        {"src": "broll/gta5_ps3/14_b3_gta5_ps3_character_switch_satellite_zoom.mp4", "bg": None, "end_frame": total_f, "label": "ENGENHARIA EXTREMA NO PS3"},
    ], total_f)

    sfx = [
        {"src": "sfx/gta5_ps3/sfx_ps3_beep_poweron.wav", "start_frame": 4, "duration_in_frames": 24, "volume": 0.14},
        {"src": "sfx/gta5_ps3/sfx_hardware_chip_ping.wav", "start_frame": f_diag, "duration_in_frames": 13, "volume": 0.15},
        {"src": "sfx/gta5_ps3/sfx_data_sector_snap.wav", "start_frame": f_dual, "duration_in_frames": 20, "volume": 0.15},
    ]
    return scenes, sfx


def build_tt2_scenes(words: List[Dict[str, Any]], total_f: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    f_sat1 = (_find_word_exact(words, "aquele", 60) or 100) - 2
    f_olhar = (_find_word_exact(words, "olhar", f_sat1 + 50) or 196) - 2
    f_gen = (_find_word_exact(words, "é", f_olhar + 70) or 328) - 3
    f_cad = (_find_word_exact(words, "já", f_gen + 50) or 422) - 4
    f_call = (_find_word_exact(words, "em", f_cad + 60) or 530) - 2
    f_luzes = (_find_word_exact(words, "salpicada", f_call + 45) or 605) - 3
    f_quad = (_find_word_exact(words, "feitas", f_luzes + 50) or 700) - 2
    f_post = (_find_word_exact(words, "que", f_quad + 80) or 837) - 1
    f_aviao = (_find_word_exact(words, "e", f_post + 80) or 985) - 3
    f_trava = (_find_word_exact(words, "jogo", f_aviao + 70) or 1133) - 3
    f_malhas = (_find_word_exact(words, "ele", f_trava + 45) or 1201) - 2
    f_blu = (_find_word_exact(words, "para", f_malhas + 50) or 1300) - 2
    f_disf = (_find_word_exact(words, "mas", f_blu + 50) or 1393) - 4
    f_mft = (_find_word_exact(words, "trocar", f_disf + 60) or 1522) - 2
    f_cam = (_find_word_exact(words, "quando", f_mft + 40) or 1591) - 2
    f_diag = (_find_word_exact(words, "até", f_cam + 50) or 1701) - 3
    f_esv = (_find_word_exact(words, "para", f_diag + 90) or 1870) - 2
    f_sem = (_find_word_exact(words, "sem", f_esv + 70) or 1999) - 2
    f_prov = (_find_word_exact(words, "provando", f_sem + 45) or 2084) - 4

    scenes = _enforce_no_long_scenes([
        {"src": "broll/gta5_ps3/17_b4_intervention_3_freeze_punchin_reflections.mp4", "bg": None, "end_frame": f_sat1, "label": "TROCA DE PERSONAGEM • LOADING OCULTO"},
        {"src": "broll/gta5_ps3/14_b3_gta5_ps3_character_switch_satellite_zoom.mp4", "bg": None, "end_frame": f_olhar, "label": "ZOOM NO SATÉLITE LIMPAVA A RAM"},
        {"src": "broll/gta5_ps3/24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "bg": None, "end_frame": f_gen, "label": "VINEWOOD HILLS À NOITE NO PS3"},
        {"src": "broll/gta5_ps3/12_b3_intervention_2_freeze_punchin_vinewood_lod.mp4", "bg": None, "end_frame": f_cad, "label": "HORIZONTE ILUMINADO SEM CARREGAR"},
        {"src": "broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4", "bg": None, "end_frame": f_call, "label": "VINEWOOD HILLS • CADEIAS GIGANTES"},
        {"src": "broll/gta5_ps3/courreges_vinewood_terrain.jpg", "bg": "broll/gta5_ps3/16_b4_gta5_ps3_clouds_sun_shadows.mp4", "end_frame": f_luzes, "label": "1 ÚNICA DRAW CALL SIMPLIFICADA"},
        {"src": "broll/gta5_ps3/courreges_light_quads.jpg", "bg": "broll/gta5_ps3/09_b2_gta5_ps3_usb_and_psn_warning.mp4", "end_frame": f_quad, "label": "DEZENAS DE MILHARES DE LUZES"},
        {"src": "broll/gta5_ps3/courreges_light_wireframe.jpg", "bg": "broll/gta5_ps3/02_b1_gta5_360_popin_pier_glitch_preview.mp4", "end_frame": f_post, "label": "QUADRADINHOS 32×32 AGRUPADOS"},
        {"src": "broll/gta5_ps3/19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "bg": None, "end_frame": f_aviao, "label": "POSTES E FARÓIS SÓ PERTO DO CHÃO"},
        {"src": "broll/gta5_ps3/11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "bg": None, "end_frame": f_trava, "label": "CUBAN 800 E JATOS NO CÉU"},
        {"src": "broll/gta5_ps3/13_b3_gta5_ps3_jet_high_speed_flight.mp4", "bg": None, "end_frame": f_malhas, "label": "TRAVA DISCRETA DE VELOCIDADE"},
        {"src": "broll/gta5_ps3/courreges_reversed_z_depth.jpg", "bg": "broll/gta5_ps3/08_b2_gta5_360_missing_pier_ferris_wheel_popin.mp4", "end_frame": f_blu, "label": "DETALHE DAS MALHAS REDUZIDO NO AR"},
        {"src": "broll/gta5_ps3/doc_alastair_macgregor_gdc2014.mp4", "bg": None, "end_frame": f_disf, "label": "POUPANDO OS 9 MB/S DO BLU-RAY"},
        {"src": "broll/gta5_ps3/aaron_garbut_rockstar_north.jpg", "bg": "broll/gta5_ps3/21_b5_intervention_4_split_ps3_vs_360_ground.mp4", "end_frame": f_mft, "label": "O DISFARCE MAIS ELEGANTE DA RAM"},
        {"src": "broll/gta5_ps3/15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "bg": None, "end_frame": f_cam, "label": "MICHAEL, FRANKLIN E TREVOR"},
        {"src": "broll/gta5_ps3/01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "bg": None, "end_frame": f_diag, "label": "CÂMERA SUBIA AO CÉU EM 4 ESTÁGIOS"},
        {"src": "broll/gta5_ps3/hf_diagram_gta5_vinewood_lod.mp4", "bg": "broll/gta5_ps3/18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4", "end_frame": f_esv, "label": "DIAGRAMA • ZOOM ESVAZIAVA A RAM"},
        {"src": "broll/gta5_ps3/doc_rockstar_north_studio_archive.mp4", "bg": None, "end_frame": f_sem, "label": "LIMPA BAIRRO ANTIGO • CARREGA NOVO"},
        {"src": "broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4", "bg": None, "end_frame": f_prov, "label": "ZERO BARRA DE CARREGAMENTO"},
        {"src": "broll/gta5_ps3/10_b2_aaron_garbut_rockstar_north_blur.jpg", "bg": "broll/gta5_ps3/20_b5_gta5_ps3_oneil_farm_explosion_20fps.mp4", "end_frame": total_f, "label": "ENGENHARIA INVISÍVEL NO PS3"},
    ], total_f)

    sfx = [
        {"src": "sfx/gta5_ps3/sfx_camera_punchin_click.wav", "start_frame": f_cad, "duration_in_frames": 15, "volume": 0.15},
        {"src": "sfx/gta5_ps3/sfx_jet_flyby_whoosh.wav", "start_frame": f_aviao, "duration_in_frames": 70, "volume": 0.13},
        {"src": "sfx/gta5_ps3/sfx_satellite_zoom_pulse.wav", "start_frame": f_diag, "duration_in_frames": 45, "volume": 0.16},
    ]
    return scenes, sfx


def _find_clean_valleys(rec_dir: Path) -> Dict[str, Tuple[int, int]]:
    res: Dict[str, Tuple[int, int]] = {}
    pairs = [
        ("short1", "short1_abert_loop_editado-aprimorado-v2-limpo.mp3"),
        ("short2", "short2_abert_loop_editado-aprimorado-v2-limpo.mp3"),
        ("short3", "short3_abert_loop_editado-aprimorado-v2-limpo.mp3"),
        ("tiktok1", "tiktok1_abert_loop_editado-aprimorado-v2-limpo.mp3"),
        ("tiktok2", "tiktok2_abert_loop_editado-aprimorado-v2-limpo.mp3"),
    ]
    for key, fname in pairs:
        aud = AudioSegment.from_file(str(rec_dir / fname))
        arr = np.array(aud.get_array_of_samples(), dtype=np.float64) / float(2 ** (8 * aud.sample_width - 1))
        sps = int(aud.frame_rate * 10 / 1000)
        n = len(arr) // sps
        fr = arr[: n * sps].reshape(n, sps)
        db = 20.0 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-12)
        sil = db < -55.0
        best = None
        in_v = False
        vs = 0
        for i, v in enumerate(sil):
            if v and not in_v:
                vs = i
                in_v = True
            elif not v and in_v:
                if 400 <= vs * 10 <= 2500 and (i - vs) * 10 >= 150:
                    cand = (vs * 10, i * 10)
                    if best is None or (cand[1] - cand[0]) > (best[1] - best[0]):
                        best = cand
                in_v = False
        assert best is not None, f"Vale intermediário não encontrado em {fname}"
        res[key] = best
    return res


def build_all_gta5_verticals() -> List[Dict[str, Any]]:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gta5_ps3"
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    valleys = _find_clean_valleys(rec_dir)
    print("🔍 Vales exatos (Loop end -> Abertura start):", valleys)

    long_enh = rec_dir / "gta5_ps3_narracao_editada-aprimorado-v2-limpo.mp3"
    v_files = {
        "short1": rec_dir / "short1_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "short2": rec_dir / "short2_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "short3": rec_dir / "short3_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "tiktok1": rec_dir / "tiktok1_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "tiktok2": rec_dir / "tiktok2_abert_loop_editado-aprimorado-v2-limpo.mp3",
    }

    whisper_model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8)

    with tempfile.TemporaryDirectory(prefix="gta5_norm_shorts_") as tmpdir:
        tmp = Path(tmpdir)
        long_wav_p = tmp / "long_norm_1x.wav"
        print("🎚️ Normalizando narração longa + 5 pares Loop/Abertura GTA V para -15.5 LUFS @ 1.0x...")
        loudnorm_two_pass_to_wav(long_enh, long_wav_p, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
        long_aud = AudioSegment.from_wav(long_wav_p)

        v_auds: Dict[str, AudioSegment] = {}
        for key, vpath in v_files.items():
            w = tmp / f"{key}_norm_1x.wav"
            loudnorm_two_pass_to_wav(vpath, w, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
            v_auds[key] = AudioSegment.from_wav(w)

        specs = [
            {
                "id": "gta5_short_01",
                "compositionId": "GTA5Short01",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta5_short_01.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta5_short_01_thumb_nao_instale.png",
                "hook_title": "A ROCKSTAR PROIBIU INSTALAR GTA 5 NO HD?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta5_ps3/bgm_02_b2_streaming_data_drive.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short1"], 1540, len(v_auds["short1"]), 0),
                    (long_aud, 170450, 182500, 110),
                    (long_aud, 196420, 216600, 110),
                    (long_aud, 226250, 238500, 110),
                    (v_auds["short1"], 0, 720, 85),
                    (v_auds["short1"], 1210, 1510, 0),
                ],
                "scene_builder": build_s1_scenes,
            },
            {
                "id": "gta5_short_02",
                "compositionId": "GTA5Short02",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta5_short_02.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta5_short_02_thumb_reflexos.png",
                "hook_title": "CARROS E PESSOAS SOMEM DOS REFLEXOS EM GTA 5?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta5_ps3/bgm_04_b4_neon_reflections_groove.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short2"], 1635, len(v_auds["short2"]), 0),
                    (long_aud, 431400, 474000, 110),
                    (v_auds["short2"], 0, valleys["short2"][0] + 25, 85),
                ],
                "scene_builder": build_s2_scenes,
            },
            {
                "id": "gta5_short_03",
                "compositionId": "GTA5Short03",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta5_short_03.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta5_short_03_thumb_ps3_vs_360.png",
                "hook_title": "PS3 OU XBOX 360: QUAL RODAVA GTA 5 MELHOR?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta5_ps3/bgm_05_b5_traffic_battle_tech.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short3"], 1320, len(v_auds["short3"]), 0),
                    (long_aud, 561950, 612050, 110),
                    (v_auds["short3"], 0, valleys["short3"][0] + 25, 85),
                ],
                "scene_builder": build_s3_scenes,
            },
            {
                "id": "gta5_tiktok_01",
                "compositionId": "GTA5TikTok01",
                "slot_type": "tiktok_extra",
                "target_platforms": ["tiktok", "instagram", "facebook"],
                "hide_cta_arrow": True,
                "output_filename": "gta5_tiktok_01.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta5_tiktok_01_thumb_256mb.png",
                "hook_title": "COMO 17,4 GB DE GTA 5 COUBERAM NUM PS3 DE 2006?!",
                "cta_text": "VÍDEO COMPLETO NO YOUTUBE • BEAR PIXEL BR",
                "bgm_file": "music/gta5_ps3/bgm_01_b1_vinewood_pulse_night.mp3",
                "bgm_volume": 0.11,
                "atempo": TIKTOK_ATEMPO,
                "parts": [
                    (v_auds["tiktok1"], valleys["tiktok1"][1] - 25, len(v_auds["tiktok1"]), 0),
                    (long_aud, 43150, 77250, 110),
                    (long_aud, 129250, 134700, 110),
                    (long_aud, 148300, 170250, 110),
                    (long_aud, 182850, 192600, 110),
                    (v_auds["tiktok1"], 0, valleys["tiktok1"][0] + 25, 85),
                ],
                "scene_builder": build_tt1_scenes,
            },
            {
                "id": "gta5_tiktok_02",
                "compositionId": "GTA5TikTok02",
                "slot_type": "tiktok_extra",
                "target_platforms": ["tiktok", "instagram", "facebook"],
                "hide_cta_arrow": True,
                "output_filename": "gta5_tiktok_02.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta5_tiktok_02_thumb_zoom_sky.png",
                "hook_title": "O SEGREDO DAS MONTANHAS E DO ZOOM EM GTA 5!",
                "cta_text": "VÍDEO COMPLETO NO YOUTUBE • BEAR PIXEL BR",
                "bgm_file": "music/gta5_ps3/bgm_03_b3_aerial_horizon_glide.mp3",
                "bgm_volume": 0.11,
                "atempo": TIKTOK_ATEMPO,
                "parts": [
                    (v_auds["tiktok2"], valleys["tiktok2"][1] - 25, len(v_auds["tiktok2"]), 0),
                    (long_aud, 263550, 272200, 110),
                    (long_aud, 301700, 337800, 110),
                    # Inclui a frase inteira 'trocar entre Michael, Franklin e Trevor' sem amputação!
                    (long_aud, 347550, 372950, 110),
                    (v_auds["tiktok2"], 0, valleys["tiktok2"][0] + 25, 85),
                ],
                "scene_builder": build_tt2_scenes,
            },
        ]

        shorts_data: List[Dict[str, Any]] = []
        shorts_out_dir = remotion_dir / "out" / "shorts" / "gta5_ps3"
        shorts_out_dir.mkdir(parents=True, exist_ok=True)

        for sp in specs:
            audio_rel = f"shorts/{sp['id']}.mp3"
            out_mp3 = public_dir / audio_rel
            dur_sec = _assemble_refined_short_audio(sp["parts"], out_mp3, sp["atempo"])
            total_frames = math.ceil(dur_sec * FPS) + SHORT_LOOP_END_FRAMES

            if sp["slot_type"] == "tiktok_extra":
                assert dur_sec >= 60.5, f"{sp['id']} precisa de >=60.5s pós-{sp['atempo']}x (deu {dur_sec:.2f}s)"

            words = _transcribe_gta5_short_words(out_mp3, whisper_model)
            scene_defs, sfx_events = sp["scene_builder"](words, total_frames)
            scenes = build_short_scenes(public_dir, total_frames, scene_defs)

            entry = {
                "id": sp["id"],
                "compositionId": sp["compositionId"],
                "slot_type": sp["slot_type"],
                "target_platforms": sp["target_platforms"],
                "hide_cta_arrow": sp["hide_cta_arrow"],
                "output_filename": sp["output_filename"],
                "thumbnail_file": sp["thumbnail_file"],
                "hook_title": sp["hook_title"],
                "cta_text": sp["cta_text"],
                "audio_file": audio_rel,
                "bgm_file": sp["bgm_file"],
                "bgm_volume": sp["bgm_volume"],
                "sfx_events": sfx_events,
                "accent_color": "#38BDF8",
                "total_frames": total_frames,
                "duration_sec": round(dur_sec, 3),
                "words": words,
                "scenes": scenes,
            }
            shorts_data.append(entry)
            print(
                f"   ✅ {sp['compositionId']} ({sp['id']}.mp3): {dur_sec:.2f}s "
                f"({total_frames}f @ {sp['atempo']:.2f}x) | {len(words)} palavras | {len(scenes)} cenas"
            )

        (src_dir / "gta5-shorts-data.json").write_text(json.dumps(shorts_data, ensure_ascii=False, indent=2), encoding="utf-8")
        (shorts_out_dir / "shorts-data.json").write_text(json.dumps(shorts_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return shorts_data


def rebuild_scenes_only() -> List[Dict[str, Any]]:
    """Atualiza apenas cenas e SFX de GTA5Short01, GTA5Short03, GTA5TikTok01 e GTA5TikTok02 (preserva Short02)."""
    toolkit_dir = Path(__file__).resolve().parent
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"
    shorts_out_dir = remotion_dir / "out" / "shorts" / "gta5_ps3"

    data = json.loads((src_dir / "gta5-shorts-data.json").read_text(encoding="utf-8"))
    builders = {
        "GTA5Short01": build_s1_scenes,
        "GTA5Short03": build_s3_scenes,
        "GTA5TikTok01": build_tt1_scenes,
        "GTA5TikTok02": build_tt2_scenes,
    }
    for entry in data:
        cid = entry["compositionId"]
        if cid not in builders:
            print(f"   ⏭️ {cid}: preservado sem alterações")
            continue
        scene_defs, sfx_events = builders[cid](entry["words"], entry["total_frames"])
        entry["scenes"] = build_short_scenes(public_dir, entry["total_frames"], scene_defs)
        entry["sfx_events"] = sfx_events
        print(f"   ✅ {cid}: {len(entry['scenes'])} cenas realinhadas | {len(sfx_events)} SFX")

    (src_dir / "gta5-shorts-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (shorts_out_dir / "shorts-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenes-only", action="store_true")
    args = ap.parse_args()
    if args.scenes_only:
        rebuild_scenes_only()
    else:
        build_all_gta5_verticals()
