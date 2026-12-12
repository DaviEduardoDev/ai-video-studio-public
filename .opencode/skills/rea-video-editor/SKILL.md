---
name: rea-video-editor
description: Workflow do ai-video-studio usando rea-video e rea_bridge.py para engenharia reversa de vídeos de referência, conversão para timelines do Remotion, alinhamento de cortes no beat e auditoria pós-render (Safe Zones 9:16, pacing e áudio).
---

# rea-video Editor Workflow (`ai-video-studio`)

Use esta skill em conjunto com `rea-video` (`rea-video/skills/rea-video/SKILL.md`) e `remotion-ad-director` sempre que precisar:
1. Analisar um vídeo de referência e gerar um blueprint executável no `remotion-studio` / `manim-studio`.
2. Alinhar cortes de `broll-timeline.json` às batidas musicais da trilha.
3. Auditar um `.mp4` renderizado antes de aprovar ou publicar.

## 1. Desmontar vídeo de referência (sem poluir o monorepo)

```bash
# Análise local determinística (rápida, sem custo de API)
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py decompose caminho/referencia.mp4

# Com VLM ativo (herda OPENROUTER_API_KEY do .env ou usa REA_VLM_API_KEY)
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py decompose caminho/referencia.mp4 --vlm
```

Saídas principais em `rea-video/out/<slug>/`:
- `VIDEO.md`: índice estruturado para leitura por agentes (`rea-video videomd <dir> --check` valida o formato).
- `breakdown.json`: decupagem shot a shot, métricas de câmera, áudio/BPM/tom e classificação (`live_action`, `ai_video`, `code_render`, `screen_capture`, `still`, etc.).
- `packaging/timeline.json` e `packaging/subtitles.srt`: textos, estilos, animações, `bbox` e eventos de SFX.
- `stems/`: faixas separadas (`original.wav`, `vocals.wav`, `music.wav`).

## 2. Converter para artefatos do Remotion (`to-remotion`)

```bash
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py to-remotion rea-video/out/<slug> --export-assets
```

Gera em `rea-video/out/<slug>/remotion/` (ou diretamente em `remotion-studio/src/` se passar `--apply-remotion`):
- `REMAKE_BLUEPRINT.md` e `editing-blueprint.json`: composição recomendada (`FacelessShort`, `BearPixelCountdown` ou `NomadArchiveEssay`), rota sugerida por take (`remotion_tsx`, `screen_record`, `ai_video_or_manim`, `broll_stock_or_filming`) e lista de overlays/SFX.
- `broll-timeline.json`: clipes contíguos compatíveis com `BRollClip` (`motion` derivado de `zoom_per_s`/`pan_px_per_s`).
- `captions.json`: `WordTiming[]` derivado do SRT/legendas detectadas.
- `video-meta.json`: `durationInSeconds`, `durationInFrames`, `fps`, `bpm`, `musicalKey`, `beatTimes`.
- Com `--export-assets`, copia `stems/*.wav` para `remotion-studio/public/reference/<slug>/stems/`.

Ao implementar cenas `code_render` no Remotion:
- Respeite as regras de `AGENTS.md`: apenas `useCurrentFrame()`, `useVideoConfig()`, `interpolate()`/`spring()` (nunca `transition` CSS), gráficos/UI em SVG/HTML inline puro e `<EndingRetroCTA />` no final de composições longas quando aplicável.

## 3. Alinhar cortes ao beat musical (`beat-snap`)

```bash
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py beat-snap caminho/trilha.mp3 \
  --timeline remotion-studio/src/broll-timeline.json \
  --tolerance-s 0.18 \
  --write
```

Extrai BPM e batidas via `rea_video.audio.analyze_audio` e ajusta fronteiras entre clipes `background` contíguos sem abrir lacunas nem alterar `total_frames`.

## 4. Auditoria pós-render & Safe Zones 9:16 (`audit`)

```bash
# Audita um MP4 final do Remotion contra pacing, áudio e Safe Zones 9:16
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py audit remotion-studio/out/video.mp4 --strict

# Compara visualmente um remake com o vídeo de referência
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py audit remotion-studio/out/video.mp4 --ref caminho/referencia.mp4
```

Critérios verificados automaticamente:
- **Safe Zones 9:16 (1080x1920)**: topo (`y < 110px`), base (`y > 1620px`) e botões laterais no canto inferior direito (`x > 960px` e `y > 960px`).
- **Gancho inicial (0–3s)**: detecta aberturas sem cortes nem overlays visuais nos primeiros 3s.
- **Dead air / holds longos**: alerta takes estáticos `still > 5s` ou takes contínuos `> 7s`.
- **Mix de áudio**: ausência de áudio, silêncio `> 25%`, risco de clipping (`> -0.3 dBFS`) e baixa taxa de cortes na batida (`< 20%`) quando há música pulsada.
