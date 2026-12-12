# HyperFrames Studio (`hyperframes-studio`)

Subestúdio baseado em [`heygen-com/hyperframes`](https://github.com/heygen-com/hyperframes) (HTML/CSS/GSAP/SVG/ECharts -> MP4/WebM/MOV determinístico) integrado ao monorepo `ai-video-studio` para criar gráficos técnicos animados, diagramas, intros e overlays para o `remotion-studio`.

## Composições Disponíveis (`BearPixelCrash` & Shorts)

- `compositions/crash-ps1-ram-map/`: Placa-mãe Sony SCPH-1000 real + comparação `2 MB RAM vs +100 MB` -> `hf_diagram_ps1_ram_map.mp4`
- `compositions/crash-64kb-window/`: Janela deslizante de spooling 64 KB (`hf_diagram_64kb_spooling.mp4`)
- `compositions/crash-cd-spiral-track/`: Espiral contínua do CD-ROM 2× (`300 KB/s`, zero seek -> `hf_diagram_cd_spiral_track.mp4`)
- `compositions/crash-sgi-visibility/`: Pré-cálculo de visibilidade (PVS) na estação SGI Indigo² (`hf_diagram_sgi_visibility.mp4`)
- `compositions/crash-320-vs-512/`: Comparador live split-wipe `320×240` vs `512×240` (`hf_diagram_320_vs_512.mp4`)
- `compositions/crash-532-triangles/`: Modelo de 532 triângulos sem textura / Gouraud (`hf_diagram_532_triangles.mp4`)
- `compositions/crash-gool-compiler/`: Pipeline Lisp -> bytecode R3000A do compilador GOOL (`hf_diagram_gool_compiler.mp4`)
- `compositions/crash-direct-registers/`: Comparativo `LibPSX/BIOS` vs acesso direto aos registradores (`hf_diagram_direct_registers.mp4`)

## Identidade Visual Compartilhada (`Bear Pixel Taste`)

- Tema CSS & stage base: `shared/bear-pixel-theme.css` e `shared/bear-pixel-stage.css` (Obsidian `#0D1117`/`#141923`/`#1A212E`, acento mestre `#E86F24`, assinatura xadrez `#DF7126`/`#BD8966` e fósforo creme `#CFCB7B` derivados de `../bear-pixel-br/BRAND_IDENTITY.md`).
- Fontes & Branding locais em `shared/fonts/` (`Silkscreen`, `PixelifySans`, `Press Start 2P`, `VT323`) e `shared/branding/bear_mascot.png`.
- Skill de direção visual: `../.opencode/skills/bear-pixel-taste/SKILL.md` (combinada com `design-taste-frontend`).

## Comandos Principais

```bash
cd hyperframes-studio

# Renderizar todos os 8 gráficos técnicos do episódio Crash PS1
npm run render:crash-diagrams

# Abrir preview interativo no navegador
npx hyperframes preview compositions/crash-ps1-ram-map

# Validar lint, layout, contraste WCAG e determinismo
npx hyperframes check compositions/crash-ps1-ram-map --json

# Helper genérico para qualquer composição (saída MP4, WebM transparente ou MOV)
node render-scene.mjs compositions/<nome> ../remotion-studio/public/broll/<episodio>/<arquivo>.mp4
```
