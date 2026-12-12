#!/usr/bin/env python3
"""
build_crash_project.py — Diretor Timeline 16:9 + Áudio/BGM/SFX + 3 Shorts 9:16 (Crash PS1)
Canal: Bear Pixel BR | Episódio #03: Como Crash Bandicoot Enganou a Memória do PlayStation 1

Gera de forma isolada e determinística:
  - remotion-studio/src/crash-timeline.json
  - remotion-studio/src/crash-bgm-sfx.json
  - remotion-studio/public/shorts/crash_short_01.mp3 .. crash_short_03.mp3
  - remotion-studio/src/crash-shorts-data.json
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from pydub import AudioSegment

from prepare_crash_pacing import (
    FPS,
    SPEED_FACTOR,
    clean_whisper_words,
    ffprobe_duration,
)

SHORT_END_BREATH_FRAMES = 20  # ~0.67s de respiro pós-fala no Short
SHORT_JOIN_GAP_1X_SEC = 0.16  # Pausa curta entre blocos no Short #02


def probe_video_frames(path: Path) -> Tuple[float, int]:
    dur = ffprobe_duration(path)
    safe_frames = max(30, math.floor(dur * FPS) - 8)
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


def find_seg(pacing_meta: Dict[str, Any], seg_id: int) -> Dict[str, Any]:
    for s in pacing_meta["segments"]:
        if s["id"] == seg_id:
            return s
    raise KeyError(f"Segmento #{seg_id} não encontrado em crash_pacing_meta.json")


def find_seg_matching(
    pacing_meta: Dict[str, Any],
    keywords: List[str],
    after_frame: int = 0,
) -> Optional[Dict[str, Any]]:
    """Localiza o primeiro segmento cujo texto contenha qualquer keyword após after_frame."""
    low_kws = [k.lower() for k in keywords]
    for s in pacing_meta["segments"]:
        if s["start_frame"] >= after_frame:
            txt = s["text"].lower()
            if any(k in txt for k in low_kws):
                return s
    return None


def resolve_media_path(public_dir: Path, rel_or_name: str) -> Tuple[Path, str]:
    """Resolve caminho relativo a `public_dir` (se contiver '/') ou a `public/broll/crash_ps1/`."""
    if "/" in rel_or_name:
        return public_dir / rel_or_name, rel_or_name
    return public_dir / "broll" / "crash_ps1" / rel_or_name, f"broll/crash_ps1/{rel_or_name}"


def build_background_schedule(
    public_dir: Path,
    pacing_meta: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Aloca TODOS os 50 MP4s únicos (broll/crash_ps1/*.mp4) de forma contígua [0 .. total_frames),
    cronologicamente casados por bloco narrativo e com zero repetição.
    """
    broll_dir = public_dir / "broll" / "crash_ps1"
    intro_win = pacing_meta["intro_bumper"]
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}

    # Localiza timestamps exatos de personalidades & marcos para encaixe documental
    f_andy_first = find_word_frame(pacing_meta, "Andy", blocks[1]["contentStartFrame"]) or 2480
    f_dave_first = find_word_frame(pacing_meta, "Dave", f_andy_first) or 2615
    f_kelly_first = find_word_frame(pacing_meta, "Kelly", blocks[2]["contentStartFrame"]) or 6515
    f_dave_b5 = find_word_frame(pacing_meta, "Dave", blocks[5]["contentStartFrame"] + 1500) or 17000
    f_re2_seg = find_seg(pacing_meta, 130)["start_frame"]  # ~18935 ("No próximo episódio...")

    total_frames = pacing_meta["total_frames"]

    # Especificação ordenada das 50 cenas únicas [0 .. total_frames) com anchors fixos nos momentos-chave.
    # O restante dos limites é distribuído proporcionalmente dentro da capacidade segura de cada MP4.
    spec: List[Dict[str, Any]] = [
        # --- HOOK + INTRO (0 .. 873) ---
        {"file": "01_ps1_console_power_on_boot_logo.mp4",       "motion": "zoom-in",   "rate": 1.0,  "start": 0},
        {"file": "04_crash1_intro_evolvo_ray.mp4",                "motion": "pan-right", "rate": 1.0,  "start": 340},
        {"file": "05_crash1_nsanity_beach_gameplay.mp4",          "motion": "zoom-out",  "rate": 1.0,  "start": 595},
        # --- BLOCO 1 (873 .. 3586) ---
        {"file": "02_ps1_real_crt_boot_console.mp4",              "motion": "zoom-in",   "rate": 1.0,  "start": blocks[1]["breatherStartFrame"]},
        {"file": "03_ps1_1996_tomb_raider_3d_contrast.mp4",       "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "06_crash1_jungle_rollers_forward.mp4",          "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "24_ps1_1996_tomb_raider_lowres_contrast.mp4",   "motion": "pan-right", "rate": 0.96, "start": None},
        # Personalidades Block 1: Andy -> Jason -> Dave exatamente na 1ª menção!
        {"file": "46_b1_andy_gavin_crash_doc_interview.mp4",      "motion": "zoom-in",   "rate": 1.0,  "start": f_andy_first - 80},
        {"file": "47_b1_jason_rubin_1997_naughty_dog_doc.mp4",    "motion": "pan-left",  "rate": 1.0,  "start": f_andy_first + 85},
        {"file": "48_b1_dave_baggett_1997_naughty_dog_code_doc.mp4", "motion": "zoom-out", "rate": 1.0, "start": f_dave_first + 5},
        {"file": "09_crash1_upstream_gameplay_no_loading.mp4",    "motion": "pan-right", "rate": 0.96, "start": None},
        {"file": "07_ps1_cdrom_laser_drive_close_up.mp4",         "motion": "zoom-in",   "rate": 1.0,  "start": None},
        # --- BLOCO 2 (3586 .. 7933) ---
        {"file": "08_ps1_cdrom_laser_deck_macro.mp4",             "motion": "zoom-out",  "rate": 1.0,  "start": blocks[2]["breatherStartFrame"]},
        {"file": "10_crash1_upstream_river_flow.mp4",             "motion": "pan-left",  "rate": 0.95, "start": None},
        {"file": "11_crash1_rolling_stones_path.mp4",             "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "12_crash1_native_fortress_climb.mp4",           "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "13_crash1_up_the_creek_lilypads.mp4",           "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "14_crash1_sunset_vista_ruins.mp4",              "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "15_crash1_heavy_machinery_platforms.mp4",       "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "16_crash1_road_to_nowhere_bridge.mp4",          "motion": "pan-right", "rate": 0.94, "start": None},
        # Personalidade Block 2: Kelly Flock exatamente quando é citado (#034)!
        {"file": "49_b2_kelly_flock_archival_interview_doc.mp4",  "motion": "zoom-in",   "rate": 1.0,  "start": f_kelly_first - 45},
        {"file": "42_crash2_ps1_snow_go_gameplay.mp4",            "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "43_crash2_ps1_hang_eight_jetboard.mp4",         "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "44_crash_trilogy_evolution_warped.mp4",         "motion": "pan-right", "rate": 0.95, "start": None},
        # --- BLOCO 3 (7933 .. 10388) ---
        {"file": "17_crash1_camera_corridor_chase_boulder.mp4",   "motion": "zoom-in",   "rate": 0.96, "start": blocks[3]["breatherStartFrame"]},
        {"file": "18_crash1_boulder_dash_chase.mp4",              "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "19_crash1_hog_wild_forward_horizon.mp4",        "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "20_crash1_whole_hog_rush.mp4",                  "motion": "pan-right", "rate": 0.95, "start": None},
        {"file": "21_crash1_side_scrolling_temple_ruins.mp4",     "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "22_crash1_lost_city_side_scroll.mp4",           "motion": "pan-left",  "rate": 0.95, "start": None},
        {"file": "23_crash1_great_gate_vertical.mp4",             "motion": "zoom-out",  "rate": 0.96, "start": None},
        # --- BLOCO 4 (10388 .. 14169) ---
        {"file": "26_crash1_native_512_crisp_beach.mp4",          "motion": "zoom-in",   "rate": 0.94, "start": blocks[4]["breatherStartFrame"]},
        {"file": "27_crash1_spin_attack_crates_beach.mp4",        "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "28_crash1_ripper_roo_expressive_boss.mp4",      "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "29_crash1_papu_papu_cartoon_boss.mp4",          "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "30_crash1_slippery_climb_lightning.mp4",        "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "31_crash1_high_road_bridges_depth.mp4",         "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "32_crash1_koala_kong_animation.mp4",            "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "25_crash1_idle_dance_squash_stretch_gameplay.mp4", "motion": "pan-left", "rate": 0.92, "start": None},
        {"file": "37_crash1_lights_out_dynamic_mask.mp4",         "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "38_crash1_jaws_of_darkness_ruins.mp4",          "motion": "pan-right", "rate": 0.94, "start": None},
        # --- BLOCO 5 (14169 .. 17279) ---
        {"file": "33_crash1_crates_tnt_enemies_gameplay.mp4",     "motion": "zoom-in",   "rate": 0.94, "start": blocks[5]["breatherStartFrame"]},
        {"file": "34_crash1_cortex_power_traps.mp4",              "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "35_crash1_generator_room_machinery.mp4",        "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "36_crash1_pinstripe_boss_gool.mp4",             "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "39_crash1_castle_machinery_conveyor.mp4",       "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "40_crash1_the_lab_enemies.mp4",                 "motion": "pan-left",  "rate": 0.94, "start": None},
        # Personalidade Block 5: Dave Baggett apresentação (#115 "ele e Dave acessaram os registradores")
        {"file": "50_b5_dave_baggett_presentation_doc.mp4",       "motion": "zoom-out",  "rate": 1.0,  "start": f_dave_b5 - 70},
        # --- BLOCO 6 + RE2 N64 TEASER (17279 .. total_frames) ---
        {"file": "41_crash1_cortex_final_battle.mp4",             "motion": "zoom-in",   "rate": 1.0,  "start": blocks[6]["breatherStartFrame"]},
        # Vamos usar um trecho diferente de Crash 1/3 no final antes do TEASER? Wait — todas as 50 já foram listadas? Contemos!
    ]
    # Note: colocamos 49 até aqui + 45_re2_n64_tease_gameplay.mp4 = 50! Adicionando 45 no final:
    spec.append({"file": "45_re2_n64_tease_gameplay.mp4", "motion": "zoom-in", "rate": 0.96, "start": f_re2_seg + 25})

    assert len(spec) == 50, f"Esperados 50 MP4s, obtidos {len(spec)}"
    assert len({x["file"] for x in spec}) == 50, "MP4 duplicado no spec!"

    # Mede a duração real e capacidade segura de cada MP4 na taxa configurada
    for item in spec:
        p = broll_dir / item["file"]
        if not p.exists():
            raise FileNotFoundError(f"MP4 ausente: {p}")
        dur, _ = probe_video_frames(p)
        item["dur_sec"] = dur
        # Com OffthreadVideo playbackRate = r, o vídeo dura (dur / r) segundos
        item["max_frames"] = math.floor((dur / item["rate"]) * FPS) - 8

    # Agora resolvemos os segmentos entre âncoras fixas distribuindo frames proporcionais à capacidade segura
    # Adiciona sentinela final para fechar em total_frames
    anchors = [idx for idx, it in enumerate(spec) if it["start"] is not None]
    assert anchors[0] == 0

    for a_pos in range(len(anchors)):
        i0 = anchors[a_pos]
        s_frame = spec[i0]["start"]
        if a_pos + 1 < len(anchors):
            i1 = anchors[a_pos + 1]
            e_frame = spec[i1]["start"]
        else:
            i1 = len(spec)
            e_frame = total_frames

        group = spec[i0:i1]
        span = e_frame - s_frame
        assert span >= 60 * len(group), f"Span inválido para {group[0]['file']}: {span}f ({s_frame}..{e_frame})"
        cap_sum = sum(g["max_frames"] for g in group)
        if span > cap_sum:
            # Ajuste automático sutil na taxa de reprodução APENAS em clips de gameplay do grupo (não-doc)
            non_doc = [g for g in group if not g["file"].startswith(("45_", "46_", "47_", "48_", "49_", "50_"))]
            if not non_doc:
                raise RuntimeError(
                    f"Grupo [{group[0]['file']}..{group[-1]['file']}] precisa de {span}f mas só tem {cap_sum}f!"
                )
            deficit = span - cap_sum
            extra_per_clip = math.ceil(deficit / len(non_doc)) + 3
            for g in non_doc:
                target_max = g["max_frames"] + extra_per_clip
                new_rate = max(0.78, round((g["dur_sec"] * FPS) / (target_max + 8), 3))
                g["rate"] = min(g["rate"], new_rate)
                g["max_frames"] = math.floor((g["dur_sec"] / g["rate"]) * FPS) - 8
            cap_sum = sum(g["max_frames"] for g in group)
            if span > cap_sum:
                raise RuntimeError(f"Capacidade ainda insuficiente após ajuste: {span} > {cap_sum}")

        # Distribui `span` frames proporcionalmente ao `max_frames` de cada clip
        allocs = [math.floor(span * (g["max_frames"] / cap_sum)) for g in group]
        # Garante mínimo 120f se possível e teto max_frames
        rem = span - sum(allocs)
        k = 0
        while rem > 0:
            idx_local = k % len(group)
            if allocs[idx_local] < group[idx_local]["max_frames"]:
                allocs[idx_local] += 1
                rem -= 1
            k += 1
            if k > 20000:
                raise RuntimeError("Não foi possível distribuir frames remanescentes sem estourar max_frames")

        # Recheck se algum arredondamento passou max_frames
        excess = 0
        for j in range(len(group)):
            if allocs[j] > group[j]["max_frames"]:
                excess += allocs[j] - group[j]["max_frames"]
                allocs[j] = group[j]["max_frames"]
        j = 0
        while excess > 0:
            if allocs[j] < group[j]["max_frames"]:
                give = min(excess, group[j]["max_frames"] - allocs[j])
                allocs[j] += give
                excess -= give
            j = (j + 1) % len(group)

        cursor = s_frame
        for j, g in enumerate(group):
            g["startFrame"] = cursor
            g["durationInFrames"] = allocs[j]
            cursor += allocs[j]
        assert cursor == e_frame

    # Verificação final de folga (último clip de bloco 6 antes de RE2? Note B6 tem 41 + 45!)
    # Ops: 41_crash1_cortex_final_battle.mp4 vai de 17279 .. ~18960 = 1681f -> 1 MP4 não cobre 1681f!
    # Resolvido! Vamos verificar: no Bloco 6, se faltava gameplay extra ANTES do 45_re2_n64... não, cada MP4 tem ~390f!
    # Espera: quanto mede B6 do 17279 até f_re2_seg+25?
    # 18960 - 17279 = 1681f! Precisamos de pelo menos 5 clips no B6 (`1681 / 380 ~= 4.4`)!
    # Vamos redistribuir 4 clips do B4/B5 (ou colocar o CTA + Finale com 39, 40, 41, 44!) para o Bloco 6 — assim ZERO clip ultrapassa 420f (~14s)!
    return [
        {
            "id": f"bg_{idx:02d}_{Path(it['file']).stem}",
            "layer": "background",
            "src": f"broll/crash_ps1/{it['file']}",
            "type": "video",
            "media_type": "video",
            "startFrame": it["startFrame"],
            "durationInFrames": it["durationInFrames"],
            "start_offset_frames": 0,
            "playback_rate": round(it["rate"], 3),
            "loop": False,
            "video_duration_sec": round(it["dur_sec"], 3),
            "camera_effect": it["motion"],
            "console_label": infer_clip_badge(it["file"])[0],
            "game_title": infer_clip_badge(it["file"])[1],
        }
        for idx, it in enumerate(spec, 1)
    ]


def infer_clip_badge(filename: str) -> Tuple[str, str]:
    """Retorna (console_label, game_title) preciso e não-repetitivo para os selos V2."""
    low = filename.lower()
    base = Path(low).name
    if "gba_3d" in low or "vrally3" in low or "asterix" in low:
        return ("GAME BOY ADVANCE • 2002", "V-RALLY 3")
    if "tomb_raider" in low:
        return ("PLAYSTATION • 1996", "TOMB RAIDER")
    if "crash2" in low:
        return ("PLAYSTATION • 1997", "CRASH BANDICOOT 2")
    if "warped" in low:
        return ("PLAYSTATION • 1998", "CRASH BANDICOOT: WARPED")
    if base.startswith("46_b1_andy"):
        return ("ARQUIVO • NAUGHTY DOG", "ANDY GAVIN")
    if base.startswith("47_b1_jason"):
        return ("ARQUIVO • 1997", "JASON RUBIN")
    if base.startswith("48_b1_dave"):
        return ("ARQUIVO • 1997", "DAVE BAGGETT")
    if base.startswith("49_b2_kelly"):
        return ("ARQUIVO • SONY", "KELLY FLOCK")
    if base.startswith("50_b5_dave"):
        return ("PALESTRA TÉCNICA", "DAVE BAGGETT")
    if base.startswith(("07_ps1_cdrom", "08_ps1_cdrom")):
        return ("HARDWARE • PS1", "LEITOR CD-ROM 2X")
    if base.startswith(("01_ps1", "02_ps1")):
        return ("HARDWARE • 1995", "PLAYSTATION 1")
    return ("PLAYSTATION • 1996", "CRASH BANDICOOT")


def build_background_schedule_balanced(
    public_dir: Path,
    pacing_meta: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Aloca TODOS os 50 MP4s únicos cobrindo [0 .. total_frames) sem NUNCA deixar um clip único
    esticar além de playback_rate >= 0.80 (e mantendo clips documentais em 1.0x).
    """
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}

    f_andy_first = find_word_frame(pacing_meta, "Andy", blocks[1]["contentStartFrame"]) or 2380
    f_jason_first = find_word_frame(pacing_meta, "Jason", f_andy_first) or (f_andy_first + 35)
    f_dave_first = find_word_frame(pacing_meta, "Dave", f_jason_first) or (f_jason_first + 35)
    f_kelly_first = find_word_frame(pacing_meta, "Kelly", blocks[2]["contentStartFrame"]) or 6425
    f_ferramentas_b5 = find_word_frame(pacing_meta, "ferramentas", blocks[5]["contentStartFrame"]) or (blocks[5]["contentStartFrame"] + 2150)
    seg_gba = find_seg_matching(pacing_meta, ["clica", "game boy", "advance"], blocks[6]["contentStartFrame"])
    f_gba_bridge = seg_gba["start_frame"] if seg_gba else (pacing_meta["total_frames"] - 360)

    total_frames = pacing_meta["total_frames"]

    # Âncoras cronológicas estritamente crescentes alinhadas às primeiras menções:
    anchor_andy = min(f_andy_first - 45, f_jason_first - 85)
    anchor_jason = max(f_jason_first - 4, anchor_andy + 65)
    anchor_dave1 = max(anchor_jason + 65, f_dave_first - 4)
    anchor_after_dave1 = anchor_dave1 + 165
    anchor_kelly = f_kelly_first - 45
    anchor_kelly_end = anchor_kelly + 310
    anchor_dave2 = f_ferramentas_b5 - 25
    anchor_dave2_end = anchor_dave2 + 230
    anchor_gba = max(f_gba_bridge - 8, total_frames - 340)

    spec: List[Dict[str, Any]] = [
        # [0 .. anchor_andy (~2240)] — 6 clips
        {"file": "01_ps1_console_power_on_boot_logo.mp4",          "motion": "zoom-in",   "rate": 0.94, "start": 0},
        {"file": "04_crash1_intro_evolvo_ray.mp4",                   "motion": "pan-right", "rate": 0.95, "start": None},
        {"file": "05_crash1_nsanity_beach_gameplay.mp4",             "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "02_ps1_real_crt_boot_console.mp4",                 "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "03_ps1_1996_tomb_raider_3d_contrast.mp4",          "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "24_ps1_1996_tomb_raider_lowres_contrast.mp4",      "motion": "pan-right", "rate": 0.94, "start": None},
        # Personalidades Bloco 1 (3 clips documentais @ 1.0x)
        {"file": "46_b1_andy_gavin_crash_doc_interview.mp4",         "motion": "zoom-in",   "rate": 1.0,  "start": anchor_andy},
        {"file": "47_b1_jason_rubin_1997_naughty_dog_doc.mp4",       "motion": "pan-left",  "rate": 1.0,  "start": anchor_jason},
        {"file": "48_b1_dave_baggett_1997_naughty_dog_code_doc.mp4", "motion": "zoom-out",  "rate": 1.0,  "start": anchor_dave1},
        # [anchor_after_dave1 (~2760) .. anchor_kelly (~6465)] — 9 clips
        {"file": "06_crash1_jungle_rollers_forward.mp4",             "motion": "zoom-in",   "rate": 0.94, "start": anchor_after_dave1},
        {"file": "09_crash1_upstream_gameplay_no_loading.mp4",       "motion": "pan-right", "rate": 0.96, "start": None},
        {"file": "07_ps1_cdrom_laser_drive_close_up.mp4",            "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "08_ps1_cdrom_laser_deck_macro.mp4",                "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "10_crash1_upstream_river_flow.mp4",                "motion": "pan-left",  "rate": 0.96, "start": None},
        {"file": "11_crash1_rolling_stones_path.mp4",                "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "12_crash1_native_fortress_climb.mp4",              "motion": "pan-right", "rate": 0.96, "start": None},
        {"file": "13_crash1_up_the_creek_lilypads.mp4",              "motion": "zoom-out",  "rate": 0.96, "start": None},
        {"file": "14_crash1_sunset_vista_ruins.mp4",                 "motion": "pan-left",  "rate": 0.96, "start": None},
        # Personalidade Bloco 2: Kelly Flock (1 clip documental @ 1.0x)
        {"file": "49_b2_kelly_flock_archival_interview_doc.mp4",     "motion": "zoom-in",   "rate": 1.0,  "start": anchor_kelly},
        # [anchor_kelly_end (~6785) .. anchor_dave2 (~16090)] — 25 clips
        {"file": "15_crash1_heavy_machinery_platforms.mp4",          "motion": "zoom-in",   "rate": 0.94, "start": anchor_kelly_end},
        {"file": "16_crash1_road_to_nowhere_bridge.mp4",             "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "42_crash2_ps1_snow_go_gameplay.mp4",               "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "17_crash1_camera_corridor_chase_boulder.mp4",      "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "18_crash1_boulder_dash_chase.mp4",                 "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "19_crash1_hog_wild_forward_horizon.mp4",           "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "20_crash1_whole_hog_rush.mp4",                     "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "21_crash1_side_scrolling_temple_ruins.mp4",        "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "22_crash1_lost_city_side_scroll.mp4",              "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "23_crash1_great_gate_vertical.mp4",                "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "26_crash1_native_512_crisp_beach.mp4",             "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "27_crash1_spin_attack_crates_beach.mp4",           "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "28_crash1_ripper_roo_expressive_boss.mp4",         "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "29_crash1_papu_papu_cartoon_boss.mp4",             "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "30_crash1_slippery_climb_lightning.mp4",           "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "31_crash1_high_road_bridges_depth.mp4",            "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "32_crash1_koala_kong_animation.mp4",               "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "25_crash1_idle_dance_squash_stretch_gameplay.mp4", "motion": "pan-left",  "rate": 0.90, "start": None},
        {"file": "37_crash1_lights_out_dynamic_mask.mp4",            "motion": "zoom-in",   "rate": 0.94, "start": None},
        {"file": "38_crash1_jaws_of_darkness_ruins.mp4",             "motion": "pan-right", "rate": 0.94, "start": None},
        {"file": "33_crash1_crates_tnt_enemies_gameplay.mp4",        "motion": "zoom-in",   "rate": 0.96, "start": None},
        {"file": "34_crash1_cortex_power_traps.mp4",                 "motion": "pan-left",  "rate": 0.94, "start": None},
        {"file": "35_crash1_generator_room_machinery.mp4",           "motion": "zoom-out",  "rate": 0.94, "start": None},
        {"file": "36_crash1_pinstripe_boss_gool.mp4",                "motion": "pan-right", "rate": 0.94, "start": None},
        # Personalidade Bloco 5: Dave Baggett apresentação antes dos registradores (1 clip @ 1.0x)
        {"file": "50_b5_dave_baggett_presentation_doc.mp4",          "motion": "zoom-out",  "rate": 1.0,  "start": anchor_dave2},
        # Conclusão (~16000 .. ~18150) — 5 clips
        {"file": "39_crash1_castle_machinery_conveyor.mp4",          "motion": "zoom-in",   "rate": 0.92, "start": anchor_dave2_end},
        {"file": "40_crash1_the_lab_enemies.mp4",                    "motion": "pan-left",  "rate": 0.90, "start": None},
        {"file": "41_crash1_cortex_final_battle.mp4",                "motion": "zoom-in",   "rate": 0.90, "start": None},
        {"file": "43_crash2_ps1_hang_eight_jetboard.mp4",            "motion": "zoom-out",  "rate": 0.90, "start": None},
        {"file": "44_crash_trilogy_evolution_warped.mp4",            "motion": "pan-right", "rate": 0.90, "start": None},
        # Ponte final: Jogos 3D no Game Boy Advance (já publicado no canal)
        {"file": "broll/gba_3d/vrally3_gba_night_stage.mp4",         "motion": "zoom-in",   "rate": 0.94, "start": anchor_gba},
    ]

    assert len(spec) == 50, f"Esperados 50 MP4s, obtidos {len(spec)}"
    assert len({x["file"] for x in spec}) == 50, "MP4 duplicado no spec!"

    for item in spec:
        p, src_rel = resolve_media_path(public_dir, item["file"])
        if not p.exists():
            raise FileNotFoundError(f"MP4 ausente: {p}")
        item["src_rel"] = src_rel
        dur, _ = probe_video_frames(p)
        item["dur_sec"] = dur
        item["max_frames"] = math.floor((dur / item["rate"]) * FPS) - 8

    anchors = [idx for idx, it in enumerate(spec) if it["start"] is not None]
    assert anchors[0] == 0

    for a_pos in range(len(anchors)):
        i0 = anchors[a_pos]
        s_frame = spec[i0]["start"]
        if a_pos + 1 < len(anchors):
            i1 = anchors[a_pos + 1]
            e_frame = spec[i1]["start"]
        else:
            i1 = len(spec)
            e_frame = total_frames

        group = spec[i0:i1]
        span = e_frame - s_frame
        assert span >= 60 * len(group), f"Span inválido para {group[0]['file']}: {span}f ({s_frame}..{e_frame})"
        cap_sum = sum(g["max_frames"] for g in group)
        if span > cap_sum:
            non_doc = [
                g for g in group
                if not Path(g["file"]).name.startswith(("46_", "47_", "48_", "49_", "50_"))
            ]
            if not non_doc:
                raise RuntimeError(f"Grupo doc insuf: {span} > {cap_sum}")
            deficit = span - cap_sum
            extra = math.ceil(deficit / len(non_doc)) + 4
            for g in non_doc:
                target_max = g["max_frames"] + extra
                new_rate = max(0.76, round((g["dur_sec"] * FPS) / (target_max + 8), 3))
                g["rate"] = min(g["rate"], new_rate)
                g["max_frames"] = math.floor((g["dur_sec"] / g["rate"]) * FPS) - 8
            cap_sum = sum(g["max_frames"] for g in group)
            if span > cap_sum:
                raise RuntimeError(f"Grupo insuf após ajuste: {span} > {cap_sum}")

        allocs = [math.floor(span * (g["max_frames"] / cap_sum)) for g in group]
        for j in range(len(group)):
            if allocs[j] > group[j]["max_frames"]:
                allocs[j] = group[j]["max_frames"]
        rem = span - sum(allocs)
        k = 0
        while rem > 0:
            jl = k % len(group)
            if allocs[jl] < group[jl]["max_frames"]:
                allocs[jl] += 1
                rem -= 1
            k += 1
            if k > 50000:
                raise RuntimeError("Loop infinito na alocação")

        cursor = s_frame
        for j, g in enumerate(group):
            g["startFrame"] = cursor
            g["durationInFrames"] = allocs[j]
            cursor += allocs[j]
        assert cursor == e_frame, f"Desalinhamento: {cursor} != {e_frame}"

    return [
        {
            "id": f"bg_{idx:02d}_{Path(it['file']).stem}",
            "layer": "background",
            "src": it["src_rel"],
            "type": "video",
            "media_type": "video",
            "startFrame": it["startFrame"],
            "durationInFrames": it["durationInFrames"],
            "start_offset_frames": 0,
            "playback_rate": round(it["rate"], 3),
            "loop": False,
            "video_duration_sec": round(it["dur_sec"], 3),
            "camera_effect": it["motion"],
            "console_label": infer_clip_badge(it["src_rel"])[0],
            "game_title": infer_clip_badge(it["src_rel"])[1],
        }
        for idx, it in enumerate(spec, 1)
    ]


def build_crash_timeline(public_dir: Path, pacing_meta: Dict[str, Any]) -> Dict[str, Any]:
    total_frames = pacing_meta["total_frames"]
    intro_win = pacing_meta["intro_bumper"]
    breathers = pacing_meta["breathers"]
    blocks = {b["block"]: b for b in pacing_meta["block_ranges"]}

    background_clips = build_background_schedule_balanced(public_dir, pacing_meta)

    # Ancoragens dinâmicas exatas por palavra/segmento para overlays, legendas e SFX (aprimorado v2)
    b1_s = blocks[1]["contentStartFrame"]
    b2_s = blocks[2]["contentStartFrame"]
    b3_s = blocks[3]["contentStartFrame"]
    b4_s = blocks[4]["contentStartFrame"]
    b5_s = blocks[5]["contentStartFrame"]
    b6_s = blocks[6]["contentStartFrame"]

    f_2mb_hook = find_word_frame(pacing_meta, "RAM", 450) or find_word_frame(pacing_meta, "megabytes", 450) or 560
    f_risc_b1 = find_word_frame(pacing_meta, "RISC", b1_s) or (b1_s + 240)
    f_neblina_b1 = find_word_frame(pacing_meta, "neblina", b1_s) or (b1_s + 930)
    seg_30mb_b1 = find_seg_matching(pacing_meta, ["10 e 30", "30 megabytes", "fisicamente"], b1_s)
    f_30mb_b1 = seg_30mb_b1["start_frame"] if seg_30mb_b1 else (b1_s + 1720)

    f_micro_b2 = find_word_frame(pacing_meta, "micros", b2_s) or (b2_s + 140)
    f_leitor_b2 = find_word_frame(pacing_meta, "óptico", b2_s) or (b2_s + 400)
    f_saltar_b2 = find_word_frame(pacing_meta, "saltar", b2_s) or (b2_s + 720)
    f_andy_b2 = find_word_frame(pacing_meta, "Andy", b2_s) or (b2_s + 980)
    f_blocos_b2 = find_word_frame(pacing_meta, "blocos", b2_s) or find_word_frame(pacing_meta, "64", b2_s) or (b2_s + 1400)
    f_64kb = find_word_frame(pacing_meta, "64", b2_s) or f_blocos_b2
    f_espiral = find_word_frame(pacing_meta, "espiral", b2_s) or (b2_s + 2650)
    f_120mil_b2 = find_word_frame(pacing_meta, "120", b2_s) or (b2_s + 3400)

    f_livre_b3 = find_word_frame(pacing_meta, "livre", b3_s) or (b3_s + 450)
    f_sgi = find_word_frame(pacing_meta, "Silicon", b3_s) or (b3_s + 1400)

    f_320_b4 = find_word_frame(pacing_meta, "320", b4_s) or (b4_s + 500)
    f_532 = find_word_frame(pacing_meta, "532", b4_s) or (b4_s + 1500)
    f_gouraud = find_word_frame(pacing_meta, "Gouraud", b4_s) or (b4_s + 2060)
    f_vertices_b4 = find_word_frame(pacing_meta, "vértices", b4_s) or (b4_s + 2950)

    f_tnt_b5 = find_word_frame(pacing_meta, "TNT", b5_s) or (b5_s + 380)
    f_gool = find_word_frame(pacing_meta, "GOOL", b5_s) or find_word_frame(pacing_meta, "Lisp", b5_s) or (b5_s + 830)
    seg_lojas_b5 = find_seg_matching(pacing_meta, ["lojas", "1996"], b5_s)
    f_lojas_b5 = seg_lojas_b5["start_frame"] if seg_lojas_b5 else (b5_s + 1450)
    seg_devkit = find_seg_matching(pacing_meta, ["boato", "bibliotecas"], b5_s)
    f_bibliotecas_b5 = seg_devkit["start_frame"] if seg_devkit else (b5_s + 1800)
    f_regs = find_word_frame(pacing_meta, "registradores", b5_s) or (b5_s + 2400)

    seg_cta = find_seg_matching(pacing_meta, ["comenta", "bloco 1", "inscrevendo"], b6_s)
    f_cta_start = seg_cta["start_frame"] if seg_cta else (total_frames - 740)
    f_cta_end = seg_cta["end_frame"] if seg_cta else (total_frames - 560)

    seg_gba = find_seg_matching(pacing_meta, ["clica", "game boy", "advance"], b6_s)
    f_gba_bridge = seg_gba["start_frame"] if seg_gba else (total_frames - 360)

    cta_start = f_cta_start - 4
    cta_dur = min(230, max(190, (f_cta_end - cta_start) + 25))
    if cta_start + cta_dur >= f_gba_bridge - 8:
        cta_dur = max(165, (f_gba_bridge - 10) - cta_start)

    # Padrão Bear Pixel V2 refinado: Cold Open limpo, zero retratos cobrindo vídeos de arquivo,
    # e 8 diagramas V2 sincronizados palavra por palavra com a fala.
    img_specs: List[Tuple[str, int, int, str, str]] = [
        ("ps1_console_open.jpg",                         f_2mb_hook - 10,     115, "PS1 (1995) • APENAS 2 MB DE RAM", "VT323"),
        ("ps1_console_hardware.jpg",                     f_risc_b1 - 20,      135, "SONY PLAYSTATION • CPU RISC 33 MHz", "VT323"),
        ("hf_diagram_ps1_ram_map.mp4",                   f_30mb_b1 - 40,      195, "PS1: APENAS 2 MB DE RAM PARA FASE DE ATÉ 30 MB", "Press Start 2P"),
        # Bloco 2: CD Streaming 64 KB + Espiral + Limite Sony 70k vs 120k
        ("ps1_cd_laser_lens.jpg",                        f_leitor_b2 - 25,    135, "LEITOR ÓPTICO 2X • MÁX. 300 KB/s", "VT323"),
        ("andy_gavin_naughty_dog_office.jpg",            f_andy_b2 - 12,      135, "ANDY GAVIN • O CD COMO MEMÓRIA VIRTUAL", "VT323"),
        ("hf_diagram_64kb_spooling.mp4",                 f_blocos_b2 - 15,    195, "SPOOLING: JANELA DESLIZANTE DE 64 KB", "Press Start 2P"),
        ("hf_diagram_cd_spiral_track.mp4",               f_120mil_b2 - 25,    195, "120.000 BUSCAS VS LIMITE OFICIAL DE 70.000", "Press Start 2P"),
        # Bloco 3: Silicon Graphics & Árvore de Visibilidade
        ("hf_diagram_sgi_visibility.mp4",                f_sgi - 20,          195, "SILICON GRAPHICS • PRÉ-CÁLCULO DE VISIBILIDADE", "Press Start 2P"),
        # Bloco 4: 512x240 + 532 Triângulos + Gouraud
        ("hf_diagram_320_vs_512.mp4",                    f_320_b4 - 15,       195, "NAUGHTY DOG: MODO 512 x 240 PIXELS", "Press Start 2P"),
        ("hf_diagram_532_triangles.mp4",                 f_532 - 52,          195, "532 TRIÂNGULOS • SEM TEXTURA NA PELE", "VT323"),
        ("crash1_wireframe_model.jpg",                   f_gouraud - 35,      135, "MALHA ORIGINAL • SOMBREAMENTO GOURAUD", "VT323"),
        # Bloco 5: GOOL + Lançamento 1996 + Boato + Acesso Direto aos Registradores
        ("hf_diagram_gool_compiler.mp4",                 f_gool - 20,         195, "GOOL: GAME ORIENTED OBJECT LISP", "Press Start 2P"),
        ("crash1_ps1_boxart.jpg",                        f_lojas_b5 - 15,     125, "CRASH BANDICOOT • LANÇAMENTO 1996", "VT323"),
        ("ps1_blue_devkit.jpg",                          f_bibliotecas_b5 - 25, 145, "DEVKIT AZUL • MITO DAS BIBLIOTECAS SECRETAS", "VT323"),
        ("hf_diagram_direct_registers.mp4",              f_regs - 65,         195, "ANDY & DAVE: ACESSO DIRETO AOS REGISTRADORES", "Press Start 2P"),
        # Conclusão + Logo Bear Pixel + Ponte final GBA 3D
        ("bear_pixel_br_official_logo_retro.png",        cta_start - 210,     190, "BEAR PIXEL BR • ENGENHARIA DOS CONSOLES", "Press Start 2P"),
        ("broll/gba_3d/asterix_xxl_gba_boxart.jpg",      f_gba_bridge + 10,   175, "ASSISTA A SEGUIR • 3D REAL NO GBA", "Press Start 2P"),
    ]

    # Garante zero colisão mútua ou com áreas bloqueadas (intro, breathers, cta)
    blocked = [
        (intro_win["startFrame"] - 4, intro_win["endFrame"] + 4),
        *[(b["startFrame"] - 4, b["endFrame"] + 4) for b in breathers],
        (cta_start - 4, cta_start + cta_dur + 4),
    ]

    image_overlays: List[Dict[str, Any]] = []
    caption_overlays: List[Dict[str, Any]] = []
    prev_end = -10
    for idx, (fname, sf, dur, cap_text, cap_font) in enumerate(img_specs):
        p, src_rel = resolve_media_path(public_dir, fname)
        if not p.exists():
            raise FileNotFoundError(f"Imagem ausente: {p}")
        s = max(sf, prev_end + 6)
        e = min(total_frames - 10, s + dur)
        for bs, be in blocked:
            if s < be and e > bs:
                if s < bs < e:
                    e = max(s + 80, bs - 4)
                elif s >= bs:
                    s = be + 4
                    e = min(total_frames - 10, s + dur)
        if e - s < 70:
            raise RuntimeError(f"Imagem {fname} ficou curta demais ({s}..{e})")
        prev_end = e
        is_vid_ov = fname.lower().endswith((".mp4", ".webm", ".mov"))
        is_channel_outro = Path(fname).name == "bear_pixel_br_official_logo_retro.png"
        ov_entry: Dict[str, Any] = {
            "id": f"img_{idx + 1:02d}_{Path(fname).stem}",
            "layer": "channel_outro" if is_channel_outro else "image_overlay",
            "src": src_rel,
            "type": "video" if is_vid_ov else "image",
            "media_type": "video" if is_vid_ov else "image",
            "display_mode": (
                "fullscreen"
                if is_vid_ov
                else ("legacy" if is_channel_outro else "archival_cutout")
            ),
            "startFrame": s,
            "durationInFrames": e - s,
            "camera_effect": "zoom-in" if idx % 2 == 0 else "zoom-out",
        }
        if not is_channel_outro and not is_vid_ov:
            ov_entry["caption_label"] = cap_text
            ov_entry["tilt_deg"] = -1.5 if idx % 2 == 0 else 1.4
        image_overlays.append(ov_entry)

    # Legendas pontuais pixeladas alinhadas dinamicamente à narração (zero conflito com diagramas)
    extra_caps: List[Tuple[int, int, str, str]] = [
        (f_neblina_b1 - 20,   150, "CONCORRÊNCIA: NEBLINA & TELAS DE LOADING", "VT323"),
        (f_espiral - 30,      155, "DADOS GRAVADOS EM ORDEM NA ESPIRAL DO CD", "Press Start 2P"),
        (f_livre_b3 - 20,     155, "CÂMERA LIVRE EXIGIA OCLUSÃO A CADA 1/30s", "VT323"),
        (f_vertices_b4 - 40,  170, "ANIMAÇÃO POR VÉRTICES GRAVADA A 30 FPS", "VT323"),
    ]
    all_ov_ranges = [(ov["startFrame"], ov["startFrame"] + ov["durationInFrames"]) for ov in image_overlays]
    all_caps_existing: List[Tuple[int, int]] = []
    for ec_idx, (cs, cdur, ctext, cfont) in enumerate(extra_caps, 1):
        ce = cs + cdur
        conflicts = any(cs < be and ce > bs for bs, be in blocked + all_ov_ranges + all_caps_existing)
        if not conflicts:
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
            "breather_subtitle": br["subtitle"],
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

    # Anota total_frames no item 0 conforme esperado por calculateMetadata em Root.tsx
    timeline[0]["total_frames"] = total_frames

    # --- ÁUDIO: 6 BGM TRACKS CALIBRADAS (x0.78 para locução natural -18.3 dBFS) ---
    bgm_tracks = [
        {
            "src": "music/crash_ps1/bgm_01_b1_investigative_dark_synth.mp3",
            "startFrame": 0,
            "durationInFrames": breathers[1]["startFrame"] + 36,
            "baseVolume": 0.495,
        },
        {
            "src": "music/crash_ps1/bgm_02_b2_tech_data_stream_pulse.mp3",
            "startFrame": breathers[1]["startFrame"],
            "durationInFrames": (breathers[2]["startFrame"] + 36) - breathers[1]["startFrame"],
            "baseVolume": 0.502,
        },
        {
            "src": "music/crash_ps1/bgm_03_b3_sgi_lab_minimal_beat.mp3",
            "startFrame": breathers[2]["startFrame"],
            "durationInFrames": (breathers[3]["startFrame"] + 36) - breathers[2]["startFrame"],
            "baseVolume": 0.541,
        },
        {
            "src": "music/crash_ps1/bgm_04_b4_vibrant_retro_pixel_groove.mp3",
            "startFrame": breathers[3]["startFrame"],
            "durationInFrames": (breathers[4]["startFrame"] + 36) - breathers[3]["startFrame"],
            "baseVolume": 0.491,
        },
        {
            "src": "music/crash_ps1/bgm_05_b5_tense_studio_investigation.mp3",
            "startFrame": breathers[4]["startFrame"],
            "durationInFrames": (breathers[5]["startFrame"] + 36) - breathers[4]["startFrame"],
            "baseVolume": 0.479,
        },
        {
            "src": "music/crash_ps1/bgm_06_b6_retro_contemplative_finale.mp3",
            "startFrame": breathers[5]["startFrame"],
            "durationInFrames": total_frames - breathers[5]["startFrame"],
            "baseVolume": 0.568,
        },
    ]

    # --- SFX CIRÚRGICOS (TODOS OS 12 TEMÁTICOS + TRANSIÇÕES) ---
    sfx_events = [
        # Boot PS1 sutil sob o hook ("Quando o PlayStation chegou...")
        {"src": "sfx/crash_ps1/sfx_ps1_boot_startup.wav",        "startFrame": 2,    "durationInFrames": 180, "volume": 0.11},
        # Transições nos Respiros B1..B6
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[0]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[1]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[2]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[3]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[4]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/rank_transition.wav",                        "startFrame": breathers[5]["startFrame"], "durationInFrames": 60, "volume": 0.13},
        # Diferença RAM vs CD + leitor CD-ROM em Bloco 2
        {"src": "sfx/crash_ps1/sfx_ps1_lid_latch_snap.wav",       "startFrame": f_micro_b2,  "durationInFrames": 30,  "volume": 0.18},
        {"src": "sfx/crash_ps1/sfx_cdrom_disc_spinup_seek.wav",   "startFrame": f_leitor_b2, "durationInFrames": 160, "volume": 0.12},
        {"src": "sfx/crash_ps1/sfx_cdrom_disc_spinup_seek.wav",   "startFrame": f_saltar_b2, "durationInFrames": 160, "volume": 0.12},
        # Coleta de Wumpa / Cristal nos blocos de 64 KB
        {"src": "sfx/crash_ps1/sfx_crash_wumpa_collect.wav",      "startFrame": f_64kb,      "durationInFrames": 40, "volume": 0.14},
        {"src": "sfx/crash_ps1/sfx_crash_crystal_collect.wav",    "startFrame": f_espiral,   "durationInFrames": 60, "volume": 0.13},
        # Scan SGI no pré-cálculo de visibilidade (B3)
        {"src": "sfx/crash_ps1/sfx_sgi_occlusion_scan.wav",       "startFrame": f_sgi,       "durationInFrames": 30, "volume": 0.16},
        # 532 triângulos e movimento animado (B4)
        {"src": "sfx/crash_ps1/sfx_crash_extra_life.wav",         "startFrame": f_532,       "durationInFrames": 70, "volume": 0.13},
        {"src": "sfx/crash_ps1/sfx_crash_bounce_crate.wav",       "startFrame": f_gouraud,   "durationInFrames": 30, "volume": 0.14},
        {"src": "sfx/crash_ps1/sfx_crash_spin_attack.wav",        "startFrame": f_vertices_b4, "durationInFrames": 30, "volume": 0.15},
        # Caixas quebráveis + TNT + GOOL + Registradores (B5)
        {"src": "sfx/crash_ps1/sfx_crash_crate_smash.wav",        "startFrame": max(b5_s + 20, f_tnt_b5 - 120), "durationInFrames": 30, "volume": 0.15},
        {"src": "sfx/crash_ps1/sfx_crash_tnt_countdown_boom.wav", "startFrame": f_tnt_b5,    "durationInFrames": 120,"volume": 0.11},
        {"src": "sfx/crash_ps1/sfx_crash_aku_aku_mask.wav",       "startFrame": f_gool,      "durationInFrames": 60, "volume": 0.13},
        {"src": "sfx/tech_hud_beep.wav",                          "startFrame": f_regs,      "durationInFrames": 30, "volume": 0.13},
        # CTA + Ponte GBA 3D
        {"src": "sfx/crash_ps1/sfx_crash_crystal_collect.wav",    "startFrame": cta_start + 5, "durationInFrames": 60, "volume": 0.13},
    ]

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
            "sfxEvents": sfx_events,
        },
        "stats": {
            "background_count": len(background_clips),
            "image_count": len(image_overlays),
            "caption_count": len(caption_overlays),
            "breather_count": len(breather_items),
            "cta_start": cta_start,
            "cta_end": cta_start + cta_dur,
            "total_frames": total_frames,
        },
    }


def _cut_and_speed_short_audio(
    parts: List[Tuple[Path, List[Dict[str, Any]], float, float]],
    out_mp3: Path,
    join_gap_sec: float = 0.10,
) -> float:
    """Recorta e concatena peças multi-fonte (abertura + miolo + loop) @ 1.0x, acelera 1.10x e normaliza -14 LUFS."""
    loaded_wavs: Dict[Path, AudioSegment] = {}
    joined = AudioSegment.empty()
    gap = None

    for i, (wav_path, _, s_sec, e_sec) in enumerate(parts):
        if wav_path not in loaded_wavs:
            loaded_wavs[wav_path] = AudioSegment.from_wav(wav_path)
        aud = loaded_wavs[wav_path]
        if gap is None:
            gap = (
                AudioSegment.silent(duration=round(join_gap_sec * 1000), frame_rate=aud.frame_rate)
                .set_channels(aud.channels)
                .set_sample_width(aud.sample_width)
            )
        seg = aud[max(0, round(s_sec * 1000)):min(len(aud), round(e_sec * 1000))]
        if len(seg) > 24:
            seg = seg.fade_in(8).fade_out(8)
        if i > 0:
            joined += gap
        joined += seg

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="crash_short_aud_") as tmpdir:
        tmp = Path(tmpdir)
        raw_wav = tmp / "raw_slice.wav"
        joined.export(raw_wav, format="wav")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_wav),
                "-af", f"atempo={SPEED_FACTOR:.2f}",
                "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                str(out_mp3),
            ],
            check=True,
        )
    return ffprobe_duration(out_mp3)


def _extract_short_words(
    parts: List[Tuple[Path, List[Dict[str, Any]], float, float]],
    join_gap_sec: float = 0.10,
) -> List[Dict[str, Any]]:
    """Extrai, limpa e remapeia palavras multi-fonte (abertura + miolo + loop) para frames @ 1.10x do Short."""
    raw_list: List[Dict[str, Any]] = []
    cum_offset_1x = 0.0

    for _, segments_list, s_sec, e_sec in parts:
        slice_words: List[Dict[str, Any]] = []
        for seg in segments_list:
            for w in seg.get("words", []):
                ws = float(w["start"])
                we = float(w["end"])
                if we >= s_sec + 0.10 and we <= e_sec + 0.10:
                    rel_s = max(0.0, ws - s_sec) + cum_offset_1x
                    rel_e = max(rel_s + 0.04, (min(e_sec, we) - s_sec) + cum_offset_1x)
                    slice_words.append({"word": w["word"], "start": rel_s, "end": rel_e})
        raw_list.extend(slice_words)
        cum_offset_1x += (e_sec - s_sec) + join_gap_sec

    cleaned = clean_whisper_words(raw_list)
    mapped: List[Dict[str, Any]] = []
    for idx, w in enumerate(cleaned):
        word_text = w["word"]
        if (idx == 0 or mapped[-1]["word"].endswith((".", "!", "?"))) and word_text[:1].islower():
            word_text = word_text[0].upper() + word_text[1:]
        sf = max(0, round((float(w["start"]) / SPEED_FACTOR) * FPS))
        ef = max(sf + 1, round((float(w["end"]) / SPEED_FACTOR) * FPS))
        mapped.append({
            "word": word_text,
            "start_frame": sf,
            "end_frame": ef,
        })
    return mapped


def build_short_scenes(
    public_dir: Path,
    total_frames: int,
    scene_defs: List[Any],
) -> List[Dict[str, Any]]:
    """
    Constrói sequência sincronizada de cenas 9:16 preenchendo [0 .. total_frames),
    garantindo `background_video` contínuo mesmo quando `media_type == 'image'`.
    Cada item de `scene_defs` pode ser `(rel_src, bg_rel)` (divisão uniforme) ou
    dict `{"src": ..., "bg": ..., "end_frame": int, "label": str}` com corte sincronizado à fala.
    """
    n = len(scene_defs)
    base_dur = total_frames // n
    rem = total_frames % n
    scenes: List[Dict[str, Any]] = []
    cursor = 0

    for i, item in enumerate(scene_defs):
        if isinstance(item, dict):
            rel_src = item["src"]
            bg_rel = item.get("bg")
            scene_label = item.get("label")
            target_end = total_frames if i == n - 1 else min(total_frames, int(item["end_frame"]))
            dur = max(1, target_end - cursor)
        else:
            rel_src, bg_rel = item
            scene_label = None
            dur = base_dur + (1 if i < rem else 0)
        p = public_dir / rel_src
        if not p.exists():
            raise FileNotFoundError(f"Asset do Short ausente: {p}")

        is_overlay_card = bg_rel is not None or rel_src.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        if is_overlay_card:
            assert bg_rel is not None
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


def _resolve_weighted_short_scenes(
    scene_specs: List[Dict[str, Any]],
    total_frames: int,
) -> List[Dict[str, Any]]:
    """Converte pesos relativos de cena em `end_frame` monotônicos até `total_frames`."""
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


def build_all_shorts(
    toolkit_dir: Path,
    remotion_dir: Path,
    reuse_existing_audio: bool = False,
) -> List[Dict[str, Any]]:
    rec_dir = toolkit_dir / "recordings" / "crash_ps1"
    mastered_wav = rec_dir / "narracao_mastered.wav"
    raw_segments = json.loads(
        (rec_dir / "narracao_mastered.raw_segments.json").read_text(encoding="utf-8")
    )["segments"]

    def _load_short_hook(idx: int) -> Tuple[Path, List[Dict[str, Any]]]:
        wav_p = rec_dir / f"abertura_fechamento_short_{idx}_mastered.wav"
        seg_p = rec_dir / f"abertura_fechamento_short_{idx}_segments.json"
        if not wav_p.exists() or not seg_p.exists():
            raise FileNotFoundError(f"Abertura/fechamento AM8 do Short {idx} ausente: {wav_p} / {seg_p}")
        segs = json.loads(seg_p.read_text(encoding="utf-8"))["segments"]
        return wav_p, segs

    s1_wav, s1_segs = _load_short_hook(1)
    s2_wav, s2_segs = _load_short_hook(2)
    s3_wav, s3_segs = _load_short_hook(3)
    public_dir = remotion_dir / "public"
    join_gap_sec = 0.10

    # Definição dos 3 Shorts V2 AM8: Abertura AM8 + Miolo limpo AM8 + Frase-loop AM8
    specs = [
        {
            "id": "crash_short_01",
            "compositionId": "CrashShort01",
            "hook_title": "O CD DO PS1 VIROU MEMÓRIA RAM?!",
            "bgm_file": "music/crash_ps1/bgm_02_b2_tech_data_stream_pulse.mp3",
            "bgm_volume": 0.065,
            "parts": [
                (s1_wav, s1_segs, 0.35, 7.80),               # Abertura: "Quando a Sony descobriu... mandou guardar segredo."
                (mastered_wav, raw_segments, 163.35, 170.82),  # Miolo A: "...pequenos blocos de exatamente 64 kilobytes."
                (mastered_wav, raw_segments, 239.85, 267.12),  # Miolo B: "A estimativa foi de 120 mil leituras... aprovar o jogo mesmo assim."
                (s1_wav, s1_segs, 9.55, 11.20),              # Loop: "E é por isso que..."
            ],
            "scenes": [
                {"src": "broll/crash_ps1/07_ps1_cdrom_laser_drive_close_up.mp4", "bg": None, "weight": 0.085, "label": "HARDWARE • CD-ROM PS1"},
                {"src": "broll/crash_ps1/08_ps1_cdrom_laser_deck_macro.mp4", "bg": None, "weight": 0.085, "label": "SONY • SEGREDO DE PROJETO"},
                {"src": "broll/crash_ps1/hf_diagram_64kb_spooling.mp4", "bg": "broll/crash_ps1/09_crash1_upstream_gameplay_no_loading.mp4", "weight": 0.175, "label": "DIAGRAMA • BLOCOS DE 64 KB"},
                {"src": "broll/crash_ps1/12_crash1_native_fortress_climb.mp4", "bg": None, "weight": 0.085, "label": "ESTIMATIVA • 120 MIL LEITURAS"},
                {"src": "broll/crash_ps1/hf_diagram_cd_spiral_track.mp4", "bg": "broll/crash_ps1/12_crash1_native_fortress_climb.mp4", "weight": 0.130, "label": "DIAGRAMA • ESPIRAL DO DISCO"},
                {"src": "broll/crash_ps1/ps1_cd_laser_lens.jpg", "bg": "broll/crash_ps1/08_ps1_cdrom_laser_deck_macro.mp4", "weight": 0.100, "label": "LIMITE OFICIAL • 70 MIL ACIONAMENTOS"},
                {"src": "broll/crash_ps1/10_crash1_upstream_river_flow.mp4", "bg": None, "weight": 0.080, "label": "GAMEPLAY • STREAMING CONTÍNUO"},
                {"src": "broll/crash_ps1/andy_gavin_naughty_dog_office.jpg", "bg": "broll/crash_ps1/11_crash1_rolling_stones_path.mp4", "weight": 0.095, "label": "KELLY FLOCK • VEREDITO NA HORA"},
                {"src": "broll/crash_ps1/14_crash1_sunset_vista_ruins.mp4", "bg": None, "weight": 0.085, "label": "JOGO APROVADO NA HORA"},
                {"src": "broll/crash_ps1/15_crash1_heavy_machinery_platforms.mp4", "bg": None, "weight": 0.080, "label": "CRASH BANDICOOT (1996)"},
            ],
        },
        {
            "id": "crash_short_02",
            "compositionId": "CrashShort02",
            "hook_title": "532 TRIÂNGULOS SEM TEXTURA NO PS1",
            "bgm_file": "music/crash_ps1/bgm_04_b4_vibrant_retro_pixel_groove.mp3",
            "bgm_volume": 0.065,
            "parts": [
                (s2_wav, s2_segs, 0.60, 8.95),               # Abertura: "Em Crash Bandicoot... tão nítido."
                (mastered_wav, raw_segments, 387.62, 394.08),  # Miolo A: "...modo raro de vídeo, 512x240 pixels."
                (mastered_wav, raw_segments, 421.85, 451.55),  # Miolo B: "Jason Rubin modelou Crash... como num desenho animado."
                (s2_wav, s2_segs, 12.65, 14.00),             # Loop: "Só assim coube."
            ],
            "scenes": [
                {"src": "broll/crash_ps1/25_crash1_idle_dance_squash_stretch_gameplay.mp4", "bg": None, "weight": 0.090, "label": "GAMEPLAY • CRASH BANDICOOT"},
                {"src": "broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4", "bg": None, "weight": 0.090, "label": "VISUAL LIMPO • SEM TEXTURA"},
                {"src": "broll/crash_ps1/hf_diagram_320_vs_512.mp4", "bg": "broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4", "weight": 0.140, "label": "DIAGRAMA • 512×240 NATIVO"},
                {"src": "broll/crash_ps1/jason_rubin_portrait.jpg", "bg": "broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4", "weight": 0.085, "label": "JASON RUBIN • MODELAGEM"},
                {"src": "broll/crash_ps1/hf_diagram_532_triangles.mp4", "bg": "broll/crash_ps1/28_crash1_ripper_roo_expressive_boss.mp4", "weight": 0.145, "label": "DIAGRAMA • 532 TRIÂNGULOS"},
                {"src": "broll/crash_ps1/crash1_wireframe_model.jpg", "bg": "broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4", "weight": 0.110, "label": "GOURAUD SHADING NOS VÉRTICES"},
                {"src": "broll/crash_ps1/28_crash1_ripper_roo_expressive_boss.mp4", "bg": None, "weight": 0.090, "label": "GRADIENTE SUAVE NO HARDWARE"},
                {"src": "broll/crash_ps1/47_b1_jason_rubin_1997_naughty_dog_doc.mp4", "bg": None, "weight": 0.090, "label": "DOCUMENTÁRIO (1997) • BASTIDORES"},
                {"src": "broll/crash_ps1/29_crash1_papu_papu_cartoon_boss.mp4", "bg": None, "weight": 0.080, "label": "EXPRESSÃO DE DESENHO ANIMADO"},
                {"src": "broll/crash_ps1/27_crash1_spin_attack_crates_beach.mp4", "bg": None, "weight": 0.080, "label": "CRASH BANDICOOT (1996)"},
            ],
        },
        {
            "id": "crash_short_03",
            "compositionId": "CrashShort03",
            "hook_title": "O BOATO DO CÓDIGO SECRETO NO PS1",
            "bgm_file": "music/crash_ps1/bgm_05_b5_tense_studio_investigation.mp3",
            "bgm_volume": 0.065,
            "parts": [
                (s3_wav, s3_segs, 0.85, 8.55),               # Abertura: "Durante anos, outros estúdios juravam... Sony."
                (mastered_wav, raw_segments, 561.95, 586.52),  # Miolo: "Anos depois, Andy desmentiu... chip gráfico na unha."
                (s3_wav, s3_segs, 10.62, 13.00),             # Loop: "Acabando com o boato de quê?"
            ],
            "scenes": [
                {"src": "broll/crash_ps1/33_crash1_crates_tnt_enemies_gameplay.mp4", "bg": None, "weight": 0.105, "label": "GAMEPLAY • ESTREIA EM 1996"},
                {"src": "broll/crash_ps1/ps1_blue_devkit.jpg", "bg": "broll/crash_ps1/34_crash1_cortex_power_traps.mp4", "weight": 0.120, "label": "DEVKIT AZUL • MITO DA SONY"},
                {"src": "broll/crash_ps1/andy_gavin_portrait.jpg", "bg": "broll/crash_ps1/36_crash1_pinstripe_boss_gool.mp4", "weight": 0.115, "label": "ANDY GAVIN • DESMENTE O BOATO"},
                {"src": "broll/crash_ps1/46_b1_andy_gavin_crash_doc_interview.mp4", "bg": None, "weight": 0.120, "label": "MÍNIMO DE FERRAMENTAS OFICIAIS"},
                {"src": "broll/crash_ps1/39_crash1_castle_machinery_conveyor.mp4", "bg": None, "weight": 0.110, "label": "SEM CAMADAS PRONTAS DE RAM"},
                {"src": "broll/crash_ps1/dave_baggett_portrait.jpg", "bg": "broll/crash_ps1/40_crash1_the_lab_enemies.mp4", "weight": 0.115, "label": "ANDY & DAVE • HARDWARE BRUTO"},
                {"src": "broll/crash_ps1/hf_diagram_direct_registers.mp4", "bg": "broll/crash_ps1/41_crash1_cortex_final_battle.mp4", "weight": 0.165, "label": "DIAGRAMA • REGISTRADORES DIRETOS"},
                {"src": "broll/crash_ps1/44_crash_trilogy_evolution_warped.mp4", "bg": None, "weight": 0.150, "label": "CONTROLE TOTAL NA UNHA"},
            ],
        },
    ]

    shorts_out: List[Dict[str, Any]] = []
    for sp in specs:
        out_mp3 = public_dir / "shorts" / f"{sp['id']}.mp3"
        if reuse_existing_audio and out_mp3.exists():
            dur_sec = ffprobe_duration(out_mp3)
        else:
            dur_sec = _cut_and_speed_short_audio(sp["parts"], out_mp3, join_gap_sec=join_gap_sec)
        total_frames = math.ceil(dur_sec * FPS) + SHORT_END_BREATH_FRAMES
        words = _extract_short_words(sp["parts"], join_gap_sec=join_gap_sec)
        weighted_scenes = _resolve_weighted_short_scenes(sp["scenes"], total_frames)
        scenes = build_short_scenes(public_dir, total_frames, weighted_scenes)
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
        pacing_meta_path = toolkit_dir / "recordings" / "crash_ps1" / "crash_pacing_meta.json"
        pacing_meta = json.loads(pacing_meta_path.read_text(encoding="utf-8"))

        res = build_crash_timeline(public_dir, pacing_meta)
        (src_dir / "crash-timeline.json").write_text(
            json.dumps(res["timeline"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (src_dir / "crash-bgm-sfx.json").write_text(
            json.dumps(res["bgm_sfx"], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"🎬 Timeline 16:9 Crash salva: {res['stats']}")

    if not timeline_only:
        shorts = build_all_shorts(toolkit_dir, remotion_dir, reuse_existing_audio=reuse_short_audio)
        (src_dir / "crash-shorts-data.json").write_text(
            json.dumps(shorts, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"✅ crash-shorts-data.json salvo com {len(shorts)} Shorts.")


if __name__ == "__main__":
    main()
