#!/usr/bin/env python3
"""
build_re2_project.py — Diretor Timeline 16:9 + Áudio/BGM/SFX + 3 Shorts 9:16 (RE2 N64)
Canal: Bear Pixel BR | Episódio #04: Como Resident Evil 2 Coube em 64 MB no Nintendo 64

Gera de forma isolada e determinística:
  - remotion-studio/src/re2-timeline.json
  - remotion-studio/src/re2-bgm-sfx.json
  - remotion-studio/public/shorts/re2_short_01.mp3 .. re2_short_03.mp3
  - remotion-studio/src/re2-shorts-data.json
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from faster_whisper import WhisperModel
from pydub import AudioSegment

from prepare_re2_pacing import (
    FPS,
    RE2_WHISPER_PROMPT,
    SPEED_FACTOR,
    TARGET_LRA,
    TARGET_LUFS,
    TARGET_TP,
    clean_re2_words,
    ffprobe_duration,
    loudnorm_two_pass_to_wav,
)

SHORT_END_BREATH_FRAMES = 22  # ~0.73s de respiro pós-fala no Short
BLACKLIST_ASSETS = (
    "angel_studios_logo_card",
    "gta_san_andreas",
)


def _assert_allowed_asset(path_or_name: str) -> None:
    low = path_or_name.lower()
    for bad in BLACKLIST_ASSETS:
        if bad in low:
            raise ValueError(f"Asset proibido pela blacklist usado no projeto: {path_or_name}")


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
    _assert_allowed_asset(rel_or_name)
    if "/" in rel_or_name:
        return public_dir / rel_or_name, rel_or_name
    return public_dir / "broll" / "re2_n64" / rel_or_name, f"broll/re2_n64/{rel_or_name}"


def infer_clip_badge(src_rel: str) -> Tuple[str, str]:
    """Retorna (console_label, game_title) preciso e contextual para os selos V2."""
    low = src_rel.lower()
    base = Path(low).name
    if "zelda_oot/" in low or "zelda_oot" in base:
        return ("NINTENDO 64 • 1998", "ZELDA: OCARINA OF TIME")
    if "super_mario_64" in base:
        return ("NINTENDO 64 • 1996", "SUPER MARIO 64")
    if "conkers_bad_fur_day" in base:
        return ("NINTENDO 64 • 2001", "CONKER'S BAD FUR DAY")
    if "pokemon_stadium_2" in base:
        return ("NINTENDO 64 • 2000", "POKÉMON STADIUM 2")
    if "spiderman_n64" in base:
        return ("NINTENDO 64 • 2000", "SPIDER-MAN (N64)")
    if "re1_ps1" in base:
        return ("PLAYSTATION • 1996", "RESIDENT EVIL")
    if "re_code_veronica" in base:
        return ("DREAMCAST • 2000", "RE: CODE VERONICA")
    if "re_zero" in base:
        return ("GAMECUBE • 2002", "RESIDENT EVIL ZERO")
    if "midnight_club" in base:
        return ("PLAYSTATION 2 • 2000", "MIDNIGHT CLUB")
    if "red_dead_redemption" in base:
        return ("ROCKSTAR SAN DIEGO", "RED DEAD REDEMPTION")
    if "01_b1_re2_n64_boot" in base:
        return ("NINTENDO 64 • 1999", "BOOT • MUSYX / FACTOR 5")
    if "chris_hulsbeck_factor5" in base:
        return ("ARQUIVO • FACTOR 5", "CHRIS HÜLSBECK")
    if "expansion_pak" in base:
        return ("HARDWARE • EXPANSION PAK", "8 MB RDRAM")
    if "jumper_pak" in base:
        return ("HARDWARE • NINTENDO 64", "JUMPER PAK 4 MB")
    if "controller_analog" in base:
        return ("HARDWARE • CONTROLE N64", "ANALÓGICO 3D")
    if "35_b5_re2_n64_ex_files" in base:
        return ("EXCLUSIVO N64", "EX FILES • ARQUIVO")
    if "49_b5_re2_n64_green_blood" in base:
        return ("EXCLUSIVO N64", "COR DO SANGUE • EXTRAS")
    if "36_b5_re2_n64_randomizer" in base or "37_b6_re2_n64_claire_b_randomizer" in base:
        return ("EXCLUSIVO N64", "MODO RANDOMIZER")
    if "hunk_4th_survivor" in base:
        return ("NINTENDO 64 • 1999", "THE 4TH SURVIVOR • HUNK")
    if "tofu_survivor" in base:
        return ("NINTENDO 64 • 1999", "TOFU SURVIVOR")
    if "_ps1_" in base:
        return ("PLAYSTATION • 1998", "RESIDENT EVIL 2")
    if "birkin" in base or "alligator" in base or "tyrant" in base:
        return ("NINTENDO 64 • 1999", "RACCOON LAB & ESGOTOS")
    return ("NINTENDO 64 • 1999", "RESIDENT EVIL 2")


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
            if not Path(g["file"]).name.startswith(("01_", "44_", "45_", "46_", "47_", "48_"))
        ]
        targets = non_fixed or group
        deficit = span - cap_sum
        extra = math.ceil(deficit / len(targets)) + 6
        for g in targets:
            off_sec = g.get("offset", 0) / FPS
            avail_sec = max(1.0, g["dur_sec"] - off_sec)
            target_max = g["max_frames"] + extra
            new_rate = max(0.86, round((avail_sec * FPS) / (target_max + 6), 3))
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
    Aloca cortes inéditos (ZERO repetição de arquivo de vídeo em toda a timeline 16:9),
    com cada jogo citado (Conker's, Pokémon Stadium 2, Homem-Aranha, RE1, Code Veronica,
    RE Zero, Midnight Club, Red Dead Redemption, Zelda OoT) e momentos-chave de hardware/FMV
    ancorados por palavra exata em `re2_pacing_meta.json`.
    """
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}
    b1_s = blocks[1]["contentStartFrame"]
    b3_s = blocks[3]["contentStartFrame"]
    b4_s = blocks[4]["contentStartFrame"]
    b5_s = blocks[5]["contentStartFrame"]
    b6_s = blocks[6]["contentStartFrame"]
    total_frames = pacing_meta["total_frames"]

    f_mario = find_word_frame(pacing_meta, "Mario", b1_s) or (b1_s + 540)
    f_zelda_b1 = find_word_frame(pacing_meta, "Zelda", b1_s) or find_word_frame(pacing_meta, "Ocarina", b1_s) or (f_mario + 90)
    f_conker = find_word_frame(pacing_meta, "Conker", b1_s) or (f_zelda_b1 + 340)
    f_pokemon = find_word_frame(pacing_meta, "Pokémon", f_conker) or find_word_frame(pacing_meta, "Stadium", f_conker) or (f_conker + 45)
    f_re2_poke = find_word_frame(pacing_meta, "Resident", f_pokemon) or (f_pokemon + 50)
    f_spiderman = (
        find_word_frame(pacing_meta, "Aranha", b1_s)
        or find_word_frame(pacing_meta, "Homem-Aranha", b1_s)
        or (find_seg_matching(pacing_meta, ["homem-aranha"], b1_s) or {}).get("start_frame")
        or (blocks[2]["breatherStartFrame"] - 850)
    )
    f_re2_after_spider = find_word_frame(pacing_meta, "Resident", f_spiderman + 40) or (f_spiderman + 100)

    f_explosoes = find_word_frame(pacing_meta, "explosões", b3_s + 1400) or (b3_s + 1950)
    f_factor5 = (
        find_word_frame(pacing_meta, "Factor", b4_s)
        or find_word_frame(pacing_meta, "Hülsbeck", b4_s)
        or (b4_s + 520)
    )

    seg_sem_acess = find_seg_matching(pacing_meta, ["sem acessório", "sem o acessório"], b5_s + 800)
    f_sem_acess = seg_sem_acess["start_frame"] if seg_sem_acess else (b5_s + 1230)
    f_acc_conectado = (
        (find_seg_matching(pacing_meta, ["acessório conectado"], b5_s + 1000) or {}).get("start_frame")
        or (f_sem_acess + 245)
    )
    f_segredo = find_word_frame(pacing_meta, "segredo", b5_s + 1400) or (b5_s + 1850)
    f_zombies_b5 = find_word_frame(pacing_meta, "zumbis", b5_s + 1400) or (f_segredo + 70)
    seg_controles = find_seg_matching(pacing_meta, ["controles diretos", "analógico"], b5_s + 1800)
    f_controles = seg_controles["start_frame"] if seg_controles else (find_word_frame(pacing_meta, "controles", b5_s + 1800) or (b5_s + 2650))
    seg_ex_files = find_seg_matching(pacing_meta, ["ex files"], b5_s + 2200)
    f_ex_files = seg_ex_files["start_frame"] if seg_ex_files else (find_word_frame(pacing_meta, "Files", b5_s + 2200) or (b5_s + 2950))
    f_re1_ex = find_word_frame(pacing_meta, "Resident", f_ex_files + 100) or (f_ex_files + 160)
    f_cv = find_word_frame(pacing_meta, "Code", f_re1_ex + 25) or (f_re1_ex + 50)
    f_re_zero = find_word_frame(pacing_meta, "Zero", f_cv + 20) or (f_cv + 49)
    f_aleatorio = find_word_frame(pacing_meta, "aleatório", f_re_zero + 20) or (f_re_zero + 85)
    f_verde = find_word_frame(pacing_meta, "verde", f_aleatorio + 30) or (f_aleatorio + 96)

    f_midnight = find_word_frame(pacing_meta, "Midnight", b6_s + 800) or (b6_s + 1070)
    f_rdr = find_word_frame(pacing_meta, "Red", f_midnight + 20) or (f_midnight + 39)
    seg_cta = find_seg_matching(pacing_meta, ["comenta", "memory card", "inscrevendo"], b6_s + 1000)
    f_cta_s = seg_cta["start_frame"] if seg_cta else (total_frames - 710)
    seg_zelda_outro = find_seg_matching(pacing_meta, ["ocarina", "zelda", "metade desse cartucho"], b6_s)
    f_zelda_bridge = seg_zelda_outro["start_frame"] if seg_zelda_outro else (total_frames - 560)

    # Âncoras estritamente crescentes e alinhadas por palavra/frase
    a_mario = f_mario - 14
    a_zelda_b1 = max(a_mario + 85, f_zelda_b1 - 12)
    a_cartuchos_b1 = a_zelda_b1 + 111
    a_conker = max(a_cartuchos_b1 + 200, f_conker - 28)
    a_pokemon = max(a_conker + 55, f_pokemon - 12)
    a_re2_after_poke = max(a_pokemon + 50, f_re2_poke - 8)
    a_spider = max(a_re2_after_poke + 500, f_spiderman - 25)
    a_after_spider = min(blocks[2]["breatherStartFrame"] - 320, max(a_spider + 80, f_re2_after_spider - 18))

    a_explosoes = max(b3_s + 1400, f_explosoes - 20)
    a_after_explosoes = min(blocks[4]["breatherStartFrame"] - 800, a_explosoes + 240)

    a_boot_musyx = max(b4_s + 320, f_factor5 - 85)
    a_factor5 = a_boot_musyx + 105
    a_after_factor5 = a_factor5 + 205

    a_sem_acess = max(b5_s + 600, f_sem_acess - 8)
    a_exp_conn = max(a_sem_acess + 180, min(f_segredo - 240, f_acc_conectado - 10))
    a_exp_over = a_exp_conn + 215
    a_zombies_b5 = max(a_exp_over + 140, f_segredo - 10)
    a_after_zombies = max(a_zombies_b5 + 260, f_zombies_b5 + 210)
    a_controles = max(a_after_zombies + 300, f_controles - 5)
    a_ex_files = max(a_controles + 180, f_ex_files - 3)
    a_re1 = max(a_ex_files + 110, f_re1_ex - 13)
    a_cv = max(a_re1 + 42, f_cv - 13)
    a_re0 = max(a_cv + 38, f_re_zero - 20)
    a_rando = max(a_re0 + 60, f_aleatorio - 14)
    a_sangue = max(a_rando + 75, f_verde - 21)

    a_midnight = max(b6_s + 950, f_midnight - 25)
    a_rdr = max(a_midnight + 48, f_rdr - 8)
    a_cta_bg = max(a_rdr + 72, f_rdr + 70)
    a_zelda_bridge = max(a_cta_bg + 250, min(total_frames - 420, max(f_cta_s + 140, f_zelda_bridge - 5)))

    # 76 cortes com ZERO repetição de arquivo de vídeo
    spec: List[Dict[str, Any]] = [
        # --- HOOK + INTRO (0 .. 1099) ---
        {"file": "04_b1_re2_n64_raccoon_streets_bus_action.mp4",    "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": 0},
        {"file": "02_b1_re2_ps1_eyeball_title_intro.mp4",           "motion": "pan-right", "rate": 0.96, "offset": 0,   "start": None},
        {"file": "65_b1_re2_n64_rpd_entrance_fire.mp4",             "motion": "zoom-out",  "rate": 0.96, "offset": 0,   "start": None},
        {"file": "64_b1_re2_ps1_kendo_alley.mp4",                   "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": None},
        # --- BLOCO 1 (1099 .. 4435) ---
        {"file": "03_b1_re2_ps1_raccoon_streets_night.mp4",         "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": blocks[1]["breatherStartFrame"]},
        {"file": "05_b1_re2_n64_kendo_gunshop_scene.mp4",           "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": None},
        {"file": "07_b1_re2_ps1_rpd_courtyard_exterior.mp4",        "motion": "pan-right", "rate": 0.94, "offset": 0,   "start": None},
        # Mario 64 (8 MB) -> Zelda OoT (32 MB) -> RPD 64 MB -> Conker's -> Pokémon Stadium 2 -> volta RE2
        {"file": "44_b1_super_mario_64_n64_8mb_comparison.mp4",     "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_mario},
        {"file": "45_b1_zelda_oot_n64_32mb_comparison.mp4",         "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_zelda_b1},
        {"file": "06_b1_re2_n64_rpd_main_hall_arrival.mp4",         "motion": "zoom-out",  "rate": 0.98, "offset": 0,   "start": a_cartuchos_b1},
        {"file": "51_b1_conkers_bad_fur_day_n64_64mb.mp4",          "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_conker},
        {"file": "52_b1_pokemon_stadium_2_n64_64mb.mp4",           "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_pokemon},
        {"file": "14_b2_re2_n64_claire_streets_bus.mp4",            "motion": "pan-right", "rate": 0.94, "offset": 0,   "start": a_re2_after_poke},
        {"file": "50_b5_re2_n64_ex_files_ada_sherry.mp4",           "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": None},
        {"file": "24_b4_re2_n64_rpd_courtyard_rain_ambience.mp4",   "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "67_b2_re2_n64_rpd_basement_garage.mp4",           "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": None},
        # Homem-Aranha rejeitado (corta fora ANTES de "e escolheu converter o RE2")
        {"file": "46_b1_spiderman_n64_rejected_project.mp4",        "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_spider},
        {"file": "13_b2_re2_n64_rpd_west_hall_combat.mp4",          "motion": "pan-left",  "rate": 0.95, "offset": 0,   "start": a_after_spider},
        {"file": "28_b4_re2_n64_rpd_corridor_shooting.mp4",         "motion": "zoom-out",  "rate": 0.95, "offset": 0,   "start": None},
        # --- BLOCO 2 (4435 .. 7224) — 9 cortes únicos ---
        {"file": "08_b2_re2_ps1_rpd_main_hall_claire.mp4",          "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": blocks[2]["breatherStartFrame"]},
        {"file": "12_b2_re2_ps1_stars_office_claire.mp4",           "motion": "pan-right", "rate": 0.94, "offset": 0,   "start": None},
        {"file": "09_b2_re2_n64_rpd_statue_corridor_claire.mp4",    "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": None},
        {"file": "10_b2_re2_n64_rpd_licker_hall_leon.mp4",          "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "11_b2_re2_n64_rpd_stars_office_leon.mp4",         "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "66_b2_re2_ps1_rpd_library_leon.mp4",              "motion": "pan-right", "rate": 0.94, "offset": 0,   "start": None},
        {"file": "25_b4_re2_n64_giant_alligator_sewers_boss.mp4",   "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": None},
        {"file": "23_b4_re2_n64_rpd_east_office_zombies.mp4",       "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "68_b4_re2_n64_kennel_dogs_action.mp4",            "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": None},
        # --- BLOCO 3 (7224 .. 10653) — 13 FMVs 100% únicas + Explosões sincronizadas ---
        {"file": "15_b3_re2_n64_opening_fmv_cutscene_comparison.mp4", "motion": "zoom-in", "rate": 0.94, "offset": 0,  "start": blocks[3]["breatherStartFrame"]},
        {"file": "16_b3_re2_ps1_opening_fmv_umbrella_vial.mp4",     "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "17_b3_re2_n64_opening_fmv_claire_diner.mp4",      "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "18_b3_re2_ps1_opening_fmv_police_car.mp4",        "motion": "pan-right", "rate": 0.94, "offset": 0,   "start": None},
        {"file": "19_b3_re2_n64_opening_fmv_leon_closeup.mp4",      "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": None},
        {"file": "20_b3_re2_n64_lab_self_destruct_timer.mp4",       "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "21_b3_re2_n64_birkin_train_explosion_fmv.mp4",    "motion": "zoom-out",  "rate": 0.98, "offset": 120, "start": a_explosoes},
        {"file": "58_b3_re2_n64_fmv_truck_crash.mp4",               "motion": "pan-right", "rate": 0.95, "offset": 0,   "start": a_after_explosoes},
        {"file": "59_b3_re2_n64_fmv_ada_wong_sewers.mp4",           "motion": "zoom-in",   "rate": 0.95, "offset": 0,   "start": None},
        {"file": "60_b3_re2_n64_fmv_birkin_g_virus.mp4",            "motion": "pan-left",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "61_b3_re2_n64_fmv_licker_intro.mp4",              "motion": "zoom-out",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "62_b3_re2_n64_fmv_sherry_annette.mp4",            "motion": "pan-right", "rate": 0.95, "offset": 0,   "start": None},
        {"file": "63_b3_re2_n64_fmv_tyrant_lab_escape.mp4",         "motion": "zoom-in",   "rate": 0.95, "offset": 0,   "start": None},
        # --- BLOCO 4 (10653 .. 13092) — Boot MusyX -> Chris Hülsbeck -> ação única ---
        {"file": "22_b4_re2_n64_dialogue_radio_marvin_claire.mp4",  "motion": "zoom-in",   "rate": 0.95, "offset": 0,   "start": blocks[4]["breatherStartFrame"]},
        {"file": "27_b4_re2_n64_claire_item_box_ui_sounds.mp4",     "motion": "pan-left",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "01_b1_re2_n64_boot_title_screen_gameplay.mp4",    "motion": "zoom-in",   "rate": 1.0,  "offset": 15,  "start": a_boot_musyx},
        {"file": "47_b4_chris_hulsbeck_factor5_doc.mp4",            "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_factor5},
        {"file": "26_b4_re2_n64_birkin_g2_elevator_boss.mp4",       "motion": "zoom-out",  "rate": 0.93, "offset": 0,   "start": a_after_factor5},
        {"file": "69_b4_re2_n64_clocktower_puzzle.mp4",             "motion": "pan-left",  "rate": 0.93, "offset": 0,   "start": None},
        {"file": "70_b4_re2_n64_sewers_spiders.mp4",                "motion": "pan-right", "rate": 0.93, "offset": 0,   "start": None},
        {"file": "41_b6_re2_n64_sewers_underground_finale.mp4",     "motion": "zoom-in",   "rate": 0.93, "offset": 0,   "start": None},
        # --- BLOCO 5 (13092 .. 16689) — Hardware + Resolução + Controles + EX Files + RE1/CV/RE0 + Randomizer + Sangue Verde ---
        {"file": "33_b5_re2_n64_perspective_correct_corridor.mp4",  "motion": "zoom-in",   "rate": 0.95, "offset": 0,   "start": blocks[5]["breatherStartFrame"]},
        {"file": "71_b5_re2_n64_lab_corridor_zbuffer.mp4",          "motion": "pan-left",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "72_b5_re2_n64_marshalling_yard.mp4",              "motion": "zoom-out",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "73_b5_re2_n64_nest_lab_moths.mp4",                "motion": "pan-right", "rate": 0.95, "offset": 120, "start": None},
        {"file": "30_b5_n64_jumper_pak_removal_hardware.mp4",       "motion": "pan-left",  "rate": 0.98, "offset": 0,   "start": a_sem_acess},
        {"file": "29_b5_n64_expansion_pak_8mb_ram_install.mp4",     "motion": "zoom-in",   "rate": 0.96, "offset": 60,  "start": a_exp_conn},
        {"file": "31_b5_n64_expansion_pak_overview_tabletop.mp4",   "motion": "zoom-out",  "rate": 0.96, "offset": 0,   "start": a_exp_over},
        {"file": "32_b5_re2_n64_high_res_vs_low_res_zombies_scene.mp4", "motion": "zoom-in", "rate": 0.96, "offset": 120, "start": a_zombies_b5},
        {"file": "76_b5_re2_n64_tv_tube_gameplay.mp4",              "motion": "pan-left",  "rate": 0.95, "offset": 0,   "start": a_after_zombies},
        {"file": "37_b6_re2_n64_claire_b_randomizer_streets.mp4",   "motion": "zoom-out",  "rate": 0.95, "offset": 0,   "start": None},
        {"file": "48_b5_n64_controller_analog_stick_closeup.mp4",   "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_controles},
        {"file": "35_b5_re2_n64_ex_files_randomizer_exclusive.mp4", "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": a_ex_files},
        {"file": "53_b5_re1_ps1_spencer_mansion.mp4",               "motion": "pan-left",  "rate": 1.0,  "offset": 0,   "start": a_re1},
        {"file": "54_b5_re_code_veronica_dc.mp4",                   "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_cv},
        {"file": "55_b5_re_zero_gamecube_train.mp4",                "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_re0},
        {"file": "36_b5_re2_n64_randomizer_leon_a_exclusive.mp4",   "motion": "zoom-out",  "rate": 1.0,  "offset": 0,   "start": a_rando},
        {"file": "49_b5_re2_n64_green_blood_extras.mp4",            "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_sangue},
        # --- BLOCO 6 (16689 .. 18340) + PONTE ZELDA (18340 .. 18900) ---
        {"file": "38_b6_re2_n64_hunk_4th_survivor_action.mp4",      "motion": "zoom-in",   "rate": 0.94, "offset": 0,   "start": blocks[6]["breatherStartFrame"]},
        {"file": "39_b6_re2_n64_tofu_survivor_secret_mode.mp4",     "motion": "pan-left",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "74_b6_re2_n64_birkin_g3_boss.mp4",                "motion": "zoom-out",  "rate": 0.94, "offset": 0,   "start": None},
        {"file": "56_b6_midnight_club_ps2_racing.mp4",              "motion": "pan-right", "rate": 1.0,  "offset": 0,   "start": a_midnight},
        {"file": "57_b6_red_dead_redemption_western.mp4",           "motion": "zoom-in",   "rate": 1.0,  "offset": 0,   "start": a_rdr},
        {"file": "75_b6_re2_n64_tyrant_final_escape.mp4",           "motion": "pan-left",  "rate": 0.96, "offset": 0,   "start": a_cta_bg},
        # --- PONTE FINAL: ZELDA OCARINA OF TIME ---
        {"file": "broll/zelda_oot/01b_oot_title_screen.mp4",        "motion": "zoom-in",   "rate": 1.0,  "offset": 240, "start": a_zelda_bridge},
        {"file": "broll/zelda_oot/03a_cartucho_dourado.mp4",        "motion": "pan-right", "rate": 0.96, "offset": 0,   "start": None},
        {"file": "broll/zelda_oot/08_link_epona_sunset.mp4",        "motion": "zoom-out",  "rate": 0.96, "offset": 0,   "start": None},
        {"file": "broll/zelda_oot/15a_master_sword.mp4",            "motion": "zoom-in",   "rate": 0.96, "offset": 0,   "start": None},
    ]

    assert len({x["file"] for x in spec}) == len(spec), "Arquivo de vídeo repetido na timeline!"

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


def build_re2_timeline(public_dir: Path, pacing_meta: Dict[str, Any]) -> Dict[str, Any]:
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

    # Ancoragens exatas na narração RE2 (palavras e segmentos)
    f_hook_64mb = find_word_frame(pacing_meta, "64", 350) or 470
    f_ps1_2discs = b1_s + 15
    f_3_cartuchos = (
        find_seg_matching(pacing_meta, ["apenas três", "apenas 3", "limite máximo"], b1_s) or {}
    ).get("start_frame", b1_s + 860)
    f_fodor_peso = find_word_frame(pacing_meta, "peso", b1_s + 1000) or (b1_s + 1500)
    f_team_b1 = find_word_frame(pacing_meta, "programadores", b1_s + 2400) or (b1_s + 2980)

    f_claire_b2 = find_word_frame(pacing_meta, "Claire", b2_s + 250) or (b2_s + 420)
    seg_dedup = find_seg_matching(pacing_meta, ["juntar leon", "mesmo cartucho"], b2_s + 500)
    f_dedup = seg_dedup["start_frame"] if seg_dedup else (b2_s + 980)
    f_estourou_b2 = find_word_frame(pacing_meta, "estourou", b2_s + 400) or (b2_s + 850)
    f_jamie_b2 = find_word_frame(pacing_meta, "Jamie", b2_s + 1000) or (b2_s + 1720)

    f_bruto_b3 = find_word_frame(pacing_meta, "bruto", b3_s + 200) or (b3_s + 920)
    seg_ycbcr = find_seg_matching(pacing_meta, ["brilho e cor", "ycbcr", "primeiro"], b3_s + 500)
    f_ycbcr = seg_ycbcr["start_frame"] if seg_ycbcr else (b3_s + 1290)
    f_15fps_b3 = find_word_frame(pacing_meta, "quadros", b3_s + 1400) or (b3_s + 1850)

    seg_n64_nochip = find_seg_matching(pacing_meta, ["processador próprio", "oficiais da nintendo"], b4_s)
    f_n64_nochip_b4 = seg_n64_nochip["start_frame"] if seg_n64_nochip else (b4_s + 260)
    f_musyx_b4 = find_word_frame(pacing_meta, "MusyX", b4_s + 500) or (b4_s + 760)
    f_dolby_b4 = find_word_frame(pacing_meta, "Dolby", b4_s + 1400) or (b4_s + 1950)

    f_240p_b5 = find_word_frame(pacing_meta, "240", b5_s + 600) or (b5_s + 1280)
    f_dyn_res_b5 = (
        find_word_frame(pacing_meta, "zumbis", b5_s + 1400)
        or find_word_frame(pacing_meta, "dinâmica", b5_s + 1200)
        or (b5_s + 1920)
    )
    f_porta_b5 = find_word_frame(pacing_meta, "porta", b5_s + 1500) or (b5_s + 2020)
    f_ex_files_b5 = find_word_frame(pacing_meta, "Files", b5_s + 2200) or (b5_s + 3000)
    f_nemesis_b5 = find_word_frame(pacing_meta, "NEMESIS", b5_s + 2400) or (b5_s + 3490)

    f_1999_b6 = find_word_frame(pacing_meta, "1999", b6_s) or (b6_s + 70)
    seg_angel = find_seg_matching(pacing_meta, ["2002", "rockstar", "angel"], b6_s + 300)
    f_angel_legacy = seg_angel["start_frame"] if seg_angel else (b6_s + 850)

    seg_cta = find_seg_matching(pacing_meta, ["comenta", "memory card", "inscrevendo"], b6_s)
    f_cta_start = seg_cta["start_frame"] if seg_cta else (total_frames - 710)
    f_cta_end = seg_cta["end_frame"] if seg_cta else (total_frames - 575)

    seg_zelda = find_seg_matching(pacing_meta, ["ocarina", "zelda", "metade desse cartucho"], b6_s)
    f_zelda_bridge = seg_zelda["start_frame"] if seg_zelda else (total_frames - 555)
    f_zelda_4kb = find_word_frame(pacing_meta, "textura", f_zelda_bridge) or (total_frames - tail_frames - 75)

    cta_start = max(b6_s + 120, f_cta_start - 4)
    cta_dur = min(180, max(145, (f_cta_end - cta_start) + 18))
    if cta_start + cta_dur >= f_zelda_bridge - 8:
        cta_dur = max(135, (f_zelda_bridge - 10) - cta_start)

    outro_dur = min(84, tail_frames)
    outro_start = max(f_zelda_bridge + 60, total_frames - outro_dur)

    # Regra 85/15 V2: 6 diagramas nativos (fullscreen 195f) + 6 archival_cutouts sem repetição
    # Zero repetição de imagens já exibidas nos 6 diagramas V2 (boxart 2 CDs, placa PCB, magazine,
    # Chris Hülsbeck, Expansion Pak, Complete-in-Box) e PROIBIDO angel_studios_logo_card / gta_san_andreas.
    ov_specs: List[Tuple[str, int, int, str]] = [
        # Bloco 1: Diagrama Storage Ratio -> Cartucho N64
        ("hf_diagram_re2_storage_ratio.mp4",     f_3_cartuchos - 10, 195, ""),
        ("re2_n64_cartridge.jpg",                f_fodor_peso - 15,  110, "CARTUCHO NINTENDO 64 • 64 MB"),
        # Bloco 2: Disco 2 Claire -> Diagrama Deduplicação
        ("re2_ps1_disc2_claire.jpg",             f_claire_b2 - 15,   110, "CD 2 CLAIRE • DADOS DUPLICADOS"),
        ("hf_diagram_re2_disc_dedup.mp4",        f_dedup - 12,       195, ""),
        # Bloco 3: Diagrama FMV 6 camadas (com Game Developer Magazine inclusa)
        ("hf_diagram_re2_fmv_pipeline.mp4",      f_ycbcr - 10,       195, ""),
        # Bloco 4: Placa N64 sem chip de som -> Diagrama MusyX & Dolby Surround (após rosto de Chris Hülsbeck!)
        ("n64_motherboard_top.jpg",              f_n64_nochip_b4 - 6, 110, "NINTENDO 64 • SEM CHIP DE ÁUDIO"),
        ("hf_diagram_re2_musyx_audio.mp4",       max(f_musyx_b4 + 45, 11515), 195, ""),
        # Bloco 5: Diagrama Resolução Dinâmica (EX Files roda limpo em tela cheia em `35_b5`!)
        ("hf_diagram_re2_dynamic_res.mp4",       f_dyn_res_b5 - 16,  195, ""),
        # Bloco 6: Box Art N64 1999 -> Diagrama Legado -> Zelda bridge -> Outro
        ("re2_n64_boxart.jpg",                   f_1999_b6 - 6,      110, "RESIDENT EVIL 2 N64 • 16 NOV 1999"),
        ("hf_diagram_re2_legacy_extras.mp4",     f_angel_legacy - 12,195, ""),
        ("broll/zelda_oot/12a_rcp_motherboard_4kb.png", max(f_zelda_bridge + 35, min(outro_start - 115, f_zelda_4kb - 95)), 95, "ZELDA OOT • 32 MB ROM / 4 KB CACHE"),
        ("bear_pixel_br_official_logo_retro.png", outro_start, outro_dur, ""),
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
            s = max(sf, prev_end + 120 if idx > 0 else sf)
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

    # Micro-legendas pontuais V2 (curtas, zero conflito com breathers, overlays, outro ou CTA)
    extra_caps: List[Tuple[int, int, str, str]] = [
        (f_hook_64mb - 10,   88, "2 CDS DE PS1 EM 64 MB NO N64", "Press Start 2P"),
        (f_team_b1 - 24,     88, "9 PROGRAMADORES • 12 MESES", "VT323"),
        (f_jamie_b2 - 10,    88, "SO PRÓPRIO + EMULAÇÃO NO N64", "VT323"),
        (f_bruto_b3 - 25,    88, "4,15 GB BRUTOS SEM CHIP FMV", "Press Start 2P"),
        (f_15fps_b3 - 12,    85, "30 -> 15 FPS + TAXA VARIÁVEL", "VT323"),
        (f_dolby_b4 - 15,    88, "MUSYX • DOLBY SURROUND NO N64", "VT323"),
        (f_240p_b5 - 45,     85, "SEM EXPANSION PAK: 320x240", "VT323"),
        (f_nemesis_b5 - 20,  88, "RANDOMIZER + GUEST -> NEMESIS", "Press Start 2P"),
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

    # --- ÁUDIO: 6 BGM TRACKS CALIBRADAS PARA LOCUÇÃO -15.5 LUFS ---
    bgm_tracks = [
        {
            "src": "music/re2_n64/bgm_01_b1_raccoon_lab_dark_synth.mp3",
            "startFrame": 0,
            "durationInFrames": breathers[1]["startFrame"] + 30,
            "baseVolume": 0.56,
        },
        {
            "src": "music/re2_n64/bgm_02_b2_data_dedup_pulse.mp3",
            "startFrame": breathers[1]["startFrame"],
            "durationInFrames": (breathers[2]["startFrame"] + 30) - breathers[1]["startFrame"],
            "baseVolume": 0.55,
        },
        {
            "src": "music/re2_n64/bgm_03_b3_fmv_tension_escalation.mp3",
            "startFrame": breathers[2]["startFrame"],
            "durationInFrames": (breathers[3]["startFrame"] + 30) - breathers[2]["startFrame"],
            "baseVolume": 0.52,
        },
        {
            "src": "music/re2_n64/bgm_04_b4_somber_echo_suspense.mp3",
            "startFrame": breathers[3]["startFrame"],
            "durationInFrames": (breathers[4]["startFrame"] + 30) - breathers[3]["startFrame"],
            "baseVolume": 0.50,
        },
        {
            "src": "music/re2_n64/bgm_05_b5_expansion_pak_tech_drive.mp3",
            "startFrame": breathers[4]["startFrame"],
            "durationInFrames": (breathers[5]["startFrame"] + 30) - breathers[4]["startFrame"],
            "baseVolume": 0.50,
        },
        {
            "src": "music/re2_n64/bgm_06_b6_legacy_contemplative_outro.mp3",
            "startFrame": breathers[5]["startFrame"],
            "durationInFrames": total_frames - breathers[5]["startFrame"],
            "baseVolume": 0.55,
        },
    ]

    # --- SFX TEMÁTICOS RE2 N64 SINCRONIZADOS À FALA (BreatherChapterOverlay já toca rank_transition.wav) ---
    sfx_events: List[Dict[str, Any]] = [
        {"src": "sfx/re2_n64/sfx_re2_title_announce.wav",     "startFrame": 4,                "durationInFrames": 110, "volume": 0.14},
        {"src": "sfx/re2_n64/sfx_ps1_boot_startup.wav",       "startFrame": b1_s + 2,         "durationInFrames": 180, "volume": 0.11},
        {"src": "sfx/re2_n64/sfx_n64_cartridge_insert.wav",   "startFrame": f_3_cartuchos,    "durationInFrames": 64,  "volume": 0.16},
        {"src": "sfx/re2_n64/sfx_re2_inventory_close.wav",    "startFrame": max(0, f_fodor_peso - 15), "durationInFrames": 15, "volume": 0.15},
        {"src": "sfx/re2_n64/sfx_re2_self_destruct_alert.wav","startFrame": f_estourou_b2,    "durationInFrames": 75,  "volume": 0.13},
        {"src": "sfx/re2_n64/sfx_re2_compression_scan.wav",   "startFrame": f_dedup,          "durationInFrames": 24,  "volume": 0.18},
        {"src": "sfx/re2_n64/sfx_re2_compression_scan.wav",   "startFrame": f_ycbcr,          "durationInFrames": 24,  "volume": 0.18},
        {"src": "sfx/re2_n64/sfx_re2_menu_cursor_select.wav", "startFrame": f_musyx_b4,       "durationInFrames": 20,  "volume": 0.16},
        {"src": "sfx/re2_n64/sfx_n64_expansion_pak_snap.wav", "startFrame": max(b5_s, f_240p_b5 - 95), "durationInFrames": 20, "volume": 0.20},
        {"src": "sfx/re2_n64/sfx_re2_zombie_groan.wav",       "startFrame": f_dyn_res_b5,     "durationInFrames": 54,  "volume": 0.14},
        {"src": "sfx/re2_n64/sfx_re2_door_creak_open.wav",    "startFrame": f_porta_b5,       "durationInFrames": 75,  "volume": 0.15},
        {"src": "sfx/re2_n64/sfx_re2_page_turn_ex_file.wav",  "startFrame": f_ex_files_b5,    "durationInFrames": 32,  "volume": 0.18},
        {"src": "sfx/re2_n64/sfx_re2_menu_cursor_select.wav", "startFrame": f_nemesis_b5,     "durationInFrames": 20,  "volume": 0.16},
        {"src": "sfx/re2_n64/sfx_re2_typewriter_hit.wav",     "startFrame": cta_start + 8,    "durationInFrames": 20,  "volume": 0.19},
    ]

    for ov in image_overlays:
        if ov["layer"] == "image_overlay" and ov["display_mode"] == "archival_cutout":
            sfx_events.append({
                "src": "sfx/image_pop.wav",
                "startFrame": ov["startFrame"],
                "durationInFrames": 30,
                "volume": 0.14,
            })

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
) -> float:
    """
    Concatena segmentos já normalizados (-15.5 LUFS, stereo 48kHz @ 1.0x) na ordem
    [Abertura] + [Miolo] + [Loop], aplica atempo=1.10x e grava MP3 48kHz stereo 192k.
    Cada tupla em `parts` contém: (audio_1x_norm, start_ms, end_ms, gap_before_ms).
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
    with tempfile.TemporaryDirectory(prefix="re2_short_aud_") as tmpdir:
        tmp = Path(tmpdir)
        raw_wav = tmp / "short_1x.wav"
        joined.export(raw_wav, format="wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_wav),
                "-af", f"atempo={SPEED_FACTOR:.4f},aformat=sample_rates=48000:channel_layouts=stereo",
                "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                str(out_mp3),
            ],
            check=True,
        )
    return ffprobe_duration(out_mp3)


def _transcribe_short_words(mp3_path: Path, model: WhisperModel) -> List[Dict[str, Any]]:
    """Transcreve o Short MP3 final em 1.10x garantindo palavras limpas e start_frame monotonic."""
    raw_segs, _ = model.transcribe(
        str(mp3_path),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=RE2_WHISPER_PROMPT,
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

    cleaned = clean_re2_words(raw_words)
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


def _resolve_weighted_short_scenes(
    scene_specs: List[Dict[str, Any]],
    total_frames: int,
) -> List[Dict[str, Any]]:
    weights = [max(0.01, float(s["weight"])) for s in scene_specs]
    total_w = sum(weights)
    resolved: List[Dict[str, Any]] = []
    cum_w = 0.0
    prev_end = 0
    remaining = len(scene_specs)

    for i, s in enumerate(scene_specs):
        cum_w += weights[i]
        remaining -= 1
        if remaining == 0:
            end_f = total_frames
        else:
            raw_end = round((cum_w / total_w) * total_frames)
            min_end = prev_end + 30
            max_end = total_frames - remaining * 30
            end_f = max(min_end, min(max_end, raw_end))
        item = {k: v for k, v in s.items() if k != "weight"}
        item["end_frame"] = end_f
        resolved.append(item)
        prev_end = end_f
    return resolved


def build_short_scenes(
    public_dir: Path,
    total_frames: int,
    scene_defs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    n = len(scene_defs)
    scenes: List[Dict[str, Any]] = []
    cursor = 0

    for i, item in enumerate(scene_defs):
        rel_src = item["src"]
        _assert_allowed_asset(rel_src)
        bg_rel = item.get("bg")
        scene_label = item.get("label")
        target_end = total_frames if i == n - 1 else min(total_frames, int(item["end_frame"]))
        dur = max(1, target_end - cursor)

        p = public_dir / rel_src
        if not p.exists():
            raise FileNotFoundError(f"Asset do Short ausente: {p}")

        is_overlay_card = bg_rel is not None or rel_src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        if is_overlay_card:
            assert bg_rel is not None
            _assert_allowed_asset(bg_rel)
            bgp = public_dir / bg_rel
            if not bgp.exists():
                raise FileNotFoundError(f"BG de card do Short ausente: {bgp}")
            _, bg_safe = probe_video_frames(bgp)
            clip_frames = min(dur + 30, 185)
            bg_clip_frames = bg_safe
            bg_src = bg_rel
        else:
            _, vid_safe = probe_video_frames(p)
            clip_frames = min(dur + 4, vid_safe)
            bg_clip_frames = vid_safe
            bg_src = rel_src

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
    """Converte specs com `end_frame` ancorado em palavra-chave garantindo >= 45f por cena."""
    resolved: List[Dict[str, Any]] = []
    prev_end = 0
    remaining = len(scene_specs)
    for s in scene_specs:
        remaining -= 1
        if remaining == 0:
            end_f = total_frames
        else:
            raw_end = int(s["end_frame"])
            min_end = prev_end + 45
            max_end = total_frames - remaining * 45
            end_f = max(min_end, min(max_end, raw_end))
        item = {k: v for k, v in s.items() if k != "weight"}
        item["end_frame"] = end_f
        resolved.append(item)
        prev_end = end_f
    return resolved


def build_all_shorts(
    toolkit_dir: Path,
    remotion_dir: Path,
    reuse_existing_audio: bool = False,
) -> List[Dict[str, Any]]:
    rec_dir = toolkit_dir / "recordings" / "re2_n64"
    public_dir = remotion_dir / "public"
    long_enh = rec_dir / "re2_n64_narracao_editada-aprimorado-v2.mp3"
    s_files = {
        1: rec_dir / "short1_abertura_e_loop_editado-aprimorado-v2.mp3",
        2: rec_dir / "short2_abertura_e_loop_editado-aprimorado-v2.mp3",
        3: rec_dir / "short3_abertura_e_loop_editado-aprimorado-v2.mp3",
    }
    for p in [long_enh, *s_files.values()]:
        if not p.exists():
            raise FileNotFoundError(f"Arquivo aprimorado de Short ausente: {p}")

    whisper_model = WhisperModel("medium", device="cpu", compute_type="int8", cpu_threads=8)

    with tempfile.TemporaryDirectory(prefix="re2_norm_shorts_") as tmpdir:
        tmp = Path(tmpdir)
        long_wav_p = tmp / "long_norm_1x.wav"
        print("🎚️ Normalizando narração longa + 3 pares Loop/Abertura para -15.5 LUFS @ 1.0x...")
        loudnorm_two_pass_to_wav(long_enh, long_wav_p, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
        long_aud = AudioSegment.from_wav(long_wav_p)

        s_auds: Dict[int, AudioSegment] = {}
        for idx, spath in s_files.items():
            w = tmp / f"short{idx}_norm_1x.wav"
            loudnorm_two_pass_to_wav(spath, w, TARGET_LUFS, TARGET_TP, TARGET_LRA, atempo=None)
            s_auds[idx] = AudioSegment.from_wav(w)

        def build_s1_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
            f_claire = (_find_short_word_frame(words, "Claire") or 266) - 8
            f_midia = _find_short_word_frame(words, "mídia", f_claire) or 355
            f_verdade = _find_short_word_frame(words, "verdade", f_midia) or 550
            f_estourou = _find_short_word_frame(words, "estourou", f_verdade) or 660
            f_juntar = (_find_short_word_frame(words, "juntar", f_estourou) or 788) - 18
            f_dupl = (_find_short_word_frame(words, "toda", f_juntar + 100) or 886) + 48
            # Garante 190..195f no diagrama V2 sem ultrapassar 195f
            diag_end = min(total_f - 65, max(f_juntar + 175, min(f_juntar + 195, f_dupl)))
            return _resolve_anchored_short_scenes([
                {"src": "broll/re2_n64/02_b1_re2_ps1_eyeball_title_intro.mp4", "bg": None, "end_frame": 135, "label": "PLAYSTATION • 2 CDS"},
                {"src": "broll/re2_n64/03_b1_re2_ps1_raccoon_streets_night.mp4", "bg": None, "end_frame": f_claire, "label": "LEON OU CLAIRE • CD DIRETO"},
                {"src": "broll/re2_n64/re2_ps1_disc2_claire.jpg", "bg": "broll/re2_n64/08_b2_re2_ps1_rpd_main_hall_claire.mp4", "end_frame": f_midia + 15, "label": "DISCO 2 • CLAIRE REDFIELD"},
                {"src": "broll/re2_n64/10_b2_re2_n64_rpd_licker_hall_leon.mp4", "bg": None, "end_frame": f_verdade - 8, "label": "INIMIGOS E DELEGACIA DUPLICADOS"},
                {"src": "broll/re2_n64/11_b2_re2_n64_rpd_stars_office_leon.mp4", "bg": None, "end_frame": f_estourou - 6, "label": "PLANO INICIAL ERA 1 SÓ CD"},
                {"src": "broll/re2_n64/12_b2_re2_ps1_stars_office_claire.mp4", "bg": None, "end_frame": f_juntar, "label": "ESTOUROU E VIROU 2 DISCOS"},
                {"src": "broll/re2_n64/hf_diagram_re2_disc_dedup.mp4", "bg": "broll/re2_n64/14_b2_re2_n64_claire_streets_bus.mp4", "end_frame": diag_end, "label": "DIAGRAMA • DESDUPLICAÇÃO EM 64 MB"},
                {"src": "broll/re2_n64/14_b2_re2_n64_claire_streets_bus.mp4", "bg": None, "end_frame": total_f, "label": "NINTENDO 64 • CARTUCHO ÚNICO"},
            ], total_f)

        def build_s2_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
            f_15min = (_find_short_word_frame(words, "15", 140) or 185) - 10
            f_320 = (_find_short_word_frame(words, "320", 300) or 360) - 10
            f_1998 = (_find_short_word_frame(words, "dezembro", 440) or 498) - 12
            f_primeiro = (_find_short_word_frame(words, "Primeiro", f_1998 + 150) or 730) - 25
            f_reduziu = (_find_short_word_frame(words, "reduziu", f_primeiro + 100) or 980) - 15
            f_explosoes = (_find_short_word_frame(words, "Depois", f_reduziu) or 1024) - 6
            f_15fps = (_find_short_word_frame(words, "sequência", f_explosoes + 100) or 1227) - 12
            f_identicos = (_find_short_word_frame(words, "segurou", f_15fps + 100) or 1390) - 10
            f_rcp = (_find_short_word_frame(words, "coprocessador", f_identicos + 100) or 1510) - 12
            diag_end = min(f_1998 + 195, max(f_1998 + 175, f_primeiro))
            return _resolve_anchored_short_scenes([
                {"src": "broll/re2_n64/15_b3_re2_n64_opening_fmv_cutscene_comparison.mp4", "bg": None, "end_frame": f_15min, "label": "N64 • SEM CHIP DE VÍDEO"},
                {"src": "broll/re2_n64/re2_n64_cartridge.jpg", "bg": "broll/re2_n64/58_b3_re2_n64_fmv_truck_crash.mp4", "end_frame": f_320, "label": "CARTUCHO DE 64 MB • LIMITE FÍSICO"},
                {"src": "broll/re2_n64/16_b3_re2_ps1_opening_fmv_umbrella_vial.mp4", "bg": None, "end_frame": f_1998, "label": "27 MIL QUADROS • COR 24 BITS"},
                {"src": "broll/re2_n64/hf_diagram_re2_fmv_pipeline.mp4", "bg": "broll/re2_n64/19_b3_re2_n64_opening_fmv_leon_closeup.mp4", "end_frame": diag_end, "label": "TODD MEYNINK • 6 CAMADAS FMV"},
                {"src": "broll/re2_n64/19_b3_re2_n64_opening_fmv_leon_closeup.mp4", "bg": None, "end_frame": f_reduziu, "label": "FORMATO YCBCR • COR CORTADA"},
                {"src": "broll/re2_n64/17_b3_re2_n64_opening_fmv_claire_diner.mp4", "bg": None, "end_frame": f_explosoes + 70, "label": "1/2 BRILHO + TAXA VARIÁVEL"},
                {"src": "broll/re2_n64/21_b3_re2_n64_birkin_train_explosion_fmv.mp4", "bg": None, "end_frame": f_15fps, "label": "MAIS DADOS NAS EXPLOSÕES"},
                {"src": "broll/re2_n64/18_b3_re2_ps1_opening_fmv_police_car.mp4", "bg": None, "end_frame": f_identicos, "label": "30 -> 15 FPS + INTERPOLAÇÃO"},
                {"src": "broll/re2_n64/20_b3_re2_n64_lab_self_destruct_timer.mp4", "bg": None, "end_frame": f_rcp, "label": "QUADROS IDÊNTICOS REAPROVEITADOS"},
                {"src": "broll/re2_n64/26_b4_re2_n64_birkin_g2_elevator_boss.mp4", "bg": None, "end_frame": total_f, "label": "COPROCESSADOR AMPLIA NA TELA"},
            ], total_f)

        def build_s3_scenes(words: List[Dict[str, Any]], total_f: int) -> List[Dict[str, Any]]:
            f_acess = (_find_short_word_frame(words, "acessório", 120) or 170) - 14
            f_altern = (_find_short_word_frame(words, "alternando", 220) or 289) - 10
            f_trocar = (_find_short_word_frame(words, "chegando", 340) or 389) - 10
            f_segredo = (_find_short_word_frame(words, "segredo", 480) or 526) - 10
            f_motor = (_find_short_word_frame(words, "motor", f_segredo + 140) or 737) - 14
            f_invis = (_find_short_word_frame(words, "Invisível", f_motor + 100) or 956) - 12
            f_sinal = (_find_short_word_frame(words, "hoje", f_invis + 50) or 1058) - 10
            diag_end = min(f_segredo + 195, max(f_segredo + 175, f_motor))
            return _resolve_anchored_short_scenes([
                {"src": "broll/re2_n64/32_b5_re2_n64_high_res_vs_low_res_zombies_scene.mp4", "bg": None, "end_frame": f_acess, "label": "GAMEPLAY • TROCA DE RESOLUÇÃO"},
                {"src": "broll/re2_n64/29_b5_n64_expansion_pak_8mb_ram_install.mp4", "bg": None, "end_frame": f_altern, "label": "EXPANSION PAK • 8 MB INSTALADO"},
                {"src": "broll/re2_n64/31_b5_n64_expansion_pak_overview_tabletop.mp4", "bg": None, "end_frame": f_trocar, "label": "ALTERNÂNCIA 240p <-> 480i"},
                {"src": "broll/re2_n64/65_b1_re2_n64_rpd_entrance_fire.mp4", "bg": None, "end_frame": f_segredo, "label": "CENAS INICIAIS • TROCAS NA HORA"},
                {"src": "broll/re2_n64/hf_diagram_re2_dynamic_res.mp4", "bg": "broll/re2_n64/32_b5_re2_n64_high_res_vs_low_res_zombies_scene.mp4", "end_frame": diag_end, "label": "DIAGRAMA • ZUMBIS VS 480i"},
                {"src": "broll/re2_n64/33_b5_re2_n64_perspective_correct_corridor.mp4", "bg": None, "end_frame": f_invis, "label": "CORREDOR LIMPO • 480 LINHAS"},
                {"src": "broll/re2_n64/13_b2_re2_n64_rpd_west_hall_combat.mp4", "bg": None, "end_frame": f_sinal + 45, "label": "INVISÍVEL NAS TVS DE TUBO"},
                {"src": "broll/re2_n64/06_b1_re2_n64_rpd_main_hall_arrival.mp4", "bg": None, "end_frame": total_f, "label": "CONVERSORES HDMI PERDEM SINAL"},
            ], total_f)

        # IMPORTANTE: Nos 3 arquivos gravados pelo usuário, [Parte 1 = Loop] + [Parte 2 = Abertura]!
        # Montagem obrigatória: [Parte 2 (Abertura)] + [Miolo do longo] + [Parte 1 (Loop)]
        specs = [
            {
                "id": "re2_short_01",
                "compositionId": "RE2Short01",
                "hook_title": "OS 2 CDS DE RESIDENT EVIL 2 ERAM UM ERRO?!",
                "bgm_file": "music/re2_n64/bgm_02_b2_data_dedup_pulse.mp3",
                "bgm_volume": 0.11,
                "parts": [
                    # Abertura: "dois CDs inteiros era puro desperdício na versão de PlayStation de Resident Evil 2."
                    (s_auds[1], 1735, len(s_auds[1]), 0),
                    # Miolo (#034..#040): "Como o jogador podia começar direto... cortou toda essa duplicação de uma vez só."
                    (long_aud, 172512, 201702, 200),
                    # Loop: "Só assim eles provaram que"
                    (s_auds[1], 0, 1735, 220),
                ],
                "scene_builder": build_s1_scenes,
            },
            {
                "id": "re2_short_02",
                "compositionId": "RE2Short02",
                "hook_title": "4 GB DE FILME NUM CARTUCHO DE 64 MB?!",
                "bgm_file": "music/re2_n64/bgm_03_b3_fmv_tension_escalation.mp3",
                "bgm_volume": 0.11,
                "parts": [
                    # Abertura: "4 GB de vídeo bruto couberam num cartucho de Nintendo 64 sem chip de vídeo."
                    (s_auds[2], 1495, len(s_auds[2]), 0),
                    # Miolo A (#058): "Os 15 minutos de cutscenes somavam mais de 27 mil quadros em 320 por 240 e 24 bits."
                    (long_aud, 283212, 294392, 200),
                    # Miolo B (#060..#066): "Em dezembro de 1998, Todd Meynink... ampliar a imagem na tela em tempo real." (pula #059 repetitivo e fecha <58s!)
                    (long_aud, 302232, 344982, 260),
                    # Loop: "Foi com esse truque que"
                    (s_auds[2], 0, 1495, 220),
                ],
                "scene_builder": build_s2_scenes,
            },
            {
                "id": "re2_short_03",
                "compositionId": "RE2Short03",
                "hook_title": "MATAR ZUMBIS DOBRAVA O GRÁFICO NO N64?!",
                "bgm_file": "music/re2_n64/bgm_05_b5_expansion_pak_tech_drive.mp3",
                "bgm_volume": 0.11,
                "parts": [
                    # Abertura: "matar os zumbis da sala dobrava a resolução de Resident Evil 2 no Nintendo 64."
                    (s_auds[3], 1635, len(s_auds[3]), 0),
                    # Miolo (#108..#115): "Com o acessório conectado, o jogo ativava resolução dinâmica... perderem o sinal na hora."
                    (long_aud, 519652, 557682, 200),
                    # Loop: "Tudo porque, nesse jogo,"
                    (s_auds[3], 0, 1635, 220),
                ],
                "scene_builder": build_s3_scenes,
            },
        ]

        shorts_out: List[Dict[str, Any]] = []
        for sp in specs:
            out_mp3 = public_dir / "shorts" / f"{sp['id']}.mp3"
            if reuse_existing_audio and out_mp3.exists():
                dur_sec = ffprobe_duration(out_mp3)
            else:
                dur_sec = _assemble_short_audio_from_normalized(sp["parts"], out_mp3)

            if dur_sec >= 59.0:
                raise RuntimeError(f"Short {sp['id']} excedeu 59s: {dur_sec:.2f}s!")

            total_frames = math.ceil(dur_sec * FPS) + SHORT_END_BREATH_FRAMES
            words = _transcribe_short_words(out_mp3, whisper_model)
            anchored_scenes = sp["scene_builder"](words, total_frames)
            scenes = build_short_scenes(public_dir, total_frames, anchored_scenes)
            shorts_out.append({
                "id": sp["id"],
                "compositionId": sp["compositionId"],
                "hook_title": sp["hook_title"],
                "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
                "audio_file": f"shorts/{sp['id']}.mp3",
                "bgm_file": sp["bgm_file"],
                "bgm_volume": sp["bgm_volume"],
                "audio_duration_sec": round(dur_sec, 3),
                "total_frames": total_frames,
                "duration_sec": round(total_frames / FPS, 3),
                "scenes": scenes,
                "words": words,
            })
            print(
                f"📱 [{sp['compositionId']}] áudio={dur_sec:.2f}s | total={total_frames/FPS:.2f}s ({total_frames}f) | "
                f"{len(scenes)} cenas | {len(words)} palavras"
            )

        return shorts_out


def main() -> None:
    import sys

    shorts_only = "--shorts-only" in sys.argv
    timeline_only = "--timeline-only" in sys.argv
    reuse_short_audio = "--reuse-short-audio" in sys.argv
    toolkit_dir = Path(__file__).resolve().parent
    remotion_dir = toolkit_dir.parent / "remotion-studio"
    public_dir = remotion_dir / "public"
    src_dir = remotion_dir / "src"

    if not shorts_only:
        pacing_meta_path = toolkit_dir / "recordings" / "re2_n64" / "re2_pacing_meta.json"
        pacing_meta = json.loads(pacing_meta_path.read_text(encoding="utf-8"))

        res = build_re2_timeline(public_dir, pacing_meta)
        (src_dir / "re2-timeline.json").write_text(
            json.dumps(res["timeline"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (src_dir / "re2-bgm-sfx.json").write_text(
            json.dumps(res["bgm_sfx"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"🎬 Timeline 16:9 RE2 salva: {res['stats']}")

    if not timeline_only:
        shorts = build_all_shorts(toolkit_dir, remotion_dir, reuse_existing_audio=reuse_short_audio)
        (src_dir / "re2-shorts-data.json").write_text(
            json.dumps(shorts, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"✅ re2-shorts-data.json salvo com {len(shorts)} Shorts.")


if __name__ == "__main__":
    main()
