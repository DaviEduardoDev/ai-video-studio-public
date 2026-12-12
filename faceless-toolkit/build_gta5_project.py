#!/usr/bin/env python3
"""
build_gta5_project.py — Diretor Timeline 16:9 + BGM/SFX (GTA V no PlayStation 3)
Canal: Bear Pixel BR | Episódio #06: GTA 5 no PS3: Como Rodou em Apenas 256 MB de RAM?!

Edição cinematográfica V3 (densidade @MKTS.officially / @LowPolyMaple + identidade Bear Pixel BR):
  - ~98–106 cortes de BG sincronizados palavra a palavra (~6.2s de média, <= 2x por clipe).
  - 4 Intervenções fullscreen nativas (orcamento fechado Regra 85/15) + recortes táteis centrais
    + recortes laterais PIP (`pip_left`/`pip_right`) sem desfocar o gameplay vivo.
  - Micro-legendas / Impact Stats (`stat_hero` + padrão V2) + selos contextuais dinâmicos.
  - Ponte final de 3 cidades do GTA: San Andreas (PS2) usando public/broll/gta_sa_ps2/.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from prepare_gta_pacing import FPS, ffprobe_duration

SPECIAL_NO_REPEAT_PREFIXES = (
    "02_b1_",
    "04_b1_",
    "08_b2_",
    "09_b2_",
    "12_b3_",
    "14_b3_",
    "17_b4_",
    "20_b5_",
    "21_b5_",
    "22_b5_",
    "23_b6_",
    "25_b6_",
    "27_b1_",
    "28_b1_",
    "31_b1_",
    "35_b2_",
    "36_b2_",
    "41_b2_",
    "42_b2_",
    "48_b3_",
    "49_b3_",
    "51_b3_",
    "53_b4_",
    "54_b4_",
    "56_b4_",
    "59_b5_",
    "60_b5_",
    "61_b5_",
    "62_b5_",
    "63_b5_",
    "64_b5_",
    "65_b6_",
    "66_b6_",
    "67_b6_",
    "68_b2_",
    "69_b5_",
    "doc_",
)


def probe_video_frames(path: Path) -> Tuple[float, int]:
    dur = ffprobe_duration(path)
    safe_frames = max(30, math.floor(dur * FPS) - 6)
    return dur, safe_frames


def find_word_frame(
    pacing_meta: Dict[str, Any],
    substr: str,
    after_frame: int = 0,
    exact: bool = False,
) -> Optional[int]:
    needle = substr.lower().strip(".,!?;:")
    for w in pacing_meta["words"]:
        wf = round(float(w["start"]) * FPS)
        if wf < after_frame:
            continue
        clean = str(w["word"]).lower().strip(".,!?;:")
        if exact and clean == needle:
            return wf
        if not exact and needle in str(w["word"]).lower():
            return wf
    return None


def find_seg_matching(
    pacing_meta: Dict[str, Any],
    keywords: List[str],
    after_frame: int = 0,
) -> Optional[Dict[str, Any]]:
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
    return public_dir / "broll" / "gta5_ps3" / rel_or_name, f"broll/gta5_ps3/{rel_or_name}"


def infer_clip_badge(src_rel: str) -> Tuple[str, str]:
    base = Path(src_rel.lower()).name
    if "gta_sa_ps2" in src_rel.lower() or "25_b6_bear_pixel_cta" in base:
        return ("PLAYSTATION 2 • 2004", "GTA: SAN ANDREAS")
    if "04_b1_xbox_360_vs_ps3_gta4" in base or "31_b1_gta4_" in base:
        return ("PLAYSTATION 3 • 2008", "GRAND THEFT AUTO IV")
    if (
        "02_b1_gta5_360" in base
        or "08_b2_gta5_360" in base
        or "27_b1_gta5_360_popin" in base
        or "28_b1_gta5_360_popin" in base
        or "68_b2_gta5_360" in base
    ):
        return ("XBOX 360 • TESTE DIGITAL FOUNDRY", "GTA V (POP-IN DISCO 2)")
    if "09_b2_gta5_ps3" in base or "41_b2_gta5_psn" in base or "42_b2_gta5_psn" in base:
        return ("PS3 DISCO VS. PSN DIGITAL • 2013", "GRAND THEFT AUTO V")
    if "doc_thomas_morgan" in base:
        return ("DIGITAL FOUNDRY • 2013", "THOMAS MORGAN")
    if "doc_rockstar_north" in base:
        return ("ARQUIVO • ROCKSTAR NORTH", "EDIMBURGO • ESCÓCIA")
    if "doc_alastair_macgregor" in base or "44_b2_gdc_" in base:
        return ("GDC 2014 • RAGE AUDIO", "ALASTAIR MACGREGOR")
    if "53_b4_uncharted2" in base:
        return ("PLAYSTATION 3 • 2009", "UNCHARTED 2: AMONG THIEVES")
    if "59_b5_gta4_vs_gta5_euphoria" in base:
        return ("EUPHORIA PHYSICS • 2008 VS. 2013", "GTA IV VS. GTA V")
    if "20_b5_gta5_ps3_oneil_farm" in base or "60_b5_gta5_ps3_police_chase" in base or "69_b5_gta5_desert_shootout" in base:
        return ("TESTE DE FPS • DIGITAL FOUNDRY", "PS3 VS. XBOX 360")
    if (
        "21_b5_intervention_4" in base
        or "22_b5_gta5_ps3" in base
        or "32_b1_gta5_ps3_720p" in base
        or "39_b2_gta5_x360" in base
        or "61_b5_" in base
        or "62_b5_" in base
        or "63_b5_" in base
        or "64_b5_" in base
    ):
        return ("XBOX 360 VS. PS3 • 2013", "GRAND THEFT AUTO V")
    if (
        "23_b6_gta5_ps4_pc" in base
        or "65_b6_" in base
        or "66_b6_" in base
        or "67_b6_" in base
    ):
        return ("PS4 / XBOX ONE / PC • 2014–2015", "GRAND THEFT AUTO V")
    return ("PLAYSTATION 3 • 2013", "GRAND THEFT AUTO V")


def _allocate_group_frames(group: List[Dict[str, Any]], s_frame: int, e_frame: int) -> None:
    span = e_frame - s_frame
    min_per_clip = 36 if len(group) == 1 else 50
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
            new_rate = max(0.72, round((avail_sec * FPS) / (target_max + 6), 3))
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
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}
    b1_s = blocks[1]["contentStartFrame"]
    b2_s = blocks[2]["contentStartFrame"]
    b3_s = blocks[3]["contentStartFrame"]
    b4_s = blocks[4]["contentStartFrame"]
    b5_s = blocks[5]["contentStartFrame"]
    b6_s = blocks[6]["contentStartFrame"]
    total_frames = pacing_meta["total_frames"]

    # Âncoras exatas no áudio (verificadas sobre gta5_pacing_meta.json)
    f_hook_aviso = find_word_frame(pacing_meta, "aviso", 650) or 789
    f_hook_desap = find_word_frame(pacing_meta, "desaparecer", 850) or 970
    f_hook_512 = find_word_frame(pacing_meta, "502", 1100) or 1200
    f_hook_256 = find_word_frame(pacing_meta, "256", 1320) or 1374
    f_hook_37x = find_word_frame(pacing_meta, "37", 1850) or 1965

    a_hook_aviso = max(650, f_hook_aviso - 35)
    a_hook_desap = max(a_hook_aviso + 130, f_hook_desap - 20)
    a_hook_512 = max(a_hook_desap + 140, f_hook_512 - 20)
    a_hook_256 = max(a_hook_512 + 120, f_hook_256 - 20)
    a_hook_37x = max(a_hook_256 + 180, min(2030, f_hook_37x - 30))

    # Bloco 1 (2254..3498)
    f_gta4_b1 = find_word_frame(pacing_meta, "GTA", b1_s + 350) or 2815
    f_rockstar_b1 = find_word_frame(pacing_meta, "anos", b1_s + 650) or 3045
    f_720p_b1 = find_word_frame(pacing_meta, "720p", b1_s + 800) or 3246
    a_gta4_b1 = max(blocks[1]["breatherStartFrame"] + 380, f_gta4_b1 - 70)
    a_rock_b1 = max(a_gta4_b1 + 240, f_rockstar_b1 - 24)
    a_720p_b1 = max(a_rock_b1 + 140, min(blocks[2]["breatherStartFrame"] - 160, f_720p_b1 - 20))

    # Bloco 2 (3498..7459)
    f_deserto_b2 = find_word_frame(pacing_meta, "deserto", b2_s) or 3616
    f_mar_b2 = find_word_frame(pacing_meta, "fundo", b2_s + 40) or 3642
    f_bluray_b2 = find_word_frame(pacing_meta, "leitor", b2_s + 180) or 3803
    f_rage_b2 = find_word_frame(pacing_meta, "RAGE", b2_s + 650) or 4342
    f_360_b2 = find_word_frame(pacing_meta, "Xbox", b2_s + 1250) or 4931
    f_disc2_b2 = find_word_frame(pacing_meta, "disco", b2_s + 2050) or 5688
    f_thomas_b2 = find_word_frame(pacing_meta, "Thomas", b2_s + 2250) or 5880
    f_praia_b2 = find_word_frame(pacing_meta, "praia", b2_s + 2350) or 6002
    f_roda_b2 = find_word_frame(pacing_meta, "roda", b2_s + 2450) or 6081
    f_usb_b2 = find_word_frame(pacing_meta, "pendrive", b2_s + 2650) or 6304
    f_psn_b2 = find_word_frame(pacing_meta, "PSN", b2_s + 2900) or 6590
    f_aaron_b2 = find_word_frame(pacing_meta, "Aaron", b2_s + 3150) or 6845
    f_alastair_b2 = find_word_frame(pacing_meta, "Alastair", b2_s + 3450) or 7120

    a_deserto_b2 = max(blocks[2]["breatherStartFrame"] + 100, f_deserto_b2 - 4)
    a_mar_b2 = max(a_deserto_b2 + 38, f_mar_b2 - 2)
    a_bluray_b2 = max(a_mar_b2 + 120, f_bluray_b2 - 6)
    a_rage_b2 = max(a_bluray_b2 + 360, f_rage_b2 - 15)
    a_360_b2 = max(a_rage_b2 + 420, f_360_b2 - 10)
    a_disc2_b2 = max(a_360_b2 + 520, f_disc2_b2 - 40)
    a_thomas_b2 = max(a_disc2_b2 + 160, f_thomas_b2 - 15)
    a_praia_b2 = max(a_thomas_b2 + 100, f_praia_b2 - 6)
    a_roda_b2 = max(a_praia_b2 + 65, f_roda_b2 - 4)
    a_usb_b2 = max(a_roda_b2 + 130, f_usb_b2 - 65)
    a_psn_b2 = max(a_usb_b2 + 180, f_psn_b2 - 140)
    a_aaron_b2 = max(a_psn_b2 + 300, f_aaron_b2 - 30)
    a_alastair_b2 = max(a_aaron_b2 + 220, min(blocks[3]["breatherStartFrame"] - 220, f_alastair_b2 - 15))

    # Bloco 3 (7459..10517)
    f_adrian_b3 = find_word_frame(pacing_meta, "Adrian", b3_s + 250) or 7959
    f_zbuf_b3 = find_word_frame(pacing_meta, "profundidade", b3_s + 500) or 8213
    f_vinewood_b3 = find_word_frame(pacing_meta, "Vinewood", b3_s + 950) or 8617
    f_postes_b3 = find_word_frame(pacing_meta, "postes", b3_s + 1350) or 9016
    f_cuban_b3 = find_word_frame(pacing_meta, "Cuban", b3_s + 1550) or 9206
    f_jato_b3 = find_word_frame(pacing_meta, "jato", b3_s + 1650) or 9244
    f_lod_b3 = find_word_frame(pacing_meta, "reduzia", b3_s + 1750) or 9365
    f_switch_b3 = find_word_frame(pacing_meta, "trocar", b3_s + 2200) or 9941
    f_sat_b3 = find_word_frame(pacing_meta, "satélite", b3_s + 2450) or 10142

    a_adrian_b3 = max(blocks[3]["breatherStartFrame"] + 340, f_adrian_b3 - 80)
    a_zbuf_b3 = max(a_adrian_b3 + 220, f_zbuf_b3 - 25)
    a_vinewood_b3 = max(a_zbuf_b3 + 260, f_vinewood_b3 - 40)
    a_postes_b3 = max(a_vinewood_b3 + 280, f_postes_b3 - 25)
    a_cuban_b3 = max(a_postes_b3 + 110, f_cuban_b3 - 40)
    a_jato_b3 = max(a_cuban_b3 + 48, f_jato_b3 - 4)
    a_lod_b3 = max(a_jato_b3 + 95, f_lod_b3 - 6)
    a_switch_b3 = max(a_lod_b3 + 360, f_switch_b3 - 45)
    a_sat_b3 = max(a_switch_b3 + 120, min(blocks[4]["breatherStartFrame"] - 240, f_sat_b3 - 40))

    # Bloco 4 (10517..13864)
    f_tunel_b4 = find_word_frame(pacing_meta, "túnel", b4_s + 200) or 10892
    f_uncharted_b4 = find_word_frame(pacing_meta, "Uncharted", b4_s + 500) or 11252
    f_ceu_b4 = find_word_frame(pacing_meta, "céu", b4_s + 700) or 11411
    f_sombras_b4 = find_word_frame(pacing_meta, "sombras", b4_s + 950) or 11675
    f_lataria_b4 = find_word_frame(pacing_meta, "lataria", b4_s + 1250) or 12015
    f_cubemap_b4 = find_word_frame(pacing_meta, "cubemap", b4_s + 1700) or 12407
    f_agua_b4 = find_word_frame(pacing_meta, "piscinas", b4_s + 2050) or 12742
    f_240_b4 = find_word_frame(pacing_meta, "240", b4_s + 2250) or 13005
    f_espelho_b4 = find_word_frame(pacing_meta, "espelhos", b4_s + 2650) or 13366

    a_tunel_b4 = max(blocks[4]["breatherStartFrame"] + 280, f_tunel_b4 - 20)
    a_uncharted_b4 = max(a_tunel_b4 + 280, f_uncharted_b4 - 30)
    a_ceu_b4 = max(a_uncharted_b4 + 130, f_ceu_b4 - 15)
    a_sombras_b4 = max(a_ceu_b4 + 180, f_sombras_b4 - 20)
    a_lataria_b4 = max(a_sombras_b4 + 220, f_lataria_b4 - 30)
    a_cubemap_b4 = max(a_lataria_b4 + 320, f_cubemap_b4 - 20)
    a_agua_b4 = max(a_cubemap_b4 + 240, f_agua_b4 - 15)
    a_240_b4 = max(a_agua_b4 + 180, f_240_b4 - 25)
    a_espelho_b4 = max(a_240_b4 + 260, min(blocks[5]["breatherStartFrame"] - 320, f_espelho_b4 - 15))

    # Bloco 5 (13864..17166)
    f_ped_b5 = find_word_frame(pacing_meta, "Aaron", b5_s + 500) or 14646
    f_euph_b5 = find_word_frame(pacing_meta, "Euphoria", b5_s + 850) or 15058
    f_chase_b5 = find_word_frame(pacing_meta, "viaturas", b5_s + 1250) or 15400
    f_oneil_b5 = find_word_frame(pacing_meta, "explosões", b5_s + 1350) or 15447
    f_comp_b5 = find_word_frame(pacing_meta, "comparação", b5_s + 1600) or 15688
    f_640_b5 = find_word_frame(pacing_meta, "640p", b5_s + 1750) or 15899
    f_720p_b5 = find_word_frame(pacing_meta, "1280", b5_s + 1850) or 16039
    f_2fps_b5 = find_word_frame(pacing_meta, "corte", b5_s + 2250) or 16424
    f_asfalto_b5 = find_word_frame(pacing_meta, "asfalto", b5_s + 2500) or 16650
    f_nitidez_b5 = find_word_frame(pacing_meta, "nitidez", b5_s + 2700) or 16822
    f_veredito_b5 = find_word_frame(pacing_meta, "edi", b5_s + 2950) or 17031

    a_ped_b5 = max(blocks[5]["breatherStartFrame"] + 580, f_ped_b5 - 60)
    a_euph_b5 = max(a_ped_b5 + 260, f_euph_b5 - 45)
    a_chase_b5 = max(a_euph_b5 + 240, f_chase_b5 - 80)
    a_oneil_b5 = max(a_chase_b5 + 110, f_oneil_b5 - 12)
    a_comp_b5 = max(a_oneil_b5 + 160, f_comp_b5 - 20)
    a_640_b5 = max(a_comp_b5 + 180, f_640_b5 - 18)
    a_720p_b5 = max(a_640_b5 + 120, f_720p_b5 - 25)
    a_2fps_b5 = max(a_720p_b5 + 200, f_2fps_b5 - 120)
    a_asfalto_b5 = max(a_2fps_b5 + 160, f_asfalto_b5 - 45)
    a_nitidez_b5 = max(a_asfalto_b5 + 140, f_nitidez_b5 - 15)
    a_veredito_b5 = max(a_nitidez_b5 + 120, min(blocks[6]["breatherStartFrame"] - 140, f_veredito_b5 - 30))

    # Bloco 6 (17166..19642)
    f_chop_b6 = find_word_frame(pacing_meta, "Cachorro", b6_s + 200) or 17714
    f_surf_b6 = find_word_frame(pacing_meta, "superfícies", b6_s + 450) or 17833
    f_2006_b6 = find_word_frame(pacing_meta, "2006", b6_s + 650) or 17984
    f_cta_b6 = find_word_frame(pacing_meta, "E", b6_s + 1200, exact=True) or 18521
    seg_sa = find_seg_matching(pacing_meta, ["san andreas", "clica agora", "32 mb"], b6_s + 1400)
    f_sa_bridge = seg_sa["start_frame"] if seg_sa else (total_frames - 460)
    f_3cid_b6 = find_word_frame(pacing_meta, "espremeu", b6_s + 1700) or (f_sa_bridge + 160)

    a_ps4_b6 = blocks[6]["breatherStartFrame"]
    a_chop_b6 = max(a_ps4_b6 + 380, f_chop_b6 - 40)
    a_surf_b6 = max(a_chop_b6 + 80, f_surf_b6 - 40)
    a_2006_b6 = max(a_surf_b6 + 110, f_2006_b6 - 20)
    a_cta_b6 = max(a_2006_b6 + 420, f_cta_b6 - 10)
    a_sa_bridge = max(a_cta_b6 + 420, min(total_frames - 450, f_sa_bridge - 8))
    a_3cid_b6 = max(a_sa_bridge + 120, min(total_frames - 290, f_3cid_b6 - 10))

    spec: List[Dict[str, Any]] = [
        # --- BLOCO 0: COLD OPEN / HOOK (0 .. 2254) ---
        {"file": "01_b1_gta5_ps3_los_santos_skyline_aerial.mp4",          "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": 0},
        {"file": "26_b1_gta5_downtown_cruise.mp4",                       "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "29_b1_gta5_highway_day_scale.mp4",                     "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "33_b1_gta5_vinewood_sunshine.mp4",                     "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "02_b1_gta5_360_popin_pier_glitch_preview.mp4",         "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_hook_aviso},
        {"file": "27_b1_gta5_360_popin_road_vanish.mp4",                 "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_hook_desap},
        {"file": "28_b1_gta5_360_popin_buildings.mp4",                   "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_hook_512},
        {"file": "30_b1_gta5_city_traffic_aerial.mp4",                   "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_hook_256},
        {"file": "05_b1_gta5_ps3_highway_sunset_chase.mp4",              "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "38_b2_gta5_ps3_city_install_scale.mp4",                "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "13_b3_gta5_ps3_jet_high_speed_flight.mp4",             "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_hook_37x},
        {"file": "11_b3_gta5_ps3_cuban800_vinewood_flight.mp4",          "motion": "pan-right", "rate": 0.98, "offset": 0,   "start": None},

        # --- BLOCO 1: 512 MB DIVIDIDOS VS. XBOX 360 (2254 .. 3498) ---
        {"file": "32_b1_gta5_ps3_720p_turnaround.mp4",                   "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": blocks[1]["breatherStartFrame"]},
        {"file": "39_b2_gta5_x360_city_dvd_stream.mp4",                  "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "04_b1_xbox_360_vs_ps3_gta4_comparison.mp4",            "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_gta4_b1},
        {"file": "31_b1_gta4_ps3_640p_day_blur.mp4",                     "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "doc_rockstar_north_studio_archive.mp4",                "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_rock_b1},
        {"file": "06_b2_gta5_ps3_beach_pier_opening.mp4",                "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_720p_b1},
        {"file": "15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4",             "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": None},

        # --- BLOCO 2: LEITURA DUPLA BLU-RAY + HD (3498 .. 7459) ---
        {"file": "34_b2_gta5_los_santos_boulevard.mp4",                  "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": blocks[2]["breatherStartFrame"]},
        {"file": "35_b2_gta5_desert_blaine_county.mp4",                  "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_deserto_b2},
        {"file": "36_b2_gta5_underwater_ocean_floor.mp4",                "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_mar_b2},
        {"file": "40_b2_gta5_highway_highspeed_blur.mp4",                "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_bluray_b2},
        {"file": "37_b2_gta5_fast_freeway_stream.mp4",                   "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "44_b2_gta5_sandy_shores_street.mp4",                   "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "01_b1_gta5_ps3_los_santos_skyline_aerial.mp4",         "motion": "zoom-out",  "rate": 1.0,  "offset": 40,  "start": a_rage_b2},
        {"file": "29_b1_gta5_highway_day_scale.mp4",                     "motion": "pan-left",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "05_b1_gta5_ps3_highway_sunset_chase.mp4",              "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4",    "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_360_b2},
        {"file": "38_b2_gta5_ps3_city_install_scale.mp4",                "motion": "punch-out", "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4",       "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "27_b1_gta5_360_popin_road_vanish.mp4",                 "motion": "punch-in",  "rate": 1.0,  "offset": 30,  "start": a_disc2_b2},
        {"file": "doc_thomas_morgan_digital_foundry.mp4",                "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_thomas_b2},
        {"file": "08_b2_gta5_360_missing_pier_ferris_wheel_popin.mp4",   "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_praia_b2},
        {"file": "68_b2_gta5_360_pier_fast_popin.mp4",                   "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_roda_b2},
        {"file": "28_b1_gta5_360_popin_buildings.mp4",                   "motion": "pan-left",  "rate": 1.0,  "offset": 30,  "start": a_usb_b2},
        {"file": "09_b2_gta5_ps3_usb_and_psn_warning.mp4",               "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_psn_b2},
        {"file": "41_b2_gta5_psn_digital_popin_2.mp4",                   "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "42_b2_gta5_psn_digital_popin_3.mp4",                   "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "43_b2_gta5_art_direction_sunset.mp4",                  "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_aaron_b2},
        {"file": "26_b1_gta5_downtown_cruise.mp4",                       "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "doc_alastair_macgregor_gdc2014.mp4",                   "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_alastair_b2},
        {"file": "45_b2_gta5_radio_night_cruise.mp4",                    "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": None},

        # --- BLOCO 3: VINEWOOD E O ZOOM DE SATÉLITE (7459 .. 10517) ---
        {"file": "12_b3_intervention_2_freeze_punchin_vinewood_lod.mp4", "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": blocks[3]["breatherStartFrame"]},
        {"file": "46_b3_gta5_vinewood_night_overlook.mp4",               "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "33_b1_gta5_vinewood_sunshine.mp4",                     "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": a_adrian_b3},
        {"file": "34_b2_gta5_los_santos_boulevard.mp4",                  "motion": "zoom-out",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "47_b3_gta5_distant_mountains_horizon.mp4",             "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_zbuf_b3},
        {"file": "24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4",       "motion": "pan-left",  "rate": 1.0,  "offset": 40,  "start": None},
        {"file": "43_b2_gta5_art_direction_sunset.mp4",                  "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": a_vinewood_b3},
        {"file": "45_b2_gta5_radio_night_cruise.mp4",                    "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "48_b3_gta5_night_street_headlights.mp4",               "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_postes_b3},
        {"file": "11_b3_gta5_ps3_cuban800_vinewood_flight.mp4",          "motion": "pan-right", "rate": 1.0,  "offset": 40,  "start": a_cuban_b3},
        {"file": "49_b3_gta5_lazer_fighter_jet_ps3.mp4",                 "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_jato_b3},
        {"file": "50_b3_gta5_high_altitude_lod_flight.mp4",              "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_lod_b3},
        {"file": "13_b3_gta5_ps3_jet_high_speed_flight.mp4",             "motion": "zoom-out",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "51_b3_gta5_character_switch_2.mp4",                    "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_switch_b3},
        {"file": "14_b3_gta5_ps3_character_switch_satellite_zoom.mp4",   "motion": "zoom-out",  "rate": 0.96, "offset": 0,   "start": a_sat_b3},
        {"file": "06_b2_gta5_ps3_beach_pier_opening.mp4",                "motion": "pan-left",  "rate": 1.0,  "offset": 40,  "start": None},

        # --- BLOCO 4: HDR, UNCHARTED 2, REFLEXOS E ÁGUA 240×120 (10517 .. 13864) ---
        {"file": "52_b4_gta5_golden_hour_cinema.mp4",                    "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": blocks[4]["breatherStartFrame"]},
        {"file": "30_b1_gta5_city_traffic_aerial.mp4",                   "motion": "pan-left",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4",             "motion": "punch-in",  "rate": 1.0,  "offset": 20,  "start": a_tunel_b4},
        {"file": "40_b2_gta5_highway_highspeed_blur.mp4",                "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "53_b4_uncharted2_ps3_tonemap.mp4",                     "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_uncharted_b4},
        {"file": "54_b4_gta5_sky_clouds_horizon.mp4",                    "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_ceu_b4},
        {"file": "16_b4_gta5_ps3_clouds_sun_shadows.mp4",                "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_sombras_b4},
        {"file": "47_b3_gta5_distant_mountains_horizon.mp4",             "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "17_b4_intervention_3_freeze_punchin_reflections.mp4",  "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_lataria_b4},
        {"file": "55_b4_gta5_car_paint_reflection_close.mp4",            "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "48_b3_gta5_night_street_headlights.mp4",               "motion": "zoom-out",  "rate": 1.0,  "offset": 30,  "start": a_cubemap_b4},
        {"file": "57_b5_gta5_sports_car_traffic_clones.mp4",             "motion": "pan-right", "rate": 1.0,  "offset": 20,  "start": None},
        {"file": "56_b4_gta5_pool_ocean_waves.mp4",                      "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_agua_b4},
        {"file": "50_b3_gta5_high_altitude_lod_flight.mp4",              "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": a_240_b4},
        {"file": "36_b2_gta5_underwater_ocean_floor.mp4",                "motion": "zoom-out",  "rate": 1.0,  "offset": 20,  "start": None},
        {"file": "18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4",    "motion": "zoom-in",   "rate": 0.92, "offset": 235, "start": a_espelho_b4},
        {"file": "39_b2_gta5_x360_city_dvd_stream.mp4",                  "motion": "pan-left",  "rate": 1.0,  "offset": 30,  "start": None},

        # --- BLOCO 5: CARROS REPETIDOS, EUPHORIA E PS3 VS. 360 (13864 .. 17166) ---
        {"file": "19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4",    "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": blocks[5]["breatherStartFrame"]},
        {"file": "57_b5_gta5_sports_car_traffic_clones.mp4",             "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "37_b2_gta5_fast_freeway_stream.mp4",                   "motion": "zoom-out",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "58_b5_gta5_pedestrians_vespucci.mp4",                  "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_ped_b5},
        {"file": "32_b1_gta5_ps3_720p_turnaround.mp4",                   "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "59_b5_gta4_vs_gta5_euphoria_ragdoll.mp4",              "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_euph_b5},
        {"file": "60_b5_gta5_ps3_police_chase_fps.mp4",                  "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_chase_b5},
        {"file": "20_b5_gta5_ps3_oneil_farm_explosion_20fps.mp4",        "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_oneil_b5},
        {"file": "69_b5_gta5_desert_shootout_fps.mp4",                   "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "61_b5_gta5_df_720p_fxaa_comparison.mp4",               "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_comp_b5},
        {"file": "31_b1_gta4_ps3_640p_day_blur.mp4",                     "motion": "zoom-out",  "rate": 1.0,  "offset": 20,  "start": a_640_b5},
        {"file": "62_b5_gta5_df_shadow_cascades_split.mp4",              "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_720p_b5},
        {"file": "63_b5_gta5_df_cutscene_2fps_360.mp4",                  "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_2fps_b5},
        {"file": "21_b5_intervention_4_split_ps3_vs_360_ground.mp4",     "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_asfalto_b5},
        {"file": "22_b5_gta5_ps3_sharp_sidewalk_victory.mp4",            "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_nitidez_b5},
        {"file": "64_b5_gta5_df_verdict_ps3_win.mp4",                    "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_veredito_b5},

        # --- BLOCO 6: PS4/PC 8 GB, LEGADO + 3 CIDADES DO GTA SAN ANDREAS PS2 (17166 .. 19642) ---
        {"file": "65_b6_gta5_ps4_1080p_city_upgrade.mp4",                "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_ps4_b6},
        {"file": "66_b6_gta5_ps4_chop_fur_closeup.mp4",                  "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "23_b6_gta5_ps4_pc_grass_chop_comparison.mp4",          "motion": "punch-in",  "rate": 1.0,  "offset": 0,   "start": a_chop_b6},
        {"file": "67_b6_gta5_ps4_firstperson_parallax.mp4",              "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_surf_b6},
        {"file": "46_b3_gta5_vinewood_night_overlook.mp4",               "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": a_2006_b6},
        {"file": "44_b2_gta5_sandy_shores_street.mp4",                   "motion": "zoom-in",   "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "52_b4_gta5_golden_hour_cinema.mp4",                    "motion": "pan-left",  "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "58_b5_gta5_pedestrians_vespucci.mp4",                  "motion": "zoom-out",  "rate": 1.0,  "offset": 30,  "start": a_cta_b6},
        {"file": "12_b3_intervention_2_freeze_punchin_vinewood_lod.mp4", "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": None},
        {"file": "49_b3_gta5_lazer_fighter_jet_ps3.mp4",                 "motion": "pan-right", "rate": 1.0,  "offset": 30,  "start": None},
        {"file": "broll/gta_sa_ps2/02_b1_gta_sa_ps2_intro_credits_los_santos_flight.mp4", "motion": "zoom-in",  "rate": 0.96, "offset": 0, "start": a_sa_bridge},
        {"file": "broll/gta_sa_ps2/08_b1_gta_sa_ps2_san_fierro_industrial_docks.mp4",     "motion": "pan-left", "rate": 0.96, "offset": 0, "start": a_3cid_b6},
        {"file": "broll/gta_sa_ps2/07_b1_gta_sa_ps2_las_venturas_neon_strip.mp4",         "motion": "zoom-out", "rate": 0.96, "offset": 0, "start": None},
    ]

    # Garante limite de repetição global <= 2x e nenhum consecutivo igual
    cnt = Counter(it["file"] for it in spec)
    over = {k: v for k, v in cnt.items() if v > 2}
    assert not over, f"Clipes repetidos mais de 2x: {over}"
    for i in range(1, len(spec)):
        assert spec[i]["file"] != spec[i - 1]["file"], f"Repetição consecutiva em {spec[i]['file']}"
        if spec[i]["motion"] == spec[i - 1]["motion"]:
            alt = ("zoom-in", "pan-right", "zoom-out", "pan-left")
            spec[i]["motion"] = next(m for m in alt if m != spec[i - 1]["motion"])

    for it in spec:
        p, src_rel = resolve_media_path(public_dir, it["file"])
        if not p.exists():
            raise FileNotFoundError(f"B-Roll ausente: {p}")
        dur_sec, _ = probe_video_frames(p)
        off_sec = it.get("offset", 0) / FPS
        avail_sec = max(1.2, dur_sec - off_sec)
        it["src_rel"] = src_rel
        it["dur_sec"] = dur_sec
        it["max_frames"] = math.floor((avail_sec / it["rate"]) * FPS) - 6

    anchors = [idx for idx, it in enumerate(spec) if it["start"] is not None]
    assert anchors[0] == 0
    for a_pos, i0 in enumerate(anchors):
        s_frame = spec[i0]["start"]
        if a_pos + 1 < len(anchors):
            i1 = anchors[a_pos + 1]
            e_frame = spec[i1]["start"]
        else:
            i1 = len(spec)
            e_frame = total_frames
        _allocate_group_frames(spec[i0:i1], s_frame, e_frame)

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


def build_gta5_timeline(public_dir: Path, pacing_meta: Dict[str, Any]) -> Dict[str, Any]:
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

    # --- Âncoras exatas para Overlays e Micro-Legendas ---
    f_hook_ps3 = find_word_frame(pacing_meta, "PlayStation", 140) or 208
    f_hook_256_a = find_word_frame(pacing_meta, "256", 240) or 304
    f_hook_256_b = find_word_frame(pacing_meta, "256", 380) or 433
    f_hook_aviso = find_word_frame(pacing_meta, "aviso", 650) or 789
    f_hook_512 = find_word_frame(pacing_meta, "502", 1100) or 1200
    f_hook_256_s = find_word_frame(pacing_meta, "256", 1320) or 1374
    f_hook_37x = find_word_frame(pacing_meta, "37", 1850) or 1965

    f_360_b1 = find_word_frame(pacing_meta, "512", b1_s) or 2385
    f_edram_b1 = find_word_frame(pacing_meta, "10", b1_s + 100) or 2460
    f_gta4_b1 = find_word_frame(pacing_meta, "GTA", b1_s + 350) or 2815
    f_rock_b1 = find_word_frame(pacing_meta, "Rockstar", b1_s + 650) or 3140

    f_bluray_b2 = find_word_frame(pacing_meta, "leitor", b2_s + 180) or 3803
    f_dvd_b2 = find_word_frame(pacing_meta, "DVD", b2_s + 300) or 3958
    f_rage_b2 = find_word_frame(pacing_meta, "RAGE", b2_s + 650) or 4342
    f_hdd_b2 = find_word_frame(pacing_meta, "instalação", b2_s + 850) or 4499
    f_agulha_b2 = find_word_frame(pacing_meta, "agulha", b2_s + 1700) or 5435
    f_thomas_b2 = find_word_frame(pacing_meta, "Thomas", b2_s + 2250) or 5880
    f_usb_b2 = find_word_frame(pacing_meta, "pendrive", b2_s + 2650) or 6304
    f_aaron_b2 = find_word_frame(pacing_meta, "Aaron", b2_s + 3150) or 6845
    f_alastair_b2 = find_word_frame(pacing_meta, "Alastair", b2_s + 3450) or 7120

    f_adrian_b3 = find_word_frame(pacing_meta, "Adrian", b3_s + 250) or 7959
    f_zbuffer_b3 = find_word_frame(pacing_meta, "Z", b3_s + 550, exact=True) or 8271
    f_vinewood_b3 = find_word_frame(pacing_meta, "Vinewood", b3_s + 950) or 8617
    f_luzes_b3 = find_word_frame(pacing_meta, "milhares", b3_s + 1200) or 8810
    f_quads_b3 = find_word_frame(pacing_meta, "quadradinhos", b3_s + 1280) or 8878
    f_lod_b3 = find_word_frame(pacing_meta, "reduzia", b3_s + 1750) or 9365
    f_pcopt_b3 = find_word_frame(pacing_meta, "opção", b3_s + 2050) or 9697
    f_sat_b3 = find_word_frame(pacing_meta, "satélite", b3_s + 2450) or 10142

    f_hdr_b4 = find_word_frame(pacing_meta, "HDR", b4_s + 350) or 11075
    f_sky_b4 = find_word_frame(pacing_meta, "céu", b4_s + 700) or 11411
    f_nuvens_b4 = find_word_frame(pacing_meta, "nuvens", b4_s + 780) or 11495
    f_sombras_b4 = find_word_frame(pacing_meta, "sombras", b4_s + 950) or 11675
    f_cubemap_b4 = find_word_frame(pacing_meta, "cubemap", b4_s + 1700) or 12407
    f_cenario_b4 = find_word_frame(pacing_meta, "estático", b4_s + 1850) or 12520
    f_agua_pisc_b4 = find_word_frame(pacing_meta, "piscinas", b4_s + 2050) or 12742
    f_agua_240_b4 = find_word_frame(pacing_meta, "240", b4_s + 2250) or 13005
    f_espelho_b4 = find_word_frame(pacing_meta, "espelhos", b4_s + 2650) or 13366

    f_frota_b5 = find_word_frame(pacing_meta, "pulso", b5_s + 350) or 14386
    f_peds_b5 = find_word_frame(pacing_meta, "55", b5_s + 800) or 14837
    f_euph_b5 = find_word_frame(pacing_meta, "Euphoria", b5_s + 950) or 15058
    f_oneil_b5 = find_word_frame(pacing_meta, "explosões", b5_s + 1350) or 15447
    f_720p_b5 = find_word_frame(pacing_meta, "1280", b5_s + 1850) or 16039
    f_vitoria_b5 = find_word_frame(pacing_meta, "direção", b5_s + 2950) or 17031

    f_ps4_b6 = find_word_frame(pacing_meta, "PS4", b6_s) or 17289
    seg_sa = find_seg_matching(pacing_meta, ["san andreas", "clica agora", "32 mb"], b6_s + 1400)
    f_sa_bridge = seg_sa["start_frame"] if seg_sa else (total_frames - 460)
    f_memory_save = find_word_frame(pacing_meta, "salva", b6_s + 1200) or 19000

    cta_start = max(b6_s + 1100, min(total_frames - 660, f_sa_bridge - 196))
    cta_dur = min(190, max(160, (f_sa_bridge - 8) - cta_start))

    outro_dur = min(84, tail_frames)
    outro_start = max(f_sa_bridge + 350, total_frames - outro_dur)

    # 4 Diagramas fullscreen + 9 Recortes táteis centrais (blur seletivo) + 21 PIPs laterais sem blur + Outro (84f)
    # Tupla: (arquivo, start_frame, duracao, modo, legenda, accent_color)
    ov_specs: List[Tuple[str, int, int, str, str, str]] = [
        # --- COLD OPEN ---
        ("arch_ps3_fat_2006.jpg",                        f_hook_ps3 - 8,      88,  "pip_right",       "PLAYSTATION 3 (2006)",               "#38BDF8"),
        ("03_b1_ps3_fat_motherboard_xdr_gddr3_blur.jpg", f_hook_256_a - 4,    84,  "pip_left",        "CELL 3,2 GHZ • 256 MB XDR",          "#38BDF8"),
        ("07_b2_intervention_1_dual_streaming_blur.jpg", f_hook_256_b - 4,    84,  "pip_right",       "GPU RSX • 256 MB GDDR3",             "#22C55E"),
        ("rockstar_hd_warning_2013.png",                 f_hook_aviso - 12,   110, "archival_cutout", "ROCKSTAR SUPPORT • 16 SET 2013",     "#EF4444"),
        ("arch_ps3_parts_internal.jpg",                  f_hook_512 - 10,     86,  "pip_left",        "512 MB CORTADOS EM 2 BLOCOS",        "#38BDF8"),
        ("hf_diagram_gta5_mem_split.mp4",                f_hook_256_s - 20,   195, "fullscreen",      "",                                   "#38BDF8"),

        # --- BLOCO 1 ---
        ("arch_xbox360_console.jpg",                     f_360_b1 - 16,       78,  "pip_right",       "XBOX 360 • 512 MB UNIFICADOS",       "#22C55E"),
        ("arch_xbox360_xenos_edram.jpg",                 f_edram_b1 - 4,      84,  "pip_left",        "GPU XENOS + 10 MB eDRAM",            "#22C55E"),
        ("10_b2_aaron_garbut_rockstar_north_blur.jpg",   f_rock_b1 - 6,       84,  "pip_right",       "ROCKSTAR NORTH • EDIMBURGO",         "#38BDF8"),

        # --- BLOCO 2 ---
        ("arch_ps3_bluray_drive.jpg",                    f_bluray_b2 - 6,     84,  "pip_right",       "BLU-RAY 2X • SÓ 9 MB/S",             "#38BDF8"),
        ("arch_dvd_optical_lens.jpg",                    f_dvd_b2 - 6,        86,  "pip_left",        "DVD 12X • 8,2 A 16,5 MB/S",          "#F97316"),
        ("hf_diagram_gta5_dual_streaming.mp4",           f_rage_b2 - 15,      195, "fullscreen",      "",                                   "#38BDF8"),
        ("arch_ps3_sata_hdd.jpg",                        f_hdd_b2 + 80,       90,  "pip_right",       "HD INTERNO PS3 • 8.486 MB (8,3 GB)", "#22C55E"),
        ("arch_hdd_actuator_needle.jpg",                 f_agulha_b2 - 14,    86,  "pip_right",       "BRIGA DA AGULHA NO MESMO DISCO",     "#EF4444"),
        ("thomas_morgan_digital_foundry.jpg",            f_thomas_b2 - 10,    102, "archival_cutout", "THOMAS MORGAN • DIGITAL FOUNDRY",    "#38BDF8"),
        ("arch_usb_pendrive.jpg",                        f_usb_b2 - 10,       86,  "pip_right",       "PENDRIVE USB RESOLVIA NO 360",       "#22C55E"),
        ("aaron_garbut_rockstar_north.jpg",              f_aaron_b2 - 10,     102, "archival_cutout", "AARON GARBUT • DIRETOR DE ARTE",     "#38BDF8"),
        ("alastair_macgregor_gdc2014.jpg",               f_alastair_b2 - 10,  102, "archival_cutout", "ALASTAIR MACGREGOR • GDC 2014",      "#38BDF8"),

        # --- BLOCO 3 ---
        ("adrian_courreges_github_avatar.png",           f_adrian_b3 - 10,    96,  "archival_cutout", "ADRIAN COURRÈGES • GRAPHICS STUDY",  "#38BDF8"),
        ("courreges_reversed_z_depth.jpg",               f_zbuffer_b3 - 12,   102, "archival_cutout", "Z-BUFFER INVERTIDO • LONGO ALCANCE", "#38BDF8"),
        ("courreges_vinewood_terrain.jpg",               f_vinewood_b3 - 6,   82,  "pip_right",       "VINEWOOD • 1 ÚNICA DRAW CALL",       "#22C55E"),
        ("courreges_light_quads.jpg",                    f_luzes_b3 - 10,     78,  "pip_left",        "MILHARES DE LUZES NOTURNAS",         "#F97316"),
        ("courreges_light_wireframe.jpg",                f_quads_b3 + 22,     78,  "pip_right",       "QUADS 32×32 AGRUPADOS NA GPU",       "#38BDF8"),
        ("arch_gta5_pc_flying_option.jpg",               f_pcopt_b3 - 25,     105, "archival_cutout", "PC ADVANCED • STREAMING EM VOO",     "#F97316"),
        ("hf_diagram_gta5_vinewood_lod.mp4",             f_sat_b3 - 30,       195, "fullscreen",      "",                                   "#38BDF8"),

        # --- BLOCO 4 ---
        ("arch_courreges_hdr_tonemap.jpg",               f_hdr_b4 - 6,        90,  "pip_right",       "HDR 16 BITS • TONE MAPPING",         "#38BDF8"),
        ("arch_courreges_sky_pass.jpg",                  f_sky_b4 - 6,        78,  "pip_left",        "CÉU EM 1 ÚNICA DRAW CALL",           "#38BDF8"),
        ("arch_courreges_cloud_ring.jpg",                f_nuvens_b4 + 18,    78,  "pip_right",       "ANEL DE NUVENS • 2048×512 PX",       "#38BDF8"),
        ("arch_courreges_shadow_map.jpg",                f_sombras_b4 - 4,    84,  "pip_left",        "ATLAS DE SOMBRAS + EARLY OUT",       "#22C55E"),
        ("courreges_cubemap_static.png",                 f_cubemap_b4 - 10,   92,  "pip_right",       "CUBEMAP • ~30 DRAW CALLS/FACE",      "#38BDF8"),
        ("courreges_cubemap_box.png",                    f_cenario_b4 - 6,    80,  "pip_left",        "CENÁRIO ESTÁTICO SIMPLIFICADO",      "#F97316"),
        ("courreges_pool_final.jpg",                     f_agua_pisc_b4 - 6,  86,  "pip_right",       "REFLEXOS EM PISCINAS E MAR",         "#22C55E"),
        ("hf_diagram_gta5_reflexos_240x120.mp4",         f_agua_240_b4 - 20,  195, "fullscreen",      "",                                   "#22C55E"),
        ("courreges_water_240x120.png",                  f_agua_240_b4 + 190, 82,  "pip_left",        "BUFFER INVERTIDO 240×120 PX",        "#22C55E"),
        ("courreges_franklin_mirror.jpg",                f_espelho_b4 + 80,   100, "archival_cutout", "ESPELHO NO QUARTO DE FRANKLIN",      "#F97316"),

        # --- OUTRO ---
        ("bear_pixel_br_official_logo_retro.png",        outro_start,         outro_dur, "legacy",    "",                                   "#38BDF8"),
    ]

    blocked = [
        (intro_win["startFrame"] - 4, intro_win["endFrame"] + 4),
        *[(b["startFrame"] - 4, b["endFrame"] + 4) for b in breathers],
        (cta_start - 4, cta_start + cta_dur + 4),
    ]

    image_overlays: List[Dict[str, Any]] = []
    prev_end = -10
    prev_mode = ""
    for idx, (fname, sf, dur, mode, cap_text, acc_color) in enumerate(ov_specs):
        p, src_rel = resolve_media_path(public_dir, fname)
        if not p.exists():
            raise FileNotFoundError(f"Asset overlay ausente: {p}")

        is_outro = Path(fname).name == "bear_pixel_br_official_logo_retro.png"
        if is_outro:
            s = outro_start
            e = min(total_frames, outro_start + outro_dur)
        else:
            is_pip = mode in ("pip_left", "pip_right")
            prev_was_pip = prev_mode in ("pip_left", "pip_right")
            min_gap = 12 if (is_pip and prev_was_pip) else (24 if is_pip else 54)
            s = max(sf, prev_end + min_gap if idx > 0 else sf)
            e = min(outro_start - 8, s + dur)
            for bs, be in blocked:
                if s < be and e > bs:
                    if s < bs < e and (bs - 4 - s) >= (58 if is_pip else 75):
                        e = bs - 4
                    else:
                        s = be + 6
                        e = min(outro_start - 8, s + dur)

        if e - s < (56 if mode in ("pip_left", "pip_right") else 65):
            raise RuntimeError(f"Overlay {fname} ficou curto ({s}..{e} = {e-s}f)")
        prev_end = e
        prev_mode = mode

        is_vid_ov = fname.lower().endswith((".mp4", ".webm", ".mov"))
        ov_entry: Dict[str, Any] = {
            "id": f"ov_{idx + 1:02d}_{Path(fname).stem}",
            "layer": "channel_outro" if is_outro else "image_overlay",
            "src": src_rel,
            "type": "video" if is_vid_ov else "image",
            "media_type": "video" if is_vid_ov else "image",
            "display_mode": mode,
            "startFrame": s,
            "durationInFrames": e - s,
            "camera_effect": "zoom-in" if idx % 2 == 0 else "zoom-out",
            "accent_color": acc_color,
        }
        if not is_outro and not is_vid_ov and cap_text:
            ov_entry["caption_label"] = cap_text
            if mode == "pip_left":
                ov_entry["tilt_deg"] = -1.3
            elif mode == "pip_right":
                ov_entry["tilt_deg"] = 1.3
            else:
                ov_entry["tilt_deg"] = -1.4 if idx % 2 == 0 else 1.4
        image_overlays.append(ov_entry)

    # Micro-legendas & Impact Stats (`stat_hero` + padrão V2)
    # Colocam em bottom-left: evitam blocked, overlays fullscreen/archival_cutout e overlays `pip_left`
    # Tupla: (start_frame, duracao, texto, font, caption_style, sub_label, accent_color)
    extra_caps: List[Tuple[int, int, str, str, str, str, str]] = [
        (72,                    92, "17,4 GB EM 256 + 256 MB",       "Press Start 2P", "stat_hero", "PLAYSTATION 3 (2006) • 2013",       "#38BDF8"),
        (f_hook_aviso + 115,    84, "NÃO INSTALE NO HD!",            "Press Start 2P", "stat_hero", "POP-IN SEVERO NA LEITURA",           "#EF4444"),
        (f_hook_37x - 4,        94, "37× A 41× MAIOR QUE A RAM",     "Press Start 2P", "stat_hero", "432 A 480 MB ÚTEIS PÓS-XMB",        "#22C55E"),
        (b1_s + 22,             76, "XBOX 360: 512 MB UNIFICADOS",   "VT323",          "default",   "",                                  "#38BDF8"),
        (f_gta4_b1 + 20,        86, "GTA IV (PS3): 1152×640",        "Press Start 2P", "stat_hero", "BORRADO E NO LIMITE EM 2008",       "#EF4444"),
        (f_bluray_b2 - 12,      82, "BLU-RAY 2X: SÓ 9 MB/S",         "Press Start 2P", "stat_hero", "LEITOR ÓPTICO DO PS3",              "#38BDF8"),
        (f_hdd_b2 + 30,         84, "8.486 MB NO HD + BLU-RAY",      "VT323",          "default",   "LEITURA PARALELA NO PS3",           "#22C55E"),
        (f_usb_b2 + 95,         84, "PENDRIVE USB NO XBOX 360",      "VT323",          "default",   "DOIS CAMINHOS DE DADOS LIVRES",     "#22C55E"),
        (f_zbuffer_b3 + 110,    84, "Z-BUFFER INVERTIDO",            "VT323",          "default",   "PRECISÃO NAS MONTANHAS DISTANTES",  "#38BDF8"),
        (f_lod_b3 - 10,         92, "LOD REDUZIDO NO AR (9 MB/S)",   "Press Start 2P", "stat_hero", "TRAVA DE VELOCIDADE EM AVIÕES",     "#F97316"),
        (f_hdr_b4 + 100,        86, "HDR 16 BITS • UNCHARTED 2",     "VT323",          "default",   "TONE MAPPING FÍLMICO NO PS3",       "#38BDF8"),
        (f_frota_b5 - 30,       86, "POOL FIXO DE VEÍCULOS NA RAM",  "VT323",          "default",   "CARRO ATUAL = VAGA OBRIGATÓRIA",    "#F97316"),
        (f_peds_b5 - 16,        90, "55.000 ANIMAÇÕES GRAVADAS",     "Press Start 2P", "stat_hero", "VARIEDADE DE PEDESTRES POR BAIRRO", "#22C55E"),
        (f_euph_b5 - 10,        86, "CELL 3,2 GHZ + SPUs",           "VT323",          "default",   "FÍSICA EUPHORIA SUAVIZADA",         "#38BDF8"),
        (f_oneil_b5 - 8,        90, "QUEDAS PARA ~20 FPS",           "Press Start 2P", "stat_hero", "EXPLOSÕES E PERSEGUIÇÕES PESADAS",  "#EF4444"),
        (f_720p_b5 - 16,        92, "1280×720 NATIVOS + FXAA",       "Press Start 2P", "stat_hero", "MITO DOS 640P DERRUBADO",           "#22C55E"),
        (f_vitoria_b5 - 12,     88, "PS3 FÍSICO: MELHOR VISUAL",     "VT323",          "default",   "VEREDITO DIGITAL FOUNDRY (2013)",   "#22C55E"),
        (f_ps4_b6 - 10,         94, "PS4 / ONE / PC: 8 GB DE RAM",   "Press Start 2P", "stat_hero", "1080P • GRAMA • CHOP • 1ª PESSOA",  "#38BDF8"),
    ]
    blocking_ov_ranges = [
        (ov["startFrame"] - 4, ov["startFrame"] + ov["durationInFrames"] + 4)
        for ov in image_overlays
        if ov["display_mode"] in ("fullscreen", "archival_cutout", "pip_left", "legacy")
    ]
    all_caps_existing: List[Tuple[int, int]] = []
    caption_overlays: List[Dict[str, Any]] = []
    for ec_idx, (cs, cdur, ctext, cfont, cstyle, csub, cacc) in enumerate(extra_caps, 1):
        # Move ligeiramente se colidir com overlay bloqueante/pip_left ou bloco bloqueado
        test_s = cs
        for attempt in range(4):
            ce = test_s + cdur
            hit = None
            for bs, be in blocked + blocking_ov_ranges + all_caps_existing:
                if test_s < be and ce > bs:
                    hit = (bs, be)
                    break
            if hit is None:
                break
            test_s = hit[1] + 6
        ce = test_s + cdur
        conflicts = any(test_s < be and ce > bs for bs, be in blocked + blocking_ov_ranges + all_caps_existing)
        if not conflicts and ce < outro_start and (test_s - cs) <= 95:
            item_cap: Dict[str, Any] = {
                "id": f"cap_extra_{ec_idx:02d}",
                "layer": "caption_overlay",
                "src": "",
                "type": "caption",
                "startFrame": test_s,
                "durationInFrames": cdur,
                "caption_label": ctext,
                "caption_font": cfont,
                "caption_style": cstyle,
                "accent_color": cacc,
            }
            if csub:
                item_cap["sub_label"] = csub
            caption_overlays.append(item_cap)
            all_caps_existing.append((test_s, ce))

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

    # --- ÁUDIO: COLD OPEN + 6 BGM TRACKS GTA V ---
    bgm_tracks = [
        {"src": "music/gta5_ps3/bgm_00_cold_open_gta5_loading.mp3",     "startFrame": 12,                           "durationInFrames": 690,                                                   "baseVolume": 0.42},
        {"src": "music/gta5_ps3/bgm_01_b1_vinewood_pulse_night.mp3",    "startFrame": 695,                          "durationInFrames": (breathers[1]["startFrame"] + 30) - 695,               "baseVolume": 0.38},
        {"src": "music/gta5_ps3/bgm_02_b2_streaming_data_drive.mp3",    "startFrame": breathers[1]["startFrame"],   "durationInFrames": (breathers[2]["startFrame"] + 30) - breathers[1]["startFrame"], "baseVolume": 0.36},
        {"src": "music/gta5_ps3/bgm_03_b3_aerial_horizon_glide.mp3",    "startFrame": breathers[2]["startFrame"],   "durationInFrames": (breathers[3]["startFrame"] + 30) - breathers[2]["startFrame"], "baseVolume": 0.36},
        {"src": "music/gta5_ps3/bgm_04_b4_neon_reflections_groove.mp3", "startFrame": breathers[3]["startFrame"],   "durationInFrames": (breathers[4]["startFrame"] + 30) - breathers[3]["startFrame"], "baseVolume": 0.36},
        {"src": "music/gta5_ps3/bgm_05_b5_traffic_battle_tech.mp3",     "startFrame": breathers[4]["startFrame"],   "durationInFrames": (breathers[5]["startFrame"] + 30) - breathers[4]["startFrame"], "baseVolume": 0.36},
        {"src": "music/gta5_ps3/bgm_06_b6_legacy_sunset_outro.mp3",     "startFrame": breathers[5]["startFrame"],   "durationInFrames": total_frames - breathers[5]["startFrame"],             "baseVolume": 0.38},
    ]

    diag_starts = {
        Path(ov["src"]).stem: ov["startFrame"]
        for ov in image_overlays
        if ov["display_mode"] == "fullscreen"
    }

    sfx_raw: List[Dict[str, Any]] = [
        {"src": "sfx/gta5_ps3/sfx_ps3_beep_poweron.wav",      "startFrame": 4,                                                                "durationInFrames": 28, "volume": 0.14},
        {"src": "sfx/gta5_ps3/sfx_alert_disc_warning.wav",    "startFrame": max(10, f_hook_aviso - 12),                                       "durationInFrames": 13, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_hardware_chip_ping.wav",    "startFrame": diag_starts.get("hf_diagram_gta5_mem_split", f_hook_256_s - 20),  "durationInFrames": 13, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_data_sector_snap.wav",      "startFrame": diag_starts.get("hf_diagram_gta5_dual_streaming", f_rage_b2),     "durationInFrames": 21, "volume": 0.15},
        {"src": "sfx/gta5_ps3/sfx_glitch_popin_buzz.wav",     "startFrame": f_thomas_b2 + 115,                                                "durationInFrames": 11, "volume": 0.14},
        {"src": "sfx/gta5_ps3/sfx_camera_punchin_click.wav",  "startFrame": max(b3_s, f_vinewood_b3 - 6),                                     "durationInFrames": 15, "volume": 0.13},
        {"src": "sfx/gta5_ps3/sfx_jet_flyby_whoosh.wav",      "startFrame": max(b3_s, (find_word_frame(pacing_meta, "jato", b3_s + 1600) or 9244) - 4), "durationInFrames": 80, "volume": 0.13},
        {"src": "sfx/gta5_ps3/sfx_satellite_zoom_pulse.wav",  "startFrame": diag_starts.get("hf_diagram_gta5_vinewood_lod", f_sat_b3 - 30),   "durationInFrames": 48, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_camera_punchin_click.wav",  "startFrame": diag_starts.get("hf_diagram_gta5_reflexos_240x120", f_agua_240_b4), "durationInFrames": 15, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_explosion_heavy_bass.wav",  "startFrame": f_oneil_b5 + 15,                                                  "durationInFrames": 40, "volume": 0.15},
        {"src": "sfx/gta5_ps3/sfx_film_split_whoosh.wav",     "startFrame": find_word_frame(pacing_meta, "comparação", b5_s + 1500) or 15688, "durationInFrames": 16, "volume": 0.16},
        {"src": "sfx/gta5_ps3/sfx_memory_card_save_beep.wav", "startFrame": cta_start,                                                        "durationInFrames": 12, "volume": 0.17},
        {"src": "sfx/gta5_ps3/sfx_gta5_mission_passed.wav",   "startFrame": max(b6_s, f_memory_save),                                         "durationInFrames": 90, "volume": 0.15},
    ]

    # Sfx discretos para cutouts e alguns PIPs chave mantendo >= 60f de espaçamento
    occupied_sfx = sorted(x["startFrame"] for x in sfx_raw)
    for ov in image_overlays:
        if ov["layer"] != "image_overlay":
            continue
        sf_ov = ov["startFrame"]
        if any(abs(sf_ov - ex) < 60 for ex in occupied_sfx):
            continue
        if ov["display_mode"] == "archival_cutout":
            sfx_raw.append({"src": "sfx/gta5_ps3/sfx_retro_document_flip.wav", "startFrame": sf_ov, "durationInFrames": 16, "volume": 0.11})
            occupied_sfx.append(sf_ov)
        elif ov["display_mode"] in ("pip_left", "pip_right"):
            sfx_raw.append({"src": "sfx/gta5_ps3/sfx_hardware_chip_ping.wav", "startFrame": sf_ov, "durationInFrames": 13, "volume": 0.10})
            occupied_sfx.append(sf_ov)

    for tr in bgm_tracks:
        p = public_dir / tr["src"]
        if not p.exists():
            raise FileNotFoundError(f"BGM ausente: {p}")
    for sv in sfx_raw:
        p = public_dir / sv["src"]
        if not p.exists():
            raise FileNotFoundError(f"SFX ausente: {p}")

    return {
        "timeline": timeline,
        "bgm_sfx": {
            "bgmTracks": bgm_tracks,
            "sfxEvents": sorted(sfx_raw, key=lambda x: x["startFrame"]),
        },
        "stats": {
            "background_count": len(background_clips),
            "unique_background_count": len(set(b["src"] for b in background_clips)),
            "avg_bg_sec": round(sum(b["durationInFrames"] for b in background_clips) / len(background_clips) / FPS, 2),
            "max_bg_sec": round(max(b["durationInFrames"] for b in background_clips) / FPS, 2),
            "image_count": sum(1 for o in image_overlays if o["layer"] == "image_overlay"),
            "diagram_count": sum(1 for o in image_overlays if o["display_mode"] == "fullscreen"),
            "pip_count": sum(1 for o in image_overlays if o["display_mode"] in ("pip_left", "pip_right")),
            "cutout_count": sum(1 for o in image_overlays if o["display_mode"] == "archival_cutout"),
            "caption_count": len(caption_overlays),
            "breather_count": len(breather_items),
            "cta_start": cta_start,
            "cta_end": cta_start + cta_dur,
            "outro_start": outro_start,
            "outro_end": outro_start + outro_dur,
            "total_frames": total_frames,
        },
    }


def main() -> None:
    toolkit_dir = Path(__file__).resolve().parent
    rec_dir = toolkit_dir / "recordings" / "gta5_ps3"
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    pacing_meta = json.loads((rec_dir / "gta5_pacing_meta.json").read_text(encoding="utf-8"))
    built = build_gta5_timeline(public_dir, pacing_meta)

    (src_dir / "gta5-timeline.json").write_text(json.dumps(built["timeline"], ensure_ascii=False, indent=2), encoding="utf-8")
    (src_dir / "gta5-bgm-sfx.json").write_text(json.dumps(built["bgm_sfx"], ensure_ascii=False, indent=2), encoding="utf-8")

    st = built["stats"]
    print(
        f"✅ Timeline 16:9 V3 GTA V montada: {st['background_count']} BG clips "
        f"({st['unique_background_count']} únicos | média {st['avg_bg_sec']}s | máx {st['max_bg_sec']}s) | "
        f"{st['image_count']} overlays ({st['diagram_count']} diagramas fullscreen, "
        f"{st['cutout_count']} recortes centrais, {st['pip_count']} PIPs laterais) | "
        f"{st['caption_count']} micro-legendas | {st['breather_count']} breathers | "
        f"CTA {st['cta_start']}..{st['cta_end']} | Outro {st['outro_start']}..{st['outro_end']} | "
        f"total={st['total_frames']}f ({st['total_frames']/FPS:.2f}s)"
    )


if __name__ == "__main__":
    main()
