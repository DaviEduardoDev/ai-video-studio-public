#!/usr/bin/env python3
"""
Curadoria e preparação de 3 YouTube Shorts verticais (9:16, 1080x1920 @ 30fps)
a partir do projeto de The Legend of Zelda: Ocarina of Time (Bear Pixel BR).

Etapas executadas:
  1. Garante extração limpa (sem barras pretas 4:3 nem watermarks do master 16:9)
     dos clipes de gameplay e imagens técnicas de Ocarina of Time em
     `remotion-studio/public/broll/zelda_oot/`.
  2. Corrige termos técnicos/nomes próprios na transcrição Faster-Whisper da locução
     `narracao_cortada_natural-aprimorado-v2.mp3` mantendo timestamps exatos palavra-a-palavra.
  3. Consulta `anthropic/claude-sonnet-4.5` via OpenRouter API para selecionar os 3
     ganchos autossuficientes (35s–55s em frases completas) e montar a timeline
     contínua de cenas sem repetição por Short.
  4. Recorta os áudios `remotion-studio/public/shorts/zelda_short_01..03.mp3` via
     FFmpeg (`atempo=1.08` quando adequado dentro da janela 35–55s), mede com
     `ffprobe` (`total_frames = ceil(duration * 30) + 30`) e grava
     `remotion-studio/src/zelda-shorts-data.json`.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
REMOTION_DIR = REPO_ROOT / "remotion-studio"

VOICE_AUDIO = TOOLKIT_DIR / "recordings/ocarina_of_time_64/narracao_cortada_natural-aprimorado-v2.mp3"
CAPTIONS_JSON = TOOLKIT_DIR / "recordings/ocarina_of_time_64/narracao_cortada_natural-aprimorado-v2.captions.json"
CHAPTERS_JSON = TOOLKIT_DIR / "recordings/ocarina_of_time_64/voice_chapters.json"
MASTER_VIDEO = REMOTION_DIR / "out/zelda-ocarina-of-time-64.mp4"

OUT_BROLL_DIR = REMOTION_DIR / "public/broll/zelda_oot"
OUT_SHORTS_AUDIO_DIR = REMOTION_DIR / "public/shorts"
OUT_SHORTS_DATA = REMOTION_DIR / "src/zelda-shorts-data.json"

FPS = 30
VOICE_SPEED_IN_MASTER = 1.10
PAUSE_AFTER_TITLE_FRAMES = 164

# Mapeamento fiel das cenas de BearPixelZelda.tsx para extrair clipes e imagens limpas
# Formato: (id, media_type, base_start_frame, base_next_frame, aspect, description)
ZELDA_MASTER_SCENES: list[tuple[str, str, int, int, str, str]] = [
    ("01a_ffvii_cds", "video", 0, 187, "16:9", "Caixa Final Fantasy VII com múltiplos CDs no PS1"),
    ("01b_oot_title_screen", "video", 187, 450, "16:9", "Tela título icônica de Zelda Ocarina of Time no N64"),
    ("02_locadora_anos_90", "video", 450, 853, "16:9", "Locadora de videogames anos 90 e prateleiras"),
    ("03a_cartucho_dourado", "video", 853, 1170, "16:9", "Cartucho dourado especial de Zelda Ocarina of Time N64"),
    ("03b_cartucho_console", "video", 1170, 1497, "16:9", "Inserindo cartucho no console Nintendo 64 e TV de tubo"),
    ("04_link_hyrule_field", "video", 1497, 2070, "4:3", "Gameplay: Link saindo da Floresta Kokiri entrando em Hyrule Field"),
    ("05a_analogico_n64", "video", 2070, 2340, "16:9", "Controle Nintendo 64 em close na alavanca analógica"),
    ("05c_gameplay_kokiri", "video", 2520, 2851, "4:3", "Gameplay: Link andando, correndo e conversando na Floresta Kokiri"),
    ("06_camera_tomb_raider", "video", 2851, 3300, "4:3", "Gameplay comparativo de câmera 3D rígida em Tomb Raider 1996"),
    ("07_mira_z_stalfos", "video", 3300, 4048, "4:3", "Gameplay: Fada Navi e Mira Z em combate contra Stalfos"),
    ("08_link_epona_sunset", "video", 4048, 4439, "4:3", "Gameplay: Link cavalgando com a égua Epona ao entardecer"),
    ("09a_placa_cartucho", "image", 4439, 4749, "16:9", "Placa de circuito interna e chip ROM do cartucho N64"),
    ("09b_smartphone_camera", "image", 4749, 5010, "16:9", "Câmera de smartphone moderno 48MP (1 foto ~ 45 MB)"),
    ("09c_chart_32mb", "image", 5010, 5280, "16:9", "Gráfico comparativo: Foto de celular (45MB) vs Cartucho N64 (32MB)"),
    ("09d_dev_cartridge", "image", 5280, 5463, "16:9", "Cartucho oficial MASK ROM de 256 Mbit (32 MB)"),
    ("10a_ffvii_cds_contraste", "image", 5463, 5760, "16:9", "Múltiplos CDs do PlayStation (650 MB por disco) para áudio gravado"),
    ("10b_cartucho_audio_limite", "video", 5760, 6042, "16:9", "Cartucho N64 demonstrando limite severo de espaço para áudio"),
    ("11a_koji_kondo", "image", 6042, 6265, "16:9", "Retrato do compositor Koji Kondo na Nintendo"),
    ("11b_roland_sc88_midi", "image", 6265, 6544, "16:9", "Sintetizador Roland Sound Canvas SC-88 Pro usado em MIDI anos 90"),
    ("11c_midi_piano_roll", "video", 6544, 6810, "16:9", "Partitura digital MIDI executando notas musicais em tempo real"),
    ("11d_battle_combat_adaptive", "video", 6810, 6982, "4:3", "Gameplay: combate dinâmico com transição adaptativa da música"),
    ("12a_rcp_motherboard_4kb", "image", 6982, 7342, "16:9", "Chip gráfico SGI Reality Coprocessor (RCP) com cache de apenas 4 KB"),
    ("12b_wireframe_hyrule", "video", 7342, 7617, "4:3", "Malha wireframe 3D e geometria de polígonos em Hyrule"),
    ("13_market_town_2d", "video", 7617, 7929, "4:3", "Gameplay: Praça do Castelo (Market Town) com cenário 2D pré-renderizado"),
    ("14a_hyrule_fog_still", "image", 7929, 8240, "4:3", "Hyrule Field destacando transição de cor nos vértices dos polígonos"),
    ("14b_hyrule_fog_motion", "video", 8240, 8560, "4:3", "Gameplay: Névoa no horizonte em Hyrule Field (distance culling)"),
    ("15a_master_sword", "video", 8560, 8900, "4:3", "Gameplay: Link sacando a Master Sword no Templo do Tempo"),
    ("15b_lon_lon_ranch", "video", 8900, 9214, "4:3", "Gameplay: Encerramento em Lon Lon Ranch"),
]

# Assets curados manualmente (baixados/cortados sem bordas nem marcas d'água)
EXTERNAL_CURATED_ASSETS: list[tuple[str, str, str, str]] = [
    ("ps1_console_open", "image", "ps1_console_open.jpg", "Console PlayStation 1 clássico com tampa de CD aberta"),
    ("ffviii_ps1_4cds", "image", "ffviii_ps1_4cds.jpg", "Caixa de PlayStation 1 Final Fantasy VIII edição 4 CDs"),
    ("03a_cartucho_gold_closeup", "video", "03a_cartucho_gold_closeup.mp4", "Close no cartucho dourado de Zelda Ocarina of Time N64"),
    ("ps1_ff8_fmv_clean", "video", "ps1_ff8_fmv_clean.mp4", "Cutscene FMV clássica de PlayStation 1 (Final Fantasy VIII)"),
    ("new_oot_deku_tree", "video", "new_oot_deku_tree.mp4", "Gameplay N64 mostrando texturas espelhadas na Grande Árvore Deku"),
    ("n64_cartridge_pcb_clean", "image", "n64_cartridge_pcb_clean.jpg", "Foto limpa da placa PCB original do cartucho Nintendo 64"),
    ("04a_kokiri_exit_bridge", "video", "04a_kokiri_exit_bridge.mp4", "Link saindo da Floresta Kokiri pela ponte revelando Hyrule Field"),
    ("04b_hyrule_field_panorama", "video", "04b_hyrule_field_panorama.mp4", "Vista panorâmica de Link entrando e correndo em Hyrule Field"),
    ("koji_kondo_portrait", "image", "koji_kondo_portrait.jpg", "Foto clássica bem enquadrada do compositor Koji Kondo no teclado"),
    ("oot_link_ocarina_n64", "video", "oot_link_ocarina_n64.mp4", "Gameplay real N64: Link tocando a Ocarina (Saria's Song) com pauta musical"),
    ("new_retro_midi_piano_roll", "video", "new_retro_midi_piano_roll.mp4", "Partitura MIDI retrô em piano roll tocando notas em tempo real"),
    ("oot_stalfos_forest_clean", "video", "oot_stalfos_forest_clean.mp4", "Combate intenso contra Stalfos no Forest Temple de N64"),
    ("n64_rcp_diagram", "image", "n64_rcp_diagram.jpg", "Diagrama arquitetural do chip gráfico Reality Coprocessor (RSP/RDP) do N64"),
    ("n64_rcp_diagram_4kb", "image", "n64_rcp_diagram_4kb.jpg", "Placa-mãe N64 NUS-CPU-03 evidenciando os chips CPU-NUS e RCP-NUS"),
    ("oot_market_town_a", "video", "oot_market_town_a.mp4", "Praça do Castelo (Castle Town Market) 2D pré-renderizada ângulo 1"),
    ("oot_market_town_b", "video", "oot_market_town_b.mp4", "Praça do Castelo (Castle Town Market) 2D pré-renderizada ângulo 2"),
    ("oot_boundary_vertex_clean", "video", "oot_boundary_vertex_clean.mp4", "Câmera livre mostrando geometria 3D e cores nos vértices em Hyrule"),
    ("12b_boundary_wall_clean", "video", "12b_boundary_wall_clean.mp4", "Geometria de polígonos de baixa contagem no N64 sem texturas pesadas"),
    ("oot_lost_woods_fog_clean", "video", "oot_lost_woods_fog_clean.mp4", "Gameplay N64 na densa névoa de Sacred Forest Meadow (Lost Woods)"),
    ("14b_hyrule_fog_clean", "video", "14b_hyrule_fog_clean.mp4", "Gameplay em Hyrule Field destacando o horizonte coberto por névoa"),
]

# Roteiro de cortes exatos (máx 4.5s / min 3.0s por cena, 0 repetições no mesmo Short)
CURATED_SHORT_SPECS: list[dict[str, Any]] = [
    {
        "id": "zelda_short_01",
        "start_chapter_id": 1,
        "end_chapter_id": 10,
        "atempo": 1.08,
        "hook_title": "ZELDA N64: 32 MB CONTRA 4 CDS?!",
        "timeline": [
            (0.0, 3.6, "01a_ffvii_cds"),
            (3.6, 7.1, "ps1_console_open"),
            (7.1, 10.6, "03a_cartucho_gold_closeup"),
            (10.6, 14.5, "09d_dev_cartridge"),
            (14.5, 18.8, "ffviii_ps1_4cds"),
            (18.8, 23.3, "ps1_ff8_fmv_clean"),
            (23.3, 27.6, "08_link_epona_sunset"),
            (27.6, 31.8, "new_oot_deku_tree"),
            (31.8, 36.0, "15a_master_sword"),
            (36.0, 39.2, "05c_gameplay_kokiri"),
            (39.2, 43.5, "n64_cartridge_pcb_clean"),
            (43.5, 48.0, "04a_kokiri_exit_bridge"),
            (48.0, None, "04b_hyrule_field_panorama"),
        ],
    },
    {
        "id": "zelda_short_02",
        "start_chapter_id": 32,
        "end_chapter_id": 40,
        "atempo": 1.08,
        "hook_title": "ZELDA N64: ORQUESTRA EM TEMPO REAL",
        "timeline": [
            (0.0, 3.6, "01b_oot_title_screen"),
            (3.6, 8.1, "10a_ffvii_cds_contraste"),
            (8.1, 11.4, "03a_cartucho_gold_closeup"),
            (11.4, 14.6, "09d_dev_cartridge"),
            (14.6, 18.8, "koji_kondo_portrait"),
            (18.8, 22.8, "11b_roland_sc88_midi"),
            (22.8, 27.1, "oot_link_ocarina_n64"),
            (27.1, 31.1, "new_retro_midi_piano_roll"),
            (31.1, 34.3, "n64_rcp_diagram_4kb"),
            (34.3, 37.8, "05c_gameplay_kokiri"),
            (37.8, 41.2, "07_mira_z_stalfos"),
            (41.2, None, "oot_stalfos_forest_clean"),
        ],
    },
    {
        "id": "zelda_short_03",
        "start_chapter_id": 41,
        "end_chapter_id": 42,
        "atempo": 1.08,
        "hook_title": "COMO A NÉVOA SALVOU ZELDA N64",
        "timeline": [
            (0.0, 3.6, "15a_master_sword"),
            (3.6, 7.6, "12a_rcp_motherboard_4kb"),
            (7.6, 11.8, "n64_rcp_diagram"),
            (11.8, 15.3, "new_oot_deku_tree"),
            (15.3, 18.6, "15b_lon_lon_ranch"),
            (18.6, 22.8, "oot_market_town_a"),
            (22.8, 27.1, "oot_market_town_b"),
            (27.1, 31.6, "04b_hyrule_field_panorama"),
            (31.6, 35.4, "oot_boundary_vertex_clean"),
            (35.4, 38.4, "12b_boundary_wall_clean"),
            (38.4, 41.8, "oot_lost_woods_fog_clean"),
            (41.8, None, "14b_hyrule_fog_clean"),
        ],
    },
]


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def get_master_frame(base_frame: int) -> int:
    scaled = round(base_frame / VOICE_SPEED_IN_MASTER)
    return scaled if base_frame <= 187 else scaled + PAUSE_AFTER_TITLE_FRAMES


def ffprobe_media(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        text=True,
    )
    return json.loads(out)


def extract_zelda_assets(force: bool = False) -> list[dict[str, Any]]:
    """
    Extrai clipes de gameplay (.mp4) e quadros técnicos/retratos (.png) limpos
    diretamente do master `zelda-ocarina-of-time-64.mp4`, removendo as barras
    pretas laterais 4:3 e a faixa superior onde ficava a marca d'água/lower-third.
    """
    if not MASTER_VIDEO.exists():
        raise FileNotFoundError(f"Master video não encontrado: {MASTER_VIDEO}")

    OUT_BROLL_DIR.mkdir(parents=True, exist_ok=True)
    catalog: list[dict[str, Any]] = []

    print(f"[1/4] Extraindo/verificando {len(ZELDA_MASTER_SCENES)} assets limpos em {OUT_BROLL_DIR}...")
    for scene_id, media_type, base_s, base_next, aspect, desc in ZELDA_MASTER_SCENES:
        s_frame = get_master_frame(base_s)
        e_frame = get_master_frame(base_next)
        dur_frames = max(30, e_frame - s_frame)

        # Para 4:3, remove pillarboxes 240px e faixa superior; para 16:9 mantém máximo de área útil fora do watermark superior direito
        if media_type == "image" and aspect == "16:9":
            # Chart32MB tem painel inferior centralizado (x=470..1450, bottom=70); retratos como Koji Kondo precisam do topo intacto
            crop_filter = "crop=1660:1020:130:55" if scene_id == "09c_chart_32mb" else "crop=1620:1040:20:20"
        else:
            crop_filter = "crop=1440:980:240:95" if aspect == "4:3" else "crop=1720:980:100:95"

        if media_type == "video":
            out_file = OUT_BROLL_DIR / f"{scene_id}.mp4"
            trim_s_frame = s_frame + 10
            trim_dur_sec = max(1.5, (e_frame - 6 - trim_s_frame) / FPS)
            t_start = trim_s_frame / FPS

            if force or not out_file.exists():
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t_start:.3f}",
                    "-t",
                    f"{trim_dur_sec:.3f}",
                    "-i",
                    str(MASTER_VIDEO),
                    "-vf",
                    f"{crop_filter},scale=1280:-2:flags=lanczos",
                    "-r",
                    str(FPS),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "17",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    "-movflags",
                    "+faststart",
                    str(out_file),
                ]
                subprocess.run(cmd, check=True)

            info = ffprobe_media(out_file)
            clip_dur = float(info["format"]["duration"])
            catalog.append(
                {
                    "id": scene_id,
                    "src": f"broll/zelda_oot/{out_file.name}",
                    "media_type": "video",
                    "description": desc,
                    "clip_frames": max(30, int(math.floor(clip_dur * FPS))),
                }
            )
        else:
            out_file = OUT_BROLL_DIR / f"{scene_id}.png"
            # Escolhe frame após LowerThirdTitle (>130f quando couber) e após animação Chart32MB (>75f)
            preferred = max(134, int(dur_frames * 0.72)) if dur_frames > 150 else int(dur_frames * 0.62)
            offset_frames = 134 if scene_id == "09c_chart_32mb" else preferred
            pick_frame = min(e_frame - 12, s_frame + offset_frames)
            t_pick = max(0.0, pick_frame / FPS)

            if force or not out_file.exists():
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t_pick:.3f}",
                    "-i",
                    str(MASTER_VIDEO),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"{crop_filter},scale=1280:-2:flags=lanczos",
                    str(out_file),
                ]
                subprocess.run(cmd, check=True)

            catalog.append(
                {
                    "id": scene_id,
                    "src": f"broll/zelda_oot/{out_file.name}",
                    "media_type": "image",
                    "description": desc,
                    "clip_frames": 150,
                }
            )

    for ext_id, ext_type, ext_filename, ext_desc in EXTERNAL_CURATED_ASSETS:
        ext_path = OUT_BROLL_DIR / ext_filename
        if not ext_path.exists():
            continue
        if ext_type == "video":
            info = ffprobe_media(ext_path)
            clip_dur = float(info["format"]["duration"])
            c_frames = max(30, int(math.floor(clip_dur * FPS)))
        else:
            c_frames = 150
        catalog.append(
            {
                "id": ext_id,
                "src": f"broll/zelda_oot/{ext_filename}",
                "media_type": ext_type,
                "description": ext_desc,
                "clip_frames": c_frames,
            }
        )

    return catalog


def clean_whisper_ptbr_words(raw_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Corrige desvios de reconhecimento do Faster-Whisper nos nomes próprios de Zelda
    e termos técnicos em PT-BR mantendo timestamps exatos originais por palavra.
    """
    words = [{**w, "word": w["word"].strip()} for w in raw_words if w["word"].strip()]

    def matches(idx: int, seq: list[str]) -> bool:
        if idx + len(seq) > len(words):
            return False
        for k, expected in enumerate(seq):
            token = re.sub(r"[^\wÀ-ÿ0-9]", "", words[idx + k]["word"].lower())
            if token != expected.lower():
                return False
        return True

    def replace_span(idx: int, count: int, new_tokens: list[str]) -> int:
        s0 = words[idx]["start"]
        e0 = words[idx + count - 1]["end"]
        span = max(0.05, e0 - s0)
        rebuilt: list[dict[str, Any]] = []
        for j, tok in enumerate(new_tokens):
            ws = round(s0 + span * (j / len(new_tokens)), 3)
            we = round(s0 + span * ((j + 1) / len(new_tokens)), 3)
            rebuilt.append({"word": tok, "start": ws, "end": we})
        words[idx : idx + count] = rebuilt
        return idx + len(rebuilt)

    # Substituições de multi-palavras (preservando pontuações e corrigindo v2.mp3 + raw wav)
    multi_rules: list[tuple[list[str], list[str]]] = [
        (["o", "que", "ele", "cartuchou"], ["aquele", "cartucho"]),
        (["sua", "prova", "o", "conectou"], ["Soprava", "o", "conector"]),
        (["só", "pra", "ver", "o", "conector"], ["Soprava", "o", "conector"]),
        (["soprava", "o", "conector"], ["Soprava", "o", "conector"]),
        (["hallyu", "fields", "revela"], ["Hyrule", "Field", "se", "revela"]),
        (["hylury", "fields", "revela"], ["Hyrule", "Field", "se", "revela"]),
        (["ocarim", "novetime"], ["Ocarina", "of", "Time,"]),
        (["carinov", "time"], ["Ocarina", "of", "Time,"]),
        (["o", "carinho", "of", "time"], ["Ocarina", "of", "Time"]),
        (["o", "karin", "of", "time"], ["Ocarina", "of", "Time"]),
        (["fadinha", "nave"], ["fadinha", "Navi."]),
        (["a", "nave", "voava"], ["a", "Navi", "voava"]),
        (["suiziam", "no", "chão"], ["surgiam", "do", "chão,"]),
        (["suijam", "no", "chão"], ["surgiam", "do", "chão,"]),
        (["caloparco", "é", "boanda"], ["galopar", "com", "a", "Epona"]),
        (["o", "caloparco", "aibanda"], ["galopar", "com", "a", "Epona"]),
        (["em", "minho"], ["imenso,"]),
        (["de", "março", "murros"], ["de", "masmorras,"]),
        (["de", "marmorras"], ["de", "masmorras,"]),
        (["ciclo", "dinâmica"], ["ciclo", "dinâmico"]),
        (["de", "harley"], ["de", "hardware."]),
        (["30", "e", "2"], ["32."]),
        (["e", "de", "esportes"], ["desse", "porte"]),
        (["e", "de", "esporte"], ["desse", "porte"]),
        (["kochi", "kondo"], ["Koji", "Kondo"]),
        (["nos", "audos"], ["no", "áudio."]),
        (["caixa", "de", "textura", "minusco"], ["cache", "de", "textura", "minúsculo"]),
        (["caixa", "de", "textura", "minúscula"], ["cache", "de", "textura", "minúsculo"]),
        (["pré", "renderizados"], ["pré-renderizados"]),
        (["obra", "prima"], ["obra-prima"]),
        (["néva", "no", "horizonte"], ["névoa", "no", "horizonte"]),
        (["nevoa", "no", "horizonte"], ["névoa", "no", "horizonte"]),
        (["de", "soldado"], ["de", "sobra."]),
        (["memória", "card"], ["Memory", "Card"]),
        (["criatividade", "puro"], ["criatividade", "pura."]),
        (["da", "história", "e", "dos", "videogames"], ["da", "história", "dos", "videogames."]),
        (["taxa", "de", "quadros", "mais"], ["taxa", "de", "quadros.", "Mais"]),
    ]

    i = 0
    while i < len(words):
        matched = False
        for pat, repl in multi_rules:
            if matches(i, pat):
                # Preserva quebra real após 'quadros.' quando Whisper absorveu a pausa em 'mais'
                if pat == ["taxa", "de", "quadros", "mais"]:
                    q_end = words[i + 2]["end"]
                    m_end = words[i + 3]["end"]
                    words[i : i + 4] = [
                        words[i],
                        words[i + 1],
                        {"word": "quadros.", "start": words[i + 2]["start"], "end": q_end},
                        {"word": "Mais", "start": round(max(q_end + 0.8, m_end - 0.45), 3), "end": m_end},
                    ]
                    i += 4
                else:
                    i = replace_span(i, len(pat), repl)
                matched = True
                break
        if matched:
            continue

        # Ajustes unitários mantendo pontuação final original
        w_text = words[i]["word"]
        m_punct = re.match(r"^([A-Za-zÀ-ÿ0-9-]+)(.*)$", w_text)
        if m_punct:
            stem, trail = m_punct.groups()
            single_map = {
                "Playstation": "PlayStation",
                "playstation": "PlayStation",
                "link": "Link",
                "miseros": "míseros",
                "Miseros": "Míseros",
                "midi": "MIDI",
                "2d": "2D",
                "gargalho": "gargalo",
                "adversária": "adversário",
                "adversar": "adversário,",
                "trabalhava": "travava",
                "caia": "caía",
                "memory": "Memory",
                "card": "Card",
            }
            if stem in single_map:
                words[i]["word"] = single_map[stem] + trail
            elif w_text == "em" and i + 1 < len(words) and words[i + 1]["word"].startswith("dourado") and i > 0 and "cartucho" in words[i - 1]["word"].lower():
                words.pop(i)
                continue
        i += 1

    return words


