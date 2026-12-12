/**
 * Design Tokens oficiais do canal Bear Pixel.
 * Derivados pixel-a-pixel de `bear-pixel-br/mascote_bear_pixel.aseprite`
 * e `bear-pixel-br/banner_youtube_2560x1440.png`, alinhados as regras do `taste-skill`.
 */
export const BEAR_PIXEL_COLORS = {
  // Neutros Obsidian (base da hierarquia visual)
  bgVoid: '#090C11',
  bgCanvas: '#0D1117',
  bgIntro: '#0E131A',
  surfaceBanner: '#141923',
  surfaceElev: '#1A212E',
  surfaceHi: '#222B3B',
  gridLine: 'rgba(28, 36, 52, 0.55)',
  borderSubtle: '#2C364A',

  // Tipografia e Contraste
  inkPrimary: '#F5F7FA',
  inkPure: '#FFFFFF',
  inkMuted: '#9CA7B8',
  shadowHard: '#000000',

  // Acento Mestre (Assinatura do Canal — Faixa do Banner + Bone)
  orangeMaster: '#E86F24',
  orangeCapDark: '#DF7126',
  orangeCapTan: '#BD8966',
  orangeDeep: '#884517',
  orangePanelTint: '#1B1410',

  // Destaque Fosforo Retro (Orelhas/Focinho do Mascote)
  creamMascot: '#CFCB7B',
  creamSubtitle: '#DFD782',
  creamOlive: '#77743B',

  // Semantica Tecnica (restrita a alertas reais / limite excedido)
  dangerSignal: '#E04F44',
  okSignal: '#38B26B',
} as const;

export const BEAR_PIXEL_MOTION = {
  /** Assentamento firme de hardware sem overshoot mole (alinhado ao motion.md do taste-skill). */
  enterSpring: { damping: 18, stiffness: 165 },
  /** Pulso tatil de resposta no CTA. */
  ctaClickSpring: { damping: 14, stiffness: 190 },
  /** Micro-elevacao controlada para frames tecnicos. */
  frameScaleFrom: 0.94,
} as const;
