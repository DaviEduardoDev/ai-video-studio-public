# 📖 MANUAL DA CLI — AI Video Studio & Faceless Toolkit

Guia completo para download, corte e automação de cenas B-Roll do YouTube, áudio e renderização para o canal **Bear Pixel** e projetos no **Remotion Studio**.

---

## 🎬 1. Baixar Cenas do YouTube via CLI (`fetch_broll_clip.sh`)

O script [`fetch_broll_clip.sh`](./fetch_broll_clip.sh) baixa **apenas o trecho exato de tempo** que você precisa (via HTTP range streaming), sem precisar baixar o vídeo inteiro do YouTube.

Ele converte automaticamente o corte para **Full HD (1920x1080), 30fps, H.264** e remove o áudio original (`-an`) para não colidir com a narração e a trilha sonora. O arquivo é salvo diretamente na pasta de B-Roll do Remotion:
`remotion-studio/public/broll/<nome_do_arquivo>.mp4`

### 📌 Sintaxe Básica
```bash
cd faceless-toolkit

./fetch_broll_clip.sh "<URL_OU_BUSCA>" "<INICIO>" "<FIM>" "<NOME_DO_ARQUIVO>"
```

---

### 🚀 Exemplos Práticos de Uso

#### Exemplo A: Baixar por Link do YouTube
Baixa apenas o trecho de 1 minuto e 15 segundos até 1 minuto e 30 segundos:
```bash
./fetch_broll_clip.sh "https://www.youtube.com/watch?v=aqz-KE-bpKQ" "01:15" "01:30" "01_hyrule_field"
```

#### Exemplo B: Busca Direta no YouTube (Sem Abrir o Navegador)
Use o prefixo `ytsearch1:` para buscar e baixar o primeiro resultado automaticamente:
```bash
./fetch_broll_clip.sh "ytsearch1:Zelda Ocarina of Time N64 title screen 60fps" "00:05" "00:20" "01_n64_boot"
```

#### Exemplo C: Busca de Gameplays Específicas de Ocarina of Time
```bash
# Kokiri Forest
./fetch_broll_clip.sh "ytsearch1:Zelda Ocarina of Time Kokiri Forest gameplay" "00:30" "00:45" "02_kokiri_forest"

# Z-Targeting Combat com Stalfos
./fetch_broll_clip.sh "ytsearch1:Ocarina of Time Z targeting combat stalfos" "00:10" "00:25" "03_z_targeting"

# Cavalgando com a Epona no pôr do sol
./fetch_broll_clip.sh "ytsearch1:Ocarina of Time Epona riding sunset Hyrule Field" "00:15" "00:30" "04_epona_sunset"

# Templo do Tempo e Master Sword
./fetch_broll_clip.sh "ytsearch1:Ocarina of Time pulling master sword temple of time" "00:20" "00:35" "05_master_sword"
```

#### Exemplo D: Sintaxe com Intervalo em Hífen
Você também pode passar o intervalo de tempo com hífen:
```bash
./fetch_broll_clip.sh "https://www.youtube.com/watch?v=aqz-KE-bpKQ" "02:10-02:25" "06_lon_lon_ranch"
```

---

## 🗂️ 2. Nomenclatura dos Arquivos & Timeline Automática

Para que o motor de vídeo monte a sequência visual corretamente:

1. **Numere os arquivos na ordem cronológica do roteiro:**
   * `01_abertura_n64.mp4`
   * `02_kokiri_forest.mp4`
   * `03_hyrule_field.mp4`
   * `04_z_targeting.mp4`
   * `05_hardware_chip_n64.mp4`
   * ...
2. **Como a timeline é montada:**
   * O script [`build_broll_timeline.py`](./build_broll_timeline.py) lê todos os arquivos em `remotion-studio/public/broll/` e calcula o tempo de exibição de cada cena (tomadas dinâmicas de 6 a 8 segundos com transições suaves e motion Ken Burns).

---

## 🛠️ 3. Resumo dos Comandos Úteis da CLI

| Ação | Comando |
| :--- | :--- |
| **Baixar cena do YouTube** | `./fetch_broll_clip.sh "<url_ou_busca>" "<inicio>" "<fim>" "<nome>"` |
| **Atualizar timeline de B-Roll** | `.venv/bin/python build_broll_timeline.py` |
| **Ver B-Rolls baixados** | `ls -lh ../remotion-studio/public/broll/` |
| **Testar preview no Remotion** | `cd ../remotion-studio && npm run dev` |
| **Renderizar vídeo Bear Pixel** | `cd ../remotion-studio && npm run render:bearpixel` |
| **Renderizar vinheta Aseprite (Intro)** | `cd ../remotion-studio && npm run render:intro` |
| **Exportar mascote `.aseprite` / camadas** | `./export_aseprite_mascot.py` |
| **Renderizar preset do CTA Final** | `cd ../remotion-studio && npm run render:cta` |

