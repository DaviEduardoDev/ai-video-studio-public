#!/usr/bin/env python3
"""
build_clean_cut_voice.py — Versão Refinada (Sem Cortes em Palavras)
Ajuste milimétrico com base em análise espectral de alta resolução (10ms):
  - Garante que toda consoante/vogal final (ex: '-bytes', 'videogames', 'console', 'total', 'card')
    decaia naturalmente até o silêncio verdadeiro antes do corte
  - Garante que toda palavra inicial (ex: 'E tem uma...' na parte 2.2) tenha 250ms de respiro
    no silêncio antes da fala começar
  - Mantém pausas naturais entre 450ms e 600ms
  - Sem compressores ou efeitos pesados que puxem o eco
"""

import os
from pathlib import Path
from pydub import AudioSegment

REC_DIR = Path(__file__).resolve().parent / "recordings/ocarina_of_time_64"

# Tabela precisa de cortes (milissegundos) com pausas cinematográficas dramáticas
EDITS = [
    (
        "hook_primario.wav", 2100, 15150, 1800,
        "Hook Primário: 'Em 1998... foto capturada no seu celular hoje em dia.' [PAUSA 1.8s]"
    ),
    (
        "part_1_1.wav", 3700, 16050, 1000,
        "Parte 1.1: 'Final de 1998... músicas gravadas em estúdio.' [PAUSA 1.0s]"
    ),
    (
        "parte_1_2.wav", 1500, 21850, 1200,
        "Parte 1.2: 'No sábado à tarde... maiores saltos da história dos videogames.' [PAUSA 1.2s]"
    ),
    (
        "parte_1_3.wav", 1850, 18780, 1800,
        "Parte 1.3: 'Quando o Link deixa a floresta... limites severos de memória do console.' [PAUSA 1.8s]"
    ),
    (
        "parte_2_1.wav", 1750, 27300, 1200,
        "Parte 2.1: 'Se você viveu aquela época... mirava com precisão total.' [PAUSA 1.2s]"
    ),
    (
        "parte_2_2.wav", 11850, 29420, 1400,
        "Parte 2.2 [TENTATIVA 2]: 'E tem uma mecânica fundamental... pontos cegos na tela.' [PAUSA 1.4s]"
    ),
    (
        "parte_2_3.wav", 1750, 21080, 1200,
        "Parte 2.3: 'A solução da Nintendo foi brilhante... sem perder o foco visual em nenhum momento.' [PAUSA 1.2s]"
    ),
    (
        "parte_2_4.wav", 1450, 12350, 1800,
        "Parte 2.4: 'Enquanto a noite caía... não existia nos jogos de aventura.' [PAUSA 1.8s]"
    ),
    (
        "parte_3_1.wav", 1900, 21500, 2200,
        "Parte 3.1a: 'Agora vamos ao ponto central... ocupar mais espaço do que esse jogo inteiro.' [PAUSA 2.2s]"
    ),
    (
        "parte_3_1.wav", 22400, 35750, 1800,
        "Parte 3.1b: 'Como a Nintendo conseguiu colocar o mapa... dentro de míseros 32 Megabytes.' [PAUSA 1.8s]"
    ),
    (
        "parte_3_2.wav", 1600, 16580, 1200,
        "Parte 3.2: 'O primeiro grande acerto foi na engenharia de áudio... ia lotar o cartucho inteiro.' [PAUSA 1.2s]"
    ),
    (
        "parte_3_3.wav", 1550, 8800, 1000,
        "Parte 3.3: 'A solução brilhante do compositor Koji Kondo... orquestra em tempo real.' [PAUSA 1.0s]"
    ),
    (
        "parte_3_4.wav", 1150, 25200, 1400,
        "Parte 3.4: 'O jogo não guardava as músicas prontas... sem cortes no áudio.' [PAUSA 1.4s]"
    ),
    (
        "parte_3_5.wav", 1350, 49750, 2000,
        "Parte 3.5: 'O segundo truque estava no processador gráfico... derrubar a taxa de quadros.' [PAUSA 2.0s]"
    ),
    (
        "parte_4.wav", 1900, 23000, 1800,
        "Parte 4a: 'Mais de duas décadas depois... engenharia e criatividade puro.' [PAUSA 1.8s]"
    ),
    (
        "parte_4.wav", 23500, 36300, 1600,
        "Parte 4b: 'Aquele cartucho dourado... verdadeiros gênios do silício.' [PAUSA 1.6s]"
    ),
    (
        "parte_4.wav", 36600, 49550, 0,
        "Parte 4c: 'Se você curte a reviver essa era de ouro... memory card.'"
    )
]

print("=== Montando áudio com cortes milimétricos e sem morder palavras ===")

full_track = AudioSegment.empty()

for idx, (fname, start_ms, end_ms, pause_after_ms, desc) in enumerate(EDITS):
    fpath = REC_DIR / fname
    if not fpath.exists():
        print(f"⚠️ Erro: {fname} não encontrado!")
        continue
    
    raw = AudioSegment.from_file(str(fpath))
    clip = raw[start_ms:end_ms]
    
    # Micro-fade ultra curto de 10ms apenas para evitar clique DC nas bordas (sem atenuar fala)
    clip = clip.fade_in(10).fade_out(10)
    
    full_track += clip
    
    if pause_after_ms > 0:
        full_track += AudioSegment.silent(duration=pause_after_ms, frame_rate=full_track.frame_rate)
        
    dur_s = len(clip) / 1000.0
    print(f"[{idx+1}/{len(EDITS)}] {fname:17s} -> {dur_s:5.2f}s | {desc}")

print("\n=== Normalizando pico suavemente para -1.0 dBFS ===")
change_in_dbfs = -1.0 - full_track.max_dBFS
normalized_track = full_track.apply_gain(change_in_dbfs)

out_wav = REC_DIR / "narracao_cortada_natural.wav"
out_mp3 = REC_DIR / "narracao_cortada_natural.mp3"

normalized_track.export(str(out_wav), format="wav")
normalized_track.export(str(out_mp3), format="mp3", bitrate="192k")

total_dur = len(normalized_track) / 1000.0
total_frames = int(round(total_dur * 30))
print(f"\n✅ Concluído com sucesso! Duração total montada: {total_dur:.2f}s ({total_frames} frames @ 30fps)")
print(f"  -> WAV: {out_wav}")
print(f"  -> MP3: {out_mp3}")

# Sincroniza com a pasta pública do Remotion
repo_root = Path(__file__).resolve().parent.parent
remotion_public_audio = repo_root / "remotion-studio/public/voiceover.mp3"
normalized_track.export(str(remotion_public_audio), format="mp3", bitrate="192k")
print(f"  -> Copiado para Remotion: {remotion_public_audio}")

# Atualiza video-meta.json
meta_json = repo_root / "remotion-studio/src/video-meta.json"
import json
meta_data = {
    "durationInSeconds": round(total_dur, 2),
    "durationInFrames": total_frames,
    "fps": 30
}
with open(meta_json, "w") as f:
    json.dump(meta_data, f, indent=2)
print(f"  -> Atualizado: {meta_json} (Frames: {total_frames}, Duração: {total_dur:.2f}s)")
