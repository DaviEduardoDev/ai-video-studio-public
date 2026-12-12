# AGENTS.md — AI Video Studio (Remotion + Manim + HyperFrames)

Você está em um monorepo configurado para criação de **vídeos animados programáticos** usando **Remotion (React/TypeScript)**, **HyperFrames (HTML5/CSS/GSAP → MP4)** e **Manim (Python)**.

## Estrutura do Projeto

- `remotion-studio/`: Vídeos em Motion Graphics Full HD (1920x1080, 30/60fps) e Shorts/Reels/Ads Verticais (1080x1920) escritos em React + TypeScript.
  - `src/brandTokens.ts`: **Design Tokens oficiais do canal Bear Pixel** (`BEAR_PIXEL_COLORS`, `BEAR_PIXEL_MOTION` — Obsidian `#0D1117`/`#141923`, acento único `#E86F24` + `#DF7126`/`#BD8966` e destaque `#CFCB7B` alinhados ao `taste-skill`). Importe sempre esses tokens antes de estilizar overlays, legendas ou CTAs.
  - `src/Root.tsx`: Registro das composições (`BearPixelGBA`, `BearPixelCountdown`, `BearPixelIntro`, `BearPixelZelda`, `RetroCTAPreset`, `NomadArchiveEssay`, `ShowcaseVideo` e `FacelessShort`).
  - `src/BearPixelIntro.tsx`: Vinheta oficial 16-bit de abertura (`90` frames, `30` fps, `1920x1080`, `npm run render:intro` -> `out/bear-pixel-intro.mp4`) usando camadas e grade de pixels extraídas do `.aseprite` original via `faceless-toolkit/export_aseprite_mascot.py`.
  - `src/components/AsepriteSprite.tsx`: Componente reutilizável `<AsepriteSprite />` que sincroniza spritesheets e `frameTags` JSON do Aseprite com `useCurrentFrame()`.
  - `src/RetroCTAOverlay.tsx`: **Padrão oficial de encerramento (Like + Inscreva-se 16-bit Pixel Art)**. Exporte `<EndingRetroCTA />` (anexa automaticamente nos últimos ~11.2s de qualquer vídeo via `useVideoConfig()`) ou `<RetroCTAOverlay />` dentro de `<Sequence>`, além do preset isolado `RetroCTAPreset` (`npm run render:cta`).
  - `src/NomadArchiveEssay.tsx`: Ensaio visual 16:9 Cyberpunk/Megalobox com suporte a `brollTimeline` e efeito Ken Burns (`npm run render:nomad` -> `out/nomad-archive-essay.mp4`).
  - `src/ShowcaseVideo.tsx`: Componente principal 16:9 de exemplo com animações `spring()`, `interpolate()` e `<Sequence />`.
  - `src/FacelessShort.tsx`: Template vertical 9:16 para canais Faceless com legendas palavra por palavra sincronizadas (`src/captions.json`), áudio (`public/voiceover.mp3`) e suporte a vídeo de fundo (`<OffthreadVideo />`).
  - Renderizar vídeo 16:9 MP4: `cd remotion-studio && npm run render` (gera `out/showcase.mp4`).
  - Renderizar Short/Reels 9:16 MP4: `cd remotion-studio && npm run render:short` (gera `out/faceless-short.mp4`).
  - Renderizar Ensaio 16:9 MP4: `cd remotion-studio && npm run render:nomad` (gera `out/nomad-archive-essay.mp4`).
  - Abrir preview no navegador: `cd remotion-studio && npm run dev`.
