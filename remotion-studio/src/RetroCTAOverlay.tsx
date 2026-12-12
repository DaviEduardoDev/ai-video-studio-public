import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { BEAR_PIXEL_COLORS, BEAR_PIXEL_MOTION } from './brandTokens';

/** Duração padrão aprovada para o CTA final (~11.2s @ 30fps). */
export const RETRO_CTA_DEFAULT_DURATION_FRAMES = 336;

/** Deslocamento a partir do fim do vídeo (~11.6s antes do término, com 12f de folga final). */
export const RETRO_CTA_TAIL_OFFSET_FRAMES = 348;

/** Momento padrão do clique simulado dentro do CTA (~3.5s após entrada). */
export const RETRO_CTA_DEFAULT_CLICK_DELAY_FRAMES = 105;

export interface RetroCTAOverlayProps {
  /** Frame local opcional; se omitido, usa automaticamente useCurrentFrame(). */
  localFrame?: number;
  /** Duração em frames; padrão 336 frames (11.2s @ 30fps). */
  durationInFrames?: number;
  /** Taxa de quadros; se omitida, usa useVideoConfig().fps. */
  fps?: number;
  /** Texto exibido junto ao ícone pixelado de Like. */
  likeLabel?: string;
  /** Texto do botão animado de inscrição. */
  subscribeLabel?: string;
  /** Frame local em que o cursor simula o clique no botão de inscrição. */
  clickDelayFrames?: number;
  /** Distância em pixels da borda inferior (padrão 50px para não tampar o centro). */
  bottom?: number;
  /** Efeito sonoro de HUD em public/ (ex: 'sfx/tech_hud_beep.wav'). */
  sfxSrc?: string;
  /** Injeta @font-face 'Press Start 2P' localmente (útil fora do BearPixelCountdown). */
  includeFontFace?: boolean;
}

/**
 * Padrão oficial de Call-To-Action Retrô 16-bit Pixel Art (Bear Pixel):
 * Caixa clássica de diálogo RPG (SNES/GBA) na parte inferior-central com:
 * - Ícone Pixel Art + texto 'DEIXE O LIKE' em 'Press Start 2P' (#FFD700)
 * - Cursor RPG piscando + botão animado 'INSCREVA-SE NO BEAR PIXEL' com clique simulado via spring()
 * - Áudio sutil (sfx/tech_hud_beep.wav) na entrada e no clique simulado
 */
