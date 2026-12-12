#!/usr/bin/env bash
# ==============================================================================
# Pipeline de Voz Humana Real para Criativos (use_my_voice.sh)
# Recebe qualquer gravação sua (.ogg do WhatsApp, .m4a do celular, .wav ou .mp3),
# aplica tratamento de estúdio via FFmpeg (Redução de Ruído + EQ + Compressor +
# Normalização -14 LUFS), corta silêncios, transcreve com Whisper e renderiza!
#
# Uso:
#   ./use_my_voice.sh minha_gravacao.ogg
# ==============================================================================

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

if [ -z "$1" ] || [ ! -f "$1" ]; then
  echo "Uso: ./use_my_voice.sh <caminho_do_seu_audio.ogg|.mp3|.m4a|.wav>"
  exit 1
fi

INPUT_AUDIO="$1"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
mkdir -p "$SCRIPT_DIR/assets"

TREATED_AUDIO="$SCRIPT_DIR/assets/voiceover_studio.mp3"
CUT_AUDIO="$SCRIPT_DIR/assets/voiceover_cut.mp3"
PUBLIC_AUDIO="$REPO_ROOT/remotion-studio/public/voiceover.mp3"

echo "=== [1/5] Aplicando Tratamento de Estúdio na sua voz (NR + EQ + Compressor + -14 LUFS) ==="
ffmpeg -y -v error -i "$INPUT_AUDIO" \
  -af "highpass=f=80,afftdn=nf=-25,equalizer=f=220:t=q:w=1.5:g=-2.5,equalizer=f=3600:t=q:w=1.2:g=3.5,acompressor=threshold=-18dB:ratio=3.5:attack=5:release=90:makeup=4,loudnorm=I=-14:TP=-1.5:LRA=11" \
  -ar 44100 -ac 2 -b:a 192k "$TREATED_AUDIO"

echo "=== [2/5] Cortando pausas e respirações longas ==="
"$SCRIPT_DIR/auto_cut_silence.sh" "$TREATED_AUDIO" "$CUT_AUDIO"
cp "$CUT_AUDIO" "$PUBLIC_AUDIO"

echo "=== [3/5] Atualizando duração do vídeo (video-meta.json) ==="
"$SCRIPT_DIR/.venv/bin/python" - "$REPO_ROOT" <<'PY'
import json, subprocess, sys
from pathlib import Path
repo_root = Path(sys.argv[1])
p = repo_root / "remotion-studio/public/voiceover.mp3"
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)], text=True).strip())
frames30 = int(dur * 30) + 30
meta = repo_root / "remotion-studio/src/video-meta.json"
meta.write_text(json.dumps({"durationInSeconds": round(dur, 2), "durationInFrames": frames30, "fps": 30}, indent=2))
print(f"Duração final da sua voz tratada: {dur:.2f}s ({frames30} frames @ 30fps)")
PY

echo "=== [4/5] Sincronizando Legendas Palavra por Palavra (Faster-Whisper) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/transcribe.py" "$PUBLIC_AUDIO" base

echo "=== [5/5] Renderizando Short Vertical 9:16 (FacelessShort) ==="
cd "$REPO_ROOT/remotion-studio"
npm run render:short

echo "=== PRONTO! Vídeo com a sua voz tratada salvo em: ==="
echo "  -> $REPO_ROOT/remotion-studio/out/faceless-short.mp4"
