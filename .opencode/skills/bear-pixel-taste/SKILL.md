---
name: bear-pixel-taste
description: >-
  Direção de arte e engenharia visual oficial do canal Bear Pixel (HyperFrames + Remotion),
  adaptando as regras anti-slop do Leonxlnx/taste-skill à identidade Obsidian + Laranja #E86F24
  + Creme #CFCB7B extraída do mascote .aseprite e do banner oficial.
---

# Bear Pixel Taste — Regras Visuais do Canal

Use esta skill em conjunto com `hyperframes` e `design-taste-frontend` sempre que criar ou revisar cenas HTML5/GSAP em `hyperframes-studio/` ou overlays/templates em `remotion-studio/src/`.

## 1. Disciplina Cromática (Zero Arco-íris SaaS)
Consulte `bear-pixel-br/BRAND_IDENTITY.md` e `remotion-studio/src/brandTokens.ts`:
- **90%+ Neutros Obsidian**: `#0D1117` (fundo com grid `32px`), `#141923` (faixas e cartões base), `#1A212E` (blocos elevados), `#2C364A` (hairlines `1px–2px`).
- **Acento Mestre Único (`#E86F24`)**: Marca o sujeito ativo, pulso de barramento, bordas principais e botão/tag primária.
- **Fósforo Retrô (`#CFCB7B` / `#DFD782`)**: Marcadores de janela, cantoneiras pixeladas, valores de referência base (`Sony 70.000`).
- **Semântico Exclusivo (`#E04F44`)**: Apenas sobrecarga real ou descarte de memória; nunca usar verde/ciano/roxo/rosa decorativos competindo no mesmo gráfico.

## 2. Estrutura & Hierarquia (`taste-skill`)
- **Dois níveis no máximo**: Painel `#141923` -> células ou linhas *ledger* (`1px` rule) com dados diretos. Nunca aninhar card dentro de painel com borda dentro de outro card.
- **Geometria Hardware Seca**: `border-radius: 0px` ou `2px` com sombras duras `#000` ou cantoneiras pixeladas `6px` (`#CFCB7B`), nunca bolhas SaaS `16px`.
- **Assinatura Sutil**: Inclua no máximo 1 assinatura de marca no cabeçalho/frame (ex.: filete `#E86F24`, micro-barra xadrez `#DF7126`/`#BD8966`, ou sprite `bear_mascot.png` em escala inteira).
- **Copy Cirúrgica**: Remova badges duplicados e frases genéricas. Fatos, números e unidades em linha única (`300 KB/s`, `64 KB`, `2 MB RAM`). Use `Silkscreen`, `VT323`, `Pixelify Sans` (todos com PT-BR completo) ou `Inter` tabular no corpo.

## 3. Movimento & Portas de Qualidade
- Curvas firmes de hardware: `power3.out` (`cubic-bezier(0.22, 1, 0.36, 1)`) em entradas GSAP e `damping: 18, stiffness: 165` no `spring()` do Remotion.
- Quadro `0` já estruturado e legível (nunca iniciar de tela vazia/preta).
- Sempre valide com `npx hyperframes check <comp> --json` (`ok: true`, contraste WCAG + overlap) e inspecione frames reais via `npx remotion still` antes de encerrar.
