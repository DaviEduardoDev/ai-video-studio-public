#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

# ==============================================================================
# BEAR PIXEL — Gerador Automático de Vídeos 16:9 (Estilo Renkai BR)
# Uso:
#   Opção A (Com roteiro .txt e voz neural):
#     ./make_bearpixel_video.sh roteiros/bear_pixel_ep01_ps1_limite.txt
#   Opção B (Usando a sua própria voz já gravada em faceless-toolkit/):
#     ./make_bearpixel_video.sh --minha-voz 1.aac 2.aac 3.aac
# ==============================================================================

TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$TOOLKIT_DIR/.." && pwd)"
REMOTION_DIR="$REPO_ROOT/remotion-studio"
VENV_PY="$TOOLKIT_DIR/.venv/bin/python"

SKIP_SHORTS="${SKIP_SHORTS:-0}"
ARGS=()
for arg in "$@"; do
  case "$arg" in
    --no-shorts|--skip-shorts)
      SKIP_SHORTS=1
      ;;
    *)
      ARGS+=("$arg")
      ;;
  esac
done
if [ "${#ARGS[@]}" -gt 0 ]; then
  set -- "${ARGS[@]}"
else
  set --
fi

cd "$TOOLKIT_DIR"

if [[ "${1:-}" == "--minha-voz" ]]; then
  shift
  echo "🎙️ [1/4] Unindo e tratando os arquivos da sua voz ($*)..."
  ./join_voice_parts.sh "$@"
else
  SCRIPT_INPUT="${1:-$TOOLKIT_DIR/roteiros/bear_pixel_ep01_ps1_limite.txt}"
  VOICE="${2:-pt-BR-AntonioNeural}"
  echo "🎙️ [1/4] Gerando narração a partir de: $SCRIPT_INPUT ($VOICE)..."
  "$VENV_PY" "$TOOLKIT_DIR/tts_voiceover.py" "$SCRIPT_INPUT" "$VOICE"

  echo "📝 [2/4] Sincronizando legendas palavra por palavra com Faster-Whisper..."
  "$VENV_PY" "$TOOLKIT_DIR/transcribe.py" "$TOOLKIT_DIR/assets/voiceover.mp3"
fi

echo "🎬 [3/4] Montando timeline dinâmica de B-Roll (intercalando gameplays e imagens limpas)..."
"$VENV_PY" "$TOOLKIT_DIR/auto_broll_director.py" --style BearPixelCountdown --download-images

echo "🚀 [4/4] Renderizando vídeo 16:9 (1920x1080) do Bear Pixel no Remotion..."
cd "$REMOTION_DIR"
npm run render:bearpixel

echo "✅ Vídeo pronto em: $REMOTION_DIR/out/bear-pixel-ep01.mp4"

if [[ "$SKIP_SHORTS" == "1" ]]; then
  echo "⏭️  [Shorts 9:16] Pulando geração automática de Shorts (--no-shorts / SKIP_SHORTS=1)."
else
  echo "📱 [5/5] Extraindo e renderizando 5 cortes verticais (3 YouTube Shorts + 2 TikTok Extras: BearPixelShort01..03 + BearPixelTikTok01..02)..."
  "$TOOLKIT_DIR/make_bearpixel_shorts.sh" \
    --slug "bear-pixel-ep01" \
    --video "$REMOTION_DIR/out/bear-pixel-ep01.mp4" \
    --audio "$REMOTION_DIR/public/voiceover.mp3" \
    --captions "$REMOTION_DIR/src/captions.json" \
    --topic "Bear Pixel Ep01"
fi
