#!/usr/bin/env python3
"""
Motor de B-Roll Inteligente para o Remotion Studio:
Monta a timeline de imagens (.jpg, .png, .webp) e vídeos (.mp4, .webm, .mov) de `public/broll/`.

Modos de Operação:
  1. Modo IA Diretor (OpenRouter / Claude Sonnet 4.5):
     Ativado automaticamente quando OPENROUTER_API_KEY estiver configurada ou via flag --ai-director.
     Analisa a narração em `voice_chapters.json`, a lista de clipes com durações (ffprobe)
     e a composição alvo para gerar cortes cinematográficos semânticos, ritmo adaptativo e motion.
  2. Modo Fallback / Regras:
     - Tags `[broll: nome]` em assets/script_cues.json (Modo Roteiro)
     - Distribuição cronológica e ritmada de arquivos enumerados (01_, 02_, etc.)

Uso:
  ./.venv/bin/python build_broll_timeline.py
  ./.venv/bin/python build_broll_timeline.py --ai-director --style BearPixelZelda
  ./.venv/bin/python build_broll_timeline.py --no-ai
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MOTIONS = ["zoom-in", "zoom-out", "pan-right", "pan-left"]
DEFAULT_STYLES = [
    "BearPixelCountdown",
    "BearPixelZelda",
    "NomadArchiveEssay",
    "FacelessShort",
]


def load_env_file(env_path: Path):
    """Carrega variáveis de ambiente do .env sem depender de bibliotecas externas."""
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
    except Exception as e:
        print(f"[Aviso] Falha ao ler {env_path}: {e}")


def get_media_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return "video" if ext in VIDEO_EXTS else "image"


def get_media_duration_sec(file_path: Path) -> float:
    """Extrai a duração em segundos de vídeos usando ffprobe."""
    if file_path.suffix.lower() in IMAGE_EXTS:
        return 0.0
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
                str(file_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=True,
        )
        val = res.stdout.strip()
        return round(float(val), 2) if val else 0.0
    except Exception:
        return 0.0


def call_ai_director(
    api_key: str,
    model: str,
    composition_style: str,
    total_frames: int,
    fps: int,
    voice_chapters: List[Dict[str, Any]],
    available_files: List[Dict[str, Any]],
) -> Optional[List[Dict[str, Any]]]:
    """Chama a API do OpenRouter para atuar como Diretor Audiovisual com Claude Sonnet 4.5."""
    print(f"[AI Director] Convocando Claude ({model}) via OpenRouter...")
    print(f"  -> Estilo: {composition_style} | Duração: {total_frames} frames ({round(total_frames / fps, 1)}s)")
    print(f"  -> Capítulos de voz: {len(voice_chapters)} frases | Clipes disponíveis: {len(available_files)}")

    system_prompt = (
        "Você é um Diretor Audiovisual Sênior e Editor de Vídeo especialista no canal Bear Pixel (estilo video-essay refinado com Remotion).\n"
        "Sua missão é gerar estritamente a timeline de B-Roll (JSON) para um vídeo de alta retenção, intercalando estrategicamente VÍDEO e IMAGEM ESTÁTICA ANIMADA.\n\n"
        "Diretrizes de Direção e Ritmo:\n"
        "1. media_type: 'video' (duração de 4s a 8s = 120 a 240 frames @ 30fps):\n"
        "   - Use sempre que a narração descrever ação, gameplay fluido, combate, chefes, exploração de mapas, mecânicas de jogo ou trilha sonora.\n"
        "2. media_type: 'image' (duração de 3s a 5s = 90 a 150 frames @ 30fps):\n"
        "   - Use sempre que a narração citar lançamento de jogo (Box Art/Capa oficial), hardware/specs técnicos (chip, placa-mãe, console), revistas de época ou criadores/diretores.\n"
        "3. Continuidade absoluta: a timeline DEVE cobrir de 0 até exatamente totalFrames, sem lacunas.\n"
        "   O primeiro clipe começa em startFrame: 0, e cada clipe seguinte começa exatamente em startFrame + durationInFrames do anterior.\n"
        "4. Movimentos de câmera (camera_effect): 'zoom-in', 'zoom-out', 'pan-right' ou 'pan-left'.\n"
        "5. Retorne SOMENTE um JSON Array válido, sem introduções ou explicações fora do bloco JSON."
    )

    user_payload = {
        "style": composition_style,
        "totalFrames": total_frames,
        "fps": fps,
        "voiceChapters": voice_chapters,
        "availableBrollFiles": available_files,
        "jsonSchema": [
            {
                "src": "broll/<nome_do_arquivo>",
                "type": "video ou image",
                "media_type": "video ou image",
                "startFrame": 0,
                "durationInFrames": 120,
                "camera_effect": "zoom-in | zoom-out | pan-right | pan-left",
                "motion": "zoom-in | zoom-out | pan-right | pan-left",
                "caption_label": "Etiqueta na tela (ex: CPU MIPS R3000A • 33.8 MHz)",
                "tech_card": "Specs opcionais (ex: 32-BIT RISC • 2MB RAM)",
                "zoom_intensity": 1.08,
                "transition": "fade | cut | wipe",
                "motion_card": False,
                "highlight_text": "Texto opcional para destaque na tela",
            }
        ],
    }

    req_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Crie a timeline de B-Roll para este vídeo:\n{json.dumps(user_payload, ensure_ascii=False, indent=2)}",
            },
        ],
        "temperature": 0.2,
        "max_tokens": 8192,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ai-video-studio",
        "X-Title": "AI Video Studio - B-Roll Director",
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

            # Remove delimitadores markdown se presentes
            if "```json" in content:
                content = content.split("```json", 1)[1].split("```", 1)[0].strip()
            elif "```" in content:
                content = content.split("```", 1)[1].split("```", 1)[0].strip()

            timeline = json.loads(content)
            if isinstance(timeline, list) and len(timeline) > 0:
                print(f"[AI Director] Sucesso! Claude gerou {len(timeline)} cenas cinematográficas.")
                return timeline
            else:
                print("[AI Director] Resposta da API não retornou uma lista válida de cenas.")
                return None
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8", errors="ignore")
        print(f"[AI Director] Erro HTTP da OpenRouter ({e.code}): {err_msg}")
        return None
    except Exception as e:
        print(f"[AI Director] Erro inesperado ao consultar OpenRouter: {e}")
        return None


def run_fallback_timeline(
    available_files: List[str],
    cues: List[Dict[str, Any]],
    captions: List[Dict[str, Any]],
    broll_dir: Path,
    total_frames: int,
    fps: int,
) -> List[Dict[str, Any]]:
    """Modo 1 e Modo 2/3 clássicos por regras (garante compatibilidade retroativa total)."""
    timeline = []

    # MODO 1: Tags explícitas [broll: arquivo] no roteiro
    resolved_cues = []
    for c in cues:
        req = c.get("file", "")
        stem = Path(req).stem
        if (broll_dir / req).exists():
            resolved_cues.append({**c, "file": req})
        else:
            matches = sorted(
                [f for f in available_files if Path(f).stem == stem],
                key=lambda x: 0 if get_media_type(x) == "video" else 1,
            )
            if matches:
                resolved_cues.append({**c, "file": matches[0]})

    valid_cues = resolved_cues
    if valid_cues and captions:
        print(f"[B-Roll Engine] Modo 1 (Roteiro Cues): Sincronizando {len(valid_cues)} tags com o Whisper...")
        cue_frames = []
        for idx, cue in enumerate(valid_cues):
            w_idx = min(cue.get("wordIndex", 0), len(captions) - 1)
            start_sec = captions[w_idx]["start"] if w_idx >= 0 and captions else 0.0
            start_frame = 0 if idx == 0 else int(start_sec * fps)
            cue_frames.append((start_frame, cue["file"]))

        for i, (sf, fname) in enumerate(cue_frames):
            next_sf = cue_frames[i + 1][0] if i + 1 < len(cue_frames) else total_frames
            dur = max(30, next_sf - sf)
            clean_label = Path(fname).stem.replace("_", " ").title()
            clean_label = re.sub(r"^\d+\s*", "", clean_label)
            timeline.append({
                "src": f"broll/{fname}",
                "type": get_media_type(fname),
                "media_type": get_media_type(fname),
                "startFrame": sf,
                "durationInFrames": dur,
                "motion": MOTIONS[i % len(MOTIONS)],
                "caption_label": clean_label,
                "tech_card": "BEAR PIXEL • ARQUIVO RETRÔ",
                "zoom_intensity": 1.10,
                "transition": "fade",
                "motion_card": False,
                "highlight_text": "",
            })
    else:
        # MODO 2 & 3: Distribuição cronológica de arquivos em public/broll/
        print(f"[B-Roll Engine] Modo 2/3 (Automático/Enumerado): Distribuindo {len(available_files)} arquivos de public/broll/...")
        target_shot_frames = 210  # ~7 segundos por tomada
        num_shots = max(len(available_files), round(total_frames / target_shot_frames))
        shot_len = total_frames // num_shots

        for i in range(num_shots):
            fname = available_files[i % len(available_files)]
            sf = i * shot_len
            dur = (total_frames - sf) if i == num_shots - 1 else shot_len
            clean_label = Path(fname).stem.replace("_", " ").title()
            clean_label = re.sub(r"^\d+\s*", "", clean_label)
            timeline.append({
                "src": f"broll/{fname}",
                "type": get_media_type(fname),
                "media_type": get_media_type(fname),
                "startFrame": sf,
                "durationInFrames": dur,
                "motion": MOTIONS[i % len(MOTIONS)],
                "caption_label": clean_label,
                "tech_card": "BEAR PIXEL • ARQUIVO RETRÔ",
                "zoom_intensity": 1.10,
                "transition": "fade",
                "motion_card": False,
                "highlight_text": "",
            })

    return timeline


def main():
    parser = argparse.ArgumentParser(description="Motor de B-Roll Inteligente para o Remotion Studio")
    parser.add_argument("--ai-director", action="store_true", help="Força a direção audiovisual via OpenRouter")
    parser.add_argument("--no-ai", action="store_true", help="Desativa IA e usa apenas regras heurísticas")
    parser.add_argument("--style", default=None, help="Estilo da composição (ex: BearPixelZelda, BearPixelCountdown, NomadArchiveEssay, FacelessShort)")
    args = parser.parse_args()

    # Raiz do projeto e diretórios
    project_root = Path(__file__).resolve().parent.parent
    remotion_dir = project_root / "remotion-studio"
    toolkit_dir = project_root / "faceless-toolkit"
    broll_dir = remotion_dir / "public/broll"
    broll_dir.mkdir(parents=True, exist_ok=True)

    # Carrega variáveis do .env
    load_env_file(project_root / ".env")
    load_env_file(toolkit_dir / ".env")

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    model = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()

    meta_file = remotion_dir / "src/video-meta.json"
    chapters_file = remotion_dir / "src/voice_chapters.json"
    captions_file = remotion_dir / "src/captions.json"
    cues_file = toolkit_dir / "assets/script_cues.json"
    out_timeline = remotion_dir / "src/broll-timeline.json"

    fps = 30
    from auto_broll_director import (
        get_exact_audio_duration_and_frames,
        run_rule_based_director,
        normalize_timeline_for_remotion,
        sanitize_no_double_slash,
    )

    exact_dur_sec, total_frames = get_exact_audio_duration_and_frames(remotion_dir, fps=fps)
    meta = {
        "durationInSeconds": exact_dur_sec,
        "durationInFrames": total_frames,
        "fps": fps,
    }
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"🎙️ [Áudio] Duração exata: {exact_dur_sec}s -> {total_frames} frames ({round(total_frames/fps, 1)}s)")

    captions = json.loads(captions_file.read_text(encoding="utf-8")) if captions_file.exists() else []
    cues = json.loads(cues_file.read_text(encoding="utf-8")) if cues_file.exists() else []

    # Carrega voice_chapters se existir (ou gera dinamicamente se houver srt)
    voice_chapters = []
    if chapters_file.exists():
        voice_chapters = json.loads(chapters_file.read_text(encoding="utf-8"))
    else:
        srt_asset = toolkit_dir / "assets/voiceover.srt"
        if srt_asset.exists():
            from transcribe import parse_srt_to_chapters
            voice_chapters = parse_srt_to_chapters(srt_asset.read_text(encoding="utf-8"), fps=fps)

    available_names = sorted(
        [
            f.name
            for f in broll_dir.iterdir()
            if f.is_file() and f.suffix.lower() in (VIDEO_EXTS | IMAGE_EXTS)
        ]
    )

    if not available_names:
        print("[B-Roll Engine] Nenhum arquivo encontrado em public/broll/. Gravando timeline vazia.")
        out_timeline.write_text("[]", encoding="utf-8")
        return

    # Extrai metadados e duração dos clipes via ffprobe
    detailed_files = []
    for fname in available_names:
        fpath = broll_dir / fname
        dur_sec = get_media_duration_sec(fpath)
        detailed_files.append({
            "filename": fname,
            "type": get_media_type(fname),
            "duration_sec": dur_sec,
            "duration_frames": int(round(dur_sec * fps)) if dur_sec > 0 else 0,
        })

    # Determina o estilo alvo
    style = args.style or "BearPixelCountdown"

    # Decide se aciona o AI Director
    has_valid_key = bool(api_key and api_key != "COLE_SUA_CHAVE_AQUI")
    should_use_ai = (args.ai_director or has_valid_key) and not args.no_ai

    timeline = None
    if should_use_ai:
        if not has_valid_key:
            print("[AI Director] Chave da OpenRouter ausente ou com placeholder 'COLE_SUA_CHAVE_AQUI' no .env.")
            print("  -> Use seu token no .env para ativar a direção inteligente. Prosseguindo com o fallback...")
        else:
            timeline = call_ai_director(
                api_key=api_key,
                model=model,
                composition_style=style,
                total_frames=total_frames,
                fps=fps,
                voice_chapters=voice_chapters,
                available_files=detailed_files,
            )

    # Se a IA não foi chamada ou falhou, executa o fallback semântico
    if not timeline:
        print("[B-Roll Engine] Executando gerador por regras heurísticas (Fallback)...")
        existing_assets = [{"file": f, "type": get_media_type(f)} for f in available_names]
        timeline = run_rule_based_director(
            existing_assets=existing_assets,
            voice_chapters=voice_chapters,
            total_frames=total_frames,
            fps=fps,
        )

    final_timeline = sanitize_no_double_slash(
        normalize_timeline_for_remotion(
            raw_timeline=timeline,
            broll_dir=broll_dir,
            total_frames=total_frames,
            fps=fps,
            composition_style=style,
        )
    )

    serialized = json.dumps(final_timeline, ensure_ascii=False, indent=2)
    out_timeline.write_text(serialized, encoding="utf-8")
    (remotion_dir / "public/broll-timeline.json").write_text(serialized, encoding="utf-8")
    print(f"[B-Roll Engine] Timeline salva com {len(final_timeline)} cenas em: {out_timeline}")


if __name__ == "__main__":
    main()
