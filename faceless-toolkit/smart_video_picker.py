#!/usr/bin/env python3
"""
smart_video_picker.py — Seletor Visual Inteligente de Vídeos e Timestamps (Anti-Watermark & Anti-Facecam)
Canal: Bear Pixel / AI Video Studio

Recursos de Alta Fidelidade:
  1. Busca e Filtro Semântico no yt-dlp:
     - Busca 5 candidatos, rejeita títulos proibidos (review, facecam, stream, shorts, tiktok, etc.).
     - Valida duração mínima (180s = 3m) e máxima (14400s = 4h) e relevância semântica.
  2. Amostragem Rápida via HTTP Range (sem baixar o vídeo todo):
     - Obtém stream direto 720p via yt-dlp.
     - Calcula 4 timestamps no miolo útil do vídeo (ex: 22%, 40%, 58%, 76%, sempre >= 120s).
     - Extrai 1 frame por timestamp via pipe FFmpeg diretamente para a memória (Pillow).
  3. Mosaico 2x2 + Juiz Visual Multimodal via OpenRouter:
     - Monta mosaico 640x360 com marcações [1], [2], [3] e [4].
     - Consulta google/gemini-2.5-flash (com fallback) rejeitando menus estáticos, telas pretas, facecams e marcas d'água.
     - Retorna a URL exata do YouTube e o timestamp exato do melhor trecho de gameplay em ação!
"""
import argparse
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageOps

# Termos expressamente proibidos em títulos de vídeos para evitar conteúdo poluído
FORBIDDEN_TITLE_TERMS = [
    "review", "reaction", "reagindo", "tier list", "facecam", "stream",
    "live", "podcast", "unboxing", "commercial", "comercial", "trailer",
    "ost", "soundtrack", "music", "trilha", "shorts", "tiktok", "mod",
    "hack", "remake", "vs", "versus", "comparison", "comparativo",
    "handheld", "camera", "ips display", "ips screen", "filming"
]

GENERIC_QUERY_WORDS = {
    "gameplay", "longplay", "playthrough", "walkthrough", "no", "commentary",
    "60fps", "full", "game", "retro", "part", "hd", "4k", "action",
    "best", "top", "cinematic", "official", "clip", "video", "broll",
    "exploration", "battle", "chase"
}


def log(msg: str):
    """Exibe mensagens no console; se --json estiver ativo, envia para stderr para manter stdout puro."""
    if "--json" in sys.argv:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    else:
        print(msg)


def load_env_variables():
    """Carrega as variáveis do .env do monorepo e do toolkit."""
    script_dir = Path(__file__).resolve().parent
    env_paths = [
        script_dir.parent / ".env",
        script_dir / ".env",
    ]
    for env_path in env_paths:
        if not env_path.exists():
            continue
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


def get_ffmpeg_bin() -> str:
    """Localiza o binário do FFmpeg com suporte robusto a HTTPS range."""
    conda_ffmpeg = Path(__file__).resolve().parent.parent / "manim-studio/.conda-env/bin/ffmpeg"
    if conda_ffmpeg.exists() and os.access(conda_ffmpeg, os.X_OK):
        return str(conda_ffmpeg)
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    return "ffmpeg"


def get_ytdlp_bin() -> str:
    """Localiza o yt-dlp dentro do .venv do toolkit ou do sistema."""
    venv_ytdlp = Path(__file__).resolve().parent / ".venv/bin/yt-dlp"
    if venv_ytdlp.exists() and os.access(venv_ytdlp, os.X_OK):
        return str(venv_ytdlp)
    system_ytdlp = shutil.which("yt-dlp")
    if system_ytdlp:
        return system_ytdlp
    return "yt-dlp"