def build_sentence_chapters_from_words(clean_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Constrói capítulos estritamente por frase completa usando pontuação e pausas reais (>0.48s),
    evitando cortes no meio de períodos quando um bloco do Whisper junta duas frases.
    """
    chapters: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []

    def flush() -> None:
        if not cur:
            return
        s_t = round(float(cur[0]["start"]), 3)
        e_t = round(float(cur[-1]["end"]), 3)
        chapters.append(
            {
                "id": len(chapters) + 1,
                "start_sec": s_t,
                "end_sec": e_t,
                "duration_sec": round(e_t - s_t, 2),
                "text": " ".join(w["word"] for w in cur),
            }
        )
        cur.clear()

    for idx, w in enumerate(clean_words):
        if cur and (w["start"] - cur[-1]["end"] >= 0.48):
            flush()
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]) and len(cur) >= 3:
            flush()
        elif idx == len(clean_words) - 1:
            flush()

    return chapters


def curate_shorts_with_openrouter(
    chapters: list[dict[str, Any]], catalog: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Chama anthropic/claude-sonnet-4.5 via OpenRouter para selecionar os 3 trechos
    autossuficientes (entre 35s e 55s após ritmo) e mapear clipes sem repetições.
    """
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    model = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()
    if not api_key or api_key == "COLE_SUA_CHAVE_AQUI":
        raise RuntimeError("OPENROUTER_API_KEY não configurada no .env na raiz do monorepo.")

    chapters_text = "\n".join(
        f"ID {c['id']:02d} | {c['start_sec']:6.2f}s -> {c['end_sec']:6.2f}s ({c['duration_sec']:4.2f}s) | {c['text']}"
        for c in chapters
    )
    catalog_text = "\n".join(
        f"- id: \"{a['id']}\" | media_type: \"{a['media_type']}\" | {a['description']}"
        for a in catalog
    )

    prompt = f"""Você é o Editor-Chefe Sênior de Shorts e Engenheiro de Retenção do canal Bear Pixel BR.
Analise a transcrição completa com timestamps exatos da locução de The Legend of Zelda: Ocarina of Time e selecione os **3 melhores trechos autossuficientes** para YouTube Shorts verticais.

REQUISITOS ESTRITOS DOS 3 SHORTS:
1. Cada Short deve cortar EXATAMENTE no início de um chapter_id inicial e fim de um chapter_id final (frases completas, ZERO corte no meio de frase, sentido 100% fechado).
2. Duração final do Short após ajuste de velocidade (`atempo`): DEVE ficar **estritamente entre 35.0s e 53.0s**.
   - Preferência padrão: use `atempo: 1.08` se `raw_duration / 1.08 >= 35.0` e `<= 53.0`.
   - Se um bloco fechado perfeito tiver `raw_duration` entre `35.0s` e `37.7s`, use `atempo: 1.0` para mantê-lo estritamente `>= 35.0s`!
   - Nota importante: não repita o mesmo trecho entre dois Shorts (zero sobreposição de capítulos entre Short 01, 02 e 03).
3. Temas obrigatórios dos 3 Shorts:
   - **zelda_short_01**: "O milagre dos 32 MB do cartucho de N64 vs. múltiplos CDs / 1 foto de celular" (dica: escolha as frases completas sobre a limitação de 32 MB vs foto de celular e mundo 3D inteiro, ou sobre os múltiplos CDs do PlayStation vs cartucho N64, mantendo 35.0s–53.0s finais!).
   - **zelda_short_02**: "Como Koji Kondo colocou uma trilha sonora épica inteira em poucos kilobytes (MIDI / amostras vs áudio gravado de CD)" (escolha exatamente do início de 'O primeiro grande acerto foi na engenharia de áudio.' até '...sem cortes no áudio.').
   - **zelda_short_03**: "O truque da névoa e cache de 4 KB em Hyrule Field (cenários 2D pré-renderizados, cores nos vértices e controle de distância para manter FPS)" (escolha exatamente do início de 'O segundo truque estava no processador gráfico...' até '...sem derrubar taxa de quadros.').
4. Título Hook (`hook_title`): CAIXA ALTA, máximo **5 palavras**, extremamente magnético, **SEM `"//"`**. Ex: `"32 MB CONTRA 4 CDS?!"`.
5. Cenas visuais (`scenes`):
   - Escolha de 4 a 6 cenas por Short usando EXCLUSIVAMENTE os IDs do catálogo abaixo.
   - **PROIBIDO repetir qualquer `asset_id` dentro do mesmo Short.**
   - Cada cena tem `asset_id` e `weight` (peso relativo de duração proporcional ao assunto falado no trecho; a soma dos pesos será normalizada para a duração exata do Short).
   - SEMPRE inclua ao menos 2 cenas `media_type: "video"` (especialmente gameplay em movimento!) e 1 a 3 cenas `media_type: "image"` sincronizadas quando o narrador cita o hardware/compositor/comparação visual! Importante: a primeira cena (`scenes[0]`) deve preferencialmente ser `"video"` para o Short já abrir com movimento imediato nos primeiros segundos.

CAPÍTULOS DA NARRAÇÃO:
{chapters_text}

CATÁLOGO DE ASSETS DISPONÍVEIS (`remotion-studio/public/broll/zelda_oot/`):
{catalog_text}

Retorne ESTRITAMENTE um JSON Array válido com exatamente 3 objetos, sem markdown extra e sem texto fora do JSON:
[
  {{
    "id": "zelda_short_01",
    "start_chapter_id": 1,
    "end_chapter_id": 10,
    "atempo": 1.08,
    "hook_title": "MUNDO ABERTO EM 32 MB?!",
    "scenes": [
      {{ "asset_id": "01a_ffvii_cds", "weight": 2 }},
      {{ "asset_id": "09c_chart_32mb", "weight": 1.5 }}
    ]
  }}
]
"""

    print(f"[2/4] Consultando {model} via OpenRouter para curadoria dos 3 Shorts...")
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.15,
        "max_tokens": 4096,
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/ai-video-studio",
            "X-Title": "Bear Pixel BR - Zelda Shorts Curator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        res = json.loads(resp.read().decode("utf-8"))

    raw_content = res["choices"][0]["message"]["content"].strip()
    if "```json" in raw_content:
        raw_content = raw_content.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in raw_content:
        raw_content = raw_content.split("```", 1)[1].split("```", 1)[0].strip()

    curated = json.loads(raw_content)
    if not isinstance(curated, list) or len(curated) != 3:
        raise ValueError(f"Resposta inesperada do Claude (esperados 3 itens): {raw_content}")
    return curated


def validate_and_slice_shorts(
    curated: list[dict[str, Any]],
    chapters: list[dict[str, Any]],
    clean_words: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    chap_by_id = {c["id"]: c for c in chapters}
    asset_by_id = {a["id"]: a for a in catalog}
    OUT_SHORTS_AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    output_data: list[dict[str, Any]] = []
    composition_names = {
        "zelda_short_01": "ZeldaShort01",
        "zelda_short_02": "ZeldaShort02",
        "zelda_short_03": "ZeldaShort03",
    }

    print("[3/4] Recortando áudios MP3 via FFmpeg e calibrando frames palavra-a-palavra...")
    for idx, item in enumerate(curated, start=1):
        short_id = f"zelda_short_0{idx}"
        s_cid = int(item["start_chapter_id"])
        e_cid = int(item["end_chapter_id"])
        atempo = 1.08 if (float(chap_by_id[e_cid]["end_sec"]) - float(chap_by_id[s_cid]["start_sec"])) / 1.08 >= 35.0 else 1.0

        # Enforça limite estrito 35s..55s no vídeo final (< 53s de áudio @ atempo) removendo últimas frases completas se necessário
        while e_cid > s_cid and (float(chap_by_id[e_cid]["end_sec"]) - float(chap_by_id[s_cid]["start_sec"])) / atempo > 52.5:
            e_cid -= 1

        s_ch = chap_by_id[s_cid]
        e_ch = chap_by_id[e_cid]

        prev_words = [w for w in clean_words if w["end"] <= s_ch["start_sec"] - 0.01]
        next_words = [w for w in clean_words if w["start"] >= e_ch["end_sec"] + 0.01]
        prev_end = prev_words[-1]["end"] if prev_words else 0.0
        next_start = next_words[0]["start"] if next_words else float(e_ch["end_sec"]) + 2.0

        start_sec = max(0.0, prev_end + 0.14 if s_ch["start_sec"] > 0.2 else 0.0, float(s_ch["start_sec"]) - 0.12)
        end_sec = min(next_start - 0.06, float(e_ch["end_sec"]) + 0.36)
        raw_dur = end_sec - start_sec

        if raw_dur / atempo < 35.0:
            atempo = 1.0
            if raw_dur < 34.1 and (next_start - 0.14 - start_sec) >= 34.1:
                end_sec = max(end_sec, start_sec + 34.15)

        audio_out = OUT_SHORTS_AUDIO_DIR / f"{short_id}.mp3"
        expected_out_dur = (end_sec - start_sec) / atempo
        fade_start = max(0.5, expected_out_dur - 0.12)
        af_parts = [
            "highpass=f=75",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            f"afade=t=out:st={fade_start:.3f}:d=0.10",
        ]
        if abs(atempo - 1.0) > 0.005:
            af_parts.insert(1, f"atempo={atempo:.4f}")

        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start_sec:.3f}",
            "-to",
            f"{end_sec:.3f}",
            "-i",
            str(VOICE_AUDIO),
            "-af",
            ",".join(af_parts),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-ar",
            "44100",
            str(audio_out),
        ]
        subprocess.run(cmd, check=True)

        # Medição exata com ffprobe e respiro final (+20 frames ~0.66s após a última palavra)
        probe = ffprobe_media(audio_out)
        audio_duration_sec = float(probe["format"]["duration"])

        # Higieniza hook_title em caixa alta mantendo integralidade do gancho (sem "//")
        raw_title = str(item.get("hook_title", "")).replace("//", " ").strip().upper()
        hook_title = re.sub(r"\s+", " ", raw_title) if raw_title else "SEGREDO DO ZELDA N64"

        # Recalibra palavras a partir do frame 0 mantendo start_frame < end_frame
        short_words: list[dict[str, Any]] = []
        raw_slice_words = [
            w for w in clean_words if w["start"] >= s_ch["start_sec"] - 0.05 and w["end"] <= e_ch["end_sec"] + 0.05
        ]
        for w in raw_slice_words:
            ws_rel = max(0.0, (w["start"] - start_sec) / atempo)
            we_rel = max(ws_rel + 0.05, (w["end"] - start_sec) / atempo)
            sf = max(0, int(round(ws_rel * FPS)))
            ef = max(sf + 2, int(round(we_rel * FPS)))
            short_words.append(
                {
                    "word": w["word"],
                    "start_frame": sf,
                    "end_frame": ef,
                }
            )

        last_word_frame = short_words[-1]["end_frame"] if short_words else int(math.ceil(audio_duration_sec * FPS))
        total_frames = max(int(math.ceil(audio_duration_sec * FPS)), last_word_frame) + 20

        # Constrói lista contínua (zero gaps) de cenas sem repetir asset no mesmo Short
        used_assets: set[str] = set()
        scenes_out: list[dict[str, Any]] = []
        if item.get("timeline"):
            timeline_items = item["timeline"]
            first_vid = next(
                (asset_by_id[aid] for _, _, aid in timeline_items if aid in asset_by_id and asset_by_id[aid]["media_type"] == "video"),
                None,
            )
            last_bg_video = first_vid["src"] if first_vid else catalog[0]["src"]
            last_bg_clip_frames = first_vid["clip_frames"] if first_vid else catalog[0]["clip_frames"]

            for t_idx, (_, t_end_s, aid) in enumerate(timeline_items):
                if aid not in asset_by_id:
                    raise ValueError(f"Asset '{aid}' não encontrado no catálogo em {short_id}")
                if aid in used_assets:
                    raise ValueError(f"Asset repetido '{aid}' dentro de {short_id}")
                used_assets.add(aid)
                asset = asset_by_id[aid]
                sf = 0 if t_idx == 0 else scenes_out[-1]["end_frame"]
                ef = total_frames if (t_end_s is None or t_idx == len(timeline_items) - 1) else min(total_frames, int(round(float(t_end_s) * FPS)))
                if asset["media_type"] == "video":
                    last_bg_video = asset["src"]
                    last_bg_clip_frames = asset["clip_frames"]
                scenes_out.append(
                    {
                        "id": asset["id"],
                        "src": asset["src"],
                        "media_type": asset["media_type"],
                        "background_video": asset["src"] if asset["media_type"] == "video" else last_bg_video,
                        "background_clip_frames": asset["clip_frames"] if asset["media_type"] == "video" else last_bg_clip_frames,
                        "clip_frames": asset["clip_frames"],
                        "start_frame": sf,
                        "end_frame": ef,
                    }
                )
        else:
            raw_scenes = item.get("scenes", [])
            chosen_scenes: list[tuple[dict[str, Any], float]] = []
            for sc in raw_scenes:
                aid = sc.get("asset_id")
                if aid in asset_by_id and aid not in used_assets:
                    used_assets.add(aid)
                    chosen_scenes.append((asset_by_id[aid], max(0.5, float(sc.get("weight", 1.0)))))

            # Garante fallback seguro se menos de 3 cenas ou nenhum vídeo base
            video_assets = [a for a, _ in chosen_scenes if a["media_type"] == "video"]
            if not video_assets:
                for a in catalog:
                    if a["media_type"] == "video" and a["id"] not in used_assets:
                        used_assets.add(a["id"])
                        chosen_scenes.insert(0, (a, 2.0))
                        video_assets.append(a)
                        break

            if chosen_scenes and chosen_scenes[0][0]["media_type"] != "video":
                first_vid_idx = next(i for i, (a, _) in enumerate(chosen_scenes) if a["media_type"] == "video")
                chosen_scenes[0], chosen_scenes[first_vid_idx] = chosen_scenes[first_vid_idx], chosen_scenes[0]

            total_weight = sum(w for _, w in chosen_scenes)
            cursor_frame = 0
            default_bg_video = chosen_scenes[0][0]["src"]
            last_bg_video = default_bg_video
            last_bg_clip_frames = chosen_scenes[0][0]["clip_frames"]

            for s_idx, (asset, weight) in enumerate(chosen_scenes):
                is_last = s_idx == len(chosen_scenes) - 1
                dur_f = (
                    total_frames - cursor_frame
                    if is_last
                    else max(45, int(round(total_frames * (weight / total_weight))))
                )
                if cursor_frame + dur_f > total_frames:
                    dur_f = total_frames - cursor_frame
                if asset["media_type"] == "video":
                    last_bg_video = asset["src"]
                    last_bg_clip_frames = asset["clip_frames"]

                scenes_out.append(
                    {
                        "id": asset["id"],
                        "src": asset["src"],
                        "media_type": asset["media_type"],
                        "background_video": asset["src"] if asset["media_type"] == "video" else last_bg_video,
                        "background_clip_frames": asset["clip_frames"] if asset["media_type"] == "video" else last_bg_clip_frames,
                        "clip_frames": asset["clip_frames"],
                        "start_frame": cursor_frame,
                        "end_frame": cursor_frame + dur_f,
                    }
                )
                cursor_frame += dur_f

        output_data.append(
            {
                "id": short_id,
                "compositionId": composition_names[short_id],
                "hook_title": hook_title,
                "audio_file": f"shorts/{short_id}.mp3",
                "audio_duration_sec": round(audio_duration_sec, 3),
                "total_frames": total_frames,
                "duration_sec": round(total_frames / FPS, 2),
                "atempo": atempo,
                "source_range_sec": [round(start_sec, 2), round(end_sec, 2)],
                "scenes": scenes_out,
                "words": short_words,
            }
        )
        print(
            f"  ✅ {short_id}: '{hook_title}' | {audio_duration_sec:.2f}s áudio -> {total_frames}f ({total_frames/FPS:.2f}s) | {len(scenes_out)} cenas | {len(short_words)} palavras"
        )

    return output_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera os 3 Shorts verticais de Zelda: Ocarina of Time.")
    parser.add_argument("--extract-only", action="store_true", help="Apenas extrai os clipes/imagens limpos para inspeção.")
    parser.add_argument("--force-extract", action="store_true", help="Re-extrai todos os clipes/imagens mesmo se já existirem.")
    parser.add_argument("--curate-llm", action="store_true", help="Consulta OpenRouter em vez da timeline curada determinística.")
    args = parser.parse_args()

    _load_env_file(REPO_ROOT / ".env")
    _load_env_file(TOOLKIT_DIR / ".env")

    catalog = extract_zelda_assets(force=args.force_extract)
    if args.extract_only:
        print(f"✨ Extração concluída: {len(catalog)} assets em {OUT_BROLL_DIR}")
        return

    raw_words = json.loads(CAPTIONS_JSON.read_text(encoding="utf-8"))

    clean_words = clean_whisper_ptbr_words(raw_words)
    clean_chapters = build_sentence_chapters_from_words(clean_words)

    curated = curate_shorts_with_openrouter(clean_chapters, catalog) if args.curate_llm else CURATED_SHORT_SPECS
    shorts_data = validate_and_slice_shorts(curated, clean_chapters, clean_words, catalog)

    print(f"[4/4] Salvando metadados finais em {OUT_SHORTS_DATA}...")
    OUT_SHORTS_DATA.write_text(json.dumps(shorts_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print("🚀 zelda-shorts-data.json gerado com sucesso!")


if __name__ == "__main__":
    main()
