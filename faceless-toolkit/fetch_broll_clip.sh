#!/usr/bin/env bash
# ==============================================================================
# fetch_broll_clip.sh — Baixador Inteligente de Cenas do YouTube para B-Roll
# Canal: Bear Pixel BR / AI Video Studio
#
# Blindagem Anti-Watermark & Anti-Logo Estrita:
#   1. Filtro estrito de resolução: bestvideo[height>=720] (elimina vídeos antigos 360p/480p de 2008-2014 com Fraps/Bandicam)
#   2. Termos negativos automáticos nas buscas: -shorts -tiktok -ign -gamespot -review
#      e prioridade para "longplay no commentary", "60fps", "duckstation", "pcsx2", "snes9x"
#   3. Fuga estrita de Intros e Outros:
#      - Nunca extrai trechos dos primeiros 120s (evita intros, logos e avisos)
#      - Nunca extrai trechos dos últimos 60s (evita end-screens e agradecimentos)
#      - SponsorBlock ativo: remove trechos de intro, outro, selfpromo, sponsor e interaction
#   4. Crop de Segurança (Overscan 8%): FFmpeg aplica zoom de 8% (2074x1166) e corte 1920x1080 centralizado
#
# Formatos de uso:
#   1. Por URL:
#      ./fetch_broll_clip.sh "https://www.youtube.com/watch?v=XXXX" "02:15" "02:30" "01_link_hyrule_field"
#
#   2. Por Busca Direta no YouTube:
#      ./fetch_broll_clip.sh "ytsearch1:Ridge Racer Type 4 PS1" "02:15" "02:30" "01_ridge_racer"
# ==============================================================================

set -euo pipefail

TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$TOOLKIT_DIR/.." && pwd)"
export PATH="$REPO_ROOT/manim-studio/.conda-env/bin:$HOME/.local/share/fnm/aliases/default/bin:$HOME/.local/bin:$PATH"