def format_seconds(sec: int) -> str:
    """Converte segundos em MM:SS ou HH:MM:SS."""
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def check_platform_match(lower_title: str, lower_query: str, platform: Optional[str] = None) -> bool:
    """Verifica se a plataforma do vídeo coincide estritamente com a plataforma solicitada na query ou no argumento."""
    target_platform = (platform or "").lower().strip()

    # 1. GBA / Game Boy Advance
    is_gba = (
        target_platform in ["gba", "gameboy advance", "game boy advance", "advance"]
        or bool(re.search(r"\b(gba|game\s*boy\s*advance|advance)\b", lower_query))
    )
    if is_gba:
        # O título OBRIGATORIAMENTE deve conter evidência de GBA / Advance / Game Boy
        has_gba = bool(re.search(r"\b(gba|game\s*boy|advance)\b", lower_title))
        if not has_gba:
            return False
        # O título NÃO PODE ter plataformas conflitantes (PS1, PS2, PC, Switch, Xbox, etc.)
        has_conflict = bool(re.search(
            r"\b(ps1|psx|ps2|ps3|ps4|ps5|playstation|playstation\s*1|pc|switch|xbox|steam|remake|remaster|romastered|hd\s*remaster)\b",
            lower_title
        ))
        if has_conflict:
            return False
        # Evita sequências erradas de Asterix XXL (XXL 2, XXL 3, Romastered, Crystal Menhir)
        if "xxl" in lower_query:
            if "xxl" not in lower_title:
                return False
            if not any(k in lower_query for k in ["xxl 2", "xxl 3", "xxl 4"]):
                if bool(re.search(r"\bxxl\s*[234]\b", lower_title)) or "crystal menhir" in lower_title or "romastered" in lower_title:
                    return False
        # Se a busca for por Wing Commander Prophecy, exige Prophecy no título
        if "prophecy" in lower_query and "prophecy" not in lower_title:
            return False

    # 2. PS1 / PlayStation 1
    is_ps1 = (
        target_platform in ["ps1", "psx", "playstation", "psone"]
        or bool(re.search(r"\b(ps1|psx|playstation\s*1|psone)\b", lower_query))
    )
    if is_ps1:
        if bool(re.search(r"\b(gba|game\s*boy|snes|n64|switch|pc|steam|xbox|remake)\b", lower_title)):
            return False

    # 3. SNES / Super Nintendo
    is_snes = (
        target_platform in ["snes", "super nintendo"]
        or bool(re.search(r"\b(snes|super\s*nintendo)\b", lower_query))
    )
    if is_snes:
        if bool(re.search(r"\b(genesis|mega\s*drive|gba|ps1|switch|pc)\b", lower_title)):
            return False

    return True


def is_title_allowed(title: str, query: str, platform: Optional[str] = None) -> bool:
    """Verifica se o título do vídeo do YouTube é válido, não contém termos proibidos e respeita a plataforma."""
    lower_title = title.lower()
    lower_query = query.lower()

    for forbidden in FORBIDDEN_TITLE_TERMS:
        # Correspondência com fronteira de palavra
        if re.search(rf"\b{re.escape(forbidden)}\b", lower_title):
            return False

    # Filtro estrito de plataforma (GBA vs PS1 vs PC/Modern)
    if not check_platform_match(lower_title, lower_query, platform):
        return False

    # Extrai tokens específicos da busca (excluindo termos genéricos como "gameplay", "longplay")
    query_tokens = [
        w.lower() for w in re.findall(r"[\w-]+", query)
        if len(w) >= 3 and w.lower() not in GENERIC_QUERY_WORDS
    ]

    if query_tokens:
        # Pelo menos um token significativo do jogo deve constar no título
        has_match = any(token in lower_title for token in query_tokens)
        if not has_match:
            # Tenta sem hífens (ex: "v-rally" -> "vrally")
            flat_title = lower_title.replace("-", "").replace(" ", "")
            has_match = any(token.replace("-", "") in flat_title for token in query_tokens)
        return has_match

    return True