- `faceless-toolkit/`: Ferramentas em Python + FFmpeg para canais Faceless (Reels, TikTok, Shorts e YouTube):
  - `MANUAL.md`: Manual prático com exemplos de uso da CLI para download de B-Roll e automação.
  - `fetch_broll_clip.sh`: Baixa trechos de vídeos do YouTube via CLI direto para `remotion-studio/public/broll/` em 1080p sem áudio.
  - `build_broll_timeline.py`: Monta a linha do tempo dinâmica de B-Rolls e sincroniza com a narração no Remotion.
  - `tts_voiceover.py`: Gera narração neural em Português (`pt-BR-AntonioNeural`, `pt-BR-FranciscaNeural`) e copia para `remotion-studio/public/voiceover.mp3`.
  - `transcribe.py`: Usa **Faster-Whisper** localmente na CPU (`int8`) para transcrever qualquer áudio/vídeo e gerar timestamps palavra por palavra em `remotion-studio/src/captions.json` + `.srt`.
  - `auto_cut_silence.sh`: Usa FFmpeg para remover silêncios/pausas automaticamente (*Jump Cuts*).
  - `make_faceless_short.sh`: Pipeline de 1 comando que gera voz -> transcreve com Whisper -> renderiza o vídeo 9:16 em MP4.
  - `make_bearpixel_video.sh`: Pipeline completo do Bear Pixel (Voz/Gravação -> Whisper -> B-Roll -> Remotion 16:9 -> 5 cortes verticais 9:16 automáticos via `make_bearpixel_shorts.sh`).
  - `make_bearpixel_shorts.sh` / `build_bearpixel_shorts.py`: Extrai **5 cortes verticais** por episódio: **3 YouTube Shorts** (`35s–55s`, reutilizados no TikTok -> `BearPixelShort01..03`) + **2 cortes extras para TikTok Creator Rewards / Reels** (`62s–75s`, rigorosamente `>60s` pós-`atempo` com CTA apontando para o YouTube sem seta inferior -> `BearPixelTikTok01..02`), recorta áudio (`atempo=1.08`), gera `remotion-studio/src/shorts-data.json` + `out/shorts/<slug>/tiktok-buffer-manifest.json`, renderiza (`out/shorts/<slug>_short_01..03.mp4` + `<slug>_tiktok_01..02.mp4`) e audita Safe Zones 9:16 via `rea_bridge.py audit --profile 9:16`. Use `--prepare-only` para pré-visualizar no `npm run dev` antes de renderizar, `--tiktok-extras 0` para gerar apenas os 3 Shorts clássicos ou `--no-shorts` (`SKIP_SHORTS=1`) nos scripts 16:9 para pular.
  - `buffer_publisher.py`: Cliente GraphQL da API do Buffer para automação multiplataforma (**TikTok + Instagram Reels + Facebook Reels**, via `--services tiktok,instagram,facebook`), com suporte a `status`, `posts`, `publish`, `schedule-episode` (envia os **5 cortes do episódio** via `tiktok-buffer-manifest.json` usando `--host auto`: `cloudinary` via `.env` se configurado, ou `pomf.lain.la` / `qu.ax` permanentes com validação `HTTP HEAD` `Content-Length > 0`, evitando o bloqueio de `HEAD Content-Length: 0` do `files.catbox.moe` e a expiração de 72h do `litterbox`) e `--dry-run`.
  - `export_aseprite_mascot.py`: Inspeciona `.aseprite`/`.ase` e exporta `bear_spritesheet.png`/`.json`, `layer_*.png` e `src/mascot-pixels.json`.
- `manim-studio/`: Animações matemáticas, diagramas técnicos e explicativos estilo 3Blue1Brown em Python.
  - `scenes/showcase.py`: Cena `AIVideoShowcase(Scene)` de exemplo.
  - Renderizar vídeo MP4: `cd manim-studio && ./render.sh AIVideoShowcase`
- `hyperframes-studio/`: Cenas HTML5/CSS/GSAP/SVG autocontidas (diagramas animados, cards técnicos, vinhetas e overlays) exportadas em MP4/WebM para a Layer 2 (`FloatingImageOverlay` com `media_type: "video"`) do `remotion-studio`.
  - `compositions/crash-64kb-window/`: Prova de conceito da janela móvel de 64 KB do PS1 (`hf_diagram_64kb_spooling.mp4`).
  - Validar: `cd hyperframes-studio && npx hyperframes check compositions/<nome> --json`
  - Renderizar para o Remotion: `cd hyperframes-studio && node render-scene.mjs compositions/<nome> ../remotion-studio/public/broll/<episodio>/<arquivo>.mp4`

