---
name: remotion-ad-director
description: Diretor de Arte e Motion Design para vídeos programáticos e criativos de tráfego pago de alta conversão no Remotion (Reels, TikTok, Shorts e YouTube). Use sempre que criar ou editar vídeos no Remotion (arquivos .tsx em remotion-studio/src/).
---

# Remotion Ad Director — Diretrizes de Edição de Nível Agência

Sempre que projetar, criar ou refatorar vídeos programáticos no Remotion (`remotion-studio/src/*.tsx`), siga rigorosamente estas regras de engenharia visual, retenção e áudio:

## 1. Proibição de Emojis do Sistema (100% Ícones SVG Vetoriais)
- **NUNCA** use caracteres de emoji Unicode (`🔥`, `🇧🇷`, `📲`, `⬇️`, `✅`) diretamente no JSX. No Chromium Headless Linux, emojis de bandeiras e símbolos renderizam quebrados ou monocromáticos.
- **SEMPRE** crie componentes SVG inline (`<WhatsAppSVG />`, `<FlameSVG />`, `<BrazilFlagSVG />`, `<CheckCircleSVG />`, `<CouponTagSVG />`, `<ChevronDownSVG />`) com cores e gradientes nítidos.

## 2. Regra de Ouro de Enquadramento (Zero Corte em Prints)
- Prints de tela de celular (`609x1280` ou `9:16`) **NUNCA** devem usar `objectFit: 'cover'` com zoom que corte cabeçalhos (como o nome do grupo do WhatsApp) ou rodapés (como cupons e preços).
- Renderize o print com `objectFit: 'contain'` dentro de um componente `PhoneMockup` com proporção exata (`492x1034`px) e aro discreto que não cubra o topo da imagem.
- Para destacar preços ou cupons pequenos dentro do print, **NUNCA** desenhe retângulos por cima do texto do print. Em vez disso, escureça levemente o fundo do celular (`dimScreen`) e faça saltar um **Card 3D Glassmorphism (`FloatingDealCard`)** na frente da metade inferior do celular!

## 3. Micro-Animações de Alta Conversão (Contador de Preço & Física)
- **Contador de Preço Rolante (`AnimatedPrice`):** Sempre que um card de oferta aparecer, anime o valor numérico descendo do preço cheio (ex.: `R$ 159,90`) até o preço com desconto (ex.: `R$ 59,90`) durante `18` a `24` frames usando `interpolate(..., { extrapolateRight: 'clamp' })`.
- **Física de Molas (`spring`):**
  - Entrada de Cards de Preço: `{ damping: 12, stiffness: 170 }` (efeito pop elástico).
  - Transição de Celular 3D: `{ damping: 14, stiffness: 145 }` combinada com `perspective(1400px) rotateY(...)`.

## 4. Sound Design Obrigatório (SFX + BGM + Locução Tratada)
Nenhum vídeo de tráfego pago pode ser mudo ou ter apenas voz seca. Inclua sempre na composição principal:
- **Locução Principal:** `<Audio src={staticFile('voiceover.mp3')} volume={1} />`
- **Trilha Instrumental Discreta (Ducking):** `<Audio src={staticFile('sfx/bgm_loop.mp3')} volume={0.14} />`
- **Impacto Sub-Grave no Hook e no CTA:** `<Sequence from={0}><Audio src={staticFile('sfx/sub_hit.mp3')} volume={0.55} /></Sequence>`
- **Whoosh nas Transições de Cena:** `<Sequence from={frameDaTransicao}><Audio src={staticFile('sfx/whoosh.mp3')} volume={0.45} /></Sequence>`
- **Pop de Notificação na Entrada de Prints:** `<Sequence from={frameDoPrint}><Audio src={staticFile('sfx/pop.mp3')} volume={0.5} /></Sequence>`
- **Ka-Ching / Chime na Abertura do Card de Preço:** `<Sequence from={frameDoCard}><Audio src={staticFile('sfx/cash.mp3')} volume={0.6} /></Sequence>`

## 5. Safe Zones de Tráfego Pago (Reels / TikTok / Shorts — 1080x1920)
- **Topo (`0px` a `110px`):** Livre de textos críticos (barra da plataforma).
- **Direita (`960px` a `1080px`, metade inferior):** Livre (ícones de curtir/compartilhar).
- **Base (`1620px` a `1920px` — últimos `300px`):** Reservado para a legenda da rede social e botão nativo `"Saiba Mais"`. Posicione as legendas dinâmicas (`DynamicSubtitles`) em `bottom: 275px` e os Cards 3D acima de `bottom: 420px`.

## 6. Verificação Visual Obrigatória Pós-Render
- Após rodar `npm run render:short`, extraia 4 a 5 frames em `/tmp/` com `ffmpeg` e inspecione-os visualmente para garantir que não há sobreposição de texto, corte de cabeçalho ou erro de ortografia nas legendas.