export const RetroCTAOverlay: React.FC<RetroCTAOverlayProps> = ({
  localFrame,
  durationInFrames,
  fps: fpsProp,
  likeLabel = 'DEIXE O LIKE',
  subscribeLabel = 'INSCREVA-SE NO BEAR PIXEL',
  clickDelayFrames = RETRO_CTA_DEFAULT_CLICK_DELAY_FRAMES,
  bottom = 50,
  sfxSrc = 'sfx/tech_hud_beep.wav',
  includeFontFace = true,
}) => {
  const hookFrame = useCurrentFrame();
  const videoConfig = useVideoConfig();

  const effectiveFrame = localFrame ?? hookFrame;
  const effectiveFps = fpsProp ?? videoConfig.fps;
  const safeDur = Math.max(
    120,
    durationInFrames ?? RETRO_CTA_DEFAULT_DURATION_FRAMES
  );

  const enterSpring = spring({
    frame: effectiveFrame,
    fps: effectiveFps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const fadeOut = interpolate(
    effectiveFrame,
    [Math.max(15, safeDur - 14), safeDur],
    [1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const slideY = interpolate(enterSpring, [0, 1], [44, 0]);

  const likeSpring = spring({
    frame: Math.max(0, effectiveFrame - 24),
    fps: effectiveFps,
    config: BEAR_PIXEL_MOTION.ctaClickSpring,
  });
  const likeScale =
    effectiveFrame >= 24 && effectiveFrame <= 46
      ? 1 + Math.sin(((effectiveFrame - 24) / 22) * Math.PI) * 0.22
      : 1;

  // Clique simulado com margem segura de fim
  const clickFrame = Math.min(safeDur - 45, Math.max(20, clickDelayFrames));
  const isClicked = effectiveFrame >= clickFrame;
  const clickDelta = effectiveFrame - clickFrame;
  const pressDepth =
    clickDelta >= 0 && clickDelta < 12
      ? Math.sin((clickDelta / 12) * Math.PI) * 4
      : 0;
  const postClickBounce =
    clickDelta >= 6
      ? spring({
          frame: clickDelta - 6,
          fps: effectiveFps,
          config: BEAR_PIXEL_MOTION.ctaClickSpring,
        })
      : 0;
  const btnScale = isClicked ? 1 + (1 - postClickBounce) * 0.04 : 1;

  // Cursor RPG piscando e deslizando em direção ao botão antes do clique
  const cursorBlink = Math.floor(effectiveFrame / 12) % 2 === 0 ? 1 : 0.45;
  const cursorSlide =
    effectiveFrame < clickFrame
      ? interpolate(effectiveFrame, [15, Math.max(16, clickFrame - 6)], [-8, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : 0;

  return (
    <div
      style={{
        position: 'absolute',
        bottom,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        opacity: enterSpring * fadeOut,
        transform: `translateY(${slideY.toFixed(1)}px)`,
        pointerEvents: 'none',
        zIndex: 66,
      }}
    >
      {includeFontFace && (
        <style>{`
          @font-face {
            font-family: 'Press Start 2P';
            src: url('${staticFile('fonts/PressStart2P-Regular.ttf')}') format('truetype');
            font-weight: normal;
            font-style: normal;
            font-display: block;
          }
        `}</style>
      )}

      {/* SFX 1: Abertura do banner RPG */}
      {sfxSrc && (
        <Sequence from={0} durationInFrames={16}>
          <Audio src={staticFile(sfxSrc)} volume={0.2} />
        </Sequence>
      )}
      {/* SFX 2: Clique simulado no botão Inscreva-se */}
      {sfxSrc && clickFrame > 16 && (
        <Sequence from={clickFrame} durationInFrames={16}>
          <Audio src={staticFile(sfxSrc)} volume={0.24} />
        </Sequence>
      )}

      {/* Caixa de Diálogo Hardware Bear Pixel (Obsidian + Bear Orange + Creme Fósforo) */}
      <div
        style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          gap: 28,
          padding: '18px 30px',
          background: `linear-gradient(180deg, rgba(20, 25, 35, 0.96) 0%, rgba(13, 17, 23, 0.98) 100%)`,
          border: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          boxShadow: `0 0 0 4px ${BEAR_PIXEL_COLORS.bgVoid}, inset 0 0 0 3px ${BEAR_PIXEL_COLORS.borderSubtle}, 0 22px 50px rgba(0, 0, 0, 0.92)`,
        }}
      >
        {/* Pinos pixelados creme-fósforo nos 4 cantos */}
        {[
          { top: 4, left: 4 },
          { top: 4, right: 4 },
          { bottom: 4, left: 4 },
          { bottom: 4, right: 4 },
        ].map((pos, i) => (
          <div
            key={i}
            style={{
              position: 'absolute',
              width: 6,
              height: 6,
              backgroundColor: BEAR_PIXEL_COLORS.creamMascot,
              ...pos,
            }}
          />
        ))}

        {/* Bloco 1: Pixel Art LIKE na paleta do canal */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            transform: `scale(${(likeScale * (0.9 + 0.1 * likeSpring)).toFixed(4)})`,
          }}
        >
          <svg
            width="36"
            height="36"
            viewBox="0 0 12 12"
            shapeRendering="crispEdges"
            style={{ imageRendering: 'pixelated' }}
          >
            <rect x="5" y="1" width="2" height="2" fill={BEAR_PIXEL_COLORS.orangeMaster} />
            <rect x="4" y="3" width="4" height="2" fill={BEAR_PIXEL_COLORS.orangeMaster} />
            <rect x="1" y="5" width="2" height="6" fill={BEAR_PIXEL_COLORS.surfaceHi} />
            <rect x="2" y="5" width="1" height="6" fill={BEAR_PIXEL_COLORS.creamMascot} />
            <rect x="3" y="5" width="7" height="6" fill={BEAR_PIXEL_COLORS.orangeMaster} />
            <rect x="9" y="6" width="2" height="4" fill={BEAR_PIXEL_COLORS.orangeDeep} />
            <rect x="4" y="6" width="2" height="2" fill={BEAR_PIXEL_COLORS.creamMascot} />
          </svg>
          <span
            style={{
              fontFamily: "'Press Start 2P', monospace",
              fontSize: 15,
              color: BEAR_PIXEL_COLORS.creamMascot,
              letterSpacing: '1px',
              textShadow: `3px 3px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
            }}
          >
            {likeLabel}
          </span>
        </div>

        {/* Separador vertical em pixel */}
        <div
          style={{
            width: 3,
            height: 36,
            backgroundColor: 'rgba(232, 111, 36, 0.48)',
          }}
        />

        {/* Bloco 2: Cursor RPG + Botão INSCREVA-SE NO BEAR PIXEL */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <div
            style={{
              fontFamily: "'Press Start 2P', monospace",
              fontSize: 16,
              color: BEAR_PIXEL_COLORS.creamMascot,
              opacity: cursorBlink,
              transform: `translateX(${cursorSlide.toFixed(1)}px)`,
              textShadow: `2px 2px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
            }}
          >
            ▶
          </div>
          <div
            style={{
              position: 'relative',
              backgroundColor: isClicked ? '#1F5C3A' : BEAR_PIXEL_COLORS.orangeMaster,
              border: `3px solid ${isClicked ? BEAR_PIXEL_COLORS.okSignal : BEAR_PIXEL_COLORS.creamMascot}`,
              padding: '13px 22px',
              transform: `translateY(${pressDepth.toFixed(1)}px) scale(${btnScale.toFixed(4)})`,
              boxShadow: isClicked
                ? '0 2px 0px #000, 0 0 18px rgba(56, 178, 107, 0.4)'
                : '0 6px 0px #000',
            }}
          >
            <span
              style={{
                fontFamily: "'Press Start 2P', monospace",
                fontSize: 14,
                color: BEAR_PIXEL_COLORS.inkPure,
                letterSpacing: '1px',
                textShadow: `2px 2px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
              }}
            >
              {subscribeLabel}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

export interface EndingRetroCTAProps
  extends Omit<RetroCTAOverlayProps, 'localFrame'> {
  /** Quantos frames antes do término da composição o CTA entra (padrão 348 = 11.6s). */
  tailOffsetFrames?: number;
}

/**
 * Wrapper plug-and-play para anexar automaticamente o CTA padrão nos últimos ~11.2s
 * de qualquer composição 16:9 no Remotion.
 */
export const EndingRetroCTA: React.FC<EndingRetroCTAProps> = ({
  tailOffsetFrames = RETRO_CTA_TAIL_OFFSET_FRAMES,
  durationInFrames = RETRO_CTA_DEFAULT_DURATION_FRAMES,
  ...rest
}) => {
  const { durationInFrames: totalCompFrames } = useVideoConfig();
  const startFrame = Math.max(0, totalCompFrames - tailOffsetFrames);
  const clampedDur = Math.max(120, Math.min(durationInFrames, totalCompFrames - startFrame));

  return (
    <Sequence from={startFrame} durationInFrames={clampedDur}>
      <RetroCTAOverlay durationInFrames={clampedDur} {...rest} />
    </Sequence>
  );
};

/**
 * Composição isolada de preset (1920x1080 @ 30fps) para visualizar ou exportar o CTA em overlay.
 */
export const RetroCTAPresetComposition: React.FC<
  RetroCTAOverlayProps & { previewBackground?: boolean }
> = ({ previewBackground = true, ...ctaProps }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: previewBackground ? '#090B10' : 'transparent',
      }}
    >
      <RetroCTAOverlay durationInFrames={durationInFrames} {...ctaProps} />
    </AbsoluteFill>
  );
};