## Regras para Criação de Vídeos no Remotion
1. **Sempre use `useCurrentFrame()` e `useVideoConfig()`** para animar propriedades. Nunca use CSS `@keyframes` ou `transition` (pois o Remotion renderiza frame a frame de forma determinística).
2. Use `spring({ frame, fps, config: { damping: 14, stiffness: 110 } })` para movimentos fluidos e naturais.
3. Use `<Sequence from={frameInicial} durationInFrames={duracao}>` para orquestrar cenas no tempo.
4. Ao criar um novo vídeo, registre a `<Composition />` em `remotion-studio/src/Root.tsx`.
5. **Padrão obrigatório de encerramento nos próximos vídeos (Bear Pixel):** reutilize `<EndingRetroCTA />` (ou `<RetroCTAOverlay />`) de `remotion-studio/src/RetroCTAOverlay.tsx` nos últimos `11–12s` (`RETRO_CTA_TAIL_OFFSET_FRAMES = 348`, duração padrão `336` frames) — nunca reimplemente o banner do zero. O `auto_broll_director.py` também injeta automaticamente a camada `cta_overlay` em timelines `BearPixel*`.
6. **Cold Open 0–30s sem vinheta nos vídeos longos (Bear Pixel):** nunca insira `BearPixelIntro` nos primeiros `30–60s` dos episódios longos; abra direto no impacto visual pagando a promessa do título/capa desde o frame `0` para evitar queda de retenção inicial.
7. **Aprovação obrigatória no preview antes de renderizar:** **Nunca** renderize vídeos longos ou Shorts finais (`npm run render*`, `remotion render`, etc.) antes de o usuário conferir visualmente no preview (`cd remotion-studio && npm run dev`) e aprovar explicitamente.

## Regras para Criação de Vídeos no Manim
1. Toda cena deve herdar de `Scene` (ou `ThreeDScene` / `MovingCameraScene`) e implementar `def construct(self):`.
2. Evite usar `Tex()` / `MathTex()` se LaTeX não estiver instalado; prefira `Text()` e `MarkupText()` (via Pango/Cairo), que renderizam sem depender de pacotes TeX pesados.

## Regras de Engenharia Reversa e Auditoria (`rea-video`)

- Use `rea-video` (`rea-video/.venv/bin/rea-video` / `rea-video`) e `faceless-toolkit/rea_bridge.py` ao analisar vídeos de referência ou auditar renders antes de finalizar entregas.
- Os diretórios `rea-video/out/`, `rea-video/.cache/` e `remotion-studio/public/reference/` são artefatos locais ignorados pelo git — não commite mídias brutas ou saídas pesadas.
- Ao converter um vídeo de referência com `rea_bridge.py to-remotion`, mantenha o padrão do Remotion: cenas `code_render` devem ser recriadas como animações TSX/SVG dirigidas por `useCurrentFrame()` (nunca copiando CSS `transition`), respeitando os presets de `motion` e Safe Zones 9:16 verificadas por `rea_bridge.py audit --strict`.
- Preserve `rea-video/LICENSE` e `rea-video/NOTICE` (licença Apache-2.0 do projeto upstream `JuneYaooo/rea-video`).

## Regras para Criação de Cenas no HyperFrames (`hyperframes-studio`)

1. **Fluxo híbrido**: Use `hyperframes-studio` para gráficos técnicos animados, UI cards, diagramas e vinhetas curtas HTML5/GSAP; mantenha o `remotion-studio` como compositor principal das timelines longas (narração, BGM, ducking, B-rolls e legendas).
2. **Offline determinístico**: Referencie fontes e GSAP locais (ex: `assets/gsap.min.js` e fontes em `assets/`/`shared/`) para que `npx hyperframes check` e `render-scene.mjs` funcionem sem depender de rede ou CDNs externos.
3. **Valide antes de integrar**: Execute `npx hyperframes check <comp> --json` (contrast WCAG, overlap e determinismo) antes de exportar para `remotion-studio/public/broll/<episodio>/` e referenciar com `"type": "video"` + `"media_type": "video"` na Layer 2.

## Identidade Visual Bear Pixel & Regras de Design (`bear-pixel-taste`)

1. **Sistema de cores canônico**: Leia `bear-pixel-br/BRAND_IDENTITY.md` e use exclusivamente `remotion-studio/src/brandTokens.ts` (no Remotion) ou `hyperframes-studio/shared/bear-pixel-theme.css` (no HyperFrames). Bases Obsidian `#0D1117`/`#141923` (90%+), acento mestre único `#E86F24` (<3% fora do foco), destaque creme `#CFCB7B`, zero roxo/violeta genérico e zero cartões aninhados acima de 2 níveis.
2. **Skill de direção visual**: Consulte `.opencode/skills/bear-pixel-taste/SKILL.md` (combinada com `design-taste-frontend` em `~/.agents/skills/design-taste-frontend/`) sempre que criar novos gráficos, overlays ou layouts.
