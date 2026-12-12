#!/usr/bin/env bash
# ==============================================================================
# Junta múltiplas gravações de voz (ex: 1.aac 2.aac 3.aac 4.aac),
# aplica Tratamento Vocal de Estúdio (Sem picotar palavras no meio!),
# transcreve com Faster-Whisper, atualiza a duração e renderiza o criativo!
#
# Uso:
#   ./join_voice_parts.sh 1.aac 2.aac 3.aac 4.aac
# ==============================================================================

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

if [ "$#" -lt 1 ]; then
  echo "Uso: ./join_voice_parts.sh <parte1.aac> [parte2.aac] [parte3.aac] ..."
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
mkdir -p "$SCRIPT_DIR/assets"
PUBLIC_AUDIO="$REPO_ROOT/remotion-studio/public/voiceover.mp3"

INPUT_ARGS=()
FILTER_PARTS=""
CONCAT_INPUTS=""
IDX=0

for f in "$@"; do
  if [ ! -f "$f" ]; then
    echo "Erro: Arquivo '$f' não encontrado!"
    exit 1
  fi
  INPUT_ARGS+=(-i "$f")
  # Remove apenas o silêncio inicial/final de cada parte sem cortar o meio da fala
  FILTER_PARTS+="[$IDX:a]silenceremove=start_periods=1:start_duration=0.05:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.12:start_threshold=-42dB,areverse,afade=t=in:st=0:d=0.04[a$IDX];"
  CONCAT_INPUTS+="[a$IDX]"
  IDX=$((IDX + 1))
done

echo "=== [1/4] Juntando $IDX partes e aplicando Tratamento de Estúdio (-14 LUFS) ==="
ffmpeg -y -v error "${INPUT_ARGS[@]}" \
  -filter_complex "${FILTER_PARTS}${CONCAT_INPUTS}concat=n=${IDX}:v=0:a=1,highpass=f=75,afftdn=nf=-22,equalizer=f=180:t=q:w=1.4:g=1.5,equalizer=f=3500:t=q:w=1.2:g=2.5,acompressor=threshold=-16dB:ratio=2.5:attack=10:release=120:makeup=2.5,loudnorm=I=-14:TP=-1.0:LRA=11[outa]" \
  -map "[outa]" -ar 44100 -ac 2 -b:a 192k "$PUBLIC_AUDIO"

cp "$PUBLIC_AUDIO" "$SCRIPT_DIR/assets/voiceover.mp3"

echo "=== [2/4] Atualizando duração do vídeo (video-meta.json) ==="
"$SCRIPT_DIR/.venv/bin/python" - "$REPO_ROOT" <<'PY'
import json, subprocess, sys
from pathlib import Path
repo_root = Path(sys.argv[1])
p = repo_root / "remotion-studio/public/voiceover.mp3"
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)], text=True).strip())
frames30 = int(dur * 30) + 20
meta = repo_root / "remotion-studio/src/video-meta.json"
meta.write_text(json.dumps({"durationInSeconds": round(dur, 2), "durationInFrames": frames30, "fps": 30}, indent=2))
print(f"Duração total sincronizada: {dur:.2f}s ({frames30} frames @ 30fps)")
PY

echo "=== [3/4] Transcrevendo Legendas Sincronizadas (Faster-Whisper) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/transcribe.py" "$PUBLIC_AUDIO" base

echo "=== [4/4] Renderizando Short Vertical 9:16 (FacelessShort) ==="
cd "$REPO_ROOT/remotion-studio"
npm run render:short

echo "=== CONCLUÍDO! Vídeo atualizado em: out/faceless-short.mp4 ==="