---

## 🎮 4. Padrão de Encerramento Pixel Art (`RetroCTAOverlay`)

A animação retrô 16-bit de **Deixe o Like + Inscreva-se no Bear Pixel** está salva de forma reutilizável em `remotion-studio/src/RetroCTAOverlay.tsx`:

- **Uso rápido em qualquer nova composição 16:9:** importe e renderize `<EndingRetroCTA />` (aparece automaticamente nos últimos ~11.2s com cursor RPG, clique simulado e `sfx/tech_hud_beep.wav`).
- **Composição isolada no Studio:** `RetroCTAPreset` (`1920x1080`, `30fps`, `336 frames`).
- **Pipeline automático:** timelines geradas por `auto_broll_director.py` / `build_broll_timeline.py` para estilos `BearPixel*` garantem automaticamente a camada `cta_overlay` ao final.

---

## 🐻 5. Mascote Aseprite & Vinheta de Abertura (`BearPixelIntro`)

- **Exportação nativa (`.aseprite` / `.ase`):** `./export_aseprite_mascot.py` inspeciona camadas/frames/tags originais e gera `remotion-studio/public/branding/bear_spritesheet.{png,json}`, `layer_*.png` (`scale=10` Nearest Neighbor) e `remotion-studio/src/mascot-pixels.json`.
- **Componente reutilizável:** `<AsepriteSprite />` em `remotion-studio/src/components/AsepriteSprite.tsx` sincroniza spritesheets JSON e tags Aseprite com `useCurrentFrame()`.
- **Abertura 16-bit:** `BearPixelIntro` (`90 frames`, `30fps`, `1920x1080`) em `remotion-studio/src/BearPixelIntro.tsx`.

## 6. Ponte `rea-video` (`rea_bridge.py`)

O script [`rea_bridge.py`](./rea_bridge.py) integra a análise multimodal/determinística do `../rea-video` diretamente ao `faceless-toolkit` e ao `../remotion-studio`:

| Subcomando | O que faz |
|---|---|
| `decompose <video>` | Chama `rea-video decompose` herdando `OPENROUTER_API_KEY` do `.env` raiz quando `--vlm` está ativo. |
| `to-remotion <dir_ou_breakdown.json>` | Converte shots, transições, câmera (`zoom_per_s`/`pan_px_per_s`), SRT e batidas em `broll-timeline.json`, `captions.json`, `video-meta.json`, `editing-blueprint.json` e `REMAKE_BLUEPRINT.md`. Use `--export-assets` para copiar `stems/*.wav` para `remotion-studio/public/reference/<slug>/` e `--apply-remotion` para gravar direto em `remotion-studio/src/`. |
| `audit <video_ou_dir>` | Audita renders finais verificando Safe Zones 9:16 (`0–110px` topo, `960–1080px` canto inferior direito, `1620–1920px` rodapé), atividade nos primeiros 3s, holds estáticos longos, silêncio/clipping e batidas (`--ref <original.mp4>` roda `rea-video compare`). |
| `beat-snap <audio_ou_video>` | Extrai BPM, tom musical e timestamps de batida via `rea_video.audio.analyze_audio` e encaixa os cortes `background` do `broll-timeline.json` preservando continuidade e `total_frames`. |

Exemplos rápidos:

```bash
# Analisar referência e exportar blueprint + stems para o Remotion
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py decompose ref.mp4
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py to-remotion rea-video/out/ref --export-assets

# Ajustar cortes do episódio atual à batida da música
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py beat-snap remotion-studio/public/bgm.mp3 \
  --timeline remotion-studio/src/broll-timeline.json --write

# Auditar render final antes de publicar
./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py audit remotion-studio/out/meu-render.mp4 --strict
```

## Automação de 5 Cortes Verticais Bear Pixel (3 YouTube Shorts + 2 Extras TikTok)

Após renderizar um vídeo principal horizontal (via `make_bearpixel_video.sh` ou `render_custom_video.sh` com `width > height` e duração `>= 75s`), o pipeline executa automaticamente `make_bearpixel_shorts.sh` -> `build_bearpixel_shorts.py --render --audit` (pule com `--no-shorts` ou `SKIP_SHORTS=1`, ou passe `--prepare-only` para gerar primeiro o preview em `npm run dev`):

