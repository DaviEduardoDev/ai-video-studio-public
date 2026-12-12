#!/usr/bin/env bash
# ==============================================================================
# master_recordings.sh — Tratamento Vocal de Estúdio para Gravações de Celular
# Canal: Bear Pixel BR
#
# Transforma áudios gravados no celular em voz de estúdio/broadcast:
#   1. High-pass Filter (80 Hz): Corta ruídos de manuseio e vento de plosivas (P/B)
#   2. Denoise Espectral (afftdn): Remove chiado de fundo, ar-condicionado e ventoinhas
#   3. De-Esser: Suaviza a sibilância estidente dos agudos (S, T, CH) do microfone de celular
#   4. EQ Corretivo & Encorpamento:
#        - Corta -3dB em ~320Hz (elimina o som oco de "caixa de sapato" do quarto)
#        - Boost +2.2dB em ~140Hz (adiciona o efeito de proximidade e peso de locutor)
#        - Boost +3dB em ~3.4kHz (presença e inteligibilidade na frente da trilha)
#        - Boost +1.8dB em ~10.5kHz (brilho aveludado nos harmônicos)
#   5. Compressão de Estúdio: Nivela a dinâmica para volume uniforme e consistente
#   6. Downward Gate: Silencia respiros profundos entre as frases sem cortar palavras
#   7. Normalização EBU R128 (-14 LUFS / True Peak -1.0 dB): Padrão de transmissão
#
# Uso:
#   ./master_recordings.sh [diretorio_com_wavs]
# ==============================================================================

set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${1:-$SCRIPT_DIR/recordings/ocarina_of_time_64}"

if [ ! -d "$TARGET_DIR" ]; then
  echo "Erro: Diretório '$TARGET_DIR' não encontrado."
  exit 1
fi

OUT_DIR="$TARGET_DIR/mastered"
mkdir -p "$OUT_DIR"

echo "=========================================================="
echo "🎙️  TRATAMENTO VOCAL PROFISSIONAL — BEAR PIXEL BR"
echo "Diretório de entrada: $TARGET_DIR"
echo "Diretório de saída:   $OUT_DIR"
echo "=========================================================="

# Filtro completo de estúdio
STUDIO_FILTER="highpass=f=80,afftdn=nf=-28:tn=1,deesser=i=0.8:m=0.5:f=0.5:s=o,equalizer=f=320:t=q:w=1.8:g=-3.0,equalizer=f=140:t=q:w=1.2:g=2.2,equalizer=f=3400:t=q:w=1.1:g=3.0,equalizer=f=10500:t=q:w=1.0:g=1.8,acompressor=threshold=-18dB:ratio=3.2:attack=8:release=100:makeup=3.5,agate=threshold=-48dB:ratio=2.5:attack=10:release=120,loudnorm=I=-14:TP=-1.0:LRA=8"

COUNT=0
for wav in "$TARGET_DIR"/*.wav; do
  [ -f "$wav" ] || continue
  BASENAME="$(basename "$wav")"
  echo "🎛️  Processando: $BASENAME..."
  
  ffmpeg -y -v error -i "$wav" \
    -af "$STUDIO_FILTER" \
    -ar 48000 -c:a pcm_s16le \
    "$OUT_DIR/$BASENAME"
    
  COUNT=$((COUNT + 1))
done

echo "----------------------------------------------------------"
echo "✅ $COUNT arquivos individuais masterizados com sucesso em:"
echo "   $OUT_DIR"
echo "----------------------------------------------------------"

# Agora cria uma versão completa unificada (timeline contínua da narração)
echo "🔗 Unindo narração completa em ordem cronológica..."

CONCAT_LIST="$OUT_DIR/concat_list.txt"
rm -f "$CONCAT_LIST"

# Ordem canônica do roteiro
FILES_ORDER=(
  "hook_primario.wav"
  "part_1_1.wav"
  "parte_1_2.wav"
  "parte_1_3.wav"
  "parte_2_1.wav"
  "parte_2_2.wav"
  "parte_2_3.wav"
  "parte_2_4.wav"
  "parte_3_1.wav"
  "parte_3_2.wav"
  "parte_3_3.wav"
  "parte_3_4.wav"
  "parte_3_5.wav"
  "parte_4.wav"
)

for fname in "${FILES_ORDER[@]}"; do
  fpath="$OUT_DIR/$fname"
  if [ -f "$fpath" ]; then
    echo "file '$fpath'" >> "$CONCAT_LIST"
  fi
done

FULL_WAV="$TARGET_DIR/narracao_completa_mastered.wav"
FULL_MP3="$TARGET_DIR/narracao_completa_mastered.mp3"

ffmpeg -y -v error -f concat -safe 0 -i "$CONCAT_LIST" \
  -ar 48000 -c:a pcm_s16le "$FULL_WAV"

ffmpeg -y -v error -i "$FULL_WAV" \
  -ar 44100 -b:a 192k "$FULL_MP3"

rm -f "$CONCAT_LIST"

echo "🎉 Narração completa unificada e masterizada pronta!"
echo "   -> WAV (Master): $FULL_WAV"
echo "   -> MP3 (192kbps): $FULL_MP3"
echo "=========================================================="
