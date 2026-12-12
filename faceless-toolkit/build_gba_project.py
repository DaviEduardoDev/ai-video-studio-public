#!/usr/bin/env python3
"""
build_gba_project.py — Construtor completo e isolado do projeto BearPixelGBA:
  1. Timeline 16:9 completa (18.254 frames / ~10m08s @ 30fps) usando TODOS os
     67 clipes B-roll únicos de GBA, 6 diagramas animados HyperFrames (<= 120f),
     27 overlays arquivais únicos (retratos, devkits, cartuchos, boxarts, logo),
     7 Respiros limpos, 1 Intro Bumper 16-bit e RetroCTAOverlay.
  2. Trilha sonora e efeitos GBA calibrados via LUFS (`gba-bgm-sfx.json`).
  3. 3 YouTube Shorts 9:16 melhorados (`GBAShort01..03`) fatiados diretamente de
     `narracao_mastered-aprimorado-v2.mp3` com legendas zero-typo derivadas de
     `gba_pacing_meta.json`, diagramas animados HyperFrames e portraits.

Execução:
  ./faceless-toolkit/.venv/bin/python ./faceless-toolkit/build_gba_project.py
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "gba_3d_sem_cpu"
REMOTION_DIR = REPO_ROOT / "remotion-studio"
PUBLIC_DIR = REMOTION_DIR / "public"
SRC_DIR = REMOTION_DIR / "src"

PACING_META_PATH = REC_DIR / "gba_pacing_meta.json"
VOICE_1X_MP3 = REC_DIR / "narracao_mastered-aprimorado-v2.mp3"

OUT_META_JSON = SRC_DIR / "gba-video-meta.json"
OUT_TIMELINE_JSON = SRC_DIR / "gba-timeline.json"
OUT_BGM_SFX_JSON = SRC_DIR / "gba-bgm-sfx.json"
OUT_SHORTS_JSON = SRC_DIR / "gba-shorts-data.json"
SHORTS_OUT_DIR = PUBLIC_DIR / "shorts"

FPS = 30
SPEED_FACTOR = 1.10
MAX_HF_DIAGRAM_FRAMES = 120  # hf_diagram_*.mp4 medem 126f..132f e NÃO usam <Loop>

CAMERAS = ["zoom-in", "pan-right", "zoom-out", "pan-left"]


def get_bin(name: str) -> str:
    candidate = REPO_ROOT / "manim-studio" / ".conda-env" / "bin" / name
    return str(candidate) if candidate.exists() else name


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            get_bin("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    )
    return float(out.strip())


def paced_sec_to_1x_sec(t_paced: float, pause_events: List[Dict[str, Any]]) -> float:
    """Inverte exatamente o offset acumulado dos respiros/intro aplicado em prepare_gba_pacing."""
    # Constrói limiares crescentes na timeline final (split_sec_110x + cum_antes + pause)
    thresholds: List[Tuple[float, float]] = []
    cum = 0.0
    for pe in pause_events:
        cum += float(pe["pause_sec"])
        block_resume_paced = float(pe["split_sec_110x"]) + cum
        thresholds.append((block_resume_paced, cum))
    applied_pause = 0.0
    for thresh, cval in thresholds:
        if t_paced >= thresh - 0.08:
            applied_pause = cval
    return (t_paced - applied_pause) * SPEED_FACTOR


def load_clean_words_1x(meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extrai todas as 1.383 palavras já corrigidas de gba_pacing_meta convertidas para 1.0x."""
    pe = meta["pause_events"]
    out: List[Dict[str, Any]] = []
    for w in meta["words"]:
        out.append(
            {
                "word": w["word"],
                "start_1x": paced_sec_to_1x_sec(float(w["start"]), pe),
                "end_1x": paced_sec_to_1x_sec(float(w["end"]), pe),
            }
        )
    return out


# ==============================================================================
# 1. CONSTRUÇÃO DA TIMELINE 16:9 (BearPixelGBA)
# ==============================================================================


