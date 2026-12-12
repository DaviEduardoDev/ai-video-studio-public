#!/usr/bin/env python3
"""
build_gta_project.py — Diretor Timeline 16:9 + BGM/SFX + 5 Cortes Verticais 9:16 (GTA San Andreas PS2)
Canal: Bear Pixel BR | Episódio #05: Como GTA San Andreas Coube em 32 MB RAM / 4 MB VRAM no PS2

Gera de forma isolada e determinística:
  - remotion-studio/src/gta-timeline.json
  - remotion-studio/src/gta-bgm-sfx.json
  - remotion-studio/public/shorts/gta_short_01.mp3 .. gta_short_03.mp3
  - remotion-studio/public/shorts/gta_tiktok_01.mp3 .. gta_tiktok_02.mp3
  - remotion-studio/src/gta-shorts-data.json
  - remotion-studio/out/shorts/gta_sa_ps2/shorts-data.json
  - remotion-studio/out/shorts/gta_sa_ps2/tiktok-buffer-manifest.json
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from faster_whisper import WhisperModel
from pydub import AudioSegment

from prepare_gta_pacing import (
    FPS,
    GTA_WHISPER_PROMPT,
    TARGET_LRA,
    TARGET_LUFS,
    TARGET_TP,
    clean_gta_words,
    ffprobe_duration,
    loudnorm_two_pass_to_wav,
)

SHORT_ATEMPO = 1.10
TIKTOK_ATEMPO = 1.08
SHORT_END_BREATH_FRAMES = 22  # ~0.73s de respiro pós-fala no corte vertical

SPECIAL_NO_REPEAT_PREFIXES = (
    "01_b1_ps2_fat_console_boot",
    "12_b2_gta_sa_hydra",
    "16_b2_gta_sa_ps2_hydra",
    "24_b4_gta_sa_ps2_identical_cars",
    "43_b1_gta1_gta2",
    "44_b2_gta_sa_radio",
    "45_b3_gta3_vice_city",
    "47_b5_gta_sa_interior_cj_house_heaven",
    "48_b5_gta_sa_ps2_vs_pc_orange_haze_skygfx",
    "49_b6_crash_bandicoot_ps1_bridge_preview",
    "50_b3_gta_sa_los_santos_distant_skyline_lod",
    "51_b1_obbe_vermeij",
    "52_b1_rockstar_north",
    "53_b4_gta_sa_ps2_police",
    "54_b4_gta_sa_ps2_pedestrians",
)


def probe_video_frames(path: Path) -> Tuple[float, int]:
    dur = ffprobe_duration(path)
    safe_frames = max(30, math.floor(dur * FPS) - 6)
    return dur, safe_frames


def find_word_frame(
    pacing_meta: Dict[str, Any],
    substr: str,
    after_frame: int = 0,
) -> Optional[int]:
    """Localiza o frame inicial da primeira palavra contendo `substr` após `after_frame`."""
    needle = substr.lower()
    for w in pacing_meta["words"]:
        wf = round(float(w["start"]) * FPS)
        if wf >= after_frame and needle in w["word"].lower():
            return wf
    return None


def find_seg_matching(
    pacing_meta: Dict[str, Any],
    keywords: List[str],
    after_frame: int = 0,
) -> Optional[Dict[str, Any]]:
    """Localiza o primeiro segmento cujo texto contenha qualquer keyword após `after_frame`."""
    low_kws = [k.lower() for k in keywords]
    for s in pacing_meta["segments"]:
        if s["start_frame"] >= after_frame:
            txt = s["text"].lower()
            if any(k in txt for k in low_kws):
                return s
    return None


def resolve_media_path(public_dir: Path, rel_or_name: str) -> Tuple[Path, str]:
    if "/" in rel_or_name:
        return public_dir / rel_or_name, rel_or_name
    return public_dir / "broll" / "gta_sa_ps2" / rel_or_name, f"broll/gta_sa_ps2/{rel_or_name}"


def infer_clip_badge(src_rel: str) -> Tuple[str, str]:
    """Retorna (console_label, game_title) preciso e contextual para os selos V2."""
    low = src_rel.lower()
    base = Path(low).name
    if "crash_ps1/" in low or "crash_bandicoot" in base:
        return ("PLAYSTATION 1 • 1996", "CRASH BANDICOOT")
    if "43_b1_gta1_gta2" in base:
        return ("PLAYSTATION • 1997–1999", "GTA 1 & GTA 2")
    if "45_b3_gta3_vice_city" in base:
        return ("PLAYSTATION 2 • 2001–2002", "GTA III & VICE CITY")
    if "48_b5_gta_sa_ps2_vs_pc" in base or "skygfx" in base:
        return ("COMPARATIVO • PS2 VS PC", "GTA: SAN ANDREAS • SKYGFX")
    if "51_b1_obbe_vermeij" in base:
        return ("ARQUIVO • ROCKSTAR NORTH", "OBBE VERMEIJ")
    if "52_b1_rockstar_north" in base:
        return ("ARQUIVO • BASTIDORES", "ROCKSTAR NORTH")
    return ("PLAYSTATION 2 • 2004", "GTA: SAN ANDREAS")


def _allocate_group_frames(group: List[Dict[str, Any]], s_frame: int, e_frame: int) -> None:
    span = e_frame - s_frame
    min_per_clip = 36 if len(group) == 1 else 55
    assert span >= min_per_clip * len(group), (
        f"Span curto demais para {[g['file'] for g in group]}: {span}f ({s_frame}..{e_frame})"
    )
    cap_sum = sum(g["max_frames"] for g in group)
    if span > cap_sum:
        non_fixed = [
            g for g in group
            if not Path(g["file"]).name.startswith(SPECIAL_NO_REPEAT_PREFIXES)
        ]
        targets = non_fixed or group
        deficit = span - cap_sum
        extra = math.ceil(deficit / len(targets)) + 6
        for g in targets:
            off_sec = g.get("offset", 0) / FPS
            avail_sec = max(1.0, g["dur_sec"] - off_sec)
            target_max = g["max_frames"] + extra
            new_rate = max(0.84, round((avail_sec * FPS) / (target_max + 6), 3))
            g["rate"] = min(g["rate"], new_rate)
            g["max_frames"] = math.floor((avail_sec / g["rate"]) * FPS) - 6
        cap_sum = sum(g["max_frames"] for g in group)
        if span > cap_sum:
            raise RuntimeError(
                f"Capacidade insuficiente para {group[0]['file']}..{group[-1]['file']}: {span} > {cap_sum}"
            )

    allocs = [math.floor(span * (g["max_frames"] / cap_sum)) for g in group]
    for j in range(len(group)):
        allocs[j] = min(allocs[j], group[j]["max_frames"])

    rem = span - sum(allocs)
    k = 0
    while rem > 0:
        jl = k % len(group)
        if allocs[jl] < group[jl]["max_frames"]:
            allocs[jl] += 1
            rem -= 1
        k += 1
        if k > 80000:
            raise RuntimeError("Loop infinito na alocação de frames")

    cursor = s_frame
    for j, g in enumerate(group):
        g["startFrame"] = cursor
        g["durationInFrames"] = allocs[j]
        cursor += allocs[j]
    assert cursor == e_frame, f"Desalinhamento na alocação: {cursor} != {e_frame}"


def build_background_schedule(
    public_dir: Path,
    pacing_meta: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Aloca todos os 39 MP4s de GTA SA PS2 (+ 4 MP4s de ponte Crash Bandicoot PS1),
    usando segundas metades (offset=165) apenas de clipes genéricos de direção/paisagem
    com distância estrita >= 2400f (80s) e sem repetir clipes especiais nem adjacentes.
    """
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}
    b1_s = blocks[1]["contentStartFrame"]
    b2_s = blocks[2]["contentStartFrame"]
    b3_s = blocks[3]["contentStartFrame"]
    b4_s = blocks[4]["contentStartFrame"]
    b5_s = blocks[5]["contentStartFrame"]
    b6_s = blocks[6]["contentStartFrame"]
    total_frames = pacing_meta["total_frames"]

    f_obbe1 = find_word_frame(pacing_meta, "Obbe", b1_s + 400) or 2665
    f_gta1 = find_word_frame(pacing_meta, "GTA", b1_s + 500) or (b1_s + 758)
    f_studio = find_word_frame(pacing_meta, "reunião", b1_s + 1100) or 3577
    f_radio = find_word_frame(pacing_meta, "11", b2_s + 2200) or find_word_frame(pacing_meta, "rádio", b2_s + 2200) or (b2_s + 2695)
    f_hydra = find_word_frame(pacing_meta, "Hydra", b2_s + 2800) or (b2_s + 3316)

    f_gta3_vc = find_word_frame(pacing_meta, "Vice", b3_s + 400) or (b3_s + 716)
    f_skyline = find_word_frame(pacing_meta, "centro", b3_s + 1500) or (b3_s + 1905)

    f_infernus = find_word_frame(pacing_meta, "Infernus", b4_s + 100) or (b4_s + 233)
    f_policia_b4 = find_word_frame(pacing_meta, "viatura", b4_s + 1100) or 12838
    f_algoritmo = find_word_frame(pacing_meta, "algoritmo", b4_s + 1200) or (b4_s + 1756)
    f_pedestres = find_word_frame(pacing_meta, "pedestres", b4_s + 1900) or 13564

    f_casa_cj = find_word_frame(pacing_meta, "casa", b5_s + 100) or (b5_s + 220)
    f_neblina = find_word_frame(pacing_meta, "neblina", b5_s + 600) or (b5_s + 829)
    f_skygfx = (
        (find_seg_matching(pacing_meta, ["versões para pc", "skygfx"], b5_s + 1800) or {}).get("start_frame")
        or (find_word_frame(pacing_meta, "SkyGfx", b5_s + 1800) or (b5_s + 2090) - 250)
    )

    seg_crash = find_seg_matching(pacing_meta, ["crash", "naughty dog", "clica agora"], b6_s + 1200)
    f_crash_bridge = seg_crash["start_frame"] if seg_crash else (total_frames - 565)

    a_obbe1 = max(blocks[1]["breatherStartFrame"] + 500, f_obbe1 - 15)
    a_gta1 = max(a_obbe1 + 290, min(a_obbe1 + 298, f_gta1 + 9))
    a_studio = max(a_gta1 + 560, f_studio - 62)
    a_radio = max(blocks[2]["breatherStartFrame"] + 2500, f_radio - 20)
    a_hydra1 = max(a_radio + 520, f_hydra - 25)
    a_hydra2 = min(blocks[3]["breatherStartFrame"] - 175, a_hydra1 + 215)

    a_gta3_vc = max(blocks[3]["breatherStartFrame"] + 620, f_gta3_vc - 30)
    a_skyline = max(a_gta3_vc + 1050, f_skyline - 20)

    a_infernus = max(blocks[4]["breatherStartFrame"] + 210, f_infernus - 18)
    a_policia = max(a_infernus + 1000, f_policia_b4 - 28)
    a_algoritmo = max(a_policia + 330, min(a_policia + 370, f_algoritmo - 65))
    a_pedestres = max(a_algoritmo + 260, min(blocks[5]["breatherStartFrame"] - 540, f_pedestres - 70))

    a_casa_cj = max(blocks[5]["breatherStartFrame"] + 200, f_casa_cj - 20)
    a_neblina = max(a_casa_cj + 540, f_neblina - 18)
    a_skygfx = max(a_neblina + 1050, min(blocks[6]["breatherStartFrame"] - 320, f_skygfx - 12))

    a_crash_bridge = max(blocks[6]["breatherStartFrame"] + 1450, min(total_frames - 420, f_crash_bridge - 8))

    spec: List[Dict[str, Any]] = [
        # --- COLD OPEN / HOOK (0 .. 2112, 7 cortes inéditos de abertura/cidades) ---
        {"file": "01_b1_ps2_fat_console_boot_and_gta_san_andreas_intro.mp4", "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": 0},
        {"file": "02_b1_gta_sa_ps2_intro_credits_los_santos_flight.mp4",     "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "08_b1_gta_sa_ps2_san_fierro_industrial_docks.mp4",         "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "07_b1_gta_sa_ps2_las_venturas_neon_strip.mp4",             "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "03_b1_gta_sa_cj_grove_street_to_countryside_flight.mp4",   "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "05_b1_gta_sa_ps2_grove_street_afternoon_cruise.mp4",       "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4",    "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": None},

        # --- BLOCO 1: A APOSTA DOS 3 MAPAS (2112 .. 4389) ---
        {"file": "41_b6_gta_sa_ps2_grove_street_night_walk.mp4",             "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": blocks[1]["breatherStartFrame"]},
        {"file": "29_b4_gta_sa_ps2_los_santos_boulevard_chase.mp4",          "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},
        {"file": "51_b1_obbe_vermeij_interview_doc.mp4",                     "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_obbe1},
        {"file": "43_b1_gta1_gta2_topdown_ps1_comparison.mp4",               "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_gta1},
        {"file": "13_b2_gta_sa_ps2_countryside_bridges_train_area.mp4",      "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "52_b1_rockstar_north_studio_doc_archive.mp4",              "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": a_studio},
        {"file": "15_b2_gta_sa_ps2_rural_offroad_hills_ranch.mp4",           "motion": "zoom-out",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "35_b5_gta_sa_ps2_san_fierro_hills_view.mp4",               "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},

        # --- BLOCO 2: O DVD VIROU MEMÓRIA RAM (4389 .. 8208) ---
        {"file": "14_b2_gta_sa_ps2_rural_highway_flint_range.mp4",           "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": blocks[2]["breatherStartFrame"]},
        {"file": "18_b3_gta_sa_ps2_downtown_underpass_bmx.mp4",              "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": None},
        {"file": "20_b3_gta_sa_ps2_freeway_viaduct_overpass.mp4",            "motion": "zoom-out",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "36_b5_gta_sa_ps2_desert_sunset_highway_race.mp4",          "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},
        {"file": "02_b1_gta_sa_ps2_intro_credits_los_santos_flight.mp4",     "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "08_b1_gta_sa_ps2_san_fierro_industrial_docks.mp4",         "motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "07_b1_gta_sa_ps2_las_venturas_neon_strip.mp4",             "motion": "pan-right", "rate": 0.96, "offset": 120, "start": None},
        {"file": "03_b1_gta_sa_cj_grove_street_to_countryside_flight.mp4",   "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "05_b1_gta_sa_ps2_grove_street_afternoon_cruise.mp4",       "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4",    "motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "30_b4_gta_sa_ps2_street_traffic_random_encounters.mp4",    "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},
        {"file": "44_b2_gta_sa_radio_driving_los_santos.mp4",                "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_radio},
        {"file": "23_b3_gta_sa_ps2_ganton_palm_trees_street.mp4",            "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "12_b2_gta_sa_hydra_afterburner_freeway_sunset.mp4",        "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_hydra1},
        {"file": "16_b2_gta_sa_ps2_hydra_harrier_base_flyover.mp4",          "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_hydra2},

        # --- BLOCO 3: 4 MB DE VRAM E PRÉDIOS FUNDIDOS (8208 .. 11423) ---
        {"file": "21_b3_gta_sa_ps2_night_city_lights_reflection.mp4",        "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": blocks[3]["breatherStartFrame"]},
        {"file": "14_b2_gta_sa_ps2_rural_highway_flint_range.mp4",           "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "15_b2_gta_sa_ps2_rural_offroad_hills_ranch.mp4",           "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "45_b3_gta3_vice_city_ps2_comparison.mp4",                  "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_gta3_vc},
        {"file": "33_b5_gta_sa_ps2_red_county_mist_night.mp4",               "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},
        {"file": "35_b5_gta_sa_ps2_san_fierro_hills_view.mp4",               "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "36_b5_gta_sa_ps2_desert_sunset_highway_race.mp4",          "motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "37_b5_gta_sa_ps2_urban_dusk_cruise.mp4",                   "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "50_b3_gta_sa_los_santos_distant_skyline_lod.mp4",          "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_skyline},
        {"file": "17_b3_gta_sa_los_santos_skyline_distant_buildings_lod.mp4","motion": "pan-right", "rate": 0.96, "offset": 0,   "start": None},
        {"file": "18_b3_gta_sa_ps2_downtown_underpass_bmx.mp4",              "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "20_b3_gta_sa_ps2_freeway_viaduct_overpass.mp4",            "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},

        # --- BLOCO 4: O MISTÉRIO DOS CARROS REPETIDOS (11423 .. 14049) ---
        {"file": "25_b4_gta_sa_ps2_lowrider_car_meeting_street.mp4",         "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": blocks[4]["breatherStartFrame"]},
        {"file": "24_b4_gta_sa_ps2_identical_cars_repeating_traffic.mp4",    "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": a_infernus},
        {"file": "27_b4_gta_sa_ps2_night_cruising_cars_neon.mp4",            "motion": "zoom-out",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "30_b4_gta_sa_ps2_street_traffic_random_encounters.mp4",    "motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "21_b3_gta_sa_ps2_night_city_lights_reflection.mp4",        "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "53_b4_gta_sa_ps2_police_ambulance_chase.mp4",              "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": a_policia},
        {"file": "46_b4_gta_sa_ps2_highway_traffic_cars.mp4",                "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": a_algoritmo},
        {"file": "54_b4_gta_sa_ps2_pedestrians_sidewalk_crowd.mp4",          "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": a_pedestres},
        {"file": "23_b3_gta_sa_ps2_ganton_palm_trees_street.mp4",            "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},

        # --- BLOCO 5: CÉU FLUTUANTE E NEBLINA TIMECYC (14049 .. 16580) ---
        {"file": "41_b6_gta_sa_ps2_grove_street_night_walk.mp4",             "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": blocks[5]["breatherStartFrame"]},
        {"file": "47_b5_gta_sa_interior_cj_house_heaven.mp4",                "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_casa_cj},
        {"file": "25_b4_gta_sa_ps2_lowrider_car_meeting_street.mp4",         "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "31_b5_gta_sa_orange_smog_sunset_los_santos.mp4",           "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": a_neblina},
        {"file": "32_b5_gta_sa_ps2_smog_horizon_palm_trees.mp4",             "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "33_b5_gta_sa_ps2_red_county_mist_night.mp4",               "motion": "pan-right", "rate": 0.96, "offset": 120, "start": None},
        {"file": "37_b5_gta_sa_ps2_urban_dusk_cruise.mp4",                   "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "17_b3_gta_sa_los_santos_skyline_distant_buildings_lod.mp4","motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "48_b5_gta_sa_ps2_vs_pc_orange_haze_skygfx.mp4",            "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": a_skygfx},

        # --- BLOCO 6: O ÁPICE DO PS2 + PONTE CRASH BANDICOOT PS1 (16580 .. 18733) ---
        {"file": "38_b6_gta_sa_ps2_night_highway_legacy_montage.mp4",        "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": blocks[6]["breatherStartFrame"]},
        {"file": "42_b6_gta_sa_ps2_diner_interior_nostalgia.mp4",            "motion": "pan-right", "rate": 0.96, "offset": 0,   "start": None},
        {"file": "13_b2_gta_sa_ps2_countryside_bridges_train_area.mp4",      "motion": "zoom-out",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "29_b4_gta_sa_ps2_los_santos_boulevard_chase.mp4",          "motion": "pan-left",  "rate": 0.96, "offset": 120, "start": None},
        {"file": "31_b5_gta_sa_orange_smog_sunset_los_santos.mp4",           "motion": "zoom-in",   "rate": 0.96, "offset": 120, "start": None},
        {"file": "46_b4_gta_sa_ps2_highway_traffic_cars.mp4",                "motion": "pan-right", "rate": 0.96, "offset": 120, "start": None},
        # Ponte Final Crash Bandicoot PS1
        {"file": "49_b6_crash_bandicoot_ps1_bridge_preview.mp4",             "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_crash_bridge},
        {"file": "broll/crash_ps1/01_ps1_console_power_on_boot_logo.mp4",    "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},
        {"file": "broll/crash_ps1/07_ps1_cdrom_laser_drive_close_up.mp4",    "motion": "zoom-out",  "rate": 0.98, "offset": 0,   "start": None},
        {"file": "broll/crash_ps1/05_crash1_nsanity_beach_gameplay.mp4",     "motion": "zoom-in",   "rate": 0.98, "offset": 0,   "start": None},
    ]

    # Validação de cobertura dos 39 MP4s de gta_sa_ps2 + limites de repetição
    gta_dir = public_dir / "broll" / "gta_sa_ps2"
    all_gta_gameplay = sorted(p.name for p in gta_dir.glob("*.mp4") if not p.name.startswith("hf_diagram_"))
    used_gta = {Path(x["file"]).name for x in spec if not "/" in x["file"]}
    missing_gta = set(all_gta_gameplay) - used_gta
    assert not missing_gta, f"MP4s GTA não utilizados na timeline: {sorted(missing_gta)}"

    seen_counts: Dict[str, int] = {}
    for item in spec:
        p, src_rel = resolve_media_path(public_dir, item["file"])
        if not p.exists():
            raise FileNotFoundError(f"MP4 ausente: {p}")
        item["src_rel"] = src_rel
        dur, _ = probe_video_frames(p)
        item["dur_sec"] = dur
        off = item.get("offset", 0)
        avail_sec = max(1.0, dur - off / FPS)
        item["max_frames"] = math.floor((avail_sec / item["rate"]) * FPS) - 6
        base = Path(item["file"]).name
        seen_counts[base] = seen_counts.get(base, 0) + 1
        assert seen_counts[base] <= 2, f"Clipe {base} usado mais de 2x na timeline!"
        if base.startswith(SPECIAL_NO_REPEAT_PREFIXES):
            assert seen_counts[base] == 1, f"Clipe especial {base} repetido!"

    anchors = [idx for idx, it in enumerate(spec) if it["start"] is not None]
    assert anchors[0] == 0
    for k in range(len(anchors) - 1):
        s_a = spec[anchors[k]]["start"]
        s_b = spec[anchors[k + 1]]["start"]
        assert s_a < s_b, (
            f"Âncoras fora de ordem: {spec[anchors[k]]['file']} ({s_a}) >= "
            f"{spec[anchors[k + 1]]['file']} ({s_b})"
        )

    for a_pos in range(len(anchors)):
        i0 = anchors[a_pos]
        s_frame = spec[i0]["start"]
        if a_pos + 1 < len(anchors):
            i1 = anchors[a_pos + 1]
            e_frame = spec[i1]["start"]
        else:
            i1 = len(spec)
            e_frame = total_frames
        _allocate_group_frames(spec[i0:i1], s_frame, e_frame)

    # Verifica distância mínima >= 2400f (80s) para eventuais segundos usos
    last_pos: Dict[str, int] = {}
    for it in spec:
        base = Path(it["file"]).name
        sf = it["startFrame"]
        ef = sf + it["durationInFrames"]
        if base in last_pos:
            gap = sf - last_pos[base]
            assert gap >= 2200, f"Repetição muito próxima para {base}: gap={gap}f"
        last_pos[base] = ef

    return [
        {
            "id": f"bg_{idx:02d}_{Path(it['file']).stem}",
            "layer": "background",
            "src": it["src_rel"],
            "type": "video",
            "media_type": "video",
            "startFrame": it["startFrame"],
            "durationInFrames": it["durationInFrames"],
            "start_offset_frames": it.get("offset", 0),
            "playback_rate": round(it["rate"], 3),
            "loop": False,
            "video_duration_sec": round(it["dur_sec"], 3),
            "camera_effect": it["motion"],
            "console_label": infer_clip_badge(it["src_rel"])[0],
            "game_title": infer_clip_badge(it["src_rel"])[1],
        }
        for idx, it in enumerate(spec, 1)
    ]


def build_gta_timeline(public_dir: Path, pacing_meta: Dict[str, Any]) -> Dict[str, Any]:
    total_frames = pacing_meta["total_frames"]
    tail_frames = pacing_meta.get("tail_frames", 84)
    intro_win = pacing_meta["intro_bumper"]
    breathers = pacing_meta["breathers"]
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}

    background_clips = build_background_schedule(public_dir, pacing_meta)

    b1_s = blocks[1]["contentStartFrame"]
    b2_s = blocks[2]["contentStartFrame"]
    b3_s = blocks[3]["contentStartFrame"]
    b4_s = blocks[4]["contentStartFrame"]
    b5_s = blocks[5]["contentStartFrame"]
    b6_s = blocks[6]["contentStartFrame"]

    # Âncoras exatas na narração GTA SA PS2
    f_hook_3cidades = find_word_frame(pacing_meta, "três", 120) or 171
    f_38km = find_word_frame(pacing_meta, "38", 300) or 385
    f_hook_32mb = find_word_frame(pacing_meta, "32", 450) or 573
    f_hook_radios = find_word_frame(pacing_meta, "11", 1050) or 1196

    f_locadora = find_word_frame(pacing_meta, "locadora", b1_s) or (b1_s + 38)
    f_3mapas = find_word_frame(pacing_meta, "três", b1_s + 500) or (b1_s + 859)
    f_reuniao = find_word_frame(pacing_meta, "reunião", b1_s + 1100) or (b1_s + 1450)
    f_leslie = find_word_frame(pacing_meta, "Leslie", b1_s + 1300) or 3649
    f_derrubou = find_word_frame(pacing_meta, "derrubou", b1_s + 1700) or 4106

    f_frag = find_word_frame(pacing_meta, "fragmentação", b2_s) or (b2_s + 720)
    f_adam = find_word_frame(pacing_meta, "Adam", b2_s + 800) or (b2_s + 1090)
    f_juntava = find_word_frame(pacing_meta, "juntava", b2_s + 1200) or 5815
    f_2e4kb = find_word_frame(pacing_meta, "KB", b2_s + 1400) or (b2_s + 1770)
    f_dvd5 = find_word_frame(pacing_meta, "DVD5", b2_s + 2200) or (b2_s + 2567)
    f_radio_b2 = find_word_frame(pacing_meta, "11", b2_s + 2400) or (b2_s + 2695)
    f_hydra = find_word_frame(pacing_meta, "Hydra", b2_s + 2900) or (b2_s + 3316)

    f_edram = find_word_frame(pacing_meta, "eDRAM", b3_s) or (b3_s + 307)
    f_compart = find_word_frame(pacing_meta, "compartilhado", b3_s + 900) or (b3_s + 1433)
    f_fundidos = find_word_frame(pacing_meta, "fundidos", b3_s + 1400) or 9968
    f_blocos_b3 = find_word_frame(pacing_meta, "blocos", b3_s + 1700) or (b3_s + 2110)

    f_infernus = find_word_frame(pacing_meta, "Infernus", b4_s + 100) or (b4_s + 233)
    f_cinco_copias = find_word_frame(pacing_meta, "tinha", b4_s + 350) or 11904
    f_obbe_b4 = find_word_frame(pacing_meta, "Obbe", b4_s + 600) or 12229
    f_7a8 = find_word_frame(pacing_meta, "80", b4_s + 800) or (b4_s + 900)
    f_7a8_ram = find_word_frame(pacing_meta, "RAM", b4_s + 950) or 12480

    f_heaven = find_word_frame(pacing_meta, "Heaven", b5_s + 200) or (b5_s + 505)
    f_timecyc = find_word_frame(pacing_meta, "timecyc", b5_s + 900) or (b5_s + 1148)
    f_skygfx = find_word_frame(pacing_meta, "SkyGfx", b5_s + 1900) or (b5_s + 2350)

    f_genios = find_word_frame(pacing_meta, "gênios", b6_s) or (b6_s + 190)
    f_iconica = find_word_frame(pacing_meta, "icônica", b6_s + 600) or (b6_s + 904)
    f_memory_save = find_word_frame(pacing_meta, "salva", b6_s + 1300) or 18077
    seg_cta = find_seg_matching(pacing_meta, ["comenta", "memory card", "inscreve"], b6_s + 800)
    f_cta_start = seg_cta["start_frame"] if seg_cta else (total_frames - 890)
    seg_cta_end = find_seg_matching(pacing_meta, ["memory card", "bloco 1"], f_cta_start)
    f_cta_end = seg_cta_end["end_frame"] if seg_cta_end else (f_cta_start + 305)

    seg_crash = find_seg_matching(pacing_meta, ["crash", "naughty dog", "clica agora"], b6_s + 1100)
    f_crash_bridge = seg_crash["start_frame"] if seg_crash else (total_frames - 565)

    cta_start = max(b6_s + 1100, min(17965, f_crash_bridge - 196))
    cta_dur = min(190, max(160, (f_crash_bridge - 8) - cta_start))

    outro_dur = min(84, tail_frames)
    outro_start = max(f_crash_bridge + 350, total_frames - outro_dur)

    # 6 Diagramas/Boards V3 (fullscreen) + 9 Archival Cutouts + Outro (84f)
    # ZERO repetição de arquivos (ps2_motherboard_top.jpg já aparece no diagrama 1, não repetir como cutout!)
    ov_specs: List[Tuple[str, int, int, str]] = [
        ("hf_diagram_gta_ps2_hardware.mp4",       max(450, f_hook_32mb - 20), 195, ""),
        ("gta_san_andreas_ps2_boxart.jpg",        f_locadora - 12,            105, "GTA SAN ANDREAS • 26 OUT 2004"),
        ("gta_sa_san_andreas_full_map.png",       f_3mapas - 15,              105, "MAPA COMPLETO • ~38 KM² SEM LOADING"),
        ("hf_diagram_gta_reuniao_devs.mp4",       f_reuniao - 2,              270, ""),
        ("adam_fowler_rockstar_north.jpg",        f_adam - 10,                110, "ADAM FOWLER • RENDERWARE"),
        ("ps2_tool_devkit_archive.jpg",           f_juntava - 25,             125, "DEVKIT PS2 TOOL • RAM MANAGER"),
        ("hf_diagram_gta_dvd_blocks.mp4",         f_2e4kb - 35,               195, ""),
        ("gta_sa_ps2_dvd_disc_closeup.jpg",       f_dvd5 - 18,                105, "DVD5 4,7 GB • LEITOR 4X DO PS2"),
        ("ps2_fat_console.jpg",                   f_edram - 40,               105, "PLAYSTATION 2 • 4 MB eDRAM"),
        ("hf_diagram_gta_shared_lod.mp4",         f_fundidos - 53,            195, ""),
        ("obbe_vermeij_portrait.jpg",             f_obbe_b4 - 8,              105, "OBBE VERMEIJ • EX-DIRETOR TÉCNICO DA ROCKSTAR NORTH"),
        ("hf_diagram_gta_traffic_pool.mp4",       f_7a8_ram - 20,             195, ""),
        ("hf_diagram_gta_fog_split.mp4",          f_timecyc - 16,             195, ""),
        ("gta_sa_ps2_disc_and_manual.jpg",        f_genios - 12,              105, "DISCO E MANUAL ORIGINAL • PS2"),
        ("ps2_fat_console_vertical_set.jpg",      f_iconica - 20,             105, "ÁPICE DO HARDWARE DE 128 BITS"),
        ("bear_pixel_br_official_logo_retro.png", outro_start,                outro_dur, ""),
    ]

    blocked = [
        (intro_win["startFrame"] - 4, intro_win["endFrame"] + 4),
        *[(b["startFrame"] - 4, b["endFrame"] + 4) for b in breathers],
        (cta_start - 4, cta_start + cta_dur + 4),
    ]

    image_overlays: List[Dict[str, Any]] = []
    prev_end = -10
    for idx, (fname, sf, dur, cap_text) in enumerate(ov_specs):
        p, src_rel = resolve_media_path(public_dir, fname)
        if not p.exists():
            raise FileNotFoundError(f"Asset overlay ausente: {p}")

        is_outro = Path(fname).name == "bear_pixel_br_official_logo_retro.png"
        if is_outro:
            s = outro_start
            e = min(total_frames, outro_start + outro_dur)
        else:
            s = max(sf, prev_end + 115 if idx > 0 else sf)
            e = min(outro_start - 8, s + dur)
            for bs, be in blocked:
                if s < be and e > bs:
                    if s < bs < e and (bs - 4 - s) >= 75:
                        e = bs - 4
                    else:
                        s = be + 6
                        e = min(outro_start - 8, s + dur)

        if e - s < 65:
            raise RuntimeError(f"Overlay {fname} ficou curto ({s}..{e} = {e-s}f)")
        prev_end = e

        is_vid_ov = fname.lower().endswith((".mp4", ".webm", ".mov"))
        ov_entry: Dict[str, Any] = {
            "id": f"ov_{idx + 1:02d}_{Path(fname).stem}",
            "layer": "channel_outro" if is_outro else "image_overlay",
            "src": src_rel,
            "type": "video" if is_vid_ov else "image",
            "media_type": "video" if is_vid_ov else "image",
            "display_mode": (
                "fullscreen"
                if is_vid_ov
                else ("legacy" if is_outro else "archival_cutout")
            ),
            "startFrame": s,
            "durationInFrames": e - s,
            "camera_effect": "zoom-in" if idx % 2 == 0 else "zoom-out",
        }
        if not is_outro and not is_vid_ov and cap_text:
            ov_entry["caption_label"] = cap_text
            ov_entry["tilt_deg"] = -1.4 if idx % 2 == 0 else 1.4
        image_overlays.append(ov_entry)

    # Micro-legendas pontuais V2 (zero conflito com overlays, breathers, intro, outro, CTA)
    extra_caps: List[Tuple[int, int, str, str]] = [
        (f_hook_3cidades - 4, 88, "3 CIDADES • 38 KM² • 0 LOADINGS", "Press Start 2P"),
        (f_38km - 6,          85, "~38 KM² • ZERO TELAS DE LOADING", "VT323"),
        (f_hook_radios - 6,   85, "32 MB RAM • 11 ESTAÇÕES DE RÁDIO", "VT323"),
        (f_derrubou - 6,      88, "ROCKSTAR NORTH • DERRUBARAM AS PAREDES", "VT323"),
        (f_adam + 118,        95, "ADAM FOWLER • RENDERWARE RAM MANAGER", "Press Start 2P"),
        (f_radio_b2 - 5,      85, "DVD5 4,7 GB • 11 RÁDIOS • 150+ MÚSICAS", "VT323"),
        (f_blocos_b3 - 15,    88, "LOD COMPARTILHADO • 4 MB eDRAM", "Press Start 2P"),
        (f_cinco_copias - 4,  85, "80 CARROS NO DISCO • 7 A 8 NA RAM", "VT323"),
        (f_heaven - 15,       85, "INTERIORES NO CÉU • HEAVEN", "VT323"),
        (f_skygfx - 17,       88, "MOD SKYGFX • VISUAL ORIGINAL DO PS2", "Press Start 2P"),
    ]
    all_ov_ranges = [(ov["startFrame"], ov["startFrame"] + ov["durationInFrames"]) for ov in image_overlays]
    all_caps_existing: List[Tuple[int, int]] = []
    caption_overlays: List[Dict[str, Any]] = []
    for ec_idx, (cs, cdur, ctext, cfont) in enumerate(extra_caps, 1):
        ce = cs + cdur
        conflicts = any(cs < be and ce > bs for bs, be in blocked + all_ov_ranges + all_caps_existing)
        if not conflicts and ce < outro_start:
            caption_overlays.append({
                "id": f"cap_extra_{ec_idx:02d}",
                "layer": "caption_overlay",
                "src": "",
                "type": "caption",
                "startFrame": cs,
                "durationInFrames": cdur,
                "caption_label": ctext,
                "caption_font": cfont,
            })
            all_caps_existing.append((cs, ce))

    breather_items = [
        {
            "id": f"breather_b{br['block']}",
            "layer": "breather",
            "src": "",
            "type": "breather",
            "is_breather": True,
            "startFrame": br["startFrame"],
            "durationInFrames": br["durationInFrames"],
            "breather_subtitle": "",
            "breather_title": br["title"],
        }
        for br in breathers
    ]

    intro_item = {
        "id": "intro_bumper_16bit",
        "layer": "intro_bumper",
        "src": "",
        "type": "intro_bumper",
        "is_intro_bumper": True,
        "startFrame": intro_win["startFrame"],
        "durationInFrames": intro_win["durationInFrames"],
    }

    cta_item = {
        "id": "cta_retro_ending",
        "layer": "cta_overlay",
        "src": "",
        "type": "cta_overlay",
        "startFrame": cta_start,
        "durationInFrames": cta_dur,
    }

    timeline = (
        background_clips
        + [intro_item]
        + breather_items
        + image_overlays
        + sorted(caption_overlays, key=lambda x: x["startFrame"])
        + [cta_item]
    )
    timeline[0]["total_frames"] = total_frames

    # --- ÁUDIO: TEMA CLÁSSICO NO COLD OPEN + 6 BGM TRACKS CALIBRADAS PARA LOCUÇÃO -15.5 LUFS ---
    bgm_tracks = [
        {
            "src": "music/gta_sa_ps2/bgm_00_cold_open_loading_theme.mp3",
            "startFrame": 48,
            "durationInFrames": 550,
            "baseVolume": 0.56,
        },
        {
            "src": "music/gta_sa_ps2/bgm_01_b1_los_santos_night_bass.mp3",
            "startFrame": 555,
            "durationInFrames": (breathers[1]["startFrame"] + 30) - 555,
            "baseVolume": 0.48,
        },
        {
            "src": "music/gta_sa_ps2/bgm_02_b2_dvd_streaming_pulse.mp3",
            "startFrame": breathers[1]["startFrame"],
            "durationInFrames": (breathers[2]["startFrame"] + 30) - breathers[1]["startFrame"],
            "baseVolume": 0.54,
        },
        {
            "src": "music/gta_sa_ps2/bgm_03_b3_los_santos_horizon_tech.mp3",
            "startFrame": breathers[2]["startFrame"],
            "durationInFrames": (breathers[3]["startFrame"] + 30) - breathers[2]["startFrame"],
            "baseVolume": 0.52,
        },
        {
            "src": "music/gta_sa_ps2/bgm_04_b4_traffic_groove_mystery.mp3",
            "startFrame": breathers[3]["startFrame"],
            "durationInFrames": (breathers[4]["startFrame"] + 30) - breathers[3]["startFrame"],
            "baseVolume": 0.46,
        },
        {
            "src": "music/gta_sa_ps2/bgm_05_b5_orange_haze_synth_warm.mp3",
            "startFrame": breathers[4]["startFrame"],
            "durationInFrames": (breathers[5]["startFrame"] + 30) - breathers[4]["startFrame"],
            "baseVolume": 0.47,
        },
        {
            "src": "music/gta_sa_ps2/bgm_06_b6_legacy_emotional_synth.mp3",
            "startFrame": breathers[5]["startFrame"],
            "durationInFrames": total_frames - breathers[5]["startFrame"],
            "baseVolume": 0.49,
        },
    ]

    # Lookup exato das entradas de diagramas para disparar SFX sincronizado
    diag_starts = {
        Path(ov["src"]).stem: ov["startFrame"]
        for ov in image_overlays
        if ov["display_mode"] == "fullscreen"
    }
    f_policia = find_word_frame(pacing_meta, "polícia", b4_s + 600) or (f_infernus + 1080)
    diag_reuniao = diag_starts.get("hf_diagram_gta_reuniao_devs", f_reuniao - 2)

    sfx_events: List[Dict[str, Any]] = [
        {"src": "sfx/gta_sa_ps2/sfx_ps2_disc_spin_boot.wav",        "startFrame": 4,                                                                   "durationInFrames": 120, "volume": 0.11},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_select.wav",        "startFrame": diag_starts.get("hf_diagram_gta_ps2_hardware", 553),                 "durationInFrames": 18,  "volume": 0.18},
        {"src": "sfx/gta_sa_ps2/sfx_retro_document_flip.wav",       "startFrame": diag_reuniao,                                                        "durationInFrames": 20,  "volume": 0.14},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav",    "startFrame": diag_reuniao + 36,                                                   "durationInFrames": 12,  "volume": 0.11},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav",    "startFrame": diag_reuniao + 70,                                                   "durationInFrames": 12,  "volume": 0.11},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav",    "startFrame": diag_reuniao + 110,                                                  "durationInFrames": 12,  "volume": 0.11},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav",    "startFrame": diag_reuniao + 141,                                                  "durationInFrames": 12,  "volume": 0.11},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_select.wav",        "startFrame": diag_reuniao + 181,                                                  "durationInFrames": 18,  "volume": 0.13},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_cheat_activated.wav",    "startFrame": f_derrubou,                                                          "durationInFrames": 32,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_cheat_activated.wav",    "startFrame": diag_starts.get("hf_diagram_gta_dvd_blocks", f_2e4kb),             "durationInFrames": 32,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_data_sector_snap.wav",          "startFrame": diag_starts.get("hf_diagram_gta_dvd_blocks", f_2e4kb) + 18,        "durationInFrames": 18,  "volume": 0.13},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_radio_dial.wav",         "startFrame": f_radio_b2,                                                          "durationInFrames": 26,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_jet_flyby_whoosh.wav",          "startFrame": max(b2_s, f_hydra - 10),                                             "durationInFrames": 84,  "volume": 0.13},
        {"src": "sfx/gta_sa_ps2/sfx_hardware_chip_ping.wav",        "startFrame": f_edram,                                                             "durationInFrames": 18,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_camera_shutter.wav",     "startFrame": diag_starts.get("hf_diagram_gta_shared_lod", f_fundidos - 53) + 44,  "durationInFrames": 20,  "volume": 0.18},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_police_siren_blip.wav",  "startFrame": f_policia,                                                           "durationInFrames": 12,  "volume": 0.10},
        {"src": "sfx/gta_sa_ps2/sfx_car_door_lock_alert.wav",       "startFrame": diag_starts.get("hf_diagram_gta_traffic_pool", f_7a8_ram - 20) + 32, "durationInFrames": 18,  "volume": 0.17},
        {"src": "sfx/gta_sa_ps2/sfx_door_teleport_chime.wav",       "startFrame": max(b5_s, f_heaven + 6),                                             "durationInFrames": 18,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_film_split_whoosh.wav",         "startFrame": diag_starts.get("hf_diagram_gta_fog_split", f_timecyc),            "durationInFrames": 20,  "volume": 0.16},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_cheat_activated.wav",    "startFrame": f_skygfx,                                                            "durationInFrames": 32,  "volume": 0.15},
        {"src": "sfx/gta_sa_ps2/sfx_memory_card_save_beep.wav",     "startFrame": cta_start,                                                           "durationInFrames": 18,  "volume": 0.17},
        {"src": "sfx/gta_sa_ps2/sfx_gta_sa_respect_stinger.wav",    "startFrame": f_memory_save,                                                       "durationInFrames": 86,  "volume": 0.16},
    ]

    cutout_sfx_idx = 0
    for ov in image_overlays:
        if ov["layer"] == "image_overlay" and ov["display_mode"] == "archival_cutout":
            use_menu = (cutout_sfx_idx % 2 == 0)
            sfx_events.append({
                "src": "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav" if use_menu else "sfx/gta_sa_ps2/sfx_retro_document_flip.wav",
                "startFrame": ov["startFrame"],
                "durationInFrames": 12 if use_menu else 18,
                "volume": 0.14,
            })
            cutout_sfx_idx += 1

    for tr in bgm_tracks:
        p = public_dir / tr["src"]
        if not p.exists():
            raise FileNotFoundError(f"BGM ausente: {p}")
    for sv in sfx_events:
        p = public_dir / sv["src"]
        if not p.exists():
            raise FileNotFoundError(f"SFX ausente: {p}")

    return {
        "timeline": timeline,
        "bgm_sfx": {
            "bgmTracks": bgm_tracks,
            "sfxEvents": sorted(sfx_events, key=lambda x: x["startFrame"]),
        },
        "stats": {
            "background_count": len(background_clips),
            "image_count": sum(1 for o in image_overlays if o["layer"] == "image_overlay"),
            "diagram_count": sum(1 for o in image_overlays if o["display_mode"] == "fullscreen"),
            "caption_count": len(caption_overlays),
            "breather_count": len(breather_items),
            "cta_start": cta_start,
            "cta_end": cta_start + cta_dur,
            "outro_start": outro_start,
            "outro_end": outro_start + outro_dur,
            "total_frames": total_frames,
        },
    }


def _assemble_short_audio_from_normalized(
    parts: List[Tuple[AudioSegment, int, int, int]],
    out_mp3: Path,
    atempo: float,
) -> float:
    """
    Concatena segmentos já normalizados (-15.5 LUFS, stereo 48kHz @ 1.0x) na ordem
    [Abertura] + [Miolo] + [Loop], aplica `atempo` individual e grava MP3 48kHz stereo 192k.
    """
    joined = AudioSegment.empty()
    for seg_aud, s_ms, e_ms, gap_before_ms in parts:
        if gap_before_ms > 0:
            joined += (
                AudioSegment.silent(duration=gap_before_ms, frame_rate=seg_aud.frame_rate)
                .set_channels(seg_aud.channels)
                .set_sample_width(seg_aud.sample_width)
            )
        piece = seg_aud[max(0, s_ms): min(len(seg_aud), e_ms)]
        if len(piece) > 20:
            piece = piece.fade_in(6).fade_out(6)
        joined += piece

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gta_short_aud_") as tmpdir:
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


def _transcribe_short_words(mp3_path: Path, model: WhisperModel) -> List[Dict[str, Any]]:
    raw_segs, _ = model.transcribe(
        str(mp3_path),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt=(
            "GTA San Andreas no PlayStation 2. Rockstar North, Obbe Vermeij, Leslie Benzies, "
            "Aaron Garbut, Adam Fowler, RenderWare, Los Santos, San Fierro, Las Venturas, "
            "Infernus, Graphics Synthesizer, eDRAM, VRAM, RAM, DVD5, timecyc, SkyGfx, "
            "32 MB, 4 MB, 4,7 GB, 2 KB, 4 KB, Tetris, loading."
        ),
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

    cleaned = clean_gta_words(raw_words)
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


def build_short_scenes(
    public_dir: Path,
    total_frames: int,
    scene_defs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    n = len(scene_defs)
    scenes: List[Dict[str, Any]] = []
    cursor = 0
    seen_bg: set[str] = set()

    for i, item in enumerate(scene_defs):
        rel_src = item["src"]
        bg_rel = item.get("bg")
        scene_label = item.get("label")
        target_end = total_frames if i == n - 1 else min(total_frames, int(item["end_frame"]))
        dur = max(1, target_end - cursor)

        p = public_dir / rel_src
        if not p.exists():
            raise FileNotFoundError(f"Asset do corte vertical ausente: {p}")

        is_overlay_card = bg_rel is not None or rel_src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        if is_overlay_card:
            assert bg_rel is not None
            bgp = public_dir / bg_rel
            if not bgp.exists():
                raise FileNotFoundError(f"BG de card ausente: {bgp}")
            _, bg_safe = probe_video_frames(bgp)
            if Path(rel_src).name.startswith("hf_diagram_"):
                diag_dur, _ = probe_video_frames(p)
                diag_raw_frames = max(1, math.floor(diag_dur * FPS))
                assert dur <= diag_raw_frames, (
                    f"Diagrama {rel_src} excedeu {diag_raw_frames}f no vertical: {dur}f"
                )
                clip_frames = dur
            else:
                clip_frames = min(dur + 30, 185)
            bg_clip_frames = bg_safe
            bg_src = bg_rel
        else:
            _, vid_safe = probe_video_frames(p)
            clip_frames = min(dur + 4, vid_safe)
            bg_clip_frames = vid_safe
            bg_src = rel_src

        assert bg_src not in seen_bg, f"Video de fundo repetido no mesmo vertical: {bg_src}"
        seen_bg.add(bg_src)

        entry: Dict[str, Any] = {
            "id": Path(rel_src).stem,
            "src": rel_src,
            "media_type": "image" if is_overlay_card else "video",
            "background_video": bg_src,
            "background_clip_frames": bg_clip_frames,
            "clip_frames": clip_frames,
            "start_frame": cursor,
            "end_frame": cursor + dur,
        }
        if scene_label:
            entry["scene_label"] = scene_label
        scenes.append(entry)
        cursor += dur

    assert cursor == total_frames
    return scenes


def _find_short_word_frame(words: List[Dict[str, Any]], substr: str, after: int = 0) -> Optional[int]:
    needle = substr.lower()
    for w in words:
        sf = int(w["start_frame"])
        if sf >= after and needle in w["word"].lower():
            return sf
    return None


def _resolve_anchored_short_scenes(
    scene_specs: List[Dict[str, Any]],
    total_frames: int,
) -> List[Dict[str, Any]]:
    resolved: List[Dict[str, Any]] = []
    prev_end = 0
    remaining = len(scene_specs)
    for idx, s in enumerate(scene_specs):
        remaining -= 1
        if remaining == 0:
            end_f = total_frames
        else:
            raw_end = int(s["end_frame"])
            min_end = prev_end + 45
            max_end = total_frames - remaining * 45
            end_f = max(min_end, min(max_end, raw_end))
            # Diagramas HyperFrames têm duração fechada (270f para reuniao_devs; 195f nos demais)
            src_name = Path(s["src"]).name
            if src_name == "hf_diagram_gta_reuniao_devs.mp4":
                if end_f - prev_end > 270:
                    end_f = prev_end + 268
            elif src_name.startswith("hf_diagram_") and end_f - prev_end > 192:
                end_f = prev_end + 190
        item = {k: v for k, v in s.items()}
        item["end_frame"] = end_f
        resolved.append(item)
        prev_end = end_f
    return resolved


def _apply_vertical_audio_upgrade(entry: Dict[str, Any], public_dir: Path) -> Dict[str, Any]:
    """Injeta SFX autênticos do GTA SA + calibragem West Coast G-Funk sem alterar legendas ou áudio de voz."""
    comp_id = entry["compositionId"]
    words = entry.get("words") or []
    scenes = entry.get("scenes") or []
    total_f = int(entry.get("total_frames") or 1500)

    is_gfunk = entry.get("slot_type") == "youtube_short"
    entry["bgm_volume"] = 0.095 if is_gfunk else 0.11
    entry["transition_sfx"] = "sfx/gta_sa_ps2/sfx_gta_sa_menu_select.wav"
    entry["overlay_sfx"] = "sfx/gta_sa_ps2/sfx_gta_sa_menu_hover_back.wav"
    entry["cta_sfx"] = "sfx/gta_sa_ps2/sfx_gta_sa_respect_stinger.wav"

    diag_scene = next(
        (sc for sc in scenes if sc["id"].startswith("hf_diagram_") and sc["id"] != "hf_diagram_gta_reuniao_devs"),
        None,
    )
    diag_f = int(diag_scene["start_frame"]) if diag_scene else total_f // 2
    sfx_events: List[Dict[str, Any]] = []

    if comp_id == "GTAShort01":
        f_entr = _find_short_word_frame(words, "entrava", 250) or 334
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_car_door_lock_alert.wav", "start_frame": f_entr, "duration_frames": 22, "volume": 0.12})
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_data_sector_snap.wav", "start_frame": diag_f + 4, "duration_frames": 20, "volume": 0.13})
    elif comp_id == "GTAShort02":
        f_derr = _find_short_word_frame(words, "derrubou", 1250) or 1411
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_ps2_disc_spin_boot.wav", "start_frame": 0, "duration_frames": 60, "volume": 0.09})
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_gta_sa_cheat_activated.wav", "start_frame": f_derr, "duration_frames": 28, "volume": 0.11})
    elif comp_id == "GTAShort03":
        f_sky = _find_short_word_frame(words, "SkyGfx", 1000) or 1396
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_film_split_whoosh.wav", "start_frame": diag_f, "duration_frames": 20, "volume": 0.13})
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_gta_sa_cheat_activated.wav", "start_frame": f_sky, "duration_frames": 28, "volume": 0.12})
    elif comp_id == "GTATikTok01":
        f_rad = _find_short_word_frame(words, "11", 1500) or _find_short_word_frame(words, "rádios", 1500) or 1873
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_data_sector_snap.wav", "start_frame": diag_f + 4, "duration_frames": 20, "volume": 0.14})
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_gta_sa_radio_dial.wav", "start_frame": f_rad, "duration_frames": 40, "volume": 0.13})
    elif comp_id == "GTATikTok02":
        f_edr = _find_short_word_frame(words, "eDRAM", 300) or 493
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_hardware_chip_ping.wav", "start_frame": f_edr, "duration_frames": 18, "volume": 0.14})
        sfx_events.append({"src": "sfx/gta_sa_ps2/sfx_gta_sa_camera_shutter.wav", "start_frame": diag_f + 44, "duration_frames": 22, "volume": 0.15})

    for rel in (entry["transition_sfx"], entry["overlay_sfx"], entry["cta_sfx"], *[ev["src"] for ev in sfx_events]):
        p = public_dir / rel
        if not p.exists():
            raise FileNotFoundError(f"SFX vertical ausente: {p}")

    entry["sfx_events"] = sfx_events
    return entry


def build_s1_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
    f_voce = (_find_short_word_frame(words, "Você", 130) or 168) - 6
    f_dois = (_find_short_word_frame(words, "dois", 320) or 373) - 8
    f_mas = (_find_short_word_frame(words, "Mas", 520) or 576) - 8
    f_disco = (_find_short_word_frame(words, "gravados", 730) or 776) + 6
    f_e_como = (_find_short_word_frame(words, "carrão", 940) or 1013) - 24
    diag_end = min(f_disco + 188, f_e_como)
    f_alg = (_find_short_word_frame(words, "algoritmo", 1120) or 1194) - 12
    f_sem = (_find_short_word_frame(words, "sem", 1300) or 1342) - 6
    return _resolve_anchored_short_scenes([
        {"src": "broll/gta_sa_ps2/24_b4_gta_sa_ps2_identical_cars_repeating_traffic.mp4", "bg": None, "end_frame": f_voce, "label": "PLAYSTATION 2 • CARROS REPETIDOS"},
        {"src": "broll/gta_sa_ps2/05_b1_gta_sa_ps2_grove_street_afternoon_cruise.mp4", "bg": None, "end_frame": f_dois, "label": "PROCURANDO UM INFERNUS RARO"},
        {"src": "broll/gta_sa_ps2/25_b4_gta_sa_ps2_lowrider_car_meeting_street.mp4", "bg": None, "end_frame": f_mas, "label": "5 CÓPIAS IDÊNTICAS NA RUA"},
        {"src": "broll/gta_sa_ps2/51_b1_obbe_vermeij_interview_doc.mp4", "bg": None, "end_frame": f_disco, "label": "OBBE VERMEIJ • EX-DIRETOR TÉCNICO"},
        {"src": "broll/gta_sa_ps2/hf_diagram_gta_traffic_pool.mp4", "bg": "broll/gta_sa_ps2/30_b4_gta_sa_ps2_street_traffic_random_encounters.mp4", "end_frame": diag_end, "label": "DIAGRAMA • 80 CARROS -> 7 A 8 NA RAM"},
        {"src": "broll/gta_sa_ps2/29_b4_gta_sa_ps2_los_santos_boulevard_chase.mp4", "bg": None, "end_frame": f_alg, "label": "CARRÃO RARO OCUPANDO UMA VAGA"},
        {"src": "broll/gta_sa_ps2/46_b4_gta_sa_ps2_highway_traffic_cars.mp4", "bg": None, "end_frame": f_sem, "label": "SEU CARRO MULTIPLICADO NO TRÂNSITO"},
        {"src": "broll/gta_sa_ps2/37_b5_gta_sa_ps2_urban_dusk_cruise.mp4", "bg": None, "end_frame": total_f, "label": "ZERO BYTES EXTRAS NA MEMÓRIA"},
    ], total_f)


def build_s2_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
    f_nos = (_find_short_word_frame(words, "Nos", 170) or 202) - 4
    f_3map = (_find_short_word_frame(words, "três", f_nos + 80) or 342) - 8
    f_aviao = (_find_short_word_frame(words, "avião", f_3map + 60) or 458) - 12
    f_papel = (_find_short_word_frame(words, "papel", f_aviao + 60) or 554) - 9
    f_viat = (_find_short_word_frame(words, "viaturas", f_papel + 100) or 714) - 6
    f_mas = (_find_short_word_frame(words, "Mas", f_viat + 60) or 810) - 6
    f_obbe = _find_short_word_frame(words, "Obbe", f_mas + 40) or 920
    # GTAReuniaoDevsBoard entra com Obbe Vermeij no frame +36, alinhando todos os 5 nomes
    f_devs = f_obbe - 36
    f_vermeij2 = (_find_short_word_frame(words, "Vermeij", f_devs + 200) or 1161) - 9
    board_end = min(f_devs + 268, f_vermeij2)
    f_deserto = (_find_short_word_frame(words, "deserto", board_end + 60) or 1253) - 7
    f_estudio = (_find_short_word_frame(words, "estúdio", f_deserto + 60) or 1373) - 11
    f_deixando = (_find_short_word_frame(words, "deixando", f_estudio + 60) or 1461) - 3
    return _resolve_anchored_short_scenes([
        {"src": "broll/gta_sa_ps2/01_b1_ps2_fat_console_boot_and_gta_san_andreas_intro.mp4", "bg": None, "end_frame": f_nos, "label": "PLAYSTATION 2 • 2004"},
        {"src": "broll/gta_sa_ps2/43_b1_gta1_gta2_topdown_ps1_comparison.mp4", "bg": None, "end_frame": f_3map, "label": "PLANO INICIAL • GTA 1 E GTA 2"},
        {"src": "broll/gta_sa_ps2/gta_sa_san_andreas_full_map.png", "bg": "broll/gta_sa_ps2/03_b1_gta_sa_cj_grove_street_to_countryside_flight.mp4", "end_frame": f_aviao, "label": "3 CIDADES SEPARADAS NO RASCUNHO"},
        {"src": "broll/gta_sa_ps2/13_b2_gta_sa_ps2_countryside_bridges_train_area.mp4", "bg": None, "end_frame": f_papel, "label": "AVIÃO, TREM OU ÔNIBUS COM LOADING"},
        {"src": "broll/gta_sa_ps2/08_b1_gta_sa_ps2_san_fierro_industrial_docks.mp4", "bg": None, "end_frame": f_viat, "label": "ECONOMIA DE HORIZONTES E RAM"},
        {"src": "broll/gta_sa_ps2/53_b4_gta_sa_ps2_police_ambulance_chase.mp4", "bg": None, "end_frame": f_mas, "label": "VIATURAS REGIONAIS E TEXTURAS"},
        {"src": "broll/gta_sa_ps2/52_b1_rockstar_north_studio_doc_archive.mp4", "bg": None, "end_frame": f_devs, "label": "ROCKSTAR NORTH • EDIMBURGO"},
        {"src": "broll/gta_sa_ps2/hf_diagram_gta_reuniao_devs.mp4", "bg": "broll/gta_sa_ps2/07_b1_gta_sa_ps2_las_venturas_neon_strip.mp4", "end_frame": board_end, "label": "REUNIÃO DECISIVA • ROCKSTAR NORTH"},
        {"src": "broll/gta_sa_ps2/51_b1_obbe_vermeij_interview_doc.mp4", "bg": None, "end_frame": f_deserto, "label": "OBBE VERMEIJ • EX-DIRETOR TÉCNICO"},
        {"src": "broll/gta_sa_ps2/36_b5_gta_sa_ps2_desert_sunset_highway_race.mp4", "bg": None, "end_frame": f_estudio, "label": "DA CIDADE AO DESERTO SEM CORTES"},
        {"src": "broll/gta_sa_ps2/04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4", "bg": None, "end_frame": f_deixando, "label": "DERRUBARAM TODAS AS PAREDES"},
        {"src": "broll/gta_sa_ps2/02_b1_gta_sa_ps2_intro_credits_los_santos_flight.mp4", "bg": None, "end_frame": total_f, "label": "MAPA CONTÍNUO EM 32 MB DE RAM"},
    ], total_f)


def build_s3_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
    f_mas = (_find_short_word_frame(words, "Mas", 140) or 174) - 4
    f_visib = (_find_short_word_frame(words, "visibilidade", f_mas + 120) or 350) - 8
    f_rock = (_find_short_word_frame(words, "Rockstar", f_visib + 150) or 552) - 18
    diag_end = min(f_visib + 192, f_rock)
    f_tudo = (_find_short_word_frame(words, "Tudo", diag_end + 60) or 643) - 4
    f_esc = (_find_short_word_frame(words, "escondendo", f_tudo + 80) or 761) - 6
    f_enq = (_find_short_word_frame(words, "Enquanto", f_esc + 80) or 879) - 5
    f_quando = (_find_short_word_frame(words, "Quando", f_enq + 180) or 1136) - 6
    f_lev = (_find_short_word_frame(words, "levando", f_quando + 160) or 1352) - 6
    return _resolve_anchored_short_scenes([
        {"src": "broll/gta_sa_ps2/31_b5_gta_sa_orange_smog_sunset_los_santos.mp4", "bg": None, "end_frame": f_mas, "label": "NEBLINA LARANJA • LOS SANTOS"},
        {"src": "broll/gta_sa_ps2/32_b5_gta_sa_ps2_smog_horizon_palm_trees.mp4", "bg": None, "end_frame": f_visib, "label": "ARQUIVO TIMECYC • ENGENHARIA DUPLA"},
        {"src": "broll/gta_sa_ps2/hf_diagram_gta_fog_split.mp4", "bg": "broll/gta_sa_ps2/36_b5_gta_sa_ps2_desert_sunset_highway_race.mp4", "end_frame": diag_end, "label": "DIAGRAMA • TIMECYC NAS 3 CIDADES"},
        {"src": "broll/gta_sa_ps2/52_b1_rockstar_north_studio_doc_archive.mp4", "bg": None, "end_frame": f_tudo, "label": "ROCKSTAR NORTH • DISTÂNCIA DE DESENHO"},
        {"src": "broll/gta_sa_ps2/35_b5_gta_sa_ps2_san_fierro_hills_view.mp4", "bg": None, "end_frame": f_esc, "label": "POUPANDO OS 4 MB DE VRAM"},
        {"src": "broll/gta_sa_ps2/50_b3_gta_sa_los_santos_distant_skyline_lod.mp4", "bg": None, "end_frame": f_enq, "label": "ESCONDENDO PRÉDIOS CARREGANDO"},
        {"src": "broll/gta_sa_ps2/33_b5_gta_sa_ps2_red_county_mist_night.mp4", "bg": None, "end_frame": f_quando, "label": "TEXTURAS 4/8 BITS • TVS DE TUBO"},
        {"src": "broll/gta_sa_ps2/48_b5_gta_sa_ps2_vs_pc_orange_haze_skygfx.mp4", "bg": None, "end_frame": f_lev, "label": "PC E XBOX SEM A NEBLINA DO PS2"},
        {"src": "broll/gta_sa_ps2/04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4", "bg": None, "end_frame": total_f, "label": "MOD SKYGFX • ATMOSFERA DO PS2"},
    ], total_f)


def build_tt1_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
    f_foi = (_find_short_word_frame(words, "Foi", 160) or 194) - 4
    f_ele = (_find_short_word_frame(words, "criou", f_foi + 80) or 329) - 9
    f_primeiro = (_find_short_word_frame(words, "Primeiro", f_ele + 80) or 454) - 6
    f_segundo = (_find_short_word_frame(words, "Segundo", f_primeiro + 140) or 655) - 5
    f_foram = (_find_short_word_frame(words, "foram", f_segundo + 80) or 779) - 17
    f_dessa = (_find_short_word_frame(words, "Dessa", f_foram + 140) or 964) - 14
    diag_end = min(f_foram + 188, f_dessa)
    f_apagava = (_find_short_word_frame(words, "apagava", diag_end + 100) or 1114) - 14
    f_espaco = (_find_short_word_frame(words, "espaço", f_apagava + 100) or 1270) - 5
    f_nao_so = (_find_short_word_frame(words, "brigando", f_espaco + 120) or 1476) - 44
    f_vice = (_find_short_word_frame(words, "Enquanto", f_nao_so + 100) or 1574) - 4
    f_sa_dvd = (_find_short_word_frame(words, "acomodar", f_vice + 80) or 1703) - 41
    f_carreg = (_find_short_word_frame(words, "carregando", f_sa_dvd + 120) or 1844) - 8
    f_porque = (_find_short_word_frame(words, "Porque", f_carreg + 180) or 2096) - 8
    return _resolve_anchored_short_scenes([
        {"src": "broll/gta_sa_ps2/01_b1_ps2_fat_console_boot_and_gta_san_andreas_intro.mp4", "bg": None, "end_frame": f_foi, "label": "PLAYSTATION 2 • LEITOR DE DVD 4X"},
        {"src": "broll/gta_sa_ps2/adam_fowler_rockstar_north.jpg", "bg": "broll/gta_sa_ps2/13_b2_gta_sa_ps2_countryside_bridges_train_area.mp4", "end_frame": f_ele, "label": "ADAM FOWLER • MOTOR RENDERWARE"},
        {"src": "broll/gta_sa_ps2/ps2_tool_devkit_archive.jpg", "bg": "broll/gta_sa_ps2/12_b2_gta_sa_hydra_afterburner_freeway_sunset.mp4", "end_frame": f_primeiro, "label": "PS2 TOOL DEVKIT • GERENCIADOR DE RAM"},
        {"src": "broll/gta_sa_ps2/52_b1_rockstar_north_studio_doc_archive.mp4", "bg": None, "end_frame": f_segundo, "label": "DESFRAGMENTAÇÃO DA RAM AO VIVO"},
        {"src": "broll/gta_sa_ps2/14_b2_gta_sa_ps2_rural_highway_flint_range.mp4", "bg": None, "end_frame": f_foram, "label": "RUAS, PRÉDIOS E TEXTURAS PADRONIZADOS"},
        {"src": "broll/gta_sa_ps2/hf_diagram_gta_dvd_blocks.mp4", "bg": "broll/gta_sa_ps2/15_b2_gta_sa_ps2_rural_offroad_hills_ranch.mp4", "end_frame": diag_end, "label": "DIAGRAMA • SETORES DE 2 KB E 4 KB"},
        {"src": "broll/gta_sa_ps2/04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4", "bg": None, "end_frame": f_apagava, "label": "QUANDO O CARRO CRUZAVA A AVENIDA"},
        {"src": "broll/gta_sa_ps2/05_b1_gta_sa_ps2_grove_street_afternoon_cruise.mp4", "bg": None, "end_frame": f_espaco, "label": "APAGAVA O BAIRRO ATRÁS DE VOCÊ"},
        {"src": "broll/gta_sa_ps2/27_b4_gta_sa_ps2_night_cruising_cars_neon.mp4", "bg": None, "end_frame": f_nao_so, "label": "ENCAIXE PERFEITO COMO TETRIS"},
        {"src": "broll/gta_sa_ps2/ps2_fat_console.jpg", "bg": "broll/gta_sa_ps2/07_b1_gta_sa_ps2_las_venturas_neon_strip.mp4", "end_frame": f_vice, "label": "LEITOR ÓPTICO 4X • DISPUTA DE DADOS"},
        {"src": "broll/gta_sa_ps2/45_b3_gta3_vice_city_ps2_comparison.mp4", "bg": None, "end_frame": f_sa_dvd, "label": "VICE CITY • LIMITE DO DISCO SIMPLES"},
        {"src": "broll/gta_sa_ps2/03_b1_gta_sa_cj_grove_street_to_countryside_flight.mp4", "bg": None, "end_frame": f_carreg, "label": "SAN ANDREAS INTEIRO EM 1 DVD5 (4,7 GB)"},
        {"src": "broll/gta_sa_ps2/44_b2_gta_sa_radio_driving_los_santos.mp4", "bg": None, "end_frame": f_porque, "label": "11 RÁDIOS • +150 MÚSICAS DO DISCO"},
        {"src": "broll/gta_sa_ps2/16_b2_gta_sa_ps2_hydra_harrier_base_flyover.mp4", "bg": None, "end_frame": total_f, "label": "STREAMING CONTÍNUO SEM LOADINGS"},
    ], total_f)


def build_tt2_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
    f_mas = (_find_short_word_frame(words, "mas", 240) or 287) - 6
    f_4mb = (_find_short_word_frame(words, "míseros", f_mas + 60) or 395) - 11
    f_seg = (_find_short_word_frame(words, "Segundo", f_4mb + 120) or 575) - 11
    f_emvez = (_find_short_word_frame(words, "vez", f_seg + 140) or 770) - 16
    # Flash branco + wireframe de GTASharedLodFreeze acontece no frame +44 -> casa exato em "fundidos@984"
    f_fund = (_find_short_word_frame(words, "fundidos", f_emvez + 120) or 984) - 44
    f_entao = (_find_short_word_frame(words, "Então", f_fund + 150) or 1154) - 24
    diag_end = min(f_fund + 190, f_entao)
    f_blocos = (_find_short_word_frame(words, "grandes", diag_end + 180) or 1410) - 40
    f_chegava = (_find_short_word_frame(words, "era", f_blocos + 100) or 1534) - 10
    f_portas = (_find_short_word_frame(words, "portas", f_chegava + 160) or 1772) - 16
    return _resolve_anchored_short_scenes([
        {"src": "broll/gta_sa_ps2/50_b3_gta_sa_los_santos_distant_skyline_lod.mp4", "bg": None, "end_frame": f_mas, "label": "LOS SANTOS • UM BLOCO GIGANTE"},
        {"src": "broll/gta_sa_ps2/ps2_fat_console.jpg", "bg": "broll/gta_sa_ps2/20_b3_gta_sa_ps2_freeway_viaduct_overpass.mp4", "end_frame": f_4mb, "label": "PLAYSTATION 2 • GARGALO GRÁFICO"},
        {"src": "broll/gta_sa_ps2/ps2_motherboard_top.jpg", "bg": "broll/gta_sa_ps2/21_b3_gta_sa_ps2_night_city_lights_reflection.mp4", "end_frame": f_seg, "label": "4 MB DE eDRAM • GRAPHICS SYNTHESIZER"},
        {"src": "broll/gta_sa_ps2/51_b1_obbe_vermeij_interview_doc.mp4", "bg": None, "end_frame": f_emvez, "label": "OBBE VERMEIJ • NÍVEL DE DETALHE"},
        {"src": "broll/gta_sa_ps2/17_b3_gta_sa_los_santos_skyline_distant_buildings_lod.mp4", "bg": None, "end_frame": f_fund, "label": "ANTES: 1 ARQUIVO POR ARRANHA-CÉU"},
        {"src": "broll/gta_sa_ps2/hf_diagram_gta_shared_lod.mp4", "bg": "broll/gta_sa_ps2/18_b3_gta_sa_ps2_downtown_underpass_bmx.mp4", "end_frame": diag_end, "label": "DIAGRAMA • PRÉDIOS FUNDIDOS EM 1 MALHA"},
        {"src": "broll/gta_sa_ps2/02_b1_gta_sa_ps2_intro_credits_los_santos_flight.mp4", "bg": None, "end_frame": f_blocos, "label": "HORIZONTE UNIFICADO NA ESTRADA"},
        {"src": "broll/gta_sa_ps2/04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4", "bg": None, "end_frame": f_chegava, "label": "GRANDES BLOCOS • TEXTURAS MINÚSCULAS"},
        {"src": "broll/gta_sa_ps2/23_b3_gta_sa_ps2_ganton_palm_trees_street.mp4", "bg": None, "end_frame": f_portas, "label": "TROCA PROGRESSIVA AO APROXIMAR"},
        {"src": "broll/gta_sa_ps2/27_b4_gta_sa_ps2_night_cruising_cars_neon.mp4", "bg": None, "end_frame": total_f, "label": "PORTAS, JANELAS E LETREIROS REAIS"},
    ], total_f)


VERTICAL_SCENE_BUILDERS = {
    "GTAShort01": build_s1_scenes,
    "GTAShort02": build_s2_scenes,
    "GTAShort03": build_s3_scenes,
    "GTATikTok01": build_tt1_scenes,
    "GTATikTok02": build_tt2_scenes,
}


def build_all_verticals(
    toolkit_dir: Path,
    remotion_dir: Path,
    reuse_existing_audio: bool = False,
) -> List[Dict[str, Any]]:
    rec_dir = toolkit_dir / "recordings" / "gta_ps2"
    public_dir = remotion_dir / "public"
    long_enh = rec_dir / "gta_ps2_narracao_editada-aprimorado-v2-limpo.mp3"
    v_files = {
        "short1": rec_dir / "short1_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "short2": rec_dir / "short2_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "short3": rec_dir / "short3_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "tiktok1": rec_dir / "tiktok1_abert_loop_editado-aprimorado-v2-limpo.mp3",
        "tiktok2": rec_dir / "tiktok2_abert_loop_editado-aprimorado-v2-limpo.mp3",
    }
    for p in [long_enh, *v_files.values()]:
        if not p.exists():
            raise FileNotFoundError(f"Áudio limpo de corte vertical ausente: {p}")

    whisper_model = WhisperModel("medium", device="cpu", compute_type="int8", cpu_threads=8)

    with tempfile.TemporaryDirectory(prefix="gta_norm_shorts_") as tmpdir:
        tmp = Path(tmpdir)
        long_wav_p = tmp / "long_norm_1x.wav"
        print("🎚️ Normalizando narração longa + 5 pares Loop/Abertura limpos para -15.5 LUFS @ 1.0x...")
        loudnorm_two_pass_to_wav(long_enh, long_wav_p, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
        long_aud = AudioSegment.from_wav(long_wav_p)

        v_auds: Dict[str, AudioSegment] = {}
        for key, vpath in v_files.items():
            w = tmp / f"{key}_norm_1x.wav"
            loudnorm_two_pass_to_wav(vpath, w, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
            v_auds[key] = AudioSegment.from_wav(w)

        # IMPORTANTE: Em todos os 5 arquivos gravados pelo usuário, [Parte A = Loop] vem ANTES de [Parte B = Abertura]!
        # Ordem obrigatória de montagem: [Parte B (Abertura)] + [Miolo do vídeo longo] + [Parte A (Loop)]
        specs = [
            {
                "id": "gta_short_01",
                "compositionId": "GTAShort01",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta_short_01.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta_short_01_thumb_carros_ram.png",
                "hook_title": "CARROS REPETIDOS NO GTA NÃO ERAM BUG?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta_sa_ps2/bgm_04_b4_traffic_groove_mystery.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short1"], 1575, len(v_auds["short1"]), 0),
                    (long_aud, 412500, 426900, 180),
                    (long_aud, 432800, 448100, 220),
                    (long_aud, 463100, 479100, 220),
                    (v_auds["short1"], 120, 990, 180),
                ],
                "scene_builder": build_s1_scenes,
            },
            {
                "id": "gta_short_02",
                "compositionId": "GTAShort02",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta_short_02.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta_short_02_thumb_3_mapas.png",
                "hook_title": "GTA SAN ANDREAS IA TER 3 MAPAS SEPARADOS?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta_sa_ps2/bgm_01_b1_los_santos_night_bass.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short2"], 3100, len(v_auds["short2"]), 0),
                    (long_aud, 97910, 144540, 180),
                    (v_auds["short2"], 120, 2020, 180),
                ],
                "scene_builder": build_s2_scenes,
            },
            {
                "id": "gta_short_03",
                "compositionId": "GTAShort03",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok", "instagram", "facebook"],
                "hide_cta_arrow": False,
                "output_filename": "gta_short_03.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta_short_03_thumb_neblina_ps2.png",
                "hook_title": "A NEBLINA DO GTA ERA UM TRUQUE DE MEMÓRIA?!",
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "bgm_file": "music/gta_sa_ps2/bgm_05_b5_orange_haze_synth_warm.mp3",
                "bgm_volume": 0.11,
                "atempo": SHORT_ATEMPO,
                "parts": [
                    (v_auds["short3"], 1660, len(v_auds["short3"]), 0),
                    (long_aud, 541310, 590780, 180),
                    (v_auds["short3"], 130, 885, 180),
                ],
                "scene_builder": build_s3_scenes,
            },
            {
                "id": "gta_tiktok_01",
                "compositionId": "GTATikTok01",
                "slot_type": "tiktok_extra",
                "target_platforms": ["tiktok", "instagram", "facebook"],
                "hide_cta_arrow": True,
                "output_filename": "gta_tiktok_01.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta_tiktok_01_thumb_dvd_ram.png",
                "hook_title": "O DVD DO PS2 VIROU MEMÓRIA RAM NO GTA?!",
                "cta_text": "VÍDEO COMPLETO NO YOUTUBE • BEAR PIXEL BR",
                "bgm_file": "music/gta_sa_ps2/bgm_02_b2_dvd_streaming_pulse.mp3",
                "bgm_volume": 0.11,
                "atempo": TIKTOK_ATEMPO,
                "parts": [
                    (v_auds["tiktok1"], 2720, len(v_auds["tiktok1"]), 0),
                    (long_aud, 191420, 260000, 180),
                    (v_auds["tiktok1"], 125, 1870, 180),
                ],
                "scene_builder": build_tt1_scenes,
            },
            {
                "id": "gta_tiktok_02",
                "compositionId": "GTATikTok02",
                "slot_type": "tiktok_extra",
                "target_platforms": ["tiktok", "instagram", "facebook"],
                "hide_cta_arrow": True,
                "output_filename": "gta_tiktok_02.mp4",
                "thumbnail_file": "remotion-studio/out/thumbnails/gta_tiktok_02_thumb_predios_4mb.png",
                "hook_title": "COMO LOS SANTOS CABIA EM 4 MB DE VRAM?!",
                "cta_text": "VÍDEO COMPLETO NO YOUTUBE • BEAR PIXEL BR",
                "bgm_file": "music/gta_sa_ps2/bgm_03_b3_los_santos_horizon_tech.mp3",
                "bgm_volume": 0.11,
                "atempo": TIKTOK_ATEMPO,
                "parts": [
                    (v_auds["tiktok2"], 3270, len(v_auds["tiktok2"]), 0),
                    (long_aud, 291045, 304600, 180),
                    (long_aud, 338000, 385000, 220),
                    (v_auds["tiktok2"], 120, 2510, 180),
                ],
                "scene_builder": build_tt2_scenes,
            },
        ]

        verticals_out: List[Dict[str, Any]] = []
        for sp in specs:
            out_mp3 = public_dir / "shorts" / f"{sp['id']}.mp3"
            if reuse_existing_audio and out_mp3.exists():
                dur_sec = ffprobe_duration(out_mp3)
            else:
                dur_sec = _assemble_short_audio_from_normalized(sp["parts"], out_mp3, sp["atempo"])

            total_frames = math.ceil(dur_sec * FPS) + SHORT_END_BREATH_FRAMES
            total_sec = total_frames / FPS
            if sp["slot_type"] == "youtube_short" and total_sec >= 59.0:
                raise RuntimeError(f"YouTube Short {sp['id']} excedeu 59.0s: {total_sec:.2f}s!")
            if sp["slot_type"] == "tiktok_extra" and (dur_sec <= 60.5 or total_sec > 78.0):
                raise RuntimeError(
                    f"TikTok Extra {sp['id']} fora da faixa >60.5s..78s: audio={dur_sec:.2f}s, total={total_sec:.2f}s"
                )

            words = _transcribe_short_words(out_mp3, whisper_model)
            anchored_scenes = sp["scene_builder"](words, total_frames)
            scenes = build_short_scenes(public_dir, total_frames, anchored_scenes)

            bgm_full = public_dir / sp["bgm_file"]
            if not bgm_full.exists():
                raise FileNotFoundError(f"BGM de corte vertical ausente: {bgm_full}")

            entry_data = _apply_vertical_audio_upgrade({
                "id": sp["id"],
                "compositionId": sp["compositionId"],
                "slot_type": sp["slot_type"],
                "target_platforms": sp["target_platforms"],
                "hide_cta_arrow": sp["hide_cta_arrow"],
                "output_filename": sp["output_filename"],
                "thumbnail_file": sp["thumbnail_file"],
                "hook_title": sp["hook_title"],
                "cta_text": sp["cta_text"],
                "audio_file": f"shorts/{sp['id']}.mp3",
                "bgm_file": sp["bgm_file"],
                "bgm_volume": sp["bgm_volume"],
                "atempo": sp["atempo"],
                "audio_duration_sec": round(dur_sec, 3),
                "total_frames": total_frames,
                "duration_sec": round(total_sec, 2),
                "scenes": scenes,
                "words": words,
            }, public_dir)
            verticals_out.append(entry_data)
            print(
                f"📱 [{sp['compositionId']} | {sp['slot_type']}] áudio={dur_sec:.2f}s | total={total_sec:.2f}s ({total_frames}f) | "
                f"{len(scenes)} cenas | {len(words)} palavras"
            )

        return verticals_out


def build_tiktok_buffer_manifest(shorts_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    caption_bodies = {
        "gta_short_01": (
            "Os carros repetidos nas ruas de GTA San Andreas no PS2 nunca foram bug! 🚗💨\n\n"
            "Obbe Vermeij explicou a regra matemática dos 7 a 8 modelos na RAM de 32 MB que fazia o jogo multiplicar seu próprio carro sem gastar 1 byte extra.\n\n"
            "#gtasanandreas #ps2 #playstation2 #retrogaming #engenhariadegames #curiosidadesgames #bearpixelbr"
        ),
        "gta_short_02": (
            "GTA San Andreas quase foi lançado em 3 mapas separados com tela de loading no PlayStation 2! 🗺️🔥\n\n"
            "Veja como uma reunião decisiva na Rockstar North derrubou as paredes entre Los Santos, San Fierro e Las Venturas em apenas 32 MB de RAM.\n\n"
            "#gtasanandreas #ps2 #rockstarnorth #retrogaming #videogames #curiosidades #bearpixelbr"
        ),
        "gta_short_03": (
            "A neblina alaranjada de GTA San Andreas no PS2 não era só estilo visual dos anos 2000! 🌫️🌇\n\n"
            "No arquivo timecyc, aquela cortina poupava os míseros 4 MB de VRAM e escondia prédios carregando do DVD — e sem ela no PC, os fãs criaram o SkyGfx.\n\n"
            "#gtasanandreas #ps2 #timecyc #skygfx #retrogaming #engenhariadegames #bearpixelbr"
        ),
        "gta_tiktok_01": (
            "O leitor de DVD 4x do PlayStation 2 precisou virar extensão da memória RAM para rodar GTA San Andreas sem telas de loading! 💿🧠\n\n"
            "Entenda o gerenciador de memória de Adam Fowler em setores de 2 KB e 4 KB que encaixava o mapa como peças de Tetris — além das 11 rádios direto do DVD5.\n\n"
            "Assista ao documentário completo no YouTube (@bearpixelbr)!\n\n"
            "#gtasanandreas #ps2 #programacao #engenhariadesoftware #retrogaming #gamesbrasil #bearpixelbr"
        ),
        "gta_tiktok_02": (
            "Como Los Santos cabia em apenas 4 MB de VRAM no PlayStation 2?! 🏙️⚙️\n\n"
            "Diferente de GTA 3 e Vice City, a Rockstar North fundiu dezenas de arranha-céus distantes em um único bloco leve (LOD compartilhado) dentro do Graphics Synthesizer!\n\n"
            "Assista ao documentário completo no YouTube (@bearpixelbr)!\n\n"
            "#gtasanandreas #ps2 #vram #3dgraphics #retrogaming #curiosidadesgamer #bearpixelbr"
        ),
    }

    cuts: List[Dict[str, Any]] = []
    for entry in shorts_data:
        out_name = entry.get("output_filename") or f"{entry['id']}.mp4"
        cuts.append({
            "id": entry["id"],
            "compositionId": entry["compositionId"],
            "slot_type": entry["slot_type"],
            "target_platforms": entry["target_platforms"],
            "hook_title": entry["hook_title"],
            "duration_sec": entry["duration_sec"],
            "video_file": f"remotion-studio/out/shorts/{out_name}",
            "thumbnail_file": entry.get("thumbnail_file"),
            "caption": caption_bodies.get(entry["id"], entry["hook_title"]),
        })

    return {
        "slug": "gta_sa_ps2",
        "topic": "GTA San Andreas no PlayStation 2",
        "total_cuts": len(cuts),
        "youtube_shorts_count": sum(1 for c in cuts if c["slot_type"] == "youtube_short"),
        "tiktok_extras_count": sum(1 for c in cuts if c["slot_type"] == "tiktok_extra"),
        "cuts": cuts,
    }


def main() -> None:
    import sys

    shorts_only = "--shorts-only" in sys.argv
    timeline_only = "--timeline-only" in sys.argv
    reuse_short_audio = "--reuse-short-audio" in sys.argv
    update_vertical_sfx = "--update-vertical-sfx" in sys.argv
    update_vertical_scenes = "--update-vertical-scenes" in sys.argv
    toolkit_dir = Path(__file__).resolve().parent
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    if not shorts_only and not update_vertical_sfx and not update_vertical_scenes:
        pacing_meta_path = toolkit_dir / "recordings" / "gta_ps2" / "gta_pacing_meta.json"
        pacing_meta = json.loads(pacing_meta_path.read_text(encoding="utf-8"))

        res = build_gta_timeline(public_dir, pacing_meta)
        (src_dir / "gta-timeline.json").write_text(
            json.dumps(res["timeline"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (src_dir / "gta-bgm-sfx.json").write_text(
            json.dumps(res["bgm_sfx"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"🎬 Timeline 16:9 GTA salva: {res['stats']}")

    if update_vertical_scenes:
        shorts_path = src_dir / "gta-shorts-data.json"
        verticals: List[Dict[str, Any]] = []
        for entry in json.loads(shorts_path.read_text(encoding="utf-8")):
            comp_id = entry["compositionId"]
            builder = VERTICAL_SCENE_BUILDERS.get(comp_id)
            if builder is None:
                raise KeyError(f"Scene builder não encontrado para {comp_id}")
            total_f = int(entry["total_frames"])
            words = entry["words"]
            anchored_scenes = builder(words, total_f)
            entry["scenes"] = build_short_scenes(public_dir, total_f, anchored_scenes)
            verticals.append(_apply_vertical_audio_upgrade(entry, public_dir))

        payload = json.dumps(verticals, ensure_ascii=False, indent=2)
        shorts_path.write_text(payload, encoding="utf-8")
        archive_dir = remotion_dir / "out" / "shorts" / "gta_sa_ps2"
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / "shorts-data.json").write_text(payload, encoding="utf-8")
        print(f"🎞️ Cenas + SFX verticais reconstruídos sem re-transcrever ({len(verticals)} cortes).")
        return

    if update_vertical_sfx:
        shorts_path = src_dir / "gta-shorts-data.json"
        verticals = [
            _apply_vertical_audio_upgrade(entry, public_dir)
            for entry in json.loads(shorts_path.read_text(encoding="utf-8"))
        ]
        payload = json.dumps(verticals, ensure_ascii=False, indent=2)
        shorts_path.write_text(payload, encoding="utf-8")
        archive_dir = remotion_dir / "out" / "shorts" / "gta_sa_ps2"
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / "shorts-data.json").write_text(payload, encoding="utf-8")
        print(f"🎧 SFX/G-Funk verticais atualizados sem re-transcrever ({len(verticals)} cortes).")
        return

    if not timeline_only:
        verticals = build_all_verticals(toolkit_dir, remotion_dir, reuse_existing_audio=reuse_short_audio)
        payload = json.dumps(verticals, ensure_ascii=False, indent=2)
        (src_dir / "gta-shorts-data.json").write_text(payload, encoding="utf-8")

        archive_dir = remotion_dir / "out" / "shorts" / "gta_sa_ps2"
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / "shorts-data.json").write_text(payload, encoding="utf-8")

        manifest = build_tiktok_buffer_manifest(verticals)
        (archive_dir / "tiktok-buffer-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"✅ gta-shorts-data.json + tiktok-buffer-manifest.json salvos "
            f"({manifest['youtube_shorts_count']} Shorts YT + {manifest['tiktok_extras_count']} Extras TikTok)."
        )


if __name__ == "__main__":
    main()