1. **Cota de 5 cortes em frases completas**: Segmenta `captions.json` por pontuação/pausas (`>= 0.48s`) e seleciona **3 YouTube Shorts** (`35s–55s`, duração ideal para o YouTube e reutilizados no TikTok) + **2 cortes extras para TikTok** (`60s–82s`, sem seta inferior no banner CTA e direcionando para o YouTube), sempre com `atempo=1.08`, sem `"//"` no `hook_title` e `+20 frames` de respiro final. (Use `--tiktok-extras 0` para gerar apenas os 3 Shorts.)
2. **Cortes dinâmicos sem repetição**: Usa `3.0s–4.5s` (`90–135f`) por cena em `BearPixelShort.tsx` (`Silkscreen` 400/700 no topo/CTA + `Pixelify Sans` 600/700 nas legendas, Ken Burns contínuo `1.0->1.07`, BGM `0.10`, SFX e CTA nos últimos `105 frames`).
3. **Saída isolada + manifesto Buffer + auditoria 9:16**: Atualiza `remotion-studio/src/shorts-data.json`, grava cópia + `tiktok-buffer-manifest.json` em `remotion-studio/out/shorts/<slug>/`, renderiza `BearPixelShort01..03` (`<slug>_short_01..03.mp4`) e `BearPixelTikTok01..02` (`<slug>_tiktok_01..02.mp4`) em `remotion-studio/out/shorts/` e audita com `rea_bridge.py audit --profile 9:16`. (As composições de referência `ZeldaShort01..03`, `GBAShort01..03`, `CrashShort01..03` e `RE2Short01..03` permanecem intactas.)

```bash
# Preparar apenas o preview dos 5 cortes antes de aprovar o render (para conferir no npm run dev)
./faceless-toolkit/make_bearpixel_shorts.sh --prepare-only \
  --audio remotion-studio/public/voiceover.mp3 \
  --slug meu-video \
  --topic "Tema do Vídeo"

# Renderizar e auditar manualmente os 5 cortes a partir de qualquer vídeo já renderizado
./faceless-toolkit/make_bearpixel_shorts.sh \
  --video remotion-studio/out/meu-video.mp4 \
  --slug meu-video \
  --audio remotion-studio/public/voiceover.mp3 \
  --topic "Tema do Vídeo"
```

---

## 7. Publicação Automática no TikTok via Buffer (`buffer_publisher.py`)

O script [`buffer_publisher.py`](./buffer_publisher.py) conecta-se à API GraphQL do Buffer (`faceless-toolkit/.secrets/buffer.json`) para gerenciar e agendar os **5 cortes verticais** por episódio no canal TikTok (`@bear.pixel`):

- Por padrão (`--host auto`), vídeos locais usam hospedagem permanente validada por `HTTP HEAD` (`Content-Length > 0`): **`cloudinary`** (quando `CLOUDINARY_CLOUD_NAME` e `CLOUDINARY_UPLOAD_PRESET` estão no `.env`) ou **`pomf.lain.la` / `qu.ax`**, evitando a expiração de 72h do `litterbox` (o Buffer só baixa o arquivo no horário `dueAt` da publicação) e o retorno `HEAD Content-Length: 0` do `files.catbox.moe`. Use `--host litterbox` apenas para testes imediatos.

```bash
# Verificar conta, canais conectados e horários configurados no Buffer (somente leitura)
./faceless-toolkit/.venv/bin/python faceless-toolkit/buffer_publisher.py status

# Listar posts já agendados no TikTok e checar URLs temporárias
./faceless-toolkit/.venv/bin/python faceless-toolkit/buffer_publisher.py posts

# Simular (sem publicar) o agendamento em lote dos 5 cortes de um episódio (padrão weekly5: Qui 19h, Sex 19h, Sáb 16h, Dom 18h, Ter 19h BRT)
./faceless-toolkit/.venv/bin/python faceless-toolkit/buffer_publisher.py schedule-episode \
  --manifest remotion-studio/out/shorts/<slug>/tiktok-buffer-manifest.json \
  --start-date 2026-12-10 \
  --cadence weekly5 \
  --dry-run

# Publicar ou agendar 1 vídeo avulso (use --dry-run para validar antes)
./faceless-toolkit/.venv/bin/python faceless-toolkit/buffer_publisher.py publish \
  --video-file remotion-studio/out/shorts/<slug>_short_01.mp4 \
  --caption "Legenda do vídeo #retrogaming #bearpixel" \
  --due-at 2026-12-10T22:00:00Z \
  --dry-run
```
