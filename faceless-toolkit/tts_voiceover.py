#!/usr/bin/env python3
"""
Gera narração neural (Microsoft Edge Neural TTS) a partir de um arquivo .txt ou texto direto.
Extrai tags [broll: nome_do_arquivo.mp4/jpg] do roteiro sem lê-las em voz alta!
Também calcula a duração exata do áudio em segundos/frames e atualiza remotion-studio/src/video-meta.json.

Uso:
  ./.venv/bin/python tts_voiceover.py roteiros/gearless_en.txt [en-US-AndrewMultilingualNeural]
"""
import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import edge_tts


def parse_script_and_cues(raw: str):
    """
    Extrai tags [broll: arquivo.ext] do roteiro, associando cada tag às primeiras palavras
    da frase seguinte, e retorna (texto_limpo_para_voz, lista_de_cues).
    """
    cleaned_lines = []
    cues = []
    pending_broll = None

    for line in raw.splitlines():
        s = line.strip().lstrip("│").strip()
        if not s:
            continue

        # Detecta [broll: nome_do_arquivo.mp4] na linha
        broll_matches = re.findall(r"\[broll:\s*([^\]]+?)\s*\]", s, flags=re.IGNORECASE)
        if broll_matches:
            pending_broll = broll_matches[-1].strip()
            s = re.sub(r"\[broll:\s*[^\]]+?\]", "", s, flags=re.IGNORECASE).strip()
            if not s:
                continue

        # Ignora linhas de cabeçalho Markdown ou direções técnicas antigas
        if s.startswith("#"):
            continue
        if re.match(r"^[•\-\*]\s*(Visual|Narração|Tradução|Pontos do Roteiro)", s, re.IGNORECASE):
            continue
        if s.startswith("(Tradução/Versão"):
            continue

        s = re.sub(r"^[•\-\*]\s*", "", s).strip('"“”').strip()
        if not s:
            continue

        # Se havia um [broll: ...] aguardando a próxima frase falada, vincula ao índice de palavras atual
        if pending_broll:
            words_so_far = sum(len(re.findall(r"\w+", prev)) for prev in cleaned_lines)
            anchor_words = re.findall(r"\w+", s.lower())[:4]
            cues.append({
                "file": pending_broll,
                "wordIndex": words_so_far,
                "anchor": anchor_words,
            })
            pending_broll = None

        cleaned_lines.append(s)

    return "\n".join(cleaned_lines), cues


async def generate(text: str, voice: str, out_file: Path, rate: str = "+12%", pitch: str = "-2Hz"):
    raw_mp3 = out_file.with_name("voiceover_raw.mp3")
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
            await communicate.save(str(raw_mp3))
            break
        except Exception:
            if attempt == 2:
                raise
            await asyncio.sleep(1.5)

    # Aplica cadeia de aquecimento de voz de estúdio (EQ + Compressor + Normalização -14 LUFS)
    ffmpeg = Path.home() / ".local/bin/ffmpeg"
    cmd = [
        str(ffmpeg if ffmpeg.exists() else "ffmpeg"),
        "-y", "-v", "error",
        "-i", str(raw_mp3),
        "-af", (
            "equalizer=f=140:t=q:w=1.2:g=2.5,"
            "equalizer=f=3400:t=q:w=1.4:g=2.0,"
            "acompressor=threshold=-18dB:ratio=3:attack=5:release=80:makeup=3,"
            "loudnorm=I=-14:TP=-1.5:LRA=11"
        ),
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "192k",
        str(out_file),
    ]
    subprocess.run(cmd, check=True)
    raw_mp3.unlink(missing_ok=True)


def get_audio_duration(audio_file: Path) -> float:
    ffprobe = Path.home() / ".local/bin/ffprobe"
    cmd = [
        str(ffprobe if ffprobe.exists() else "ffprobe"),
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_file),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def main():
    if len(sys.argv) < 2:
        print("Uso: ./.venv/bin/python tts_voiceover.py <arquivo.txt | 'Texto'> [voz]")
        sys.exit(1)

    arg1 = sys.argv[1]
    voice = sys.argv[2] if len(sys.argv) > 2 else "en-US-AndrewMultilingualNeural"
    rate = sys.argv[3] if len(sys.argv) > 3 else "+0%"

    potential_path = Path(arg1)
    if potential_path.is_file():
        print(f"Lendo roteiro do arquivo: {potential_path}")
        raw_text = potential_path.read_text(encoding="utf-8")
    else:
        raw_text = arg1

    text, cues = parse_script_and_cues(raw_text)
    if not text:
        print("Erro: O roteiro ficou vazio após limpeza.")
        sys.exit(1)

    out_dir = Path(__file__).resolve().parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "voiceover.mp3"
    cues_file = out_dir / "script_cues.json"
    cues_file.write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Gerando narração ({len(text.split())} palavras, {len(cues)} cues de B-Roll) com a voz '{voice}' (rate={rate})...")
    asyncio.run(generate(text, voice, out_file, rate))

    repo_root = Path(__file__).resolve().parent.parent
    remotion_public = repo_root / "remotion-studio/public/voiceover.mp3"
    remotion_public.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out_file, remotion_public)

    duration_sec = get_audio_duration(out_file)
    fps = 30
    duration_frames = int(duration_sec * fps) + 45

    meta_path = repo_root / "remotion-studio/src/video-meta.json"
    meta_path.write_text(
        json.dumps(
            {
                "durationInSeconds": round(duration_sec, 2),
                "durationInFrames": duration_frames,
                "fps": fps,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"Narração salva ({duration_sec:.1f}s / {duration_frames} frames) em: {remotion_public}")


if __name__ == "__main__":
    main()