def search_youtube_candidates(query: str, max_candidates: int = 5, platform: Optional[str] = None) -> List[Dict[str, Any]]:
    """Busca candidatos via yt-dlp e aplica filtro semântico de título e duração."""
    ytdlp_bin = get_ytdlp_bin()
    clean_q = re.sub(r"-shorts|-tiktok|-ign|-gamespot|-review", "", query, flags=re.IGNORECASE)
    clean_q = " ".join(clean_q.split()).strip()

    search_target = f"ytsearch{max_candidates * 2}:{clean_q}"
    cmd = [
        ytdlp_bin,
        search_target,
        "--dump-json",
        "--flat-playlist",
        "--no-warnings",
    ]

    candidates = []
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        lines = proc.stdout.strip().splitlines()
        for line in lines:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue

            duration = int(item.get("duration") or 0)
            title = item.get("title", "")
            video_id = item.get("id") or item.get("url", "")
            if not video_id:
                continue

            video_url = item.get("webpage_url") or item.get("url")
            if not video_url or not video_url.startswith("http"):
                video_url = f"https://www.youtube.com/watch?v={video_id}"

            # Filtro 1: Duração entre 3 min (180s) e 10 horas (36000s) para aceitar longplays completos
            if duration < 180 or duration > 36000:
                continue

            # Filtro 2: Título sem termos proibidos e condizente com a query e plataforma
            if not is_title_allowed(title, query, platform=platform):
                continue

            candidates.append({
                "id": video_id,
                "url": video_url,
                "title": title,
                "duration": duration,
                "channel": item.get("channel") or item.get("uploader", ""),
            })

            if len(candidates) >= max_candidates:
                break
    except Exception as e:
        sys.stderr.write(f"⚠️ [SmartVideoPicker] Erro ao buscar candidatos no yt-dlp: {e}\n")

    return candidates


def get_direct_stream_url(video_url: str) -> Optional[str]:
    """Obtém a URL direta de streaming de vídeo (720p/480p) via yt-dlp para extração instantânea."""
    ytdlp_bin = get_ytdlp_bin()
    cmd = [
        ytdlp_bin,
        "-f", "bestvideo[height<=720]/best[height<=720]",
        "-g",
        video_url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        for line in proc.stdout.strip().splitlines():
            line = line.strip()
            if line.startswith("http"):
                return line
    except Exception as e:
        sys.stderr.write(f"⚠️ [SmartVideoPicker] Falha ao obter stream URL: {e}\n")
    return None


def calculate_sample_timestamps(duration: int) -> List[int]:
    """
    Calcula 4 timestamps distribuídos na parte útil do vídeo (ex: 22%, 40%, 58%, 76%),
    garantindo sempre >= 120s (evita intros) e <= duration - 60s (evita outros).
    """
    usable_start = max(120, int(duration * 0.15))
    usable_end = max(usable_start + 60, int(duration - 60))

    ratios = [0.22, 0.40, 0.58, 0.76]
    timestamps = []
    for r in ratios:
        t = int(duration * r)
        t = max(120, min(usable_end, t))
        timestamps.append(t)

    # Garante que sejam estritamente crescentes
    for i in range(1, len(timestamps)):
        if timestamps[i] <= timestamps[i - 1]:
            timestamps[i] = min(usable_end, timestamps[i - 1] + 35)

    return timestamps


def extract_frame_from_stream(stream_url: str, timestamp_sec: int, timeout_sec: int = 8) -> Optional[Image.Image]:
    """Extrai 1 frame exato via HTTP range diretamente para a memória usando FFmpeg."""
    ffmpeg_bin = get_ffmpeg_bin()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-headers", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36\r\n",
        "-ss", str(timestamp_sec),
        "-i", stream_url,
        "-frames:v", "1",
        "-q:v", "4",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout_sec)
        if proc.returncode == 0 and len(proc.stdout) > 5000:
            img = Image.open(io.BytesIO(proc.stdout))
            img.load()
            return img
    except Exception:
        pass
    return None


