#!/usr/bin/env bash
# Remove automaticamente pausas e silêncios longos (Jump Cuts) de vídeos ou áudios gravados
set -e
export PATH="$HOME/.local/bin:$PATH"

if [ $# -lt 1 ]; then
  echo "Uso: ./auto_cut_silence.sh <entrada.mp4|mp3> [saida.mp4|mp3]"
  exit 1
fi

INPUT="$1"
EXT="${INPUT##*.}"
BASENAME="${INPUT%.*}"
OUTPUT="${2:-${BASENAME}_sem_silencio.${EXT}}"

echo "Removendo silêncios de '$INPUT' -> '$OUTPUT'..."
ffmpeg -y -i "$INPUT" \
  -af "silenceremove=stop_periods=-1:stop_duration=0.35:stop_threshold=-35dB" \
  "$OUTPUT"

echo "Pronto! Arquivo salvo em: $OUTPUT"
