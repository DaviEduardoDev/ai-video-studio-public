#!/usr/bin/env python3
"""
process_gba_voice.py — Processador e Masterizador da Narração do GBA 3D
Canal: Bear Pixel BR

Etapas:
  1. Carrega recordings/gba_3d_sem_cpu/narracao_bruta.wav
  2. Executa cortes cirúrgicos:
     - Remove repetição em [108.30s - 113.10s] ("mas alguns estúdios de desenvolvimento...")
     - Remove take 1 de encerramento em [634.30s - 651.20s], mantendo o take 2 completo
  3. Aplica cadeia de masterização de broadcast EBU R128 (-14 LUFS / EQ / Denoise / De-Esser / Compressor)
  4. Exporta para:
     - recordings/gba_3d_sem_cpu/narracao_mastered.wav
     - remotion-studio/public/voiceover.mp3
     - faceless-toolkit/assets/voiceover.mp3
  5. Roda Faster-Whisper para gerar legendas sincronizadas (captions.json) e capítulos (voice_chapters.json)
  6. Atualiza video-meta.json com a duração real
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOLKIT_DIR.parent
REMOTION_DIR = PROJECT_ROOT / "remotion-studio"
REC_DIR = TOOLKIT_DIR / "recordings/gba_3d_sem_cpu"

INPUT_WAV = REC_DIR / "narracao_bruta.wav"
EDITED_WAV = REC_DIR / "narracao_editada_raw.wav"
MASTERED_WAV = REC_DIR / "narracao_mastered.wav"
PUBLIC_MP3 = REMOTION_DIR / "public/voiceover.mp3"
ASSETS_MP3 = TOOLKIT_DIR / "assets/voiceover.mp3"

if not INPUT_WAV.exists():
    print(f"❌ Erro: {INPUT_WAV} não encontrado!")
    sys.exit(1)

print(f"🎙️ [1/5] Carregando gravação bruta ({INPUT_WAV.name})...")
audio = AudioSegment.from_file(INPUT_WAV)
orig_dur_sec = len(audio) / 1000.0
print(f"   Duração original: {orig_dur_sec:.2f}s ({len(audio)} ms)")

# 1. Corte cirúrgico com micro-fades de 25ms para evitar cliques
print("✂️ [2/5] Realizando cortes cirúrgicos de retakes...")
fade_len = 25

part_a = audio[0:108300].fade_out(fade_len)
part_b = audio[113100:634300].fade_in(fade_len).fade_out(fade_len)
part_c = audio[651200:].fade_in(fade_len)

cleaned_audio = part_a + part_b + part_c
cleaned_dur_sec = len(cleaned_audio) / 1000.0
print(f"   Duração após cortes: {cleaned_dur_sec:.2f}s (removidos {orig_dur_sec - cleaned_dur_sec:.2f}s de retakes/hesitações)")

cleaned_audio.export(EDITED_WAV, format="wav")

# 2. Masterização Broadcast via FFmpeg
print("🎛️ [3/5] Aplicando Masterização Vocal de Broadcast (EBU R128 -14 LUFS, EQ, De-Esser, Compressor)...")
STUDIO_FILTER = (
    "highpass=f=80,"
    "afftdn=nf=-26:tn=1,"
    "deesser=i=0.8:m=0.5:f=0.5:s=o,"
    "equalizer=f=320:t=q:w=1.8:g=-3.0,"
    "equalizer=f=140:t=q:w=1.2:g=2.2,"
    "equalizer=f=3400:t=q:w=1.1:g=3.0,"
    "equalizer=f=10500:t=q:w=1.0:g=1.8,"
    "acompressor=threshold=-18dB:ratio=3.2:attack=8:release=100:makeup=3.5,"
    "agate=threshold=-46dB:ratio=2.5:attack=10:release=120,"
    "loudnorm=I=-14:TP=-1.0:LRA=8"
)

cmd_wav = [
    "ffmpeg", "-y", "-v", "error",
    "-i", str(EDITED_WAV),
    "-af", STUDIO_FILTER,
    "-ar", "48000",
    "-c:a", "pcm_s16le",
    str(MASTERED_WAV)
]
subprocess.run(cmd_wav, check=True)

# Exporta MP3 para o Remotion Studio e Assets
cmd_mp3 = [
    "ffmpeg", "-y", "-v", "error",
    "-i", str(MASTERED_WAV),
    "-ar", "44100",
    "-ac", "2",
    "-b:a", "192k",
    str(PUBLIC_MP3)
]
subprocess.run(cmd_mp3, check=True)
ASSETS_MP3.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(["cp", str(PUBLIC_MP3), str(ASSETS_MP3)], check=True)
print(f"✅ Áudio masterizado exportado para:")
print(f"   -> {PUBLIC_MP3}")
print(f"   -> {MASTERED_WAV}")

# 3. Atualiza video-meta.json
fps = 30
total_frames = int(cleaned_dur_sec * fps) + 30  # +1 segundo de respiro final
meta_path = REMOTION_DIR / "src/video-meta.json"
meta_data = {
    "durationInSeconds": round(cleaned_dur_sec, 2),
    "durationInFrames": total_frames,
    "fps": fps
}
meta_path.write_text(json.dumps(meta_data, indent=2), encoding="utf-8")
print(f"⏱️ [4/5] Metadados atualizados: {cleaned_dur_sec:.2f}s | {total_frames} frames @ 30fps")

# 4. Transcrição com Faster-Whisper para Legendas (captions.json) e Capítulos (voice_chapters.json)
print("📝 [5/5] Sincronizando legendas palavra por palavra com Faster-Whisper...")
transcribe_script = TOOLKIT_DIR / "transcribe.py"
if transcribe_script.exists():
    subprocess.run([
        str(TOOLKIT_DIR / ".venv/bin/python"),
        str(transcribe_script),
        str(PUBLIC_MP3),
        "base"
    ], check=True)

print("\n🎉 Processamento completo de áudio concluído com sucesso!")
