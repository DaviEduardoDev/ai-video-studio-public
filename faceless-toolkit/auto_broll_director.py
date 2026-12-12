#!/usr/bin/env python3
"""
auto_broll_director.py — Diretor Audiovisual Inteligente (Claude Sonnet 4.5)
Canal: Bear Pixel / AI Video Studio

Funções:
  1. Analisa a narração em `voice_chapters.json` e a duração total da composição.
  2. Conecta ao Claude Sonnet 4.5 via OpenRouter com Prompt de Video-Essay de Alto Nível:
     - Alterna dinamicamente entre Cenas de Vídeo (gameplay, ação, mecânicas - 4s a 8s / 120 a 240 frames)
       e Imagens Estáticas Animadas (chips, placas, capas de jogos, revistas, diretores - 3s a 5s / 90 a 150 frames).
  3. Retorna JSON estruturado estrito com:
     media_type ("video" | "image"), search_query, start_frame, end_frame, camera_effect, caption_label, tech_card.
  4. Suporta download automático de imagens limpas (--download-images) via fetch_clean_image.py
     e download automático de clipes de vídeo (--download-videos / --download-all) via fetch_broll_clip.sh.

Uso:
  ./.venv/bin/python auto_broll_director.py --style BearPixelCountdown --download-images
  ./.venv/bin/python auto_broll_director.py --download-all
  ./.venv/bin/python auto_broll_director.py --no-ai
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
CAMERA_EFFECTS = ["zoom-in", "zoom-out", "pan-right", "pan-left"]


def sanitize_no_double_slash(val: Any) -> Any:
    """Remove qualquer ocorrência de '//' de textos visuais ou títulos."""
    if isinstance(val, str):
        if val.startswith("http://") or val.startswith("https://"):
            return val
        return re.sub(r"\s*//\s*", " • ", val).strip()
    if isinstance(val, dict):
        return {k: sanitize_no_double_slash(v) for k, v in val.items()}
    if isinstance(val, list):
        return [sanitize_no_double_slash(v) for v in val]
    return val


def load_env_file(env_path: Path):
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip("'\"")
            if key and key not in os.environ:
                os.environ[key] = val
    except Exception:
        pass


def get_exact_audio_duration_and_frames(remotion_dir: Path, fps: int = 30) -> Tuple[float, int]:
    """
    Mede a duração exata do arquivo de voz final (voiceover.wav / voiceover.mp3) via ffprobe.
    total_frames = ceil(duration_sec * 30) + 45 (1.5s de respiro final).
    """
    public_dir = remotion_dir / "public"
    candidates = [
        public_dir / "voiceover.wav",
        public_dir / "voiceover.mp3",
    ]
    audio_path = next((p for p in candidates if p.exists()), None)
    if not audio_path:
        print("[Aviso] Áudio voiceover não encontrado em public/. Usando 646.584s -> 19443 frames.")
        return 646.584, 19443

    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=8,
            check=True,
        )
        duration_sec = float(res.stdout.strip())
        total_frames = math.ceil(duration_sec * fps) + 45
        return round(duration_sec, 3), total_frames
    except Exception as e:
        print(f"[Aviso] Falha ao executar ffprobe no áudio ({e}). Usando 646.584s -> 19443 frames.")
        return 646.584, 19443


def get_video_file_duration_sec(video_path: Path) -> float:
    """Extrai a duração exata de um arquivo de vídeo via ffprobe para prevenção de travamento."""
    if not video_path.exists():
        return 10.0
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=True,
        )
        val = res.stdout.strip()
        return round(float(val), 3) if val else 10.0
    except Exception:
        return 10.0


def get_existing_broll_assets(broll_dir: Path) -> List[Dict[str, str]]:
    assets = []
    if not broll_dir.exists():
        return assets
    for f in sorted(broll_dir.iterdir()):
        if f.is_file():
            ext = f.suffix.lower()
            if ext in VIDEO_EXTS:
                assets.append({"file": f.name, "type": "video"})
            elif ext in IMAGE_EXTS:
                assets.append({"file": f.name, "type": "image"})
    return assets


def call_claude_director(
    api_key: str,
    model: str,
    composition_style: str,
    total_frames: int,
    fps: int,
    voice_chapters: List[Dict[str, Any]],
    existing_assets: List[Dict[str, str]],
) -> Optional[List[Dict[str, Any]]]:
    """Solicita ao Claude Sonnet 4.5 o roteiro visual cinematográfico alternando vídeo e imagem."""
    print(f"\n🎬 [Auto B-Roll Director] Convocando Claude Sonnet ({model}) via OpenRouter...")
    print(f"   -> Estilo: {composition_style} | Duração: {total_frames} frames ({round(total_frames / fps, 1)}s)")
    print(f"   -> Capítulos de Narração: {len(voice_chapters)} frases")
    print(f"   -> Assets existentes em public/broll/: {len(existing_assets)} arquivos")

    system_prompt = (
        "Você é um Diretor Audiovisual Sênior e Editor de Vídeo especialista no canal Bear Pixel (estilo video-essay refinado com Remotion).\n"
        "Sua missão é criar o roteiro de montagem visual completo do vídeo, intercalando estrategicamente VÍDEO (B-Roll de gameplay) e IMAGEM ESTÁTICA ANIMADA.\n\n"
        "Regras Fundamentais de Ritmo Visual e Alternância:\n"
        "1. media_type: 'video' (duração de 4s a 8s = 120 a 240 frames @ 30fps):\n"
        "   - Use sempre que a narração descrever ação, gameplay fluido, combate, chefes, exploração de mapas, mecânicas de jogo, gráficos 3D em movimento ou trilha sonora.\n"
        "   - A search_query para vídeo DEVE ser ESTRITAMENTE em INGLÊS e focada em gameplay real em ação sem comentários (ex: 'Asterix Obelix XXL GBA gameplay no commentary', 'Doom II GBA gameplay longplay', 'Ridge Racer Type 4 PS1 gameplay no commentary 60fps'). NUNCA use termos genéricos como 'video' ou títulos soltos.\n\n"
        "2. media_type: 'image' (duração de 3s a 5s = 90 a 150 frames @ 30fps):\n"
        "   - Use sempre que a narração citar:\n"
        "     * Lançamento de um jogo (buscar Box Art / Capa oficial limpa);\n"
        "     * Console ou arquitetura técnica (buscar foto de hardware, chip CPU/GPU, placa-mãe, PCB ou diagrama);\n"
        "     * Revistas clássicas da época (GamePro, EGM, SuperGamePower);\n"
        "     * Nome de diretor, criador ou programador lendário (Shigeru Miyamoto, Eiji Aonuma, Koji Kondo, Hironobu Sakaguchi).\n"
        "   - A search_query para imagem DEVE ser ESTRITAMENTE em INGLÊS e descrever OBJETOS VISUAIS CONCRETOS E TANGÍVEIS (ex: 'Golden Sun GBA official box art', 'Game Boy Advance motherboard PCB ARM7', 'V-Rally 3 GBA gameplay screenshot'). NUNCA use sentimentos, metáforas, abstrações ou frases poéticas da narração.\n\n"
        "3. Continuidade Absoluta:\n"
        "   - A timeline DEVE cobrir de 0 até exatamente totalFrames, sem lacunas.\n"
        "   - start_frame[0] = 0, e cada cena seguinte inicia onde a anterior terminou: start_frame[i] = end_frame[i-1].\n"
        "   - O último end_frame deve ser exatamente totalFrames.\n\n"
        "4. Priorize reusar os arquivos já disponíveis em 'availableAssets' se houver correspondência semântica clara; se não houver, crie um filename limpo e uma search_query detalhada.\n\n"
        "5. Para CADA cena, retorne estritamente o objeto com os seguintes campos:\n"
        "   - media_type: string ('video' ou 'image')\n"
        "   - search_query: string (query refinada de busca)\n"
        "   - filename: string (ex: 'ps1_cpu_mips_chip.jpg' para imagem ou 'ridge_racer_type4_gameplay.mp4' para vídeo)\n"
        "   - start_frame: int\n"
        "   - end_frame: int\n"
        "   - camera_effect: string ('zoom-in', 'zoom-out', 'pan-right' ou 'pan-left')\n"
        "   - caption_label: string (etiqueta elegante, ex: 'CPU MIPS R3000A • 33.8 MHz' ou 'Capa Oficial Japonesa (1997)')\n"
        "   - tech_card: string | null (opcional, resumo de specs ou detalhe técnico, ex: '32-BIT RISC • 2MB RAM' ou null)\n\n"
        "6. Retorne SOMENTE o JSON Array válido, sem introdução, sem markdown exterior ou texto explicativo adicional."
    )

    user_payload = {
        "style": composition_style,
        "totalFrames": total_frames,
        "fps": fps,
        "narrationChapters": voice_chapters,
        "availableAssets": existing_assets,
    }

    req_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Monte a timeline visual completa alternando vídeo e imagem:\n{json.dumps(user_payload, ensure_ascii=False, indent=2)}",
            },
        ],
        "temperature": 0.2,
        "max_tokens": 8192,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ai-video-studio",
        "X-Title": "Bear Pixel - Visual Director",
    }

    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(req_body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()

            if "```json" in content:
                content = content.split("```json", 1)[1].split("```", 1)[0].strip()
            elif "```" in content:
                content = content.split("```", 1)[1].split("```", 1)[0].strip()

            timeline = json.loads(content)
            if isinstance(timeline, list) and len(timeline) > 0:
                print(f"✨ [Auto B-Roll Director] Sucesso! Claude planejou {len(timeline)} cenas intercaladas.")
                return timeline
            return None
    except Exception as e:
        print(f"⚠️ [Auto B-Roll Director] Falha na chamada da OpenRouter: {e}")
        return None


def detect_gba_block_frames(remotion_dir: Path, total_frames: int, fps: int = 30) -> Dict[str, int]:
    """Retorna os frames de início dos 7 blocos (incluindo os 7 respiros de 66 frames em voz 1.10x)."""
    from prepare_gba_pacing import get_breather_timeline_windows
    windows = get_breather_timeline_windows()
    return {
        f"b{w['block']}_start": w["startFrame"]
        for w in windows
    }


def build_gba_neotrshow_timeline(
    broll_dir: Path,
    remotion_dir: Path,
    total_frames: int,
    fps: int = 30,
) -> List[Dict[str, Any]]:
    """
    Constrói a timeline documental NeoTRShow para voz 1.10x + 7 Respiros de Capítulo (2.2s / 66f):
      1. background: gameplay contínua (0 -> total_frames), ZERO repetição de .mp4, sem freeze/loop.
      2. breather: 7 interlúdios de capítulo (is_breather: true, 66 frames) com título centralizado e fundo blur.
      3. image_overlay: 12 fotos/capas tangíveis centralizadas sobre gameplay desfocada, ZERO repetição de .jpg.
      4. caption_overlay: legendas técnicas curtas (VT323) sem caixas, sem '//' e sem colisões.
      5. cta_overlay: banner final 16-bit de Like + Inscreva-se nos últimos 12 segundos do vídeo.
    """
    from prepare_gba_pacing import (
        BREATHER_FRAMES,
        INTRO_BUMPER_FRAMES,
        SPEED_FACTOR,
        get_breather_timeline_windows,
        get_intro_bumper_window,
        map_100x_time_to_final,
    )

    breathers = get_breather_timeline_windows()
    intro_win = get_intro_bumper_window()
    b1, b2, b3, b4, b5, b6, b7 = [w["startFrame"] for w in breathers]
    intro_start = intro_win["startFrame"]
    intro_end = intro_win["endFrame"]
    print(
        f"🎯 [Sync Blocos 1.10x + Respiros + Intro] B1:{b1} Intro:{intro_start}..{intro_end} "
        f"B2:{b2} B3:{b3} B4:{b4} B5:{b5} B6:{b6} B7:{b7} -> Total:{total_frames}"
    )

    def map_f(f_100x: int) -> int:
        return round(map_100x_time_to_final(f_100x / fps) * fps)

    def map_dur(d_100x: int, min_f: int = 90) -> int:
        return max(min_f, round(d_100x / SPEED_FACTOR))

    def span_clips(start_f: int, end_f: int, clip_specs: List[Tuple[str, float, str]]) -> List[Dict[str, Any]]:
        """Distribui um bloco [start_f, end_f) entre clipes únicos respeitando a duração real de cada .mp4."""
        target = end_f - start_f
        raw_weights = [w for _, w, _ in clip_specs]
        total_w = sum(raw_weights)
        alloc = [int(round(target * w / total_w)) for w in raw_weights]
        alloc[-1] += target - sum(alloc)

        max_caps = []
        for fname, _, _ in clip_specs:
            fpath = broll_dir / fname
            dur_s = get_video_file_duration_sec(fpath) if fpath.exists() else 20.0
            max_caps.append(max(30, int(dur_s * fps) - 8))

        for idx in range(len(alloc)):
            if alloc[idx] > max_caps[idx]:
                excess = alloc[idx] - max_caps[idx]
                alloc[idx] = max_caps[idx]
                for j in range(len(alloc)):
                    room = max_caps[j] - alloc[j]
                    if room > 0 and excess > 0:
                        give = min(room, excess)
                        alloc[j] += give
                        excess -= give
                if excess > 0:
                    raise RuntimeError(f"Clipes insuficientes no bloco [{start_f},{end_f}] para evitar repetição: falta {excess}f")

        out = []
        cur = start_f
        for (fname, _, motion), dur in zip(clip_specs, alloc):
            out.append({
                "fname": fname,
                "start": cur,
                "dur": dur,
                "motion": motion,
                "file_dur_sec": get_video_file_duration_sec(broll_dir / fname),
            })
            cur += dur
        return out

    bg_specs: List[Dict[str, Any]] = []
    # Bloco 1: Hook variado + Contexto de Hardware [b1, b2) (10 clipes únicos até a Vinheta 16-bit pós-"Playstation de bolso")
    bg_specs += span_clips(b1, b2, [
        ("01_hook_stuntman_gba.mp4", 220, "zoom-in"),
        ("01b_hook_vrally3_hill_gba.mp4", 160, "pan-right"),
        ("01c_hook_driver2_city_gba.mp4", 160, "zoom-out"),
        ("01e_hook_wing_space_gba.mp4", 160, "pan-left"),
        ("02c_intro_mariokart_gba.mp4", 510, "zoom-in"),
        ("02_intro_topgear_gba.mp4", 500, "pan-right"),
        ("03_intro_driv3r_gba.mp4", 490, "zoom-out"),
        ("02b_intro_payback_gba.mp4", 480, "pan-left"),
        ("01d_hook_asterix_battle_gba.mp4", 515, "zoom-in"),
        ("03b_intro_thps2_hangar_gba.mp4", 569, "pan-right"),
    ])
    # Bloco 2: #5 Tony Hawk's Pro Skater 2 (7 clipes únicos de fases distintas)
    bg_specs += span_clips(b2, b3, [
        ("04_tony_hawk_2_gameplay.mp4", 310, "zoom-in"),
        ("06_tony_hawk_warehouse_gameplay.mp4", 270, "pan-right"),
        ("04b_tony_hawk_school_gameplay.mp4", 385, "zoom-out"),
        ("05b_thps2_school_rails.mp4", 400, "pan-left"),
        ("05c_thps2_philly_rooftop.mp4", 395, "zoom-in"),
        ("06b_thps2_marseille_grind.mp4", 380, "pan-right"),
        ("06c_thps2_bullring_ramps.mp4", 374, "zoom-out"),
    ])
    # Bloco 3: #4 Driver 2 Advance (Tanner a pé exatamente durante "sair do automóvel")
    bg_specs += span_clips(b3, b4, [
        ("07_driver_2_chicago_gameplay.mp4", 310, "zoom-in"),
        ("07b_driver_2_pursuit_gameplay.mp4", 390, "pan-right"),
        ("08b_driver2_chicago_chase.mp4", 385, "zoom-out"),
        ("08c_driver2_onfoot_carjack.mp4", 340, "pan-left"),
        ("09_driver_2_havana_gameplay.mp4", 270, "zoom-in"),
        ("09b_driver2_onfoot_street.mp4", 356, "pan-right"),
        ("09d_driver2_bridges_drift.mp4", 340, "zoom-out"),
    ])
    # Bloco 4: #3 V-Rally 3 (Mode 7 + Subidas + Cockpit sincronizado à fala)
    bg_specs += span_clips(b4, b5, [
        ("10c_mode7_mariokart_sc.mp4", 415, "zoom-in"),
        ("10_v_rally_3_dirt_gameplay.mp4", 265, "pan-right"),
        ("12d_vrally3_dirt_uphill.mp4", 510, "zoom-out"),
        ("12_v_rally_3_cockpit_gameplay.mp4", 270, "pan-left"),
        ("12b_vrally3_cockpit_dashboard.mp4", 405, "zoom-in"),
        ("10b_v_rally_3_snow_gameplay.mp4", 376, "pan-right"),
    ])
    # Bloco 5: #2 Asterix & Obelix XXL
    bg_specs += span_clips(b5, b6, [
        ("13_asterix_xxl_combat_gameplay.mp4", 310, "zoom-in"),
        ("15_asterix_xxl_village_gameplay.mp4", 270, "pan-right"),
        ("14b_asterix_gaul_forest.mp4", 470, "zoom-out"),
        ("13b_asterix_xxl_forest_gameplay.mp4", 390, "pan-left"),
        ("15d_asterix_mountain_romans.mp4", 430, "zoom-in"),
        ("15c_asterix_greece_village.mp4", 434, "pan-right"),
    ])
    # Bloco 6: #1 Wing Commander Prophecy (Combate espacial puro, sem menus/diálogos)
    bg_specs += span_clips(b6, b7, [
        ("16_wing_commander_combat_gameplay.mp4", 560, "zoom-in"),
        ("17b_wc_asteroids_flyby.mp4", 440, "pan-right"),
        ("18_wing_commander_capital_ship.mp4", 265, "zoom-out"),
        ("17c_wc_space_station_approach.mp4", 420, "pan-left"),
        ("18b_wc_dogfight_red_target.mp4", 400, "zoom-in"),
        ("18c_wc_deep_space_combat.mp4", 345, "pan-right"),
        ("18d_wc_laser_intercept.mp4", 336, "zoom-out"),
    ])
    # Bloco 7: Conclusão (6 clipes inéditos de encerramento)
    bg_specs += span_clips(b7, total_frames, [
        ("18e_wc_cockpit_piranha.mp4", 405, "zoom-in"),
        ("19b_outro_thps2_ny.mp4", 370, "pan-right"),
        ("19e_outro_stuntman_desert.mp4", 365, "zoom-out"),
        ("19c_outro_vrally3_snow_red.mp4", 350, "pan-left"),
        ("19d_outro_asterix_egypt.mp4", 340, "zoom-in"),
        ("19f_outro_payback_city.mp4", 312, "zoom-out"),
    ])

    timeline: List[Dict[str, Any]] = []
    for seg in bg_specs:
        timeline.append({
            "src": f"broll/{seg['fname']}",
            "type": "video",
            "layer": "background",
            "media_type": "video",
            "filename": seg["fname"],
            "startFrame": seg["start"],
            "durationInFrames": seg["dur"],
            "start_frame": seg["start"],
            "end_frame": seg["start"] + seg["dur"],
            "motion": seg["motion"],
            "camera_effect": seg["motion"],
            "loop": False,
            "playback_rate": 1.0,
            "video_duration_sec": seg["file_dur_sec"],
            "total_frames": total_frames,
        })

    # 7 Respiros de Capítulo (2.2s = 66 frames a 30fps, título pixelizado centralizado + fundo blur)
    for w in breathers:
        timeline.append({
            "src": f"breather_{w['block']}",
            "type": "image",
            "layer": "breather",
            "is_breather": True,
            "breather_subtitle": w["subtitle"],
            "breather_title": w["title"],
            "startFrame": w["startFrame"],
            "durationInFrames": BREATHER_FRAMES,
            "start_frame": w["startFrame"],
            "end_frame": w["endFrame"],
            "motion": "none",
            "total_frames": total_frames,
        })

    # Vinheta oficial 16-bit do canal pós-abertura e pré-lista #05 (150 frames / 5.0s @ 30fps em pausa dedicada)
    timeline.append({
        "src": "bear_pixel_intro",
        "type": "intro",
        "layer": "intro_bumper",
        "is_intro_bumper": True,
        "startFrame": intro_start,
        "durationInFrames": INTRO_BUMPER_FRAMES,
        "start_frame": intro_start,
        "end_frame": intro_end,
        "motion": "none",
        "total_frames": total_frames,
    })

    # Imagens flutuantes estilo NeoTRShow mapeadas exatamente ao novo tempo 1.10x + respiros cumulativos
    image_specs_100x = [
        ("02_gba_console_hardware.jpg", 735, 120, "GAME BOY ADVANCE • LANÇADO EM 2001"),
        ("00_snes_console_hardware.jpg", 1100, 110, "PROJETADO PARA JOGOS 2D ESTILO SUPER NINTENDO"),
        ("03b_ps1_original_console.jpg", 1630, 115, "PLAYSTATION 1 • ARQUITETURA 3D DEDICADA"),
        ("03_ps1_gte_chip.jpg", 1795, 120, "PROCESSADOR GEOMÉTRICO GTE (PS1)"),
        ("01_gba_arm7tdmi_chip.jpg", 2195, 130, "CPU ARM7TDMI 32-BIT @ 16.78 MHz"),
        ("05_tony_hawk_2_boxart.jpg", 4180, 125, "VICARIOUS VISIONS • LANÇAMENTO 2001"),
        ("08_driver_2_cartridge.jpg", 7680, 125, "SENNARI INTERACTIVE • CARTUCHO DE APENAS 8 MB"),
        ("10a_super_mario_kart_mode7.jpg", 9515, 120, "TRUQUE DO MODO 7 • SUPER MARIO KART"),
        ("11_v_rally_3_boxart.jpg", 10220, 125, "VD-DEV • LANÇAMENTO 2002"),
        ("14_asterix_xxl_boxart.jpg", 12290, 130, "VD-DEV • AÇÃO EM 3ª PESSOA (2004)"),
        ("17_wing_commander_boxart.jpg", 14400, 130, "RAYLIGHT GAMES • ENGINE BLUE ROSES (2003)"),
        ("19_gba_console_sp_hardware.jpg", 17620, 130, "ENGENHARIA DE SOFTWARE EM BAIXO NÍVEL"),
    ]
    for fname, sf_100x, dur_100x, cap in image_specs_100x:
        sf = map_f(sf_100x)
        dur = map_dur(dur_100x, 95)
        timeline.append({
            "src": f"broll/{fname}",
            "type": "image",
            "layer": "image_overlay",
            "media_type": "image",
            "filename": fname,
            "startFrame": sf,
            "durationInFrames": dur,
            "start_frame": sf,
            "end_frame": sf + dur,
            "motion": "zoom-in",
            "total_frames": total_frames,
        })
        timeline.append({
            "src": f"cap_{sf}",
            "type": "image",
            "layer": "caption_overlay",
            "caption_label": cap,
            "caption_font": "VT323",
            "startFrame": sf,
            "durationInFrames": dur,
            "start_frame": sf,
            "end_frame": sf + dur,
            "motion": "none",
            "total_frames": total_frames,
        })

    # Legendas conceituais puras (ZERO imagens abstratas, ZERO '//', ZERO colisão com CTA/Respiros)
    concept_captions_100x = [
        (1285, 130, "GARGALO DE HARDWARE: ZERO GPU 3D DEDICADA"),
        (2455, 190, "APENAS 256 KB DE RAM • 96 KB DE VRAM"),
        (3305, 155, "RENDERIZAÇÃO 100% POR SOFTWARE NA CPU"),
        (5195, 195, "CENÁRIO 2D ISOMÉTRICO + SKATISTA 3D"),
        (5925, 185, "MALHA DE COLISÃO 3D INVISÍVEL"),
        (8445, 210, "PAINTER'S ALGORITHM (SEM Z-BUFFER)"),
        (8920, 180, "MATEMÁTICA DE PONTO FIXO NO ASFALTO"),
        (10645, 265, "VISÃO DO PAINEL • 30 FPS CONSTANTES"),
        (11045, 275, "ROTINAS EM ASSEMBLY • 32 KB DE IWRAM"),
        (13120, 130, "+10 SOLDADOS ROMANOS SIMULTÂNEOS"),
        (13405, 355, "FRUSTUM CULLING AGRESSIVO • TELA 240x160"),
        (15640, 280, "GOURAUD SHADING POR SOFTWARE"),
        (16360, 260, "TABELAS LUT DE SENO E COSSENO NA ROM"),
    ]
    for sf_100x, dur_100x, text in concept_captions_100x:
        sf = map_f(sf_100x)
        dur = map_dur(dur_100x, 90)
        timeline.append({
            "src": f"concept_{sf}",
            "type": "image",
            "layer": "caption_overlay",
            "caption_label": text,
            "caption_font": "VT323",
            "startFrame": sf,
            "durationInFrames": dur,
            "start_frame": sf,
            "end_frame": sf + dur,
            "motion": "none",
            "total_frames": total_frames,
        })

    # CTA Final em Pixel Art 16-bit nos últimos 11.5 segundos (~345 frames) na Conclusão
    cta_start = max(b7 + BREATHER_FRAMES + 180, total_frames - 348)
    cta_dur = max(180, (total_frames - 12) - cta_start)
    timeline.append({
        "src": "retro_cta_overlay",
        "type": "image",
        "layer": "cta_overlay",
        "startFrame": cta_start,
        "durationInFrames": cta_dur,
        "start_frame": cta_start,
        "end_frame": cta_start + cta_dur,
        "motion": "none",
        "total_frames": total_frames,
    })

    timeline = sanitize_no_double_slash(timeline)
    assert_valid_neotrshow_timeline(timeline, broll_dir, total_frames, fps=fps)
    return timeline


def assert_valid_neotrshow_timeline(
    timeline: List[Dict[str, Any]],
    broll_dir: Path,
    total_frames: int,
    fps: int = 30,
) -> None:
    """Garante zero repetições, zero '//', zero buracos no fundo, 7 respiros válidos e zero colisões."""
    bg = sorted([x for x in timeline if x.get("layer") == "background"], key=lambda x: x["startFrame"])
    imgs = [x for x in timeline if x.get("layer") == "image_overlay"]
    breathers = [x for x in timeline if x.get("layer") == "breather" or x.get("is_breather")]
    intro_bumpers = [x for x in timeline if x.get("layer") == "intro_bumper" or x.get("is_intro_bumper")]
    ranks = [x for x in timeline if x.get("layer") == "rank_title"]
    caps = [x for x in timeline if x.get("layer") == "caption_overlay"]
    ctas = [x for x in timeline if x.get("layer") == "cta_overlay"]

    assert bg and bg[0]["startFrame"] == 0, "Background deve iniciar em frame 0"
    assert bg[-1]["end_frame"] == total_frames, f"Background deve terminar em {total_frames}, terminou em {bg[-1]['end_frame']}"
    assert len(breathers) == 7, f"Esperados 7 respiros de capítulo, encontrados {len(breathers)}"
    from prepare_gba_pacing import BREATHER_FRAMES as EXPECTED_BR_F, INTRO_BUMPER_FRAMES as EXPECTED_INTRO_F
    for br in breathers:
        assert br["durationInFrames"] == EXPECTED_BR_F, f"Respiro deve ter {EXPECTED_BR_F} frames, tinha {br['durationInFrames']}"
        assert "//" not in (br.get("breather_title", "") + br.get("breather_subtitle", "")), "Proibido '//' em respiro"
    assert len(intro_bumpers) == 1, f"Esperada 1 vinheta BearPixelIntro pré-ranking, encontradas {len(intro_bumpers)}"
    assert intro_bumpers[0]["durationInFrames"] == EXPECTED_INTRO_F, (
        f"Intro bumper deve ter {EXPECTED_INTRO_F} frames, tinha {intro_bumpers[0]['durationInFrames']}"
    )

    def assert_no_double_slash(obj: Any, path: str = "") -> None:
        if isinstance(obj, str):
            assert "//" not in obj, f"String proibida '//' detectada em {path}: {obj!r}"
        elif isinstance(obj, dict):
            for k, v in obj.items():
                assert_no_double_slash(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                assert_no_double_slash(v, f"{path}[{idx}]")

    assert_no_double_slash(timeline, "timeline")

    seen_mp4 = set()
    for i, c in enumerate(bg):
        fname = c["filename"]
        assert fname not in seen_mp4, f"Vídeo repetido proibido: {fname}"
        seen_mp4.add(fname)
        fpath = broll_dir / fname
        assert fpath.exists(), f"Vídeo ausente em disco: {fpath}"
        real_dur_f = int(get_video_file_duration_sec(fpath) * fps)
        assert c["durationInFrames"] <= real_dur_f, f"Cena {fname} ({c['durationInFrames']}f) excede clipe ({real_dur_f}f)"
        if i > 0:
            assert bg[i - 1]["end_frame"] == c["startFrame"], f"Gap/overlap entre {bg[i-1]['filename']} e {fname}"

    seen_img = set()
    for im in imgs:
        fname = im["filename"]
        assert fname not in seen_img, f"Imagem repetida proibida: {fname}"
        seen_img.add(fname)
        assert (broll_dir / fname).exists(), f"Imagem ausente em disco: {fname}"

    text_events = [
        (x["startFrame"], x["startFrame"] + x["durationInFrames"], x.get("breather_title") or x.get("game_title") or x.get("caption_label") or x.get("layer"))
        for x in (breathers + intro_bumpers + ranks + caps + ctas)
    ]
    text_events.sort()
    for i in range(1, len(text_events)):
        prev_s, prev_e, prev_t = text_events[i - 1]
        cur_s, cur_e, cur_t = text_events[i]
        assert cur_s >= prev_e, f"Colisão de texto/HUD detectada: '{prev_t}' [{prev_s},{prev_e}) vs '{cur_t}' [{cur_s},{cur_e})"


def run_rule_based_director(
    existing_assets: List[Dict[str, str]],
    voice_chapters: List[Dict[str, Any]],
    total_frames: int,
    fps: int,
) -> List[Dict[str, Any]]:
    """Modo Determinístico de Alta Precisão: Gera timeline NeoTRShow com sincronia palavra-a-palavra."""
    print("⚙️ [Director] Gerando timeline NeoTRShow com 0 repetições e sincronia exata por palavra...")

    is_gba_theme = any(
        "game boy" in c.get("text", "").lower() or "gba" in c.get("text", "").lower() or "tony hawk" in c.get("text", "").lower()
        for c in voice_chapters
    )

    project_root = Path(__file__).resolve().parent.parent
    remotion_dir = project_root / "remotion-studio"
    broll_dir = remotion_dir / "public/broll"

    if is_gba_theme:
        return build_gba_neotrshow_timeline(
            broll_dir=broll_dir,
            remotion_dir=remotion_dir,
            total_frames=total_frames,
            fps=fps,
        )

    videos = [a["file"] for a in existing_assets if a["type"] == "video"]
    all_files = videos or [a["file"] for a in existing_assets]
    if not all_files:
        return []

    target_shot = 180
    num_shots = min(len(all_files), max(1, round(total_frames / target_shot)))
    shot_len = total_frames // num_shots
    current_frame = 0
    timeline = []

    for i in range(num_shots):
        fname = all_files[i]
        m_type = "video" if Path(fname).suffix.lower() in VIDEO_EXTS else "image"
        dur = (total_frames - current_frame) if i == num_shots - 1 else shot_len
        end_f = current_frame + dur

        timeline.append({
            "src": f"broll/{fname}",
            "type": m_type,
            "layer": "background" if m_type == "video" else "image_overlay",
            "media_type": m_type,
            "filename": fname,
            "startFrame": current_frame,
            "durationInFrames": dur,
            "start_frame": current_frame,
            "end_frame": end_f,
            "motion": CAMERA_EFFECTS[i % len(CAMERA_EFFECTS)],
            "camera_effect": CAMERA_EFFECTS[i % len(CAMERA_EFFECTS)],
            "total_frames": total_frames,
        })
        current_frame = end_f

    return timeline


def ensure_standard_cta_overlay(
    timeline: List[Dict[str, Any]],
    total_frames: int,
    composition_style: str = "BearPixelCountdown",
) -> List[Dict[str, Any]]:
    """
    Garante a presença do padrão final <RetroCTAOverlay /> (últimos ~11.2s)
    em toda timeline gerada para composições da família BearPixel.
    """
    if not timeline or total_frames < 420:
        return timeline
    if not str(composition_style).startswith("BearPixel"):
        return timeline
    if any(item.get("layer") == "cta_overlay" for item in timeline):
        return timeline

    cta_start = max(120, total_frames - 348)
    cta_dur = max(180, (total_frames - 12) - cta_start)
    return [
        *timeline,
        {
            "src": "retro_cta_overlay",
            "type": "image",
            "layer": "cta_overlay",
            "startFrame": cta_start,
            "durationInFrames": cta_dur,
            "start_frame": cta_start,
            "end_frame": cta_start + cta_dur,
            "motion": "none",
            "total_frames": total_frames,
        },
    ]


def normalize_timeline_for_remotion(
    raw_timeline: List[Dict[str, Any]],
    broll_dir: Path,
    total_frames: int,
    fps: int = 30,
    composition_style: str = "BearPixelCountdown",
) -> List[Dict[str, Any]]:
    """
    Preserva timelines multicamada NeoTRShow intactas, garante normalização em timelines legadas
    e anexa o CTA retrô padrão no encerramento das composições BearPixel.
    """
    if not raw_timeline:
        return []

    if any("layer" in item for item in raw_timeline):
        return sanitize_no_double_slash(
            ensure_standard_cta_overlay(raw_timeline, total_frames, composition_style)
        )

    normalized = []
    current_cursor = 0

    for idx, item in enumerate(raw_timeline):
        fname = item.get("filename") or Path(item.get("src", "")).name
        m_type = item.get("media_type") or item.get("type") or ("image" if Path(fname).suffix.lower() in IMAGE_EXTS else "video")

        sf = current_cursor
        req_dur = int(item.get("durationInFrames") or (item.get("end_frame", sf + 180) - item.get("start_frame", sf)))
        if idx == len(raw_timeline) - 1:
            dur = max(30, total_frames - sf)
        else:
            dur = max(30, req_dur)
        ef = sf + dur

        camera_effect = item.get("camera_effect") or item.get("motion") or CAMERA_EFFECTS[idx % len(CAMERA_EFFECTS)]
        loop = item.get("loop", False)
        playback_rate = item.get("playback_rate", 1.0)
        video_dur_sec = item.get("video_duration_sec")

        if m_type == "video":
            fpath = broll_dir / fname
            dur_file = get_video_file_duration_sec(fpath)
            video_dur_sec = dur_file
            if dur > int(dur_file * fps):
                loop = True
                playback_rate = 1.0

        entry = {
            "src": f"broll/{fname}",
            "type": m_type,
            "layer": "background" if m_type == "video" else "image_overlay",
            "media_type": m_type,
            "filename": fname,
            "startFrame": sf,
            "durationInFrames": dur,
            "start_frame": sf,
            "end_frame": ef,
            "motion": camera_effect,
            "camera_effect": camera_effect,
            "loop": loop,
            "playback_rate": playback_rate,
            "total_frames": total_frames,
        }
        if video_dur_sec is not None:
            entry["video_duration_sec"] = video_dur_sec
        normalized.append(entry)

        current_cursor = ef
        if current_cursor >= total_frames:
            break

    return sanitize_no_double_slash(
        ensure_standard_cta_overlay(normalized, total_frames, composition_style)
    )


def auto_download_missing_images(timeline: List[Dict[str, Any]], broll_dir: Path):
    """Baixa automaticamente imagens limpas que ainda não existem em public/broll/."""
    from fetch_clean_image import fetch_clean_image

    print("\n📦 [Auto B-Roll Director] Verificando imagens necessárias no disco...")
    images_to_fetch = [item for item in timeline if item.get("media_type") == "image"]

    for item in images_to_fetch:
        fname = item["filename"]
        target_path = broll_dir / fname
        if not target_path.exists():
            query = item.get("search_query") or item.get("caption_label") or Path(fname).stem.replace("_", " ")
            print(f"  -> Baixando imagem ausente: '{fname}' (Query: '{query}')")
            try:
                res = fetch_clean_image(
                    query=query,
                    output_filename=fname,
                    min_dim=600,
                    force=False,
                    broll_dir=broll_dir,
                )
                if res is None:
                    fallback_q = re.sub(r"\b(pcb|rom|chip|motherboard|hardware)\b", "", query, flags=re.IGNORECASE).strip()
                    if fallback_q and fallback_q != query:
                        print(f"  -> Tentando query simplificada: '{fallback_q}'")
                        fetch_clean_image(
                            query=fallback_q,
                            output_filename=fname,
                            min_dim=400,
                            force=False,
                            broll_dir=broll_dir,
                        )
            except Exception as e:
                print(f"  ⚠️ Falha ao baixar imagem '{fname}': {e}")
        else:
            print(f"  ✓ Imagem já disponível: {fname}")


def auto_download_missing_videos(timeline: List[Dict[str, Any]], broll_dir: Path, toolkit_dir: Path):
    """Baixa clipes de vídeo ausentes via smart_video_picker.py e fetch_broll_clip.sh com blindagem visual."""
    fetch_script = toolkit_dir / "fetch_broll_clip.sh"
    picker_script = toolkit_dir / "smart_video_picker.py"
    if not fetch_script.exists():
        print(f"⚠️ Script {fetch_script} não encontrado para download de vídeos.")
        return

    print("\n📦 [Auto B-Roll Director] Verificando vídeos de gameplay necessários no disco...")
    videos_to_fetch = [item for item in timeline if item.get("media_type") == "video"]

    for item in videos_to_fetch:
        fname = item["filename"]
        target_path = broll_dir / fname
        if not target_path.exists():
            query = item.get("search_query") or item.get("caption_label") or Path(fname).stem.replace("_", " ")
            dur_sec = max(5, round(item.get("durationInFrames", 180) / 30))

            print(f"\n🎬 [Auto B-Roll] Processando vídeo ausente: '{fname}' (Query: '{query}' | {dur_sec}s)")

            pick = None
            if picker_script.exists():
                try:
                    from smart_video_picker import smart_pick_video
                    pick = smart_pick_video(query=query, duration_sec=dur_sec)
                except Exception as e:
                    print(f"  ⚠️ Falha ao executar Smart Video Picker: {e}")

            if pick and pick.get("status") in ("ok", "fallback"):
                target_url = pick["url"]
                start_str = pick["start_str"]
                end_str = pick["end_str"]
                print(f"  ✨ Momento aprovado pelo Juiz Visual: {start_str} até {end_str} ({pick.get('reason')})")
                cmd = [
                    str(fetch_script),
                    target_url,
                    start_str,
                    end_str,
                    fname,
                ]
            else:
                start_str = "02:15"
                end_sec = 135 + dur_sec
                end_str = f"{end_sec // 60:02d}:{end_sec % 60:02d}"
                cmd = [
                    str(fetch_script),
                    f"ytsearch1:{query}",
                    start_str,
                    end_str,
                    fname,
                ]

            try:
                subprocess.run(cmd, check=True)
            except Exception as e:
                print(f"  ⚠️ Falha ao baixar vídeo '{fname}': {e}")
        else:
            print(f"  ✓ Vídeo já disponível: {fname}")


def main():
    parser = argparse.ArgumentParser(description="Auto B-Roll Director para o Bear Pixel")
    parser.add_argument("--style", default="BearPixelCountdown", help="Estilo da composição (BearPixelCountdown, BearPixelZelda, etc.)")
    parser.add_argument("--no-ai", action="store_true", help="Ignora a API e usa o fallback por regras")
    parser.add_argument("--download-images", action="store_true", help="Baixa automaticamente imagens que faltarem na pasta public/broll/")
    parser.add_argument("--download-videos", action="store_true", help="Baixa automaticamente vídeos de gameplay que faltarem")
    parser.add_argument("--download-all", action="store_true", help="Baixa imagens e vídeos ausentes")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    remotion_dir = project_root / "remotion-studio"
    toolkit_dir = project_root / "faceless-toolkit"
    broll_dir = remotion_dir / "public/broll"
    broll_dir.mkdir(parents=True, exist_ok=True)

    load_env_file(project_root / ".env")
    load_env_file(toolkit_dir / ".env")

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    model = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()

    meta_file = remotion_dir / "src/video-meta.json"
    chapters_file = remotion_dir / "src/voice_chapters.json"
    out_timeline = remotion_dir / "src/broll-timeline.json"

    # Mede a duração exata do áudio voiceover via ffprobe e atualiza video-meta.json
    fps = 30
    exact_dur_sec, total_frames = get_exact_audio_duration_and_frames(remotion_dir, fps=fps)
    meta = {
        "durationInSeconds": exact_dur_sec,
        "durationInFrames": total_frames,
        "fps": fps,
    }
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"🎙️ [Áudio] Duração exata: {exact_dur_sec}s -> {total_frames} frames ({round(total_frames/fps, 1)}s com 1.5s de respiro)")

    voice_chapters = []
    if chapters_file.exists():
        voice_chapters = json.loads(chapters_file.read_text(encoding="utf-8"))
    else:
        srt_file = toolkit_dir / "assets/voiceover.srt"
        if srt_file.exists():
            from transcribe import parse_srt_to_chapters
            voice_chapters = parse_srt_to_chapters(srt_file.read_text(encoding="utf-8"), fps=fps)

    existing_assets = get_existing_broll_assets(broll_dir)

    has_valid_key = bool(api_key and api_key != "COLE_SUA_CHAVE_AQUI")
    raw_timeline = None

    if has_valid_key and not args.no_ai:
        raw_timeline = call_claude_director(
            api_key=api_key,
            model=model,
            composition_style=args.style,
            total_frames=total_frames,
            fps=fps,
            voice_chapters=voice_chapters,
            existing_assets=existing_assets,
        )

    if not raw_timeline:
        raw_timeline = run_rule_based_director(
            existing_assets=existing_assets,
            voice_chapters=voice_chapters,
            total_frames=total_frames,
            fps=fps,
        )

    final_timeline = normalize_timeline_for_remotion(
        raw_timeline=raw_timeline,
        broll_dir=broll_dir,
        total_frames=total_frames,
        fps=fps,
        composition_style=args.style,
    )

    if args.download_images or args.download_all:
        auto_download_missing_images(final_timeline, broll_dir)

    if args.download_videos or args.download_all:
        auto_download_missing_videos(final_timeline, broll_dir, toolkit_dir)

    final_timeline = sanitize_no_double_slash(final_timeline)
    serialized = json.dumps(final_timeline, ensure_ascii=False, indent=2)
    out_timeline.write_text(serialized, encoding="utf-8")
    (remotion_dir / "public/broll-timeline.json").write_text(serialized, encoding="utf-8")
    print(f"\n🎉 Timeline salva com sucesso em: {out_timeline}")
    bg_cnt = sum(1 for c in final_timeline if c.get("layer", "background") == "background")
    br_cnt = sum(1 for c in final_timeline if c.get("layer") == "breather" or c.get("is_breather"))
    ib_cnt = sum(1 for c in final_timeline if c.get("layer") == "intro_bumper" or c.get("is_intro_bumper"))
    img_cnt = sum(1 for c in final_timeline if c.get("layer") == "image_overlay" or c.get("media_type") == "image")
    cap_cnt = sum(1 for c in final_timeline if c.get("layer") == "caption_overlay")
    cta_cnt = sum(1 for c in final_timeline if c.get("layer") == "cta_overlay")
    print(
        f"   Total de entradas: {len(final_timeline)} | Vídeos fundo: {bg_cnt} | Respiros: {br_cnt} | Intro: {ib_cnt} | "
        f"Imagens NeoTRShow: {img_cnt} | Legendas: {cap_cnt} | CTA: {cta_cnt}"
    )


if __name__ == "__main__":
    main()
