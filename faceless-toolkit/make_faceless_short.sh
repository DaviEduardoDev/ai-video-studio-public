#!/usr/bin/env bash
# Pipeline completa 1-Click para vídeo Faceless (Reels / Shorts / TikTok):
# 1. Gera a narração em PT-BR (tts_voiceover.py)
# 2. Transcreve palavra por palavra com Faster-Whisper (transcribe.py)
# 3. Renderiza o vídeo 9:16 1080x1920 no Remotion (out/faceless-short.mp4)

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TEXT="${1:-Você sabia que pode automatizar vídeos faceless usando inteligência artificial local, Whisper e Remotion direto no seu computador?}"
VOICE="${2:-pt-BR-AntonioNeural}"

echo "=== [Passo 1/3] Gerando Narração (TTS) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/tts_voiceover.py" "$TEXT" "$VOICE"

echo "=== [Passo 2/3] Transcrevendo Timestamps por Palavra (Faster-Whisper) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/transcribe.py" "$SCRIPT_DIR/assets/voiceover.mp3" base

echo "=== [Passo 3/3] Renderizando Vídeo Vertical 9:16 (1080x1920) no Remotion ==="
cd "$REPO_ROOT/remotion-studio"
npx remotion render src/index.ts FacelessShort out/faceless-short.mp4

echo "=== CONCLUÍDO! ==="
echo "Vídeo Faceless pronto em: $REPO_ROOT/remotion-studio/out/faceless-short.mp4"
