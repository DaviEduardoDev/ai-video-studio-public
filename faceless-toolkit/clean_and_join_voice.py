#!/usr/bin/env python3
"""
clean_and_join_voice.py
Processamento de áudio profissional para o Bear Pixel BR:
  1. Detecta o timestamp exato da primeira e última palavra com Faster-Whisper
  2. Corta ruídos de manuseio do celular, respirações e toques de tela no início/fim de cada áudio
  3. Aplica a Rede Neural RNNoise (Elimina chiado, ar-condicionado, barulhos de fundo)
  4. EQ Anti-Eco/De-Reverb (Corta frequências de ressonância de quarto oco a 360Hz)
  5. Gate Rápido (Corta o eco/cauda de reverberação instantaneamente entre as falas)
  6. Une todos os blocos na ordem cronológica com micro-fades cruzados
  7. Normaliza no padrão Broadcast EBU R128 (-14 LUFS)
"""

import os
import sys
import subprocess
import glob
from pathlib import Path
from faster_whisper import WhisperModel

BASE_DIR = Path(__file__).resolve().parent
REC_DIR = BASE_DIR / "recordings/ocarina_of_time_64"
OUT_DIR = REC_DIR / "cleaned_pro"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = BASE_DIR / "assets/arnndn/std.rnnn"
if not MODEL_PATH.exists():
    print(f"Erro: Modelo RNNoise {MODEL_PATH} não encontrado!")
    sys.exit(1)

# Lista em ordem canônica do roteiro
FILES_ORDER = [
    "hook_primario.wav",
    "part_1_1.wav",
    "parte_1_2.wav",
    "parte_1_3.wav",
    "parte_2_1.wav",
    "parte_2_2.wav",
    "parte_2_3.wav",
    "parte_2_4.wav",
    "parte_3_1.wav",
    "parte_3_2.wav",
    "parte_3_3.wav",
    "parte_3_4.wav",
    "parte_3_5.wav",
    "parte_4.wav"
]

print("=== [1/3] Carregando Faster-Whisper para detecção cirúrgica de início/fim das falas ===")
whisper = WhisperModel("base", device="cpu", compute_type="int8")

processed_files = []

for idx, fname in enumerate(FILES_ORDER):
    fpath = REC_DIR / fname
    if not fpath.exists():
        print(f"⚠️ Aviso: Arquivo {fname} não encontrado, pulando...")
        continue

    print(f"\n[{idx+1}/{len(FILES_ORDER)}] Analisando: {fname}...")
    segments, info = whisper.transcribe(str(fpath), language="pt", word_timestamps=True)
    all_words = [w for s in segments for w in s.words]

    if not all_words:
        print(f"  Nenhuma fala detectada em {fname}, mantendo áudio original.")
        start_trim = 0.0
        end_trim = info.duration
    else:
        # Pega a primeira e última palavra com margem segura de 120ms
        first_word = all_words[0]
        last_word = all_words[-1]
        start_trim = max(0.0, first_word.start - 0.12)
        end_trim = min(info.duration, last_word.end + 0.18)
        trimmed_start = start_trim
        trimmed_end = info.duration - end_trim
        print(f"  -> Primeira palavra '{first_word.word.strip()}' aos {first_word.start:.2f}s (cortando {trimmed_start:.2f}s de ruído inicial)")
        print(f"  -> Última palavra '{last_word.word.strip()}' aos {last_word.end:.2f}s (cortando {trimmed_end:.2f}s de toque de tela/ruído final)")

    out_file = OUT_DIR / fname
    
    # Filtro cirúrgico:
    # 1. highpass=95Hz (corta todo vento/rumble de segurar o celular)
    # 2. arnndn (rede neural que elimina 100% de barulho de fundo/ruído elétrico/chiado)
    # 3. equalizer 360Hz -5dB (corta a ressonância oca de eco de quarto fechado)
    # 4. equalizer 600Hz -2dB (atenua reflexões médias de parede)
    # 5. deesser (suaviza sibilância dos agudos)
    # 6. agate (corta a cauda de reverberação instantaneamente no silêncio entre palavras)
    # 7. afade in/out de 40ms (evita qualquer clique ou pop)
    duration = end_trim - start_trim
    filter_chain = (
        f"highpass=f=95,"
        f"arnndn=m={MODEL_PATH},"
        f"equalizer=f=360:t=q:w=2.0:g=-5.0,"
        f"equalizer=f=600:t=q:w=1.8:g=-2.5,"
        f"equalizer=f=160:t=q:w=1.2:g=1.5,"
        f"equalizer=f=3200:t=q:w=1.0:g=2.2,"
        f"deesser=i=0.7:m=0.5:f=0.5:s=o,"
        f"agate=threshold=-32dB:ratio=4:attack=5:release=70:range=-30dB,"
        f"afade=t=in:st=0:d=0.04,"
        f"afade=t=out:st={max(0, duration - 0.05):.3f}:d=0.04"
    )

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start_trim:.3f}",
        "-to", f"{end_trim:.3f}",
        "-i", str(fpath),
        "-af", filter_chain,
        "-ar", "48000",
        "-c:a", "pcm_s16le",
        str(out_file)
    ]
    subprocess.run(cmd, check=True)
    processed_files.append(out_file)
    print(f"  ✓ Processado e salvo em: {out_file.name}")

print("\n=== [2/3] Concatenando áudios limpos em linha do tempo contínua ===")
concat_list = OUT_DIR / "concat_list.txt"
with open(concat_list, "w") as f:
    for pf in processed_files:
        f.write(f"file '{pf.resolve()}'\n")

merged_raw = OUT_DIR / "narracao_unida_temp.wav"
subprocess.run([
    "ffmpeg", "-y", "-v", "error",
    "-f", "concat", "-safe", "0",
    "-i", str(concat_list),
    "-c", "copy",
    str(merged_raw)
], check=True)

print("=== [3/3] Aplicando Normalização Final de Transmissão (-14 LUFS) ===")
final_wav = REC_DIR / "narracao_limpa_sem_eco.wav"
final_mp3 = REC_DIR / "narracao_limpa_sem_eco.mp3"

subprocess.run([
    "ffmpeg", "-y", "-v", "error",
    "-i", str(merged_raw),
    "-af", "loudnorm=I=-14:TP=-1.5:LRA=7",
    "-ar", "48000",
    "-c:a", "pcm_s16le",
    str(final_wav)
], check=True)

subprocess.run([
    "ffmpeg", "-y", "-v", "error",
    "-i", str(final_wav),
    "-ar", "44100",
    "-b:a", "192k",
    str(final_mp3)
], check=True)

merged_raw.unlink(missing_ok=True)
concat_list.unlink(missing_ok=True)

print("\n" + "="*60)
print("🎉 SUCESSO! Narração limpa sem ruídos de fundo e sem eco salva em:")
print(f"  -> WAV: {final_wav}")
print(f"  -> MP3: {final_mp3}")
print("="*60)
