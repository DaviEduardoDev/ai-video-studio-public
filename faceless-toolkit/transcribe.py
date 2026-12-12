#!/usr/bin/env python3
"""
Transcreve um arquivo de áudio/vídeo (.mp3, .wav, .mp4) localmente usando Faster-Whisper
e gera:
  1. captions.json: Timestamps detalhados palavra por palavra (word-level) para o Remotion.
  2. .srt: Legenda tradicional formatada.
  3. voice_chapters.json: Resumo ultraleve (< 500 tokens) com frases completas,
     start_sec, end_sec, start_frame (30fps) e end_frame para a IA sincronizar animações.

Uso:
  ./.venv/bin/python transcribe.py caminho/do/audio.mp3 [modelo=small]
  ./.venv/bin/python transcribe.py --from-srt caminho/legenda.srt
"""
import json
import sys
from pathlib import Path


def format_srt_time(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def parse_srt_to_chapters(srt_content: str, fps: int = 30):
    chapters = []
    blocks = srt_content.strip().split("\n\n")
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            try:
                item_id = int(lines[0])
            except ValueError:
                item_id = len(chapters) + 1
            times = lines[1].split("-->")

            def parse_time(t_str: str) -> float:
                parts = t_str.strip().replace(",", ".").split(":")
                return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])

            start_sec = round(parse_time(times[0]), 2)
            end_sec = round(parse_time(times[1]), 2)
            text = " ".join(lines[2:])
            chapters.append({
                "id": item_id,
                "text": text,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "start_frame": int(round(start_sec * fps)),
                "end_frame": int(round(end_sec * fps)),
            })
    return chapters


def save_outputs(audio_or_srt_path: Path, words_list: list, srt_lines: list, voice_chapters: list):
    remotion_dir = Path(__file__).resolve().parent.parent / "remotion-studio"
    remotion_captions = remotion_dir / "src/captions.json"
    remotion_chapters = remotion_dir / "src/voice_chapters.json"

    local_json = audio_or_srt_path.with_suffix(".captions.json")
    local_srt = audio_or_srt_path.with_suffix(".srt")
    local_chapters = audio_or_srt_path.parent / "voice_chapters.json"

    # Salva captions detalhados apenas se houver palavras
    if words_list:
        remotion_captions.write_text(json.dumps(words_list, ensure_ascii=False, indent=2), encoding="utf-8")
        local_json.write_text(json.dumps(words_list, ensure_ascii=False, indent=2), encoding="utf-8")

    if srt_lines:
        local_srt.write_text("\n".join(srt_lines), encoding="utf-8")

    # Salva o resumo ultraleve de capítulos (< 500 tokens)
    remotion_chapters.write_text(json.dumps(voice_chapters, ensure_ascii=False, indent=2), encoding="utf-8")
    local_chapters.write_text(json.dumps(voice_chapters, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"  -> Resumo leve de sincronia gerado: {remotion_chapters} ({len(voice_chapters)} frases)")
    print(f"  -> Resumo local:                    {local_chapters}")


def main():
    if len(sys.argv) < 2:
        print("Uso:")
        print("  ./.venv/bin/python transcribe.py <arquivo-de-audio-ou-video> [modelo=small]")
        print("  ./.venv/bin/python transcribe.py --from-srt <arquivo.srt>")
        sys.exit(1)

    # Modo rápido a partir de SRT existente
    if sys.argv[1] == "--from-srt":
        if len(sys.argv) < 3:
            print("Erro: informe o caminho do arquivo .srt")
            sys.exit(1)
        srt_path = Path(sys.argv[2]).resolve()
        if not srt_path.exists():
            print(f"Erro: arquivo não encontrado: {srt_path}")
            sys.exit(1)
        srt_content = srt_path.read_text(encoding="utf-8")
        chapters = parse_srt_to_chapters(srt_content, fps=30)
        save_outputs(srt_path, words_list=[], srt_lines=[], voice_chapters=chapters)
        print("Capítulos extraídos com sucesso do arquivo SRT!")
        return

    from faster_whisper import WhisperModel

    audio_path = Path(sys.argv[1]).resolve()
    model_size = sys.argv[2] if len(sys.argv) > 2 else "small"

    if not audio_path.exists():
        print(f"Erro: arquivo não encontrado: {audio_path}")
        sys.exit(1)

    print(f"[1/3] Carregando modelo Faster-Whisper '{model_size}' na CPU (int8)...")
    model = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=8)

    print(f"[2/3] Transcrevendo '{audio_path.name}' com timestamps por palavra...")
    segments, info = model.transcribe(
        str(audio_path),
        language="pt",
        word_timestamps=True,
        vad_filter=True,
    )

    words_list = []
    srt_lines = []
    voice_chapters = []
    fps = 30
    idx = 1

    for segment in segments:
        clean_text = segment.text.strip()
        if segment.words:
            for w in segment.words:
                clean_word = w.word.strip()
                if clean_word:
                    words_list.append({
                        "word": clean_word,
                        "start": round(w.start, 2),
                        "end": round(w.end, 2),
                    })
        if clean_text:
            s_sec = round(segment.start, 2)
            e_sec = round(segment.end, 2)
            s_frame = int(round(s_sec * fps))
            e_frame = int(round(e_sec * fps))
            voice_chapters.append({
                "id": idx,
                "text": clean_text,
                "start_sec": s_sec,
                "end_sec": e_sec,
                "start_frame": s_frame,
                "end_frame": e_frame,
            })
        srt_lines.append(
            f"{idx}\n{format_srt_time(segment.start)} --> {format_srt_time(segment.end)}\n{clean_text}\n"
        )
        idx += 1

    print(f"[3/3] Concluído! {len(words_list)} palavras sincronizadas em {len(voice_chapters)} frases/capítulos.")
    save_outputs(audio_path, words_list, srt_lines, voice_chapters)


if __name__ == "__main__":
    main()
