#!/usr/bin/env bash
# Pipeline Completa para o canal @JoeNomadM (16:9 Horizontal com Motor B-Roll + Ken Burns)
# 1. Gera a narração e extrai as marcações [broll: arquivo] do roteiro
# 2. Transcreve palavra por palavra com Faster-Whisper
# 3. Monta a timeline automática de B-Roll (sincronizada por tag [broll:] ou por numeração 01_, 02_)
# 4. Renderiza o vídeo 16:9 Full HD (NomadArchiveEssay) em out/nomad-archive-essay.mp4

set -e
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env 2>/dev/null || true)"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
INPUT="${1:-$SCRIPT_DIR/roteiros/gearless_en.txt}"
VOICE="${2:-en-US-AndrewMultilingualNeural}"

echo "=== [Passo 1/4] Gerando Narração Joe Nomad (Voz: $VOICE) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/tts_voiceover.py" "$INPUT" "$VOICE"

echo "=== [Passo 2/4] Transcrevendo Timestamps por Palavra (Faster-Whisper) ==="
"$SCRIPT_DIR/.venv/bin/python" - "$SCRIPT_DIR" "$REPO_ROOT" <<'PY'
import json, sys
from pathlib import Path
from faster_whisper import WhisperModel

audio = str(Path(sys.argv[1]) / "assets/voiceover.mp3")
model = WhisperModel('base', device='cpu', compute_type='int8', cpu_threads=8)
segments, _ = model.transcribe(audio, word_timestamps=True, vad_filter=True)
words = []
for s in segments:
    for w in (s.words or []):
        if w.word.strip():
            words.append({'word': w.word.strip(), 'start': round(w.start, 2), 'end': round(w.end, 2)})
out = Path(sys.argv[2]) / 'remotion-studio/src/captions.json'
out.write_text(json.dumps(words, ensure_ascii=False, indent=2))
print(f'Sincronizadas {len(words)} palavras em {out}')
PY

echo "=== [Passo 3/4] Montando Timeline Dinâmica de B-Roll (Vídeos + Ken Burns) ==="
"$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/build_broll_timeline.py"

echo "=== [Passo 4/4] Renderizando Ensaio Visual 16:9 (NomadArchiveEssay) ==="
cd "$REPO_ROOT/remotion-studio"
npm run render:nomad

echo "=== CONCLUÍDO! ==="
echo "Vídeo Joe Nomad 16:9 pronto em: $REPO_ROOT/remotion-studio/out/nomad-archive-essay.mp4"
