# Bear Pixel — Identidade Visual & Design Engineering

Sistema visual oficial do canal **Bear Pixel**, derivado da pixel art original (`mascote_bear_pixel.aseprite` e `banner_youtube_2560x1440.png`) e estruturado com os princípios anti-slop do **`Leonxlnx/taste-skill`** (disciplina cromática, 1 acento mestre, hierarquia factual e movimento sem overshoot artificial).

---

## 1. Paleta Mestre (90%+ Neutros Obsidian + 1 Acento + 1 Fósforo)

| Token | Hex | Origem no Mascote / Banner | Uso Permitido |
|---|---|---|---|
| `--bp-bg-void` | `#090C11` | Contorno / sombra externa do banner | Fundo base atrás de overlays e sombras de profundidade |
| `--bp-bg` | `#0D1117` | Fundo escuro com matrix grid | Fundo principal de cenas, Shorts e canvas |
| `--bp-surface` | `#141923` | Faixa horizontal oficial do banner | Cartões principais, painéis de hardware, caixas de CTA |
| `--bp-surface-elev` | `#1A212E` | Degrau 1 acima de `--bp-surface` | Células de memória, blocos de diagrama, barras em repouso |
| `--bp-surface-hi` | `#222B3B` | Degrau sutil de destaque | Estados pré-carregados ou trilhos secundários |
| `--bp-grid-line` | `#1B2332` | Linhas `32px` do banner YouTube | Grid técnico sutil de engenharia |
| `--bp-border` | `#2C364A` | Hairline estrutural neutra | Divisores internos e bordas secas (`1px`–`2px`) |
| `--bp-ink` | `#F5F7FA` | Tipografia branca do banner | Títulos, números principais e texto corrido (>14:1 contraste) |
| `--bp-muted` | `#9CA7B8` | Labels neutros técnicos | Metadados, unidades, legendas de suporte (>6:1 contraste) |
| **`--bp-orange`** | **`#E86F24`** | **Assinatura oficial: borda da faixa & "BR"** | **Acento mestre**: bordas de palco, elemento ativo atual, pulso de barramento, botão principal |
| `--bp-orange-cap` | `#DF7126` | Xadrez escuro do boné & cachecol | Detalhe quadriculado assinatura e realces internos |
| `--bp-orange-tan` | `#BD8966` | Xadrez claro do boné | Alternância pixelada do padrão xadrez (máx. 4–6 px) |
| **`--bp-cream`** | **`#CFCB7B`** | **Orelhas e focinho do mascote (`.aseprite`)** | **Fósforo retrô / secundário**: marcadores ativos, números de destaque, pinos de canto, cursor |
| `--bp-sub-cream` | `#DFD782` | Subtítulo oficial da abertura 16-bit | Kickers, subtítulos de bloco e referência nominal |
| `--bp-danger` | `#E04F44` | Semântico técnico exclusivo | Apenas descarte/overflow/limite excedido (`~120.000 (+71%)`). Nunca decorativo |

### Proibições Absolutas (Anti-AI-Slop — Taste Skill)
- **Zero arco-íris SaaS**: Nunca misturar roxo/indigo, ciano neon, verde neon, azul-céu e amarelo simultaneamente em blocos adjacentes.
- **Zero violeta/lavanda decorativo**: Banhos e acentos nunca caem na faixa violeta.
- **Zero cantos moles de app SaaS (`14px–20px`)**: Usar geometria seca de hardware 16/32-bits (`0px` a `2px`) e sombras duras deslocadas (`3px 3px 0px #000`).
- **Zero caixas triplamente aninhadas**: Nunca empilhar *card colorido > painel com borda > subcard com borda* para texto comum; prefira divisões limpas com hairlines de `1px` (*ledger lines*).

---

## 2. Motivo Assinatura do Canal

Três elementos reconhecíveis em qualquer corte de `1` segundo:
1. **Faixa & Filete Laranja**: Superfície `#141923` ancorada por régua nítida `#E86F24` (como a faixa do banner).
2. **Detalhe Xadrez Pixelado do Boné**: Micro-barra ou bloco alternando `#DF7126` e `#BD8966` (`6px × 6px` ou `4px`), usado com extrema parcimônia em um único ponto focal do cabeçalho ou divisor.
3. **Cantoneiras de Hardware / Pinos de Canto (`6px` `#CFCB7B`)**: Substituem cantos arredondados genéricos nos frames do Layer 2, CTA e caixas técnicas.

---

## 3. Tipografia & Voz Editorial

- **Display / Títulos**: `'Silkscreen'` (com suporte completo PT-BR `ÀÁÂÃÉÊÍÓÔÕÚÇ`) ou `'Press Start 2P'` apenas em texto estritamente sem acentos problemáticos; `'VT323'` para índices de memória e telemetria retrô.
- **Corpo Técnico / Microcopy**: `'Inter'` ou sans geométrica tabular (`font-variant-numeric: tabular-nums`) em gráficos densos para leitura instantânea (`18px–22px` em 1080p).
- **Regra de Copy (`taste-skill/copy-tells.md`)**: Nenhuma frase de preenchimento, zero badges redundantes repetindo o título. Dê fatos e unidades concretas (`300 KB/s`, `64 KB`, `2 MB`, `70.000` vs `~120.000`).

---

## 4. Física de Movimento

- **Calibragem Remotion**: `spring({ frame, fps, config: { damping: 18, stiffness: 165 } })` — entrada firme e assentada, sem efeito elástico mole de template.
- **Calibragem HyperFrames (GSAP)**: `power3.out` (`cubic-bezier(0.22, 1, 0.36, 1)`) para entradas e `power2.inOut` para deslocamentos mecânicos de trilho/janela.
- **Protagonismo**: No máximo um evento visual protagonista por batida temporal (1–2s), mantendo o restante do quadro calmo e legível desde o frame `0`.
