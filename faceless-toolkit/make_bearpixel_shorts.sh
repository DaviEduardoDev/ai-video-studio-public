#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

# Bear Pixel — Extração, Curadoria, Renderização e Auditoria de 5 Cortes Verticais (1080x1920):
#   3 YouTube Shorts (35s–55s, reutilizados no TikTok) + 2 Cortes Extras TikTok (60s–82s) = 5 cortes no TikTok.
# Uso:
#   ./make_bearpixel_shorts.sh --video ../remotion-studio/out/meu-video.mp4 --slug meu-video
#   ./make_bearpixel_shorts.sh --prepare-only --video ../remotion-studio/out/meu-video.mp4 --slug meu-video
#   ./make_bearpixel_shorts.sh --slug bear-pixel-ep01 --audio ../remotion-studio/public/voiceover.mp3 --topic "PS1 Limites"
# Todas as flags extras (--no-ai, --strict-audit, --sanitize-crop, --allow-short-audio, --tiktok-extras 0, etc.)
# são repassadas diretamente para build_bearpixel_shorts.py.

TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PY="$TOOLKIT_DIR/.venv/bin/python"

if [[ ! -x "$VENV_PY" ]]; then
  echo "❌ Python venv não encontrado em: $VENV_PY" >&2
  exit 1
fi

PREPARE_ONLY=0
FORWARD_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --prepare-only)
      PREPARE_ONLY=1
      ;;
    *)
      FORWARD_ARGS+=("$arg")
      ;;
  esac
done

if [[ "$PREPARE_ONLY" == "1" ]]; then
  echo "📱 [Cortes 9:16] Preparando metadados e áudios de 5 cortes verticais (3 YouTube Shorts + 2 TikTok Extras) para preview..."
  if [[ "${#FORWARD_ARGS[@]}" -gt 0 ]]; then
    exec "$VENV_PY" "$TOOLKIT_DIR/build_bearpixel_shorts.py" "${FORWARD_ARGS[@]}"
  else
    exec "$VENV_PY" "$TOOLKIT_DIR/build_bearpixel_shorts.py"
  fi
else
  echo "📱 [Cortes 9:16] Gerando, renderizando e auditando 5 cortes verticais (3 YouTube Shorts + 2 TikTok Extras)..."
  if [[ "${#FORWARD_ARGS[@]}" -gt 0 ]]; then
    exec "$VENV_PY" "$TOOLKIT_DIR/build_bearpixel_shorts.py" --render --audit "${FORWARD_ARGS[@]}"
  else
    exec "$VENV_PY" "$TOOLKIT_DIR/build_bearpixel_shorts.py" --render --audit
  fi
fi
