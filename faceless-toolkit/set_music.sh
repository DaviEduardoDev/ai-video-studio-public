#!/usr/bin/env bash
# ==============================================================================
# Define ou troca a Música de Fundo do Criativo (set_music.sh)
# Aplica "Vocal Pocket EQ" (abre espaço nas frequências de 1.8kHz da voz humana)
# e fade-in/fade-out automáticos para não embolar com a locução!
#
# Uso:
#   ./set_music.sh caminho/da/sua_musica.mp3
# ==============================================================================

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

if [ -z "$1" ] || [ ! -f "$1" ]; then
  echo "Uso: ./set_music.sh <caminho_da_musica.mp3|.wav|.m4a>"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
INPUT_MUSIC="$1"
OUT_MUSIC="$REPO_ROOT/remotion-studio/public/sfx/musica_fundo.mp3"

echo "=== [1/2] Processando Música de Fundo com Vocal Pocket EQ (-6dB em 1.8kHz) ==="
ffmpeg -y -v error -ss 0 -to 45.0 -i "$INPUT_MUSIC" \
  -af "highpass=f=65,lowpass=f=9500,equalizer=f=1800:t=q:w=0.8:g=-6,afade=t=in:st=0:d=0.8,afade=t=out:st=41.0:d=2.0,loudnorm=I=-18:TP=-1.5:LRA=11" \
  -ar 44100 -ac 2 -b:a 192k "$OUT_MUSIC"

echo "=== [2/2] Renderizando Short com a Nova Música de Fundo ==="
cd "$REPO_ROOT/remotion-studio"
npm run render:short

echo "=== PRONTO! Vídeo atualizado em: out/faceless-short.mp4 ==="