def build_background_clips(meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Aloca todos os 67 B-rolls únicos contiguamente de 0 a total_frames."""
    total_frames = int(meta["total_frames"])

    # Divisão por blocos garantindo fluxo narrativo exato com zero repetições
    # Cada bloco termina exatamente no início do bloco seguinte (ou fim do vídeo).
    # Frames de transição alinhados ao fim do bloco respectivo:
    # B0: 0..746 | B1: 746..3877 | B2: 3877..6390 | B3: 6390..8779
    # B4: 8779..11032 | B5: 11032..13337 | B6: 13337..16105 | B7: 16105..18254
    blocks: List[Tuple[str, int, int, List[str]]] = [
        (
            "B0_HOOK",
            0,
            746,
            [
                "gba_console_boot_startup.mp4",
                "snes_2d_mario_world_gameplay.mp4",
                "ps1_3d_wipeout_gameplay.mp4",
            ],
        ),
        (
            "B1_HARDWARE",
            746,
            3877,
            [
                "gba_sp_handheld_legacy.mp4",
                "gba_2d_minish_cap_gameplay.mp4",
                "gba_hardware_teardown_pcb.mp4",
                "ps1_3d_gte_ridge_racer.mp4",
                "gba_2d_metroid_fusion_gameplay.mp4",
                "sega_saturn_3d_panzer.mp4",
                "blue_roses_demo_resident.mp4",
                "blue_roses_demo_temple.mp4",
                "vrally3_gba_rain_outside.mp4",
                "asterix_xxl_bridge_canyon.mp4",
            ],
        ),
        (
            "B2_THPS2",
            3877,
            6390,
            [
                "thps2_ps1_warehouse.mp4",
                "thps2_gba_warehouse_start.mp4",
                "thps2_gba_school2_gameplay.mp4",
                "thps2_gba_combo_air.mp4",
                "thps2_gba_hangar_isometric.mp4",
                "thps2_gba_grind_rail.mp4",
                "thps2_gba_manual_flip.mp4",
                "thps2_gba_360_spin.mp4",
                "thps2_gba_concrete_shadow.mp4",
                "thps2_ps1_physics_compare.mp4",
            ],
        ),
        (
            "B3_DRIVER2",
            6390,
            8779,
            [
                "driver2_gba_opening_chase.mp4",
                "driver2_gba_city_traffic.mp4",
                "driver2_gba_police_siren.mp4",
                "driver2_ps1_lag_drive.mp4",
                "driver2_gba_target_chase.mp4",
                "driver2_gba_corner_drift.mp4",
                "driver2_gba_tanner_walk.mp4",
                "driver2_gba_hijack_chicago.mp4",
                "driver2_gba_havana.mp4",
                "driver2_gba_finale_pursuit.mp4",
            ],
        ),
        (
            "B4_VRALLY3",
            8779,
            11032,
            [
                "mariokart_gba_mode7.mp4",
                "super_mario_kart_snes.mp4",
                "vddev_guillaume_studio_clip.mp4",
                "vrally3_gba_desert_hills.mp4",
                "vrally3_gba_snow_slopes.mp4",
                "vrally3_gba_rain_dust.mp4",
                "vrally3_gba_cockpit_wipers.mp4",
                "vrally3_gba_30fps_cockpit.mp4",
                "vrally3_gba_tarmac_bridge.mp4",
            ],
        ),
        (
            "B5_ASTERIX",
            11032,
            13337,
            [
                "asterix_xxl_village_3d.mp4",
                "sega_saturn_3d_boss.mp4",
                "asterix_xxl_forest_camera.mp4",
                "asterix_xxl_romans_combat.mp4",
                "asterix_xxl_crowd_brawl.mp4",
                "asterix_xxl_combos_arena.mp4",
                "asterix_xxl_culling_action.mp4",
                "asterix_xxl_catapult_fort.mp4",
            ],
        ),
        (
            "B6_WING_COMMANDER",
            13337,
            16105,
            [
                "wing_commander_gba_handheld.mp4",
                "blue_roses_demo_airrace.mp4",
                "blue_roses_demo_helicopter.mp4",
                "wing_commander_gba_combat_01.mp4",
                "wing_commander_gba_combat_02.mp4",
                "wing_commander_gba_combat_03.mp4",
                "wing_commander_gba_combat_04.mp4",
                "wing_commander_gba_combat_05.mp4",
                "wing_commander_gba_capital_ship.mp4",
                "wing_commander_gba_warp.mp4",
            ],
        ),
        (
            "B7_LEGACY",
            16105,
            total_frames,
            [
                "modern_ue5_rtx_showcase.mp4",
                "modern_3d_raytracing_city.mp4",
                "vrally3_gba_night_stage.mp4",
                "driver2_gba_night_chase.mp4",
                "thps2_gba_ramp_launch.mp4",
                "vrally3_gba_fast_dirt.mp4",
                "vrally3_gba_mud_cockpit.mp4",
            ],
        ),
    ]

    clips: List[Dict[str, Any]] = []
    cam_idx = 0
    bg_counter = 1
    seen_files = set()

    for bname, bstart, bend, filenames in blocks:
        block_target = bend - bstart
        raw_durs = []
        for fn in filenames:
            p = PUBLIC_DIR / "broll" / "gba_3d" / fn
            if not p.exists():
                raise FileNotFoundError(f"B-roll ausente: {p}")
            if fn in seen_files:
                raise ValueError(f"B-roll duplicado: {fn}")
            seen_files.add(fn)
            raw_durs.append(probe_duration(p))

        raw_total = sum(raw_durs)
        # Taxa alvo do bloco limitada ao intervalo natural [0.89..1.00] para zero looping/engasgo
        block_rate = min(1.00, max(0.89, raw_total / (block_target / FPS)))

        # Distribui frames proporcionalmente dentro do bloco
        ideal_frames = [block_target * (d / raw_total) for d in raw_durs]
        allocated = [max(60, int(round(x))) for x in ideal_frames]
        diff = block_target - sum(allocated)
        idx_adj = len(allocated) - 1
        guard = 0
        while diff != 0:
            guard += 1
            if guard > len(allocated) * 500:
                raise RuntimeError(
                    f"Bloco {bname}: impossível ajustar diff={diff} frames "
                    f"(raw_total={raw_total:.2f}s, target={block_target/FPS:.2f}s)"
                )
            step = 1 if diff > 0 else -1
            max_cap = int(math.floor((raw_durs[idx_adj] * FPS) / 0.82)) - 2
            if 60 <= allocated[idx_adj] + step <= max_cap:
                allocated[idx_adj] += step
                diff -= step
            idx_adj = (idx_adj - 1) % len(allocated)

        cur = bstart
        for i, fn in enumerate(filenames):
            dur_f = allocated[i]
            raw_s = raw_durs[i]
            req_rate = round(max(0.82, min(1.00, (raw_s * FPS) / max(1, dur_f))), 2)
            # Garante término seguro antes do fim do arquivo sem loop
            while (dur_f / FPS) * req_rate > raw_s - 0.06 and req_rate > 0.80:
                req_rate = round(req_rate - 0.01, 2)

            stem = Path(fn).stem
            item: Dict[str, Any] = {
                "id": f"bg_{bg_counter:02d}_{stem}",
                "layer": "background",
                "src": f"broll/gba_3d/{fn}",
                "type": "video",
                "media_type": "video",
                "startFrame": cur,
                "durationInFrames": dur_f,
                "start_offset_frames": 0,
                "playback_rate": req_rate,
                "loop": False,
                "video_duration_sec": round(raw_s, 3),
                "camera_effect": CAMERAS[cam_idx % len(CAMERAS)],
            }
            if bg_counter == 1:
                item["total_frames"] = total_frames
            clips.append(item)
            cur += dur_f
            bg_counter += 1
            cam_idx += 1

        assert cur == bend, f"Bloco {bname}: cur={cur} != bend={bend}"

    # Verifica que TODOS os 67 MP4 não-diagrama da pasta foram incluídos
    all_mp4 = {
        p.name
        for p in (PUBLIC_DIR / "broll" / "gba_3d").glob("*.mp4")
        if not p.name.startswith("hf_diagram_")
    }
    missing = all_mp4 - seen_files
    if missing:
        raise RuntimeError(f"B-rolls não utilizados no vídeo principal: {sorted(missing)}")

    return clips


def build_overlays_and_markers(meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Constrói Intro Bumper, 7 Respiros, 32 Overlays únicos, Caption Overlays, Outro e CTA."""
    items: List[Dict[str, Any]] = []
    ib = meta["intro_bumper"]
    items.append(
        {
            "id": "intro_bumper_16bit",
            "layer": "intro_bumper",
            "src": "",
            "type": "intro_bumper",
            "is_intro_bumper": True,
            "startFrame": int(ib["startFrame"]),
            "durationInFrames": int(ib["durationInFrames"]),
        }
    )

    # Títulos concisos (<= 23 chars) para renderizar em uma única linha no Breather Press Start 2P
    breather_titles = {
        1: "O PARADOXO DO HARDWARE",
        2: "#05 • TONY HAWK 2",
        3: "#04 • DRIVER 2 ADVANCE",
        4: "#03 • V-RALLY 3",
        5: "#02 • ASTERIX XXL",
        6: "#01 • WING COMMANDER",
        7: "ENGENHARIA DO SILÍCIO",
    }

    for br in meta["breathers"]:
        blk = int(br["block"])
        items.append(
            {
                "id": f"breather_b{blk}",
                "layer": "breather",
                "src": "",
                "type": "breather",
                "is_breather": True,
                "startFrame": int(br["startFrame"]),
                "durationInFrames": int(br["durationInFrames"]),
                "breather_subtitle": "",
                "breather_title": breather_titles.get(blk, br["title"]),
            }
        )

    # (startFrame, durationInFrames, src_or_empty, caption_label, caption_font, layer_override)
    cues: List[Tuple[int, int, str, str, str, str]] = [
        # B0 HOOK
        (35, 140, "broll/gba_3d/gba_console_indigo.png", "GAME BOY ADVANCE • REVOLUÇÃO PORTÁTIL", "VT323", "image_overlay"),
        (205, 140, "broll/gba_3d/snes_console_1990.jpg", "ARQUITETURA BASEADA EM SPRITES 2D", "VT323", "image_overlay"),
        (420, 145, "broll/gba_3d/ps1_console_open.jpg", "CONSOLES 3D DE MESA • REFERÊNCIA", "VT323", "image_overlay"),
        # B1 O PARADOXO DO HARDWARE
        (850, 145, "broll/gba_3d/gba_console_2001.jpg", "LANÇAMENTO MUNDIAL NINTENDO • 2001", "VT323", "image_overlay"),
        (1340, 155, "broll/gba_3d/gba_motherboard_arm7.jpg", "CIRCUITO SEM ACELERAÇÃO POLIGONAL", "VT323", "image_overlay"),
        (1840, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_gba_arm7_vs_ps1_gte.mp4", "PS1 GTE VS GBA ARM7 SEM HARDWARE 3D", "Press Start 2P", "image_overlay"),
        (2210, 155, "broll/gba_3d/gba_arm7_chip_closeup.jpg", "CPU ARM7TDMI • 32-BITS A 16,78 MHz", "Press Start 2P", "image_overlay"),
        (2430, 185, "", "256 KB RAM EXTERNA • 96 KB VRAM", "Press Start 2P", "caption_only"),
        (3350, 200, "", "SOFTWARE RENDERING • FORÇA BRUTA NA CPU", "VT323", "caption_only"),
        # B2 #05 TONY HAWK'S PRO SKATER 2
        (3975, 140, "broll/gba_3d/thps2_ps1_cover.jpg", "TONY HAWK'S PRO SKATER 2 (PS1)", "VT323", "image_overlay"),
        (4235, 150, "broll/gba_3d/vicarious_visions_bala_brothers.jpg", "GUHA E KARTHIK BALA • VICARIOUS VISIONS", "VT323", "image_overlay"),
        (4405, 130, "broll/gba_3d/vicarious_visions_logo.png", "VICARIOUS VISIONS • ENGENHARIA 2001", "VT323", "image_overlay"),
        (4815, 140, "broll/gba_3d/thps2_gba_boxart.jpg", "SOLUÇÃO HÍBRIDA • LANÇAMENTO GBA", "VT323", "image_overlay"),
        (5250, 145, "broll/gba_3d/thps2_gba_cartridge.jpg", "SKATISTA EM POLÍGONOS REAIS NA CPU", "VT323", "image_overlay"),
        (5540, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_thps2_hybrid_mesh.mp4", "CENÁRIO 2D ISOMÉTRICO + MALHA 3D INVISÍVEL", "VT323", "image_overlay"),
        # B3 #04 DRIVER 2 ADVANCE
        (6820, 150, "broll/gba_3d/driver2_ps1_2cds.jpg", "DRIVER 2 (PS1) • 2 CDS E QUEDAS DE FPS", "VT323", "image_overlay"),
        (7075, 150, "broll/gba_3d/driver2_gba_boxart.jpg", "TODD CIOFFI • SENNARI INTERACTIVE", "VT323", "image_overlay"),
        (7295, 140, "broll/gba_3d/gba_cartridge_pcb.jpg", "RECONSTRUÍDO EM CARTUCHO DE 8 MB", "Press Start 2P", "image_overlay"),
        (7490, 170, "", "DETETIVE TANNER • CHICAGO E HAVANA", "VT323", "caption_only"),
        (7970, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_painters_algorithm.mp4", "SEM Z-BUFFER: ALGORITMO DO PINTOR", "Press Start 2P", "image_overlay"),
        (8420, 190, "", "PONTO FIXO NO LUGAR DE PONTO FLUTUANTE", "VT323", "caption_only"),
        # B4 #03 V-RALLY 3
        (8960, 200, "", "MODO 7 PLANO • ESCALA E ROTAÇÃO 2D", "Press Start 2P", "caption_only"),
        (9440, 125, "broll/gba_3d/vddev_velez_dubail_duo.jpg", "FERNANDO VELEZ & GUILLAUME DUBAIL", "VT323", "image_overlay"),
        (9575, 120, "broll/gba_3d/vddev_studio_logo.jpg", "VD-DEV • ESTÚDIO FRANCÊS DE 2 PESSOAS", "VT323", "image_overlay"),
        (9705, 140, "broll/gba_3d/vrally3_gba_boxart.jpg", "V-RALLY 3 (GBA • 2002) A 30 FPS", "VT323", "image_overlay"),
        (10220, 145, "broll/gba_3d/vddev_guillaume_workstation.jpg", "MOTOR GRÁFICO ESCRITO EM ASSEMBLY PURO", "VT323", "image_overlay"),
        (10540, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_gba_iwram_32kb.mp4", "IWRAM: 32 KB SEM CICLOS DE ESPERA NA CPU", "Press Start 2P", "image_overlay"),
        # B5 #02 ASTERIX & OBELIX XXL
        (11585, 140, "broll/gba_3d/asterix_xxl_gba_boxart.jpg", "ASTERIX & OBELIX XXL (GBA • 2004)", "VT323", "image_overlay"),
        (11820, 135, "broll/gba_3d/sega_saturn_console.jpg", "NÍVEL VISUAL DE PS1 E SEGA SATURN", "VT323", "image_overlay"),
        (12010, 145, "broll/gba_3d/asterix_xxl_keyart.jpg", "MUNDO E CÂMERA 3D COMPLETAMENTE LIVRE", "VT323", "image_overlay"),
        (12740, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_frustum_culling.mp4", "FRUSTUM CULLING • TELA DE 240 x 160 PX", "Press Start 2P", "image_overlay"),
        # B6 #01 WING COMMANDER PROPHECY
        (13540, 145, "broll/gba_3d/wing_commander_gba_boxart.jpg", "WING COMMANDER PROPHECY (GBA • 2003)", "VT323", "image_overlay"),
        (13810, 155, "broll/gba_3d/raylight_founders_studio.jpg", "RAYLIGHT GAMES • ENGINE BLUE ROSES", "VT323", "image_overlay"),
        (14080, 145, "broll/gba_3d/raylight_massimiliano_desk.jpg", "ENGENHARIA ITALIANA • ZERO CHIPS NO CARTUCHO", "VT323", "image_overlay"),
        (14435, 150, "broll/gba_3d/wing_commander_keyart.jpg", "NAVES COLOSSAIS NA PALMA DA MÃO", "VT323", "image_overlay"),
        (14760, MAX_HF_DIAGRAM_FRAMES, "broll/gba_3d/hf_diagram_gouraud_lut_rom.mp4", "GOURAUD SHADING + TABELAS LUT NA ROM", "Press Start 2P", "image_overlay"),
        (15360, 195, "", "SENO E COSSENO PRÉ-CALCULADOS NA ROM", "Press Start 2P", "caption_only"),
        # B7 LEGADO E OUTRO
        (16230, 165, "broll/gba_3d/modern_gpu_rtx.jpg", "HOJE: GIGABYTES DE VRAM E CENTENAS DE WATTS", "VT323", "image_overlay"),
        (16880, 240, "", "MATEMÁTICA PURA EXTRAÍDA DE SILÍCIO BÁSICO", "VT323", "caption_only"),
        (17760, 195, "broll/gba_3d/bear_pixel_br_official_logo_retro.png", "", "VT323", "channel_outro"),
    ]

    last_media_end = -1
    img_idx = 1
    cap_idx = 1

    for sf, dur, src, cap_lbl, cap_font, mode in cues:
        if src:
            full_src = PUBLIC_DIR / src
            if not full_src.exists():
                raise FileNotFoundError(f"Overlay ausente: {full_src}")
            if src.endswith(".mp4") and dur > MAX_HF_DIAGRAM_FRAMES:
                raise ValueError(f"Diagrama {src} excede {MAX_HF_DIAGRAM_FRAMES}f ({dur}f)")
            if sf < last_media_end:
                raise ValueError(f"Sobreposição entre overlays: {src} em {sf} < {last_media_end}")
            last_media_end = sf + dur

            is_vid = src.endswith(".mp4")
            layer = "channel_outro" if mode == "channel_outro" else "image_overlay"
            items.append(
                {
                    "id": f"img_{img_idx:02d}_{Path(src).stem}",
                    "layer": layer,
                    "src": src,
                    "type": "video" if is_vid else "image",
                    "media_type": "video" if is_vid else "image",
                    "startFrame": sf,
                    "durationInFrames": dur,
                    "camera_effect": "zoom-in" if img_idx % 2 == 1 else "zoom-out",
                }
            )
            img_idx += 1

        if cap_lbl:
            items.append(
                {
                    "id": f"cap_{cap_idx:02d}_{Path(src).stem if src else 'text'}",
                    "layer": "caption_overlay",
                    "src": src,
                    "type": "caption",
                    "startFrame": sf + 2 if src else sf,
                    "durationInFrames": dur - 4 if src else dur,
                    "caption_label": cap_lbl,
                    "caption_font": cap_font,
                }
            )
            cap_idx += 1

    items.append(
        {
            "id": "cta_retro_ending",
            "layer": "cta_overlay",
            "src": "",
            "type": "cta_overlay",
            "startFrame": 17995,
            "durationInFrames": 240,
        }
    )

    return items


def build_bgm_sfx(meta: Dict[str, Any]) -> Dict[str, Any]:
    """Constrói trilhas musicais LUFS-calibradas por bloco e eventos SFX pontuais."""
    total_frames = int(meta["total_frames"])

    # Medições reais verificadas de LUFS dos MP3 em public/music/gba_3d/:
    # -15.50, -13.60, -12.10, -13.00, -15.00, -16.90, -16.80
    # Voz final = -13.6 LUFS; alvo cama BGM ~ -33.0 LUFS em speech (duck=0.12 -> ~-18.4 dB).
    # baseVolume = 10 ** ((-15.0 - lufs) / 20) * 0.89 (cap <= 1.15).
    # Frames de transição com sobreposição de crossfade (36f)
    tracks_spec = [
        ("bgm_01_b0_hook_hardware_dark_synth.mp3", 0, 3913, -15.50),
        ("bgm_02_b5_thps2_skate_rock.mp3", 3841, 6426, -13.60),
        ("bgm_03_b4_driver2_tense_chase.mp3", 6354, 8815, -12.10),
        ("bgm_04_b3_vrally3_turbo_breakbeat.mp3", 8743, 11068, -13.00),
        ("bgm_05_b2_asterix_adventure_chiptune.mp3", 10996, 13373, -15.00),
        ("bgm_06_b1_wing_commander_scifi_synth.mp3", 13301, 16141, -16.90),
        ("bgm_07_legacy_outro_synth.mp3", 16069, total_frames, -16.80),
    ]

    bgm_tracks = []
    for fname, sf, ef, lufs in tracks_spec:
        rel = f"music/gba_3d/{fname}"
        if not (PUBLIC_DIR / rel).exists():
            raise FileNotFoundError(f"BGM ausente: {PUBLIC_DIR / rel}")
        vol = round(min(1.15, (10 ** ((-15.0 - lufs) / 20.0)) * 0.89), 3)
        bgm_tracks.append(
            {
                "src": rel,
                "startFrame": sf,
                "durationInFrames": ef - sf,
                "baseVolume": vol,
            }
        )

    sfx_specs = [
        ("sfx/gba_3d/sfx_gba_boot_startup.wav", 2, 145, 0.11),
        ("sfx/tech_hud_beep.wav", 1840, 30, 0.09),
        ("sfx/gba_3d/sfx_gba_cartridge_snap.wav", 4815, 35, 0.13),
        ("sfx/gba_3d/sfx_thps2_trick_chime.wav", 5540, 45, 0.12),
        ("sfx/gba_3d/sfx_gba_cartridge_snap.wav", 7295, 35, 0.13),
        ("sfx/tech_hud_beep.wav", 7970, 30, 0.09),
        ("sfx/gba_3d/sfx_rally_turbo_shift.wav", 9705, 75, 0.11),
        ("sfx/tech_hud_beep.wav", 10540, 30, 0.09),
        ("sfx/gba_3d/sfx_culling_radar_ping.wav", 12740, 50, 0.11),
        ("sfx/gba_3d/sfx_space_laser_pew.wav", 14760, 50, 0.10),
        ("sfx/gba_3d/sfx_outro_chime.wav", 17760, 90, 0.13),
    ]

    sfx_events = []
    for rel, sf, dur, vol in sfx_specs:
        if not (PUBLIC_DIR / rel).exists():
            raise FileNotFoundError(f"SFX ausente: {PUBLIC_DIR / rel}")
        sfx_events.append(
            {
                "src": rel,
                "startFrame": sf,
                "durationInFrames": dur,
                "volume": vol,
            }
        )

    return {"bgmTracks": bgm_tracks, "sfxEvents": sfx_events}


# ==============================================================================
# 2. CONSTRUÇÃO DOS 3 YOUTUBE SHORTS 9:16 (GBAShort01..03)
# ==============================================================================


def slice_and_build_short_audio(
    slices_1x: List[Tuple[float, float]],
    words_1x: List[Dict[str, Any]],
    out_mp3: Path,
) -> Tuple[float, List[Dict[str, Any]]]:
    """Fatia `narracao_mastered-aprimorado-v2.mp3` (1.0x), aplica 1.10x + limiter idêntico ao 16:9."""
    ffmpeg = get_bin("ffmpeg")
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    gap_1x_sec = 0.14

    short_words: List[Dict[str, Any]] = []
    cursor_paced = 0.0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        concat_inputs: List[Path] = []
        sil_wav = tmp / "silence_gap.wav"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                f"{gap_1x_sec:.3f}",
                str(sil_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Pequena margem inicial limpa (0.15s) para entrada confortável do Short
        lead_wav = tmp / "lead_sil.wav"
        lead_sec = 0.15
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                f"{lead_sec:.3f}",
                str(lead_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        concat_inputs.append(lead_wav)
        cursor_paced += lead_sec / SPEED_FACTOR

        for s_idx, (s_start, s_end) in enumerate(slices_1x):
            seg_wav = tmp / f"seg_{s_idx}.wav"
            dur = s_end - s_start
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-ss",
                    f"{s_start:.4f}",
                    "-t",
                    f"{dur:.4f}",
                    "-i",
                    str(VOICE_1X_MP3),
                    "-acodec",
                    "pcm_s16le",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(seg_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            actual_seg_1x = probe_duration(seg_wav)
            concat_inputs.append(seg_wav)

            for w in words_1x:
                mid = 0.5 * (w["start_1x"] + w["end_1x"])
                if s_start - 0.05 <= mid <= s_end + 0.05:
                    ws = max(0.0, (w["start_1x"] - s_start) / SPEED_FACTOR) + cursor_paced
                    we = max(ws + 0.06, (w["end_1x"] - s_start) / SPEED_FACTOR + cursor_paced)
                    short_words.append(
                        {
                            "word": w["word"],
                            "start_frame": int(round(ws * FPS)),
                            "end_frame": int(round(we * FPS)),
                        }
                    )

            cursor_paced += actual_seg_1x / SPEED_FACTOR
            if s_idx + 1 < len(slices_1x):
                concat_inputs.append(sil_wav)
                cursor_paced += gap_1x_sec / SPEED_FACTOR

        joined_wav = tmp / "joined.wav"
        concat_txt = tmp / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in concat_inputs) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c",
                "copy",
                str(joined_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Mesmo chain de 1.10x + gain/limiter limpo de narracao_mastered-aprimorado-v2 -> MP3
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(joined_wav),
                "-af",
                "atempo=1.10,volume=0.8dB,alimiter=limit=0.881,pan=stereo|c0=c0|c1=c0",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                str(out_mp3),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    final_dur = probe_duration(out_mp3)
    return final_dur, short_words


def build_short_scenes(
    total_frames: int,
    words: List[Dict[str, Any]],
    cues: List[Tuple[str, str, str | None, str]],
) -> List[Dict[str, Any]]:
    """Mapeia âncoras por palavra + scene_label limpo respeitando teto <= 120f em hf_diagram_*.mp4."""
    anchors: List[int] = [0]
    search_idx = 0
    for idx, (_mtype, _src, kw, _lbl) in enumerate(cues):
        if idx == 0 or not kw:
            continue
        target_low = kw.lower()
        found = None
        for wi in range(search_idx, len(words)):
            wlow = words[wi]["word"].lower().strip(",.!?:;")
            if target_low in wlow or wlow == target_low:
                found = max(anchors[-1] + 45, words[wi]["start_frame"] - 2)
                search_idx = wi + 1
                break
        if found is None:
            found = anchors[-1] + max(65, (total_frames - anchors[-1]) // max(1, (len(cues) - idx)))
        anchors.append(found)

    anchors.append(total_frames)
    # Garante monotonia e espaço mínimo de 60f por cena
    for i in range(1, len(anchors) - 1):
        rem = len(anchors) - 1 - i
        max_allowed = total_frames - rem * 60
        anchors[i] = max(anchors[i - 1] + 60, min(anchors[i], max_allowed))

    # Se alguma cena de hf_diagram_*.mp4 exceder MAX_HF_DIAGRAM_FRAMES (120f), empurra seu fim adiante
    for i, (mtype, rel_src, _kw, _lbl) in enumerate(cues):
        if rel_src.endswith(".mp4") and mtype == "image":
            dur = anchors[i + 1] - anchors[i]
            if dur > MAX_HF_DIAGRAM_FRAMES:
                anchors[i + 1] = anchors[i] + MAX_HF_DIAGRAM_FRAMES

    scenes: List[Dict[str, Any]] = []
    last_video_src = ""
    last_video_clip_frames = 0

    for i, (mtype, rel_src, _kw, scene_label) in enumerate(cues):
        sf, ef = anchors[i], anchors[i + 1]
        full = PUBLIC_DIR / rel_src
        if not full.exists():
            raise FileNotFoundError(f"Short asset ausente: {full}")

        if mtype == "video":
            clip_f = max(90, int(math.floor(probe_duration(full) * FPS)))
            bg_src = rel_src
            bg_f = clip_f
            last_video_src = rel_src
            last_video_clip_frames = clip_f
        else:
            clip_f = min(MAX_HF_DIAGRAM_FRAMES, int(math.floor(probe_duration(full) * FPS))) if rel_src.endswith(".mp4") else 150
            if rel_src.endswith(".mp4") and (ef - sf) > MAX_HF_DIAGRAM_FRAMES:
                raise RuntimeError(f"Short diagrama {rel_src} com duração {ef - sf}f > {MAX_HF_DIAGRAM_FRAMES}f")
            bg_src = last_video_src
            bg_f = last_video_clip_frames
            if not bg_src:
                for nxt_t, nxt_src, _, _ in cues[i + 1 :]:
                    if nxt_t == "video":
                        bg_src = nxt_src
                        bg_f = max(90, int(math.floor(probe_duration(PUBLIC_DIR / nxt_src) * FPS)))
                        break

        scenes.append(
            {
                "id": Path(rel_src).stem,
                "src": rel_src,
                "media_type": mtype,
                "background_video": bg_src,
                "background_clip_frames": bg_f,
                "clip_frames": clip_f,
                "start_frame": sf,
                "end_frame": ef,
                "scene_label": scene_label,
            }
        )

    assert scenes[0]["start_frame"] == 0 and scenes[-1]["end_frame"] == total_frames
    return scenes


def build_all_shorts(words_1x: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    specs = [
        {
            "id": "gba_short_01",
            "compositionId": "GBAShort01",
            "hook_title": "TONY HAWK A 60 FPS NO GBA?!",
            "audio_file": "shorts/gba_short_01.mp3",
            "bgm_file": "music/gba_3d/bgm_02_b5_thps2_skate_rock.mp3",
            "bgm_volume": 0.088,
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # Tomada contínua 100% íntegra de THPS2: "Em 2001... construído com polígonos calculados em tempo real pela CPU."
            "slices": [(135.40, 192.45)],
            "cues": [
                ("video", "broll/gba_3d/thps2_ps1_warehouse.mp4", None, "GAMEPLAY • PS1 ORIGINAL (2000)"),
                ("image", "broll/gba_3d/gba_console_2001.jpg", "portátil", "HARDWARE • GAME BOY ADVANCE"),
                ("video", "broll/gba_3d/thps2_gba_warehouse_start.mp4", "tarefa", "CONVERSÃO PORTÁTIL • 2001"),
                ("image", "broll/gba_3d/vicarious_visions_bala_brothers.jpg", "Vicarious", "GUHA & KARTHIK BALA • VICARIOUS VISIONS"),
                ("video", "broll/gba_3d/thps2_gba_school2_gameplay.mp4", "eletrônicos", "DESAFIO DE HARDWARE • 2001"),
                ("video", "broll/gba_3d/thps2_gba_combo_air.mp4", "polígonos", "DESAFIO • LIMITE DO ARM7"),
                ("image", "broll/gba_3d/hf_diagram_thps2_hybrid_mesh.mp4", "híbrido", "DIAGRAMA ANIMADO • SISTEMA HÍBRIDO"),
                ("video", "broll/gba_3d/thps2_gba_hangar_isometric.mp4", "isométrica", "CENÁRIO • 2D ISOMÉTRICO HD"),
                ("image", "broll/gba_3d/thps2_gba_cartridge.jpg", "skatista", "CARTUCHO • CONVERSÃO IMPOSSÍVEL"),
                ("video", "broll/gba_3d/thps2_gba_360_spin.mp4", "Tony", "ATLETA • MODELO 3D POLIGONAL"),
                ("video", "broll/gba_3d/thps2_gba_concrete_shadow.mp4", "calculados", "MOTOR • POLÍGONOS NA CPU"),
            ],
        },
        {
            "id": "gba_short_02",
            "compositionId": "GBAShort02",
            "hook_title": "30 FPS EM ASSEMBLY PURO NO GBA!",
            "audio_file": "shorts/gba_short_02.mp3",
            "bgm_file": "music/gba_3d/bgm_04_b3_vrally3_turbo_breakbeat.mp3",
            "bgm_volume": 0.084,
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # Tomada contínua 100% íntegra de V-Rally 3: "Fernando Velez e Guillaume Dubail... até o limite máximo do silício."
            "slices": [(331.30, 389.35)],
            "cues": [
                ("video", "broll/gba_3d/vrally3_gba_night_stage.mp4", None, "30 FPS REAIS • V-RALLY 3 (GBA)"),
                ("image", "broll/gba_3d/vddev_velez_dubail_duo.jpg", "Guillaume", "FERNANDO VELEZ & GUILLAUME DUBAIL"),
                ("video", "broll/gba_3d/vrally3_gba_rain_outside.mp4", "criaram", "LANÇAMENTO • V-RALLY 3 (2002)"),
                ("video", "broll/gba_3d/vrally3_gba_desert_hills.mp4", "poligonal", "PISTA • MALHA POLIGONAL 3D REAL"),
                ("video", "broll/gba_3d/vrally3_gba_snow_slopes.mp4", "curvas", "TERRENO • SUBIDAS E CURVAS 3D"),
                ("video", "broll/gba_3d/vrally3_gba_cockpit_wipers.mp4", "painel", "COCKPIT • LIMPADOR EM TEMPO REAL"),
                ("video", "broll/gba_3d/vrally3_gba_fast_dirt.mp4", "quadros", "FLUIDEZ • 30 QUADROS POR SEGUNDO"),
                ("video", "broll/gba_3d/vddev_guillaume_studio_clip.mp4", "Assembly", "VD-DEV • CÓDIGO EM ASSEMBLY PURO"),
                ("image", "broll/gba_3d/hf_diagram_gba_iwram_32kb.mp4", "IWRAM", "DIAGRAMA ANIMADO • IWRAM 32 KB"),
                ("video", "broll/gba_3d/vrally3_gba_30fps_cockpit.mp4", "ARM", "ARM7 • ZERO CICLOS DE ESPERA"),
                ("video", "broll/gba_3d/vrally3_gba_tarmac_bridge.mp4", "silício", "ENGENHARIA • NO LIMITE DO SILÍCIO"),
            ],
        },
        {
            "id": "gba_short_03",
            "compositionId": "GBAShort03",
            "hook_title": "A NINTENDO DUVIDOU DESSE JOGO!",
            "audio_file": "shorts/gba_short_03.mp3",
            "bgm_file": "music/gba_3d/bgm_06_b1_wing_commander_scifi_synth.mp3",
            "bgm_volume": 0.132,
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # Pausa natural limpa entre "dentro do cartucho." (509.25) e "E como a CPU ARM7..." (534.70)
            "slices": [(472.40, 509.25), (534.70, 552.10)],
            "cues": [
                ("video", "broll/gba_3d/wing_commander_gba_handheld.mp4", None, "ÁPICE 3D • WING COMMANDER (2003)"),
                ("image", "broll/gba_3d/wing_commander_gba_boxart.jpg", "Prophecy", "WING COMMANDER PROPHECY • GBA"),
                ("video", "broll/gba_3d/blue_roses_demo_airrace.mp4", "construído", "MOTOR • ENGINE BLUE ROSES"),
                ("image", "broll/gba_3d/raylight_founders_studio.jpg", "Raylight", "ESTÚDIO ITALIANO • RAYLIGHT GAMES"),
                ("video", "broll/gba_3d/blue_roses_demo_helicopter.mp4", "Nintendo", "DEMO TÉCNICA • FEIRAS DA NINTENDO"),
                ("video", "broll/gba_3d/wing_commander_gba_combat_01.mp4", "acreditar", "ZERO CHIPS EXTRAS NO CARTUCHO"),
                ("image", "broll/gba_3d/gba_cartridge_pcb.jpg", "acelerador", "HARDWARE • CARTUCHO GBA COMUM"),
                ("video", "broll/gba_3d/wing_commander_gba_combat_02.mp4", "ARM7", "ARQUITETURA • CPU ARM7TDMI"),
                ("image", "broll/gba_3d/gba_arm7_chip_closeup.jpg", "decimais", "SEM FPU • ZERO PONTO FLUTUANTE"),
                ("image", "broll/gba_3d/hf_diagram_gouraud_lut_rom.mp4", "seno", "DIAGRAMA ANIMADO • TABELAS LUT ROM"),
                ("video", "broll/gba_3d/wing_commander_gba_combat_03.mp4", "estáticas", "COMBATE 3D • TABELAS NA ROM"),
            ],
        },
    ]

    shorts_data: List[Dict[str, Any]] = []
    for sp in specs:
        out_mp3 = PUBLIC_DIR / sp["audio_file"]
        actual_dur, words = slice_and_build_short_audio(sp["slices"], words_1x, out_mp3)
        last_word_ef = words[-1]["end_frame"] if words else 0
        total_frames = max(math.ceil(actual_dur * FPS), last_word_ef) + 18
        dur_sec = total_frames / FPS
        if not (35.0 <= dur_sec <= 55.0):
            raise ValueError(f"Short {sp['id']} duração {dur_sec:.2f}s fora de [35..55]s")

        scenes = build_short_scenes(total_frames, words, sp["cues"])
        shorts_data.append(
            {
                "id": sp["id"],
                "compositionId": sp["compositionId"],
                "hook_title": sp["hook_title"],
                "cta_text": sp["cta_text"],
                "audio_file": sp["audio_file"],
                "bgm_file": sp["bgm_file"],
                "bgm_volume": sp["bgm_volume"],
                "audio_duration_sec": round(actual_dur, 3),
                "total_frames": total_frames,
                "duration_sec": round(dur_sec, 3),
                "scenes": scenes,
                "words": words,
            }
        )
        print(
            f"[Short {sp['compositionId']}] {sp['audio_file']} -> audio={actual_dur:.2f}s | "
            f"frames={total_frames} ({dur_sec:.2f}s) | words={len(words)} | scenes={len(scenes)}"
        )

    return shorts_data


def main() -> None:
    if not PACING_META_PATH.exists():
        raise FileNotFoundError(f"Não encontrado: {PACING_META_PATH}")
    if not VOICE_1X_MP3.exists():
        raise FileNotFoundError(f"Não encontrado: {VOICE_1X_MP3}")

    meta = json.loads(PACING_META_PATH.read_text(encoding="utf-8"))
    words_1x = load_clean_words_1x(meta)

    bg_clips = build_background_clips(meta)
    overlays = build_overlays_and_markers(meta)
    timeline = bg_clips + overlays

    total_frames = int(meta["total_frames"])
    video_meta = {
        "episodeCode": "ARQUIVO 16-BITS • EPISÓDIO #02",
        "mainTitle": "5 JOGOS QUE PROVARAM QUE O GBA CONSEGUIA RODAR 3D SEM HARDWARE DEDICADO",
        "consoleSpecs": "GBA • ARM7TDMI 16.78MHz • 256KB RAM • 96KB VRAM • 32KB IWRAM",
        "audioFile": "gba_3d_voiceover.mp3",
        "durationInSeconds": round(float(meta["final_duration_sec"]), 3),
        "durationInFrames": total_frames,
        "fps": FPS,
    }

    bgm_sfx = build_bgm_sfx(meta)
    shorts_data = build_all_shorts(words_1x)

    OUT_META_JSON.write_text(json.dumps(video_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_TIMELINE_JSON.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_BGM_SFX_JSON.write_text(json.dumps(bgm_sfx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_SHORTS_JSON.write_text(json.dumps(shorts_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Sanity checks globais
    bg_total = sum(c["durationInFrames"] for c in bg_clips)
    assert bg_total == total_frames, f"Background frame sum {bg_total} != {total_frames}"
    print(
        f"\n✅ Build GBA completo!"
        f"\n   Background clips: {len(bg_clips)} únicos cobrindo {bg_total} frames ({bg_total/FPS:.2f}s)"
        f"\n   Timeline total items: {len(timeline)}"
        f"\n   BGM tracks: {len(bgm_sfx['bgmTracks'])} | SFX events: {len(sfx_events_len := bgm_sfx['sfxEvents'])}"
        f"\n   Shorts: {len(shorts_data)} salvos em {OUT_SHORTS_JSON}"
    )


if __name__ == "__main__":
    main()
