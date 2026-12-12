#!/usr/bin/env bash
# ==============================================================================
# Pipeline Universal para Qualquer Novo Vídeo e Formato (render_custom_video.sh)
# Aceita TANTO uma gravação da sua voz (.aac, .ogg, .mp3, .wav) QUANTO um
# roteiro de texto (.txt), sincroniza as legendas no Whisper, atualiza a
# duração total e renderiza qualquer Composition ID do Remotion!
#
# Uso:
#   ./render_custom_video.sh <CompositionId> <audio_ou_roteiro> [nome_saida.mp4] [voz_tts]
#
# Exemplos:
#   ./render_custom_video.sh MeuVideoNovo minha_voz.ogg meu-video.mp4
#   ./render_custom_video.sh MeuVideoNovo roteiros/novo_tema.txt meu-video.mp4 pt-BR-AntonioNeural
# ==============================================================================

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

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

if [ "$#" -lt 2 ]; then
  echo "Uso: ./render_custom_video.sh [--no-shorts] <CompositionId> <audio_gravado_ou_roteiro.txt> [saida.mp4] [voz_tts]"
  exit 1
fi

COMP_ID="$1"
INPUT_SOURCE="$2"
OUT_NAME="${3:-${COMP_ID}.mp4}"
VOICE="${4:-pt-BR-AntonioNeural}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
mkdir -p "$SCRIPT_DIR/assets"
PUBLIC_AUDIO="$REPO_ROOT/remotion-studio/public/voiceover.mp3"

EXT="${INPUT_SOURCE##*.}"
EXT_LOWER="$(echo "$EXT" | tr '[:upper:]' '[:lower:]')"

if [[ "$EXT_LOWER" =~ ^(aac|ogg|opus|mp3|m4a|wav|flac)$ ]]; then
  echo "=== [1/4] Detectado Áudio Gravado ($INPUT_SOURCE) -> Aplicando Tratamento de Estúdio ==="
  ffmpeg -y -v error -i "$INPUT_SOURCE" \
    -af "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.12:start_threshold=-42dB,areverse,highpass=f=75,afftdn=nf=-22,equalizer=f=180:t=q:w=1.4:g=1.5,equalizer=f=3500:t=q:w=1.2:g=2.5,acompressor=threshold=-16dB:ratio=2.5:attack=10:release=120:makeup=2.5,loudnorm=I=-14:TP=-1.0:LRA=11" \
    -ar 44100 -ac 2 -b:a 192k "$PUBLIC_AUDIO"
  cp "$PUBLIC_AUDIO" "$SCRIPT_DIR/assets/voiceover.mp3"
else
  echo "=== [1/4] Detectado Roteiro de Texto ($INPUT_SOURCE) -> Gerando Narração Neural ($VOICE) ==="
  "$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/tts_voiceover.py" "$INPUT_SOURCE" "$VOICE" "+10%"
fi

echo "=== [2/4] Calculando Duração Exata (video-meta.json) ==="
"$SCRIPT_DIR/.venv/bin/python" - "$REPO_ROOT" <<'PY'
import json, subprocess, sys
from pathlib import Path
repo_root = Path(sys.argv[1])
p = repo_root / "remotion-studio/public/voiceover.mp3"
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)], text=True).strip())
frames30 = int(dur * 30) + 25
meta = repo_root / "remotion-studio/src/video-meta.json"
meta.write_text(json.dumps({"durationInSeconds": round(dur, 2), "durationInFrames": frames30, "fps": 30}, indent=2))
print(f"Duração sincronizada: {dur:.2f}s ({frames30} frames @ 30fps)")
PY

echo "=== [3/4] Transcrevendo Timestamps por Palavra (Faster-Whisper) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/transcribe.py" "$PUBLIC_AUDIO" base
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/build_broll_timeline.py"

echo "=== [4/4] Renderizando Composição '$COMP_ID' -> out/$OUT_NAME ==="
REMOTION_DIR="$REPO_ROOT/remotion-studio"
cd "$REMOTION_DIR"
npx remotion render src/index.ts "$COMP_ID" "out/$OUT_NAME"

OUT_FILE="$REMOTION_DIR/out/$OUT_NAME"
echo "=== PRONTO! Vídeo salvo em: $OUT_FILE ==="

if [[ "$SKIP_SHORTS" == "1" ]]; then
  echo "=== [Shorts 9:16] Pulando geração automática (--no-shorts / SKIP_SHORTS=1). ==="
elif [[ "$COMP_ID" =~ ^(BearPixelShort|BearPixelTikTok|ZeldaShort|FacelessShort|BearPixelIntro|RetroCTAPreset) ]]; then
  echo "=== [Shorts 9:16] Composição '$COMP_ID' é Short/TikTok/Intro/Ad/CTA; pós-processamento de 5 cortes verticais não aplicável. ==="
elif [ -f "$OUT_FILE" ]; then
  read -r VID_W VID_H VID_DUR < <("$SCRIPT_DIR/.venv/bin/python" -c '
import json, subprocess, sys
out = subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
    "-of", "json", sys.argv[1]
], text=True)
data = json.loads(out)
w = h = 0
for s in data.get("streams", []):
    if s.get("width") and s.get("height"):
        w, h = int(s["width"]), int(s["height"])
        break
dur = float((data.get("format") or {}).get("duration") or 0)
print(f"{w} {h} {dur:.2f}")
' "$OUT_FILE")
  IS_ELIGIBLE=$("$SCRIPT_DIR/.venv/bin/python" -c 'import sys; w,h,d=int(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3]); print(1 if (w > h and d >= 75.0) else 0)' "$VID_W" "$VID_H" "$VID_DUR")
  if [[ "$IS_ELIGIBLE" == "1" ]]; then
    SHORT_SLUG="$(basename "${OUT_NAME%.*}")"
    echo "=== [5/5] Vídeo horizontal longo (${VID_W}x${VID_H}, ${VID_DUR}s >= 75s) -> Gerando 5 cortes verticais (3 YouTube Shorts + 2 TikTok Extras) ==="
    "$SCRIPT_DIR/make_bearpixel_shorts.sh" \
      --slug "$SHORT_SLUG" \
      --video "$OUT_FILE" \
      --audio "$PUBLIC_AUDIO" \
      --captions "$REMOTION_DIR/src/captions.json" \
      --topic "$COMP_ID"
  else
    echo "=== [Shorts 9:16] Render (${VID_W}x${VID_H}, ${VID_DUR}s) não é vídeo horizontal >= 75s; pulando 5 cortes verticais automáticos. ==="
  fi
fi
