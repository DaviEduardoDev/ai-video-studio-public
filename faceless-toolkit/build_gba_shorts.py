#!/usr/bin/env python3
"""
build_gba_shorts.py — Curadoria, Fatiamento Cirúrgico e Alinhamento Frame-by-Frame
dos 3 YouTube Shorts verticais ("Jogos 3D no Game Boy Advance") para o Bear Pixel BR.

Uso:
  .venv/bin/python build_gba_shorts.py
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
REMOTION_PUBLIC = REPO_ROOT / "remotion-studio" / "public"
SHORTS_AUDIO_DIR = REMOTION_PUBLIC / "shorts"
BROLL_DIR = REMOTION_PUBLIC / "broll" / "gba_3d"
MASTER_WAV = TOOLKIT_DIR / "recordings" / "gba_3d_sem_cpu" / "narracao_mastered.wav"
RAW_SEGMENTS_JSON = TOOLKIT_DIR / "recordings" / "gba_3d_sem_cpu" / "narracao_mastered.raw_segments.json"
OUT_JSON = REPO_ROOT / "remotion-studio" / "src" / "gba-shorts-data.json"

FPS = 30
# narracao_mastered.wav esta em 1.00x; aplicamos atempo=1.10 UMA UNICA VEZ
SPEED_FACTOR = 1.10
GAP_1X_SEC = 0.13


def get_ffmpeg_bin() -> str:
    candidate = REPO_ROOT / "manim-studio" / ".conda-env" / "bin" / "ffmpeg"
    if candidate.exists():
        return str(candidate)
    return "ffmpeg"


def get_ffprobe_bin() -> str:
    candidate = REPO_ROOT / "manim-studio" / ".conda-env" / "bin" / "ffprobe"
    if candidate.exists():
        return str(candidate)
    return "ffprobe"


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            get_ffprobe_bin(),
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


def load_raw_words() -> List[Dict[str, Any]]:
    with open(RAW_SEGMENTS_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    segs = data.get("segments", data) if isinstance(data, dict) else data
    words: List[Dict[str, Any]] = []
    for seg in segs:
        for w in seg.get("words", []):
            token = (w.get("word") or "").strip()
            if not token:
                continue
            words.append(
                {
                    "word": token,
                    "start": float(w["start"]),
                    "end": float(w["end"]),
                }
            )
    words.sort(key=lambda x: (x["start"], x["end"]))
    return words


def merge_and_clean_words(words: List[Dict[str, Any]], short_id: str) -> List[Dict[str, Any]]:
    """Corrige tokens separados e erros do Whisper mantendo timestamps exatos."""
    merged: List[Dict[str, Any]] = []
    i = 0
    while i < len(words):
        cur = dict(words[i])
        tok = cur["word"]
        low = tok.lower().strip(",.!?:;")

        # Junta tokens divididos pelo Whisper
        if i + 1 < len(words):
            nxt = words[i + 1]
            nxt_tok = nxt["word"]
            nxt_low = nxt_tok.lower().strip(",.!?:;")
            if low == "polígon" and nxt_low.startswith("dos"):
                punct = nxt_tok[len("dos"):] if len(nxt_tok) > 3 else ""
                cur["word"] = "polígonos" + punct
                cur["end"] = nxt["end"]
                i += 2
                merged.append(cur)
                continue
            if low == "iw" and ("hun" in nxt_low or "ram" in nxt_low):
                punct = "," if nxt_tok.endswith(",") else "." if nxt_tok.endswith(".") else ""
                cur["word"] = "IWRAM" + punct
                cur["end"] = nxt["end"]
                i += 2
                merged.append(cur)
                continue
            if low in ("vt", "vd") and ("dev" in nxt_low):
                punct = "," if nxt_tok.endswith(",") else "." if nxt_tok.endswith(".") else ""
                cur["word"] = "VD-Dev" + punct
                cur["end"] = nxt["end"]
                i += 2
                merged.append(cur)
                continue
            if short_id == "gba_short_01" and low == "fazer" and nxt_low.startswith("mágica"):
                cur["word"] = "mágica"
                cur["end"] = nxt["end"]
                i += 2
                merged.append(cur)
                continue

        merged.append(cur)
        i += 1

    replacements = {
        "2021": "2001,",
        "2001": "2001,",
        "2022": "2002",
        "trabalhia": "travaria",
        "esquetista": "skatista",
        "Halki": "Hawk",
        "tênico": "autêntico",
        "Playstation": "PlayStation",
        "distos": "discos",
        "Seoff": "Cioffi",
        "Scenario": "Sennari",
        "Tunner": "Tanner",
        "façãs": "façanhas",
        "postágio": "portátil",
        "Verles": "Velez",
        "Guilame": "Guillaume",
        "Dubaio": "Dubail",
        "VRali": "V-Rally",
        "pueira": "poeira",
        "parabrisa": "para-brisa",
        "assemble": "Assembly",
        "kilobytes": "Kilobytes",
        "megabytes": "Megabytes",
        "localizado": "localizada",
        "silêncio": "silício",
        "Truque": "truque",
    }

    cleaned: List[Dict[str, Any]] = []
    for idx, w in enumerate(merged):
        tok = w["word"]
        nxt_tok = merged[idx + 1]["word"].lower() if idx + 1 < len(merged) else ""
        # Remove palavras espurias reconhecidas pelo Whisper
        if tok == "o" and nxt_tok.startswith("polígonos"):
            continue
        if short_id == "gba_short_01" and tok == "do" and "postágio" in nxt_tok:
            continue
        if short_id == "gba_short_03" and tok == "e" and nxt_tok.startswith("planas"):
            continue
        if short_id == "gba_short_02" and tok == "e" and nxt_tok.startswith("movimento"):
            tok = "em"
        if short_id == "gba_short_02" and tok == "Kart,":
            tok = "Kart."
        if short_id == "gba_short_02" and tok == "rodar,":
            tok = "rodar"
        if short_id == "gba_short_02" and tok == "ARM,":
            tok = "ARM."

        core = tok.rstrip(",.!?:;")
        raw_punct = tok[len(core):]
        # Evita pontuacao duplicada (ex: ,, ou ..)
        punct = re.sub(r"([,.!?:;])+", r"\1", raw_punct)
        if core in replacements:
            rep = replacements[core]
            # Evita dobrar virgula se replacement ja termina em virgula
            if rep.endswith(",") and punct.startswith(","):
                tok = rep
            else:
                tok = rep + punct
        else:
            tok = core + punct
        if idx == 0:
            tok = tok[0].upper() + tok[1:] if tok else tok
        cleaned.append({**w, "word": tok})

    # Corrige capitalizacao apos ponto final
    for idx in range(1, len(cleaned)):
        prev_tok = cleaned[idx - 1]["word"]
        if prev_tok.endswith((".", "!", "?")):
            t = cleaned[idx]["word"]
            if t:
                cleaned[idx]["word"] = t[0].upper() + t[1:]

    return cleaned


def slice_and_build_audio(
    slices_1x: List[Tuple[float, float]],
    raw_words: List[Dict[str, Any]],
    out_mp3: Path,
    short_id: str,
) -> Tuple[float, List[Dict[str, Any]]]:
    """
    Fatia narracao_mastered.wav (1.00x), concatena com pausas curtas naturais,
    aplica atempo=1.10 uma unica vez + loudnorm, e recalibra as palavras em frames (30fps).
    """
    ffmpeg = get_ffmpeg_bin()
    SHORTS_AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    calibrated_raw: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix=f"{short_id}_") as tmp_str:
        tmp_dir = Path(tmp_str)
        concat_inputs: List[Path] = []
        gap_wav = tmp_dir / "gap.wav"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=mono",
                "-t",
                f"{GAP_1X_SEC:.3f}",
                "-c:a",
                "pcm_s16le",
                str(gap_wav),
            ],
            check=True,
        )

        offset_1x = 0.0
        for s_idx, (t_start, t_end) in enumerate(slices_1x):
            seg_dur = t_end - t_start
            seg_wav = tmp_dir / f"seg_{s_idx:02d}.wav"
            fade_out_st = max(0.02, seg_dur - 0.015)
            af = f"afade=t=in:st=0:d=0.012,afade=t=out:st={fade_out_st:.3f}:d=0.015"
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t_start:.3f}",
                    "-to",
                    f"{t_end:.3f}",
                    "-i",
                    str(MASTER_WAV),
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-af",
                    af,
                    "-c:a",
                    "pcm_s16le",
                    str(seg_wav),
                ],
                check=True,
            )
            real_seg_dur = probe_duration(seg_wav)
            concat_inputs.append(seg_wav)

            for w in raw_words:
                w_mid = 0.5 * (w["start"] + w["end"])
                if (t_start - 0.02) <= w_mid <= (t_end + 0.02):
                    rel_s = max(0.0, w["start"] - t_start)
                    rel_e = min(real_seg_dur, max(rel_s + 0.06, w["end"] - t_start))
                    out_s = (offset_1x + rel_s) / SPEED_FACTOR
                    out_e = (offset_1x + rel_e) / SPEED_FACTOR
                    calibrated_raw.append(
                        {
                            "word": w["word"],
                            "start": out_s,
                            "end": out_e,
                        }
                    )

            offset_1x += real_seg_dur
            if s_idx < len(slices_1x) - 1:
                concat_inputs.append(gap_wav)
                offset_1x += probe_duration(gap_wav)

        list_file = tmp_dir / "concat.txt"
        with open(list_file, "w", encoding="utf-8") as lf:
            for p in concat_inputs:
                lf.write(f"file '{p}'\n")

        merged_1x = tmp_dir / "merged_1x.wav"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c:a",
                "pcm_s16le",
                str(merged_1x),
            ],
            check=True,
        )

        expected_out_dur = probe_duration(merged_1x) / SPEED_FACTOR
        fade_end_st = max(0.5, expected_out_dur - 0.08)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(merged_1x),
                "-af",
                f"atempo={SPEED_FACTOR:.2f},loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=out:st={fade_end_st:.3f}:d=0.08",
                "-ac",
                "1",
                "-ar",
                "48000",
                "-b:a",
                "192k",
                str(out_mp3),
            ],
            check=True,
        )

    actual_dur = probe_duration(out_mp3)
    cleaned_words = merge_and_clean_words(calibrated_raw, short_id)

    words_frames: List[Dict[str, Any]] = []
    for w in cleaned_words:
        sf = max(0, int(round(w["start"] * FPS)))
        ef = max(sf + 2, int(round(w["end"] * FPS)))
        words_frames.append(
            {
                "word": w["word"],
                "start_frame": sf,
                "end_frame": ef,
            }
        )

    # Garante monotonicidade sem sobreposicao negativa
    for i in range(1, len(words_frames)):
        if words_frames[i]["start_frame"] < words_frames[i - 1]["end_frame"]:
            words_frames[i]["start_frame"] = words_frames[i - 1]["end_frame"]
            if words_frames[i]["end_frame"] <= words_frames[i]["start_frame"]:
                words_frames[i]["end_frame"] = words_frames[i]["start_frame"] + 2

    return actual_dur, words_frames


def find_word_frame(
    words: List[Dict[str, Any]],
    needle: str,
    after_frame: int = 0,
    occurrence: int = 1,
) -> int:
    """Encontra start_frame da palavra-chave para ancorar o corte literal de cena."""
    nl = needle.lower()
    hits = 0
    for w in words:
        if w["start_frame"] < after_frame:
            continue
        clean_w = re.sub(r"[^\wÀ-ÿ0-9-]", "", w["word"].lower())
        if nl == clean_w or nl in w["word"].lower():
            hits += 1
            if hits >= occurrence:
                return w["start_frame"]
    raise ValueError(f"Anchor '{needle}' nao encontrada apos frame {after_frame}")


def build_synced_scenes(
    total_frames: int,
    words: List[Dict[str, Any]],
    cues: List[Tuple[str, str, str | None]],
) -> List[Dict[str, Any]]:
    """
    Constroi cortes continuos (zero gaps), ancorados nas palavras faladas,
    respeitando rigorosamente 90..135 frames (3.0s..4.5s) por cena e zero repeticao.
    """
    n = len(cues)
    # 1. Calcula frames alvo ideais para cada entrada de cena (indices 0..n-1)
    starts = [0]
    for idx in range(1, n):
        anchor = cues[idx][2]
        if anchor:
            target = find_word_frame(words, anchor, after_frame=starts[-1] + 5)
        else:
            rem_frames = total_frames - starts[-1]
            rem_scenes = n - idx + 1
            target = starts[-1] + round(rem_frames / rem_scenes)
        starts.append(target)

    # 2. Projeta/repara fronteiras usando programacao dinamica para que TODA cena
    #    tenha duracao em [90, 135] frames e soma == total_frames
    if not (n * 90 <= total_frames <= n * 135):
        raise ValueError(
            f"Impossivel particionar {total_frames} frames em {n} cenas de [90..135]f "
            f"(faixa valida: {n*90}..{n*135})"
        )

    MIN_D, MAX_D = 90, 135
    dp: List[Dict[int, Tuple[int, int]]] = [{0: (0, -1)}]
    for i in range(n):
        nxt_map: Dict[int, Tuple[int, int]] = {}
        target_end = total_frames if i == n - 1 else starts[i + 1]
        rem_min = (n - 1 - i) * MIN_D
        rem_max = (n - 1 - i) * MAX_D
        lo_end = max(0, total_frames - rem_max)
        hi_end = total_frames - rem_min
        for prev_f, (cost, _) in dp[-1].items():
            for d in range(MIN_D, MAX_D + 1):
                end_f = prev_f + d
                if i == n - 1:
                    if end_f != total_frames:
                        continue
                    c = cost
                else:
                    if not (lo_end <= end_f <= hi_end):
                        continue
                    # Penaliza leve desvio da palavra ancora
                    c = cost + (end_f - target_end) ** 2
                if end_f not in nxt_map or c < nxt_map[end_f][0]:
                    nxt_map[end_f] = (c, prev_f)
        dp.append(nxt_map)

    if total_frames not in dp[-1]:
        raise RuntimeError(f"Sem particao valida para {total_frames}f em {n} cenas")

    # Reconstrucao dos limites exatos
    bounds = [total_frames]
    cur_f = total_frames
    for i in range(n, 0, -1):
        _, prev_f = dp[i][cur_f]
        bounds.append(prev_f)
        cur_f = prev_f
    bounds.reverse()

    scenes: List[Dict[str, Any]] = []
    seen_srcs = set()
    last_video_src = ""
    last_video_clip_frames = 180

    for i, (mtype, rel_src, _) in enumerate(cues):
        sf = bounds[i]
        ef = bounds[i + 1]
        dur = ef - sf
        full_file = REMOTION_PUBLIC / rel_src
        if not full_file.exists():
            raise FileNotFoundError(f"Midia ausente: {full_file}")
        if rel_src in seen_srcs:
            raise ValueError(f"Midia repetida no mesmo Short: {rel_src}")
        seen_srcs.add(rel_src)
        assert 90 <= dur <= 135, f"Duracao fora da faixa [90..135]f: {dur} em {rel_src}"

        if mtype == "video":
            clip_f = max(90, int(math.floor(probe_duration(full_file) * FPS)))
            bg_src = rel_src
            bg_f = clip_f
            last_video_src = rel_src
            last_video_clip_frames = clip_f
        else:
            if not last_video_src:
                raise RuntimeError("Imagem sem video anterior para background_video")
            clip_f = 150
            bg_src = last_video_src
            bg_f = last_video_clip_frames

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
            }
        )

    assert scenes[0]["media_type"] == "video", "Primeira cena precisa ser video!"
    return scenes


def validate_short(entry: Dict[str, Any]) -> None:
    text_blob = json.dumps(entry, ensure_ascii=False)
    if "//" in text_blob:
        raise ValueError(f"Caratere proibido '//' em {entry['id']}")
    dur = entry["total_frames"] / FPS
    if not (35.0 <= dur <= 55.0):
        raise ValueError(f"Duracao fora de [35s..55s]: {dur:.2f}s em {entry['id']}")
    sum_f = sum((s["end_frame"] - s["start_frame"]) for s in entry["scenes"])
    if sum_f != entry["total_frames"]:
        raise ValueError(f"Soma das cenas ({sum_f}) != total_frames ({entry['total_frames']})")
    if entry["scenes"][0]["start_frame"] != 0 or entry["scenes"][-1]["end_frame"] != entry["total_frames"]:
        raise ValueError(f"Cenas nao cobrem 0..{entry['total_frames']} exatamente")


def main() -> None:
    if not MASTER_WAV.exists() or not RAW_SEGMENTS_JSON.exists():
        raise FileNotFoundError("narracao_mastered.wav ou raw_segments.json nao encontrado.")

    raw_words = load_raw_words()

    specs = [
        {
            "id": "gba_short_01",
            "compositionId": "GBAShort01",
            "hook_title": "2 CDS DE PS1 EM 8 MB NO GBA?!",
            "audio_file": "shorts/gba_short_01.mp3",
            "bgm_file": "sfx/bgm_retro_synthwave.mp3",
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # "Se colocar um personagem..." ate "...Chicago e Havana." + "Entregando assim... geracao portatil."
            "slices": [
                (225.44, 273.32),
                (304.24, 309.42),
            ],
            "cues": [
                ("video", "broll/gba_3d/driver2_gba_opening_chase.mp4", None),        # Se colocar um personagem poligonal ja exigia...
                ("video", "broll/gba_3d/driver2_gba_city_traffic.mp4", "cidade"),      # colocar uma cidade inteira com carros, cruzamentos
                ("video", "broll/gba_3d/driver2_gba_police_siren.mp4", "viaturas"),    # e viaturas de policia parecia ficcao cientifica
                ("image", "broll/gba_3d/driver2_ps1_2cds.jpg", "PlayStation"),         # No PlayStation 1, Driver 2 exigia dois discos compactos
                ("video", "broll/gba_3d/driver2_ps1_lag_drive.mp4", "frequentemente"), # e frequentemente sofria com quedas bruscas de desempenho
                ("image", "broll/gba_3d/driver2_gba_boxart.jpg", "GBA"),               # No GBA, o programador solo Todd Cioffi da Sennari Interactive
                ("video", "broll/gba_3d/driver2_gba_target_chase.mp4", "reconstruiu"), # Ele reconstruiu o jogo do zero...
                ("image", "broll/gba_3d/gba_cartridge_pcb.jpg", "cartucho"),           # dentro de um cartucho de apenas 8 Megabytes
                ("video", "broll/gba_3d/driver2_gba_corner_drift.mp4", "Detetive"),    # O jogador controlava o Detetive Tanner, frear, derrapar nas esquinas
                ("video", "broll/gba_3d/driver2_gba_tanner_walk.mp4", "sair"),         # sair do automovel a qualquer momento
                ("video", "broll/gba_3d/driver2_gba_hijack_chicago.mp4", "tomar"),     # e tomar outro carro nas ruas de Chicago
                ("video", "broll/gba_3d/driver2_gba_havana.mp4", "Havana"),            # e Havana. Entregando assim...
                ("video", "broll/gba_3d/driver2_gba_finale_pursuit.mp4", "software"),  # uma das maiores facanhas de software de toda geracao portatil
            ],
        },
        {
            "id": "gba_short_02",
            "compositionId": "GBAShort02",
            "hook_title": "30 FPS EM 3D REAL NO GBA?!",
            "audio_file": "shorts/gba_short_02.mp3",
            "bgm_file": "sfx/bgm_retro_synthwave.mp3",
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # "Muitos jogos de corrida... Mario Kart." + "Mas em 2002, Fernando Velez... VD-Dev, criaram o V-Rally 3. A pista... movimento. Para fazer... Assembly. Eles carregaram... ARM. Entao, cada instrucao... silicio."
            "slices": [
                (310.76, 318.48),
                (324.54, 326.64),
                (331.48, 337.14),
                (341.32, 343.44),
                (344.50, 357.48),
                (358.62, 369.42),
                (369.78, 381.20),
                (384.36, 389.24),
            ],
            "cues": [
                ("video", "broll/gba_3d/mariokart_gba_mode7.mp4", None),               # Muitos jogos de corrida no GBA Modo 7
                ("video", "broll/gba_3d/super_mario_kart_snes.mp4", "famoso"),         # famoso truque do Modo 7, similar ao primeiro Super Mario Kart
                ("image", "broll/gba_3d/vrally3_gba_boxart.jpg", "2002"),              # Mas em 2002, Fernando Velez e Guillaume Dubail, VD-Dev
                ("video", "broll/gba_3d/vrally3_gba_rain_outside.mp4", "criaram"),     # criaram o V-Rally 3
                ("video", "broll/gba_3d/vrally3_gba_desert_hills.mp4", "pista"),       # A pista era uma verdadeira malha poligonal tridimensional
                ("video", "broll/gba_3d/vrally3_gba_snow_slopes.mp4", "subidas"),      # com subidas ingremes, descidas
                ("video", "broll/gba_3d/vrally3_gba_rain_dust.mp4", "curvas"),         # curvas fechadas, particulas de poeira
                ("video", "broll/gba_3d/vrally3_gba_cockpit_wipers.mp4", "painel"),    # visao inteira do painel com limpador de para-brisa em movimento
                ("video", "broll/gba_3d/vrally3_gba_30fps_cockpit.mp4", "rodar"),      # Para fazer essa estrutura rodar a inacreditaveis 30 quadros por segundo
                ("video", "broll/gba_3d/vrally3_gba_tarmac_bridge.mp4", "programou"),  # a dupla programou as rotinas do motor em Assembly
                ("image", "broll/gba_3d/gba_motherboard_arm7.jpg", "carregaram"),      # Eles carregaram todo o codigo de renderizacao critico dentro da IWRAM
                ("video", "broll/gba_3d/vrally3_gba_fast_dirt.mp4", "memória"),        # que e a memoria interna de 32 Kilobytes localizada
                ("image", "broll/gba_3d/gba_arm7_chip_closeup.jpg", "processador"),    # diretamente dentro do processador ARM
                ("video", "broll/gba_3d/vrally3_gba_mud_cockpit.mp4", "instrução"),    # Entao, cada instrucao de maquina era aproveitada ate limite do silicio
            ],
        },
        {
            "id": "gba_short_03",
            "compositionId": "GBAShort03",
            "hook_title": "O TRUQUE GENIAL DE TONY HAWK GBA",
            "audio_file": "shorts/gba_short_03.mp3",
            "bgm_file": "sfx/bgm_retro_synthwave.mp3",
            "cta_text": "VÍDEO COMPLETO NO LINK ABAIXO",
            # "Em 2001... fracasso. E foi ai... eletronicos. Entao a solucao... alta definicao. Mas o personagem... CPU. O skatista girava... console de mesa."
            "slices": [
                (135.62, 144.36),
                (145.22, 152.95),
                (165.56, 168.60),
                (170.12, 179.56),
                (181.16, 192.28),
                (213.30, 224.30),
            ],
            "cues": [
                ("video", "broll/gba_3d/thps2_ps1_warehouse.mp4", None),               # Em 2001, transferir um dos maiores sucessos do PlayStation
                ("image", "broll/gba_3d/gba_console_2001.jpg", "portátil"),            # para o lancamento do novo portatil parecia condenada ao fracasso
                ("video", "broll/gba_3d/thps2_gba_warehouse_start.mp4", "Vicarious"),  # E foi ai que a desenvolvedora Vicarious Visions aplicou...
                ("image", "broll/gba_3d/thps2_gba_boxart.jpg", "engenhosos"),          # um dos truques visuais mais engenhosos de toda historia
                ("video", "broll/gba_3d/thps2_gba_combo_air.mp4", "híbrido"),          # Entao a solucao foi criar um sistema hibrido
                ("video", "broll/gba_3d/thps2_gba_hangar_isometric.mp4", "enormes"),   # desenhados como enormes imagens bidimensionais
                ("video", "broll/gba_3d/thps2_gba_grind_rail.mp4", "isométrica"),      # em perspectiva isometrica de alta definicao
                ("video", "broll/gba_3d/thps2_gba_ramp_launch.mp4", "skatista"),       # Mas o personagem do skatista nao era figuras planas
                ("image", "broll/gba_3d/thps2_gba_cartridge.jpg", "Tony"),             # Tony Hawk era um modelo tridimensional autentico
                ("video", "broll/gba_3d/thps2_gba_manual_flip.mp4", "polígonos"),      # construido com poligonos calculados em tempo real pela CPU
                ("video", "broll/gba_3d/thps2_gba_360_spin.mp4", "girava"),            # O skatista girava em 360 graus com fluidez absoluta
                ("video", "broll/gba_3d/thps2_gba_concrete_shadow.mp4", "sombras"),    # Ele projetava sombras sobre o concreto
                ("video", "broll/gba_3d/thps2_ps1_physics_compare.mp4", "versão"),     # e respondia a fisica exatamente como na versao de console de mesa
            ],
        },
    ]

    output_data: List[Dict[str, Any]] = []
    for sp in specs:
        out_mp3 = REMOTION_PUBLIC / sp["audio_file"]
        actual_dur, words = slice_and_build_audio(
            sp["slices"], raw_words, out_mp3, sp["id"]
        )
        last_word_ef = words[-1]["end_frame"] if words else 0
        total_frames = max(math.ceil(actual_dur * FPS), last_word_ef) + 20
        scenes = build_synced_scenes(total_frames, words, sp["cues"])

        entry = {
            "id": sp["id"],
            "compositionId": sp["compositionId"],
            "hook_title": sp["hook_title"],
            "cta_text": sp["cta_text"],
            "audio_file": sp["audio_file"],
            "audio_duration_sec": round(actual_dur, 2),
            "bgm_file": sp["bgm_file"],
            "total_frames": total_frames,
            "duration_sec": round(total_frames / FPS, 2),
            "scenes": scenes,
            "words": words,
        }
        validate_short(entry)
        output_data.append(entry)

        print(
            f"\n=== {sp['compositionId']} ({sp['id']}) | "
            f"audio={actual_dur:.2f}s | total={total_frames}f ({entry['duration_sec']:.2f}s) | "
            f"words={len(words)} ==="
        )
        print("Texto:", " ".join(w["word"] for w in words))
        for idx, sc in enumerate(scenes):
            sf, ef = sc["start_frame"], sc["end_frame"]
            dur_f = ef - sf
            seg_txt = " ".join(
                w["word"] for w in words if sf <= w["start_frame"] < ef
            )
            print(
                f"  [{idx+1:02d}] {sf:04d}..{ef:04d} ({dur_f/FPS:.2f}s / {dur_f}f) "
                f"[{sc['media_type']:5s}] {Path(sc['src']).name:32s} -> {seg_txt}"
            )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Salvo com sucesso em {OUT_JSON}")


if __name__ == "__main__":
    main()
