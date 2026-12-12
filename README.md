# AI Video Studio

Monorepo completo para produção, automação, auditoria e publicação de vídeos no YouTube (longos `16:9` e cortes verticais `9:16` para Shorts, TikTok, Reels e Threads), combinando **Remotion** (React/TypeScript), **HyperFrames** (HTML5/GSAP → MP4), **Faceless Toolkit** (Python + FFmpeg + Silero VAD + Faster-Whisper), **Manim Studio**, **`rea-video`** e dois serviços opcionais de automação em VPS (`integrations-api` e `publica-dashboard`).

---

## Estrutura do Repositório

```text
ai-video-studio/
├── setup.sh                  # Restauração completa em 1 comando no Linux
├── .env.example              # Modelo das variáveis de ambiente (OpenRouter, YouTube, Buffer, Cloudinary)
├── ai-edit.sh                # Atalho Aider Architect (OpenRouter + Ollama local)
├── ai-reason.sh              # Planejamento de cronograma/frames via DeepSeek R1 local (Ollama)
├── ai-script.sh              # Assistente de roteiro via Gemma 2 local (Ollama)
├── opencode.json             # Config do OpenCode (OpenRouter + Ollama local)
├── AGENTS.md                 # Diretrizes técnicas e regras de animação do estúdio
├── remotion-studio/          # Composições React/Remotion, SFX, fontes, branding e timelines JSON
│   ├── src/                  # Componentes, Root.tsx e timelines/legendas de referência
│   └── public/               # Fontes, branding, backgrounds, SFX (broll/ e music/ criados vazios)
├── faceless-toolkit/         # Scripts Python/Bash (voz, Whisper, B-roll, Shorts, YouTube, Buffer, Meta)
│   ├── requirements.txt      # Dependências Python 3.12 do toolkit
│   ├── MANUAL.md             # Manual prático da CLI de B-roll, Shorts e Buffer
│   ├── roteiros/             # Roteiros e pesquisas de referência (.md / .txt)
│   ├── .secrets.example/     # Modelos de JSON para YouTube OAuth, Buffer, Meta e Publica
│   └── assets/arnndn/        # Modelos RNNoise para limpeza de áudio
├── hyperframes-studio/       # Gráficos animados, vinhetas e diagramas HTML5/GSAP → MP4
│   ├── compositions/         # Composições autocontidas
│   ├── shared/               # Tema CSS, fontes locais e GSAP offline
│   └── render-scene.mjs      # Wrapper CLI (hyperframes render) → remotion-studio/public
├── manim-studio/             # Animações vetoriais/matemáticas em Manim CE (environment.yml)
├── rea-video/                # Engenharia reversa, beat-snap e auditoria Safe Zone 9:16 (Apache-2.0)
├── bear-pixel-br/            # Identidade visual (BRAND_IDENTITY.md), mascote .aseprite e geradores de thumbs
├── integrations-api/         # [Opcional VPS] Gateway FastAPI + MCP Streamable HTTP (YouTube/Buffer/Cloudinary/Publica)
├── publica-dashboard/        # [Opcional VPS] Painel web + worker de agendamento multi-rede (Threads/IG/FB/TikTok/Kwai)
└── tests/                    # Testes automatizados (pytest) do pipeline Python
```

---

## Instalação Rápida em 1 Comando (Linux)

Pré-requisitos de sistema: `git`, `curl`, `tar`, `xz`, `bzip2`, `unzip` (e `zstd` apenas se usar `--with-ollama`).

```bash
cd ai-video-studio
./setup.sh
```

Opções úteis do `./setup.sh`:

```bash
./setup.sh --no-manim                    # Pula micromamba + manim-studio/.conda-env
./setup.sh --no-rea-video --no-manim     # Instalação mais leve focada em Remotion + HyperFrames + Toolkit
./setup.sh --with-ollama                 # Instala também Ollama local + qwen2.5-coder:7b (~4.7 GB)
```

O que o `setup.sh` instala automaticamente (em espaço de usuário, sem `sudo`):
1. `ffmpeg` e `ffprobe` estáticos em `~/.local/bin` (se ainda não existirem no sistema).
2. **Node.js 22+** via `fnm`, dependências do `remotion-studio` (`npm ci`) e browser headless do Remotion.
3. Dependências do `hyperframes-studio` + Chromium Headless Shell (exceto `--no-hyperframes`).
4. `uv` + Python 3.12 + `faceless-toolkit/.venv` com `faceless-toolkit/requirements.txt`.
5. `rea-video/.venv` (Python 3.12 + OCR) + link `~/.local/bin/rea-video` (exceto `--no-rea-video`).
6. CLIs `aider-chat` e `opencode-ai`.
7. `micromamba` + ambiente `manim-studio/.conda-env` (exceto `--no-manim`).
8. Cria diretórios ignorados no git (`remotion-studio/public/broll`, `music`, `out`, `faceless-toolkit/recordings`, `.secrets`, `integrations-api/data`, `publica-dashboard/data`) e copia `.env.example` para `.env`.

### Bibliotecas de sistema para Remotion / Chromium (Linux limpo)

Se o Chrome headless reclamar de bibliotecas ausentes no primeiro render:

- **Debian / Ubuntu:**
  ```bash
  sudo apt update && sudo apt install -y libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2t64
  ```
- **Arch Linux:**
  ```bash
  sudo pacman -S --needed nss gtk3 libdrm mesa libxkbcommon alsa-lib
  ```

---

## Configuração de Chaves e Segredos (`.env` e `.secrets/`)