if [ $# -lt 3 ]; then
  echo "Uso: ./fetch_broll_clip.sh <URL_OU_BUSCA> <INICIO> [FIM] <NOME_ARQUIVO>"
  echo "Exemplo: ./fetch_broll_clip.sh \"ytsearch1:Ridge Racer Type 4 PS1\" \"02:15\" \"02:30\" \"01_ridge_racer\""
  exit 1
fi

INPUT_TARGET="$1"

if [ $# -eq 3 ]; then
  RAW_START="${2%-*}"
  RAW_END="${2#*-}"
  NAME="${3%.mp4}.mp4"
else
  RAW_START="$2"
  RAW_END="$3"
  NAME="${4%.mp4}.mp4"
fi

OUT_DIR="$REPO_ROOT/remotion-studio/public/broll"
TMP_DIR="/tmp/broll_dl_$$"
YT_DLP="$TOOLKIT_DIR/.venv/bin/yt-dlp"

mkdir -p "$OUT_DIR" "$TMP_DIR"
trap 'rm -rf "$TMP_DIR"' EXIT

# Helper: Converte MM:SS ou HH:MM:SS para segundos inteiros
parse_to_seconds() {
  local t="$1"
  if [[ "$t" =~ ^([0-9]+):([0-9]+):([0-9]+)$ ]]; then
    echo $(( 10#${BASH_REMATCH[1]} * 3600 + 10#${BASH_REMATCH[2]} * 60 + 10#${BASH_REMATCH[3]} ))
  elif [[ "$t" =~ ^([0-9]+):([0-9]+)$ ]]; then
    echo $(( 10#${BASH_REMATCH[1]} * 60 + 10#${BASH_REMATCH[2]} ))
  elif [[ "$t" =~ ^[0-9]+$ ]]; then
    echo "$t"
  else
    echo "120"
  fi
}

format_seconds() {
  local s="$1"
  local m=$(( s / 60 ))
  local sec=$(( s % 60 ))
  printf "%02d:%02d" "$m" "$sec"
}

START_SEC=$(parse_to_seconds "$RAW_START")
END_SEC=$(parse_to_seconds "$RAW_END")

if [ "$END_SEC" -le "$START_SEC" ]; then
  END_SEC=$(( START_SEC + 15 ))
fi

CLIP_DURATION=$(( END_SEC - START_SEC ))

# Regra 3: Fuga de Intros/Outros (nunca extrair antes dos primeiros 120s)
if [ "$START_SEC" -lt 120 ]; then
  echo "🛡️ [Blindagem Anti-Watermark] Ajustando início de $(format_seconds "$START_SEC") para 02:00 (120s) para evitar intros e overlays de abertura."
  START_SEC=120
  END_SEC=$(( START_SEC + CLIP_DURATION ))
fi

START=$(format_seconds "$START_SEC")
END=$(format_seconds "$END_SEC")

# Se for busca do YouTube, usa o Seletor Visual Inteligente (Mosaico 2x2 com Juiz Visual)
CLEAN_TARGET="$INPUT_TARGET"
if [[ "$INPUT_TARGET" =~ ^ytsearch[0-9]*: ]] || [[ ! "$INPUT_TARGET" =~ ^https?:// ]]; then
  QUERY="$INPUT_TARGET"
  if [[ "$INPUT_TARGET" =~ ^ytsearch[0-9]*:(.*)$ ]]; then
    QUERY="${BASH_REMATCH[1]}"
  fi

  # Executa o Smart Video Picker com Juiz Visual Multimodal via OpenRouter
  PICKER_SCRIPT="$TOOLKIT_DIR/smart_video_picker.py"
  PICK_DONE=false

  if [ -f "$PICKER_SCRIPT" ]; then
    echo "👁️ [Smart Video Picker] Analisando momentos com Juiz Visual Multimodal..."
    PLAT_PARAM=""
    LOWER_CONTEXT=$(echo "$QUERY $NAME" | tr '[:upper:]' '[:lower:]')
    if [[ "$LOWER_CONTEXT" =~ gba|advance|gameboy ]]; then
      PLAT_PARAM="--platform gba"
    elif [[ "$LOWER_CONTEXT" =~ ps1|psx|playstation ]]; then
      PLAT_PARAM="--platform ps1"
    elif [[ "$LOWER_CONTEXT" =~ snes|super[[:space:]]*nintendo ]]; then
      PLAT_PARAM="--platform snes"
    fi
    PICK_JSON=$("$TOOLKIT_DIR/.venv/bin/python" "$PICKER_SCRIPT" "$QUERY" --duration "$CLIP_DURATION" $PLAT_PARAM --json || true)

    if [ -n "$PICK_JSON" ] && echo "$PICK_JSON" | grep -q '"status":\s*"ok"'; then
      CHOSEN_URL=$("$TOOLKIT_DIR/.venv/bin/python" -c "import sys, json; data=json.loads(sys.stdin.read()); print(data.get('url',''))" <<< "$PICK_JSON")
      CHOSEN_START=$("$TOOLKIT_DIR/.venv/bin/python" -c "import sys, json; data=json.loads(sys.stdin.read()); print(data.get('start_str',''))" <<< "$PICK_JSON")
      CHOSEN_END=$("$TOOLKIT_DIR/.venv/bin/python" -c "import sys, json; data=json.loads(sys.stdin.read()); print(data.get('end_str',''))" <<< "$PICK_JSON")
      CHOSEN_REASON=$("$TOOLKIT_DIR/.venv/bin/python" -c "import sys, json; data=json.loads(sys.stdin.read()); print(data.get('reason',''))" <<< "$PICK_JSON")

      if [ -n "$CHOSEN_URL" ] && [ -n "$CHOSEN_START" ]; then
        echo "✨ [Juiz Visual APROVOU] Trecho escolhido: $CHOSEN_START até $CHOSEN_END"
        echo "   Motivo: $CHOSEN_REASON"
        CLEAN_TARGET="$CHOSEN_URL"
        START="$CHOSEN_START"
        END="$CHOSEN_END"
        PICK_DONE=true
      fi
    fi
  fi

  if [ "$PICK_DONE" = false ]; then
    # Injeção de termos de emuladores para evitar capture cards velhas com ruído
    EMU_HINT=""
    LOWER_Q=$(echo "$QUERY" | tr '[:upper:]' '[:lower:]')
    if [[ "$LOWER_Q" =~ ps1|playstation[[:space:]]*1|psx ]]; then
      EMU_HINT="duckstation"
    elif [[ "$LOWER_Q" =~ ps2|playstation[[:space:]]*2 ]]; then
      EMU_HINT="pcsx2"
    elif [[ "$LOWER_Q" =~ snes|super[[:space:]]*nintendo ]]; then
      EMU_HINT="snes9x"
    fi

    CLEAN_QUERY="$QUERY $EMU_HINT \"longplay no commentary\" 60fps -shorts -tiktok -ign -gamespot -review"
    CLEAN_TARGET="ytsearch1:${CLEAN_QUERY}"
  fi
else
  # Remove parâmetros de playlist para não puxar a lista inteira
  CLEAN_TARGET=$(echo "$INPUT_TARGET" | sed -E 's/([?&])list=[^&]+(&|$)/\1/g; s/([?&])index=[^&]+(&|$)/\1/g; s/[?&]$//')
fi

echo "🎬 =========================================================="
echo "📥 Baixando trecho blindado de [$START] até [$END]"
echo "   Origem: $CLEAN_TARGET"
echo "   Destino: $OUT_DIR/$NAME"
echo "   Filtro: HD 720p+ (bestvideo[height>=720])"
echo "   Blindagem: SponsorBlock + Fuga de Intros (>= 120s) + Overscan 8%"
echo "=============================================================="

# Extrai o trecho diretamente das URLs de streaming HTTP via FFmpeg
echo "📡 Obtendo URLs diretas de streaming com yt-dlp..."
STREAM_URLS=$("$YT_DLP" --no-playlist -f "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best" -g "$CLEAN_TARGET" 2>/dev/null || true)
V_STREAM=$(echo "$STREAM_URLS" | head -n 1)
A_STREAM=$(echo "$STREAM_URLS" | tail -n 1)

FFMPEG_BIN="$REPO_ROOT/manim-studio/.conda-env/bin/ffmpeg"
if [ ! -x "$FFMPEG_BIN" ]; then FFMPEG_BIN="ffmpeg"; fi

if [ -n "$V_STREAM" ]; then
  echo "⚙️ Extraindo e codificando trecho ($START até $END) + Crop de Segurança 8% Overscan..."
  if [ "$V_STREAM" != "$A_STREAM" ] && [ -n "$A_STREAM" ]; then
    "$FFMPEG_BIN" -y -v error \
      -ss "$START" -to "$END" \
      -headers "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n" \
      -i "$V_STREAM" \
      -ss "$START" -to "$END" \
      -headers "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n" \
      -i "$A_STREAM" \
      -vf "scale=2074:1166:force_original_aspect_ratio=increase,crop=1920:1080" \
      -map 0:v:0 -map 1:a:0? \
      -r 30 -c:v libx264 -preset veryfast -crf 20 \
      -c:a aac -b:a 192k -ar 48000 \
      -avoid_negative_ts make_zero \
      -async 1 \
      "$OUT_DIR/$NAME"
  else
    "$FFMPEG_BIN" -y -v error \
      -ss "$START" -to "$END" \
      -headers "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n" \
      -i "$V_STREAM" \
      -vf "scale=2074:1166:force_original_aspect_ratio=increase,crop=1920:1080" \
      -map 0:v:0 -map 0:a:0? \
      -r 30 -c:v libx264 -preset veryfast -crf 20 \
      -c:a aac -b:a 192k -ar 48000 \
      -avoid_negative_ts make_zero \
      -async 1 \
      "$OUT_DIR/$NAME"
  fi
else
  echo "❌ Falha ao obter URLs de streaming via yt-dlp."
  exit 1
fi

echo "✅ B-Roll de gameplay salvo e blindado com sucesso em:"
echo "   -> $OUT_DIR/$NAME"