def build_video_contact_sheet(
    frames: List[Image.Image],
    timestamps: List[int],
) -> Tuple[str, Image.Image]:
    """
    Gera um mosaico 2x2 no formato widescreen 16:9 (640x360 pixels)
    contendo os 4 frames numerados [1] a [4] e com o tempo de cada momento.
    """
    canvas = Image.new("RGB", (640, 360), (8, 10, 16))
    draw = ImageDraw.Draw(canvas)

    # 4 Quadrantes Widescreen (316 x 176 cada, com separação de 4px)
    quadrant_boxes = [
        (2, 2, 316, 176),      # [1] Topo-Esquerda
        (322, 2, 316, 176),    # [2] Topo-Direita
        (2, 182, 316, 176),    # [3] Base-Esquerda
        (322, 182, 316, 176),  # [4] Base-Direita
    ]

    for idx, (qx, qy, qw, qh) in enumerate(quadrant_boxes):
        # Borda sutil de enquadramento
        draw.rectangle([qx, qy, qx + qw, qy + qh], outline=(30, 38, 54), width=1)

        if idx < len(frames) and frames[idx] is not None:
            frame = frames[idx].convert("RGB")
            thumb = ImageOps.contain(frame, (qw, qh), Image.Resampling.LANCZOS)
            offset_x = qx + (qw - thumb.width) // 2
            offset_y = qy + (qh - thumb.height) // 2
            canvas.paste(thumb, (offset_x, offset_y))

            t_str = format_seconds(timestamps[idx]) if idx < len(timestamps) else ""

            # Etiqueta visual no canto superior esquerdo do quadrante
            draw.rectangle(
                [qx + 6, qy + 6, qx + 72, qy + 26],
                fill=(10, 14, 22),
                outline=(245, 158, 11),
                width=1,
            )
            draw.text((qx + 10, qy + 9), f"[{idx + 1}] {t_str}", fill=(255, 255, 255))
        else:
            draw.text((qx + qw // 2 - 15, qy + qh // 2 - 8), "N/A", fill=(60, 70, 90))

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=75, optimize=True)
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
    return b64_str, canvas


def verify_video_quadrants_with_vision(
    contact_sheet_b64: str,
    query: str,
    num_frames: int,
    api_key: str,
    vision_model: str = "google/gemini-2.5-flash",
    platform: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Submete o Mosaico 2x2 do vídeo ao Juiz Visual Multimodal via OpenRouter.
    Rejeita menus parados, telas pretas, facecam/streamers e plataformas incorretas.
    """
    platform_hint = ""
    lower_q = query.lower()
    is_gba = (
        (platform and "gba" in platform.lower())
        or any(w in lower_q for w in ["gba", "game boy", "gameboy", "advance"])
    )
    if is_gba:
        platform_hint = (
            "CRITÉRIO CRÍTICO DE PLATAFORMA (GAME BOY ADVANCE):\n"
            "- O jogo DEVE ser OBRIGATORIAMENTE a versão de Game Boy Advance (resolução nativa portátil 240x160, 3:2, texturas pixeladas/renderização de software típica do GBA).\n"
            "- REJEITE IMEDIATAMENTE se a imagem for da versão de PlayStation 1, PlayStation 2, PC em alta resolução, Nintendo Switch ou remake 3D moderno!\n"
        )
        if "asterix" in lower_q and "xxl" in lower_q:
            platform_hint += (
                "- Para Asterix & Obelix XXL, DEVE ser a aventura 3D poligonal com câmera em terceira pessoa seguindo o personagem no GBA (REJEITE jogos 2D side-scrolling como Paf! Par Toutatis!).\n"
            )
    elif any(w in lower_q for w in ["ps1", "psx", "playstation"]):
        platform_hint = (
            "CRITÉRIO DE PLATAFORMA (PLAYSTATION 1):\n"
            "- O jogo deve ser a versão original de PS1 (32-bit clássico com texturas sem filtro bilinear).\n"
        )

    prompt_text = (
        f"Você é o Diretor de Edição do canal retrô Bear Pixel. Preciso de uma cena de gameplay em ação para: '{query}'. "
        f"Analise os 4 momentos do vídeo [1], [2], [3] e [4] (temos {num_frames} frames do vídeo).\n"
        f"{platform_hint}"
        "Rejeite telas pretas, telas de loading/menu estático, telas de título paradas, vídeos com facecam/webcam de pessoas, "
        "filmagens com câmera externa de console físico/mãos segurando videogame, qualquer marca d'água/logo de canal na tela "
        "ou se for claramente a plataforma/versão errada do jogo (deve ser captura digital direta limpa do jogo em ação). "
        "Retorne ESTRITAMENTE um JSON no formato: "
        '{"best_quadrant": <1, 2, 3, 4 ou 0 se todos os 4 frames forem ruins/plataforma errada/tiverem facecam/tiverem marca dagua/forem filmagem de console>, "reason": "<motivo curto em português>"}'
    )

    req_body = {
        "model": vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{contact_sheet_b64}"
                        },
                    },
                ],
            }
        ],
        "temperature": 0.1,
        "max_tokens": 160,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ai-video-studio",
        "X-Title": "Bear Pixel - Video Smart Picker",
    }

    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(req_body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()

            if "```json" in content:
                content = content.split("```json", 1)[1].split("```", 1)[0].strip()
            elif "```" in content:
                content = content.split("```", 1)[1].split("```", 1)[0].strip()

            parsed = json.loads(content)
            choice = int(parsed.get("best_quadrant", 0))
            reason = str(parsed.get("reason", "Sem justificativa")).strip()

            if choice < 0 or choice > num_frames:
                choice = 0
            return {"best_quadrant": choice, "reason": reason}
    except Exception as e:
        sys.stderr.write(f"⚠️ [Juiz Visual Vídeo - Falha API]: {e}\n")
        return {"best_quadrant": 0, "reason": f"Erro de comunicação: {e}"}


def smart_pick_video(
    query: str,
    duration_sec: int = 10,
    max_candidates: int = 4,
    use_vision: bool = True,
    vision_model: Optional[str] = None,
    platform: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Função principal do Seletor Visual Inteligente de Vídeos:
      1. Pesquisa e filtra até max_candidates vídeos no YouTube.
      2. Para cada vídeo, extrai 4 frames rápidos via stream range HTTP.
      3. Monta o mosaico 2x2 e consulta o Juiz Visual.
      4. Se aprovado, retorna a URL e o timestamp exato do início do clipe.
      5. Se rejeitado, avança para o próximo candidato.
    """
    load_env_variables()
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not vision_model:
        vision_model = os.environ.get("OPENROUTER_VISION_MODEL", "google/gemini-2.5-flash").strip()

    has_vision = bool(use_vision and api_key and api_key != "COLE_SUA_CHAVE_AQUI")

    plat_str = f" [Plataforma: {platform.upper()}]" if platform else ""
    log(f"\n🎮 [Smart Video Picker] Buscando gameplay em ação para: '{query}'{plat_str}")
    log(f"   Duração desejada do clipe: {duration_sec}s")
    log(f"   Juiz Visual: {'ATIVO (' + vision_model + ')' if has_vision else 'DESATIVADO (Fallback Direto)'}")

    candidates = search_youtube_candidates(query, max_candidates=max_candidates, platform=platform)
    if not candidates:
        log(f"❌ Nenhum vídeo candidato aceito no filtro inicial para: '{query}'")
        return None

    log(f"📋 Encontrados {len(candidates)} vídeos candidatos filtrados:")
    for idx, c in enumerate(candidates, 1):
        log(f"   [{idx}] {c['title']} ({format_seconds(c['duration'])}) - {c['url']}")

    for idx, candidate in enumerate(candidates, 1):
        v_url = candidate["url"]
        v_title = candidate["title"]
        v_dur = candidate["duration"]

        log(f"\n🔍 [Vídeo {idx}/{len(candidates)}] Inspecionando: \"{v_title}\"")
        log(f"   -> Obtendo stream direto para amostragem...")
        stream_url = get_direct_stream_url(v_url)
        if not stream_url:
            log("   ⚠️ Falha ao obter stream direto deste vídeo. Pulando...")
            continue

        sample_times = calculate_sample_timestamps(v_dur)
        log(f"   -> Extraindo 4 momentos úteis: {[format_seconds(t) for t in sample_times]}")

        extracted_frames = []
        valid_times = []
        for t in sample_times:
            frame = extract_frame_from_stream(stream_url, t, timeout_sec=8)
            if frame:
                extracted_frames.append(frame)
                valid_times.append(t)

        if len(extracted_frames) < 2:
            log("   ⚠️ Menos de 2 frames puderam ser extraídos do stream. Pulando para o próximo...")
            continue

        # Se visão não estiver ativa, seleciona o frame central
        if not has_vision:
            chosen_idx = len(valid_times) // 2
            chosen_time = valid_times[chosen_idx]
            log(f"🎉 Vídeo selecionado (modo sem visão): Início em {format_seconds(chosen_time)}")
            return {
                "status": "ok",
                "url": v_url,
                "video_id": candidate["id"],
                "title": v_title,
                "start_time": chosen_time,
                "start_str": format_seconds(chosen_time),
                "duration": duration_sec,
                "end_time": chosen_time + duration_sec,
                "end_str": format_seconds(chosen_time + duration_sec),
                "quadrant": chosen_idx + 1,
                "reason": "Seleção por fallback sem visão computacional",
            }

        # Monta o Mosaico 2x2
        log(f"🖼️  Montando Mosaico 2x2 ({len(extracted_frames)} frames)...")
        contact_sheet_b64, _ = build_video_contact_sheet(extracted_frames, valid_times)

        # Consulta o Juiz Visual
        log(f"👁️  Consultando Juiz Visual no OpenRouter ({vision_model})...")
        judgement = verify_video_quadrants_with_vision(
            contact_sheet_b64=contact_sheet_b64,
            query=query,
            num_frames=len(extracted_frames),
            api_key=api_key,
            vision_model=vision_model,
            platform=platform,
        )

        choice = judgement.get("best_quadrant", 0)
        reason = judgement.get("reason", "Sem motivo especificado")

        if choice > 0 and choice <= len(valid_times):
            chosen_time = valid_times[choice - 1]
            log(f"🎬 [Juiz Visual APROVOU] Quadrante [{choice}] em {format_seconds(chosen_time)}!")
            log(f"   Motivo: \"{reason}\"")
            log(f"   Vídeo: {v_title} ({v_url})")

            return {
                "status": "ok",
                "url": v_url,
                "video_id": candidate["id"],
                "title": v_title,
                "start_time": chosen_time,
                "start_str": format_seconds(chosen_time),
                "duration": duration_sec,
                "end_time": chosen_time + duration_sec,
                "end_str": format_seconds(chosen_time + duration_sec),
                "quadrant": choice,
                "reason": reason,
            }
        else:
            log(f"🚫 [Juiz Visual REJEITOU] Vídeo descartado (menu parado/loading/facecam/logo).")
            log(f"   Motivo: \"{reason}\"")
            log(f"   Avançando para o próximo candidato...")

    log(f"\n❌ Nenhum dos {len(candidates)} vídeos passou pelo crivo do Juiz Visual para: '{query}'")
    # Fallback seguro: pega o primeiro candidato com timestamp de segurança
    if candidates:
        first = candidates[0]
        safe_time = 150
        log(f"⚠️ Usando fallback de segurança no primeiro candidato em {format_seconds(safe_time)}")
        return {
            "status": "fallback",
            "url": first["url"],
            "video_id": first["id"],
            "title": first["title"],
            "start_time": safe_time,
            "start_str": format_seconds(safe_time),
            "duration": duration_sec,
            "end_time": safe_time + duration_sec,
            "end_str": format_seconds(safe_time + duration_sec),
            "quadrant": 0,
            "reason": "Fallback de contingência",
        }

    return None


def main():
    parser = argparse.ArgumentParser(description="Seletor Visual Inteligente de Vídeos para B-Roll do Bear Pixel")
    parser.add_argument("query", help="Termo de busca (ex: 'V-Rally 3 GBA gameplay')")
    parser.add_argument("--duration", type=int, default=10, help="Duração do clipe em segundos (padrão: 10s)")
    parser.add_argument("--max-candidates", type=int, default=4, help="Número máximo de vídeos a testar")
    parser.add_argument("--platform", default=None, help="Plataforma estrita exigida (ex: gba, ps1, snes)")
    parser.add_argument("--no-vision", action="store_true", help="Desabilitar validação visual por IA")
    parser.add_argument("--vision-model", default=None, help="Modelo multimodal do OpenRouter")
    parser.add_argument("--json", action="store_true", help="Emite estritamente o JSON resultante em stdout")
    args = parser.parse_args()

    result = smart_pick_video(
        query=args.query,
        duration_sec=args.duration,
        max_candidates=args.max_candidates,
        use_vision=not args.no_vision,
        vision_model=args.vision_model,
        platform=args.platform,
    )

    if args.json:
        if result:
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(0)
        else:
            print(json.dumps({"status": "error", "message": "Nenhum vídeo aprovado"}))
            sys.exit(1)

    if result is None:
        sys.exit(1)


if __name__ == "__main__":
    main()