1. **Arquivo `.env` na raiz:** o `setup.sh` cria `.env` a partir de [`.env.example`](.env.example). Preencha ao menos `OPENROUTER_API_KEY` se for usar scripts com IA (`auto_broll_director.py`, `rea_bridge.py --vlm`, `ai-edit.sh`).
2. **Segredos opcionais em `faceless-toolkit/.secrets/`** *(use apenas se for publicar/agendar via API)*:
   - Copie os arquivos de [`faceless-toolkit/.secrets.example/`](faceless-toolkit/.secrets.example/) para `faceless-toolkit/.secrets/` removendo o sufixo `.example`:
     - `client_secret.json` (OAuth Desktop do Google Cloud para YouTube Data/Analytics API) → depois rode `./faceless-toolkit/.venv/bin/python faceless-toolkit/youtube_cli.py auth` para gerar `youtube_token.json`.
     - `buffer.json` (token + org/channel ID do Buffer para TikTok).
     - `meta.json` (credenciais Meta Graph / Threads / Instagram, se usar `meta_cli.py`).
     - `publica.json` (URL e API key caso suba o `publica-dashboard`).

> **Nota:** Os diretórios de mídia por episódio (`remotion-studio/public/broll/`, `music/`, `*voiceover*.mp3`) não são versionados no Git; gere ou baixe os assets do vídeo antes de rodar os renders de episódios específicos no Remotion.

---

## Principais Comandos do Dia a Dia

### 1. Remotion Studio (Preview e Render)

```bash
cd remotion-studio
npm run build             # Valida compilação TypeScript + bundle
npm run dev               # Abre preview interativo em http://localhost:3000
npm run render:intro      # Renderiza a vinheta BearPixelIntro
npm run render:cta        # Renderiza o preset RetroCTAPreset
npm run render:short      # Renderiza template vertical FacelessShort
```

### 2. Faceless Toolkit (Voz, Whisper, B-Roll, Shorts e Publicação)

Consulte [`faceless-toolkit/MANUAL.md`](faceless-toolkit/MANUAL.md) para detalhes completos:

```bash
# Limpar/masterizar gravações brutas e sincronizar com Remotion
./faceless-toolkit/master_recordings.sh
./faceless-toolkit/use_my_voice.sh minha_gravacao.wav

# Montar timeline e gerar vídeo horizontal + 5 cortes verticais (3 Shorts + 2 TikTok)
./faceless-toolkit/make_bearpixel_video.sh faceless-toolkit/roteiros/02_gba_3d_sem_gpu.txt
./faceless-toolkit/make_bearpixel_shorts.sh --prepare-only --audio remotion-studio/public/voiceover.mp3 --slug meu-ep --topic "Tema"

# Exportar camadas/spritesheet do mascote .aseprite
./faceless-toolkit/.venv/bin/python faceless-toolkit/export_aseprite_mascot.py

# YouTube CLI & Buffer CLI (após configurar .secrets/)
./faceless-toolkit/.venv/bin/python faceless-toolkit/youtube_cli.py status
./faceless-toolkit/.venv/bin/python faceless-toolkit/buffer_publisher.py status
```

### 3. HyperFrames Studio (Diagramas e Cenas HTML5/GSAP → MP4)

```bash
cd hyperframes-studio
npx hyperframes preview compositions/crash-64kb-window
npx hyperframes check compositions/crash-64kb-window --json
node render-scene.mjs compositions/crash-64kb-window ../remotion-studio/public/broll/meu_ep/diagrama.mp4
```

### 4. Engenharia Reversa e Auditoria (`rea-video` + `rea_bridge.py`)

```bash
# Desmontar vídeo de referência (determinístico ou com --vlm)
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py decompose caminho/referencia.mp4

# Converter breakdown para timeline do Remotion e alinhar cortes à batida
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py to-remotion rea-video/out/referencia --export-assets
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py beat-snap caminho/musica.mp3 --timeline remotion-studio/src/broll-timeline.json --write

# Auditar vídeo renderizado (Safe Zones 9:16, gancho nos 3s iniciais, clipping e dead air)
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py audit remotion-studio/out/video.mp4 --strict
```

### 5. Manim Studio & Geradores de Thumbnail (`bear-pixel-br`)

```bash
# Manim CE
cd manim-studio && ./render.sh showcase.py AIVideoShowcase

# Avatar/banner/thumbs (usa HyperFrames Puppeteer + Sharp; pode customizar CHROME_BIN / PLATES_DIR via env)
node bear-pixel-br/make_brand_v2.mjs
./faceless-toolkit/.venv/bin/python bear-pixel-br/make_thumbnail.py
```

---

## Serviços Opcionais de VPS (`integrations-api` e `publica-dashboard`)

Estes dois diretórios são independentes do pipeline local de vídeo e servem apenas se você quiser hospedar sua própria API de integrações/MCP e painel de agendamento em Docker:

- **`integrations-api/`:** API FastAPI + MCP Streamable HTTP (`/mcp`) integrando YouTube, Buffer, Cloudinary e Publica. Configure `integrations-api/.env` a partir de [`integrations-api/.env.example`](integrations-api/.env.example) (ou rode `python3 integrations-api/sync_secrets.py`). Veja [`integrations-api/README.md`](integrations-api/README.md).
- **`publica-dashboard/`:** Painel web + worker em Docker para fila multi-rede (Threads, Instagram, Facebook, TikTok via Buffer e lembretes via Evolution API). Configure `publica-dashboard/.env` a partir de [`publica-dashboard/.env.example`](publica-dashboard/.env.example).

---

## Testes

```bash
# Testes do toolkit e bridges (raiz)
PYTHONPATH=faceless-toolkit:rea-video uv run --with pytest --python faceless-toolkit/.venv/bin/python pytest -q tests/

# Testes das APIs opcionais (nos respectivos venvs, com dependências e pytest instalados)
cd integrations-api && pytest -q tests/test_api.py
cd ../publica-dashboard && pytest -q tests/test_app.py
```
