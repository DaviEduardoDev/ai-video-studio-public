import React, { useMemo } from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import mascotPixelsData from './mascot-pixels.json';
import bearSpritesheetData from '../public/branding/bear_spritesheet.json';
import {
  AsepriteSprite,
  AsepriteSpritesheet,
  hasAsepriteAnimation,
} from './components/AsepriteSprite';
import { BEAR_PIXEL_COLORS } from './brandTokens';

export const BEAR_PIXEL_INTRO_FRAMES = 90;

export interface MascotPixel {
  x: number;
  y: number;
  color: string;
  alpha: number;
  layer: string;
}

interface MascotPixelGrid {
  width: number;
  height: number;
  bbox: { minX: number; minY: number; maxX: number; maxY: number };
  palette: string[];
  pixels: MascotPixel[];
}

export interface BearPixelIntroProps {
  withAudio?: boolean;
  subtitleText?: string;
  consoleBarText?: string;
}

const GRID = mascotPixelsData as MascotPixelGrid;
const SPRITESHEET = bearSpritesheetData as unknown as AsepriteSpritesheet;

const MASCOT_DISPLAY_SIZE = 300; // 50x50 sprite * 6x escala inteira exata
const MASCOT_PIXEL_SCALE = MASCOT_DISPLAY_SIZE / GRID.width;

const PARTICLES = Array.from({ length: 18 }, (_, i) => {
  const seed = (i * 37 + 13) % 100;
  const startX = 12 + ((i * 19 + 7) % 26); // concentra dentro da silhueta x=12..38
  const startY = 16 + ((i * 11) % 16);
  const vx = ((i % 2 === 0 ? 1 : -1) * (2.5 + (seed % 5) * 1.4));
  const peakBounce = 18 + (seed % 26);
  const spawnFrame = 3 + (i % 15);
  const colors = ['#E86F24', '#FFD700', '#DF7126', '#CFCB7B', '#BD8966'];
  return {
    id: i,
    x0: startX * MASCOT_PIXEL_SCALE,
    y0: startY * MASCOT_PIXEL_SCALE,
    vx,
    peakBounce,
    spawnFrame,
    color: colors[i % colors.length],
    size: i % 3 === 0 ? 8 : 6,
  };
});

/** Deslocamento vertical quantizado (16-bit) para bounce de pouso + respiração idle. */
function computeBodyOffsetY(animFrame: number): number {
  if (animFrame < 0) return 0;
  // Pouso elástico rápido logo após materialização (frames 0..14 pós-feixe)
  if (animFrame < 14) {
    const landingCurve = [6, 3, -3, -6, -3, 0, 3, 0, -3, 0, 0, 0, 0, 0];
    return landingCurve[Math.floor(animFrame)] ?? 0;
  }
  // Respiração idle 16-bit discreta em degraus inteiros (ciclo de 24 frames = 0.8s)
  const cycle = (animFrame - 14) % 24;
  if (cycle >= 6 && cycle < 12) return -3;
  if (cycle >= 12 && cycle < 18) return -3;
  if (cycle >= 18 && cycle < 21) return 0;
  return 0;
}

const TITLE_TOKENS: Array<{ ch: string; isAccent: boolean; slotIdx: number }> = (() => {
  const full = 'BEAR PIXEL';
  let animSlot = 0;
  return full.split('').map((ch, idx) => {
    const isAccent = idx >= 5; // "PIXEL" em #E86F24
    const slotIdx = ch === ' ' ? -1 : animSlot++;
    return { ch, isAccent, slotIdx };
  });
})();

/**
 * Abertura oficial 16-bit do canal Bear Pixel (90 frames, 30fps, 1920x1080).
 * Combina materialização pixel-a-pixel com sprite e camadas reais extraídas do `.aseprite`,
 * secondary motion no boné/sombra/olhos e layout fiel ao banner oficial.
 */
export const BearPixelIntro: React.FC<BearPixelIntroProps> = ({
  withAudio = true,
  subtitleText = 'CLÁSSICOS • JOIAS ESQUECIDAS • NOSTALGIA 16 & 32 BITS',
  consoleBarText = 'PS1 • PS2 • SNES • GBA • MEGA DRIVE',
}) => {
  const frame = useCurrentFrame();
  const useNativeAnimatedSheet = hasAsepriteAnimation(SPRITESHEET);

  // Abertura da faixa central #141923 + bordas #E86F24 (frames 0..8)
  const stripeOpenProgress = interpolate(frame, [0, 8], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const stripeHeightPx = Math.round(
    interpolate(stripeOpenProgress, [0, 1], [8, 356])
  );
  const borderWidthPct = interpolate(frame, [0, 7], [15, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // FASE 1 (Frames 0-22): Feixe vertical #E86F24 varrendo o grid 50x50
  const isMaterializing = frame < 22;
  const beamProgress = interpolate(frame, [2, 20], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const minRow = GRID.bbox.minY;
  const maxRow = GRID.bbox.maxY;
  const beamSpriteY = interpolate(beamProgress, [0, 1], [minRow - 2, maxRow + 2]);
  const beamDisplayY = Math.round(beamSpriteY * MASCOT_PIXEL_SCALE);

  // Flash sutil de encaixe nos frames 21-23
  const lockFlashOpacity = interpolate(frame, [20, 22, 25], [0, 0.72, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // FASE 2 (Frames 22-90): Secondary motion nas camadas reais extraídas do Aseprite
  const animFrame = Math.max(0, frame - 22);
  const headY = computeBodyOffsetY(animFrame);
  // Boné xadrez laranja com atraso de 2 frames em relação à cabeça no pouso e na respiração
  const capY = computeBodyOffsetY(Math.max(0, animFrame - 2));
  // Cachecol reage com atraso de 1 frame e leve balanço horizontal em passos de 2px
  const scarfY = computeBodyOffsetY(Math.max(0, animFrame - 1));
  const scarfX =
    animFrame >= 4 && animFrame < 12 ? (animFrame % 4 < 2 ? 2 : -2) : 0;

  // Olhos piscando (piscadas pixel-perfect usando layer_olhos_blink.png + piscada extra em hold estendido)
  const isBlinking =
    (frame >= 43 && frame <= 45) ||
    (frame >= 74 && frame <= 76) ||
    (frame >= 106 && frame <= 108);
  // Olhar rápido para a direita em direção ao título "BEAR PIXEL" e olhada sutil em hold
  const eyeShiftX =
    frame >= 52 && frame <= 68 ? 3 : frame >= 114 && frame <= 126 ? 2 : 0;

  // Pulso sutil da sombra no chão em oposição à altura da cabeça
  const shadowScaleX = interpolate(headY, [-6, 0, 6], [0.91, 1.0, 1.06], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const shadowOpacity = interpolate(headY, [-6, 0, 6], [0.76, 0.96, 1.0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Subtítulo com efeito de digitação + cursor █ (frames 32..68)
  const typedCount = Math.floor(
    interpolate(frame, [32, 68], [0, subtitleText.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );
  const visibleSubtitle = subtitleText.slice(0, typedCount);
  const cursorVisible =
    frame >= 30 && (frame < 78 || Math.floor(frame / 6) % 2 === 0);

  // Barra retrô de consoles carregando como barra de energia 16-bit (frames 42..72)
  const energyFillPct = interpolate(frame, [42, 72], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  // Quantiza carregamento em 20 blocos de energia para parecer barra arcade real
  const quantizedEnergyPct = Math.round(energyFillPct / 5) * 5;
  const barTextOpacity = interpolate(frame, [52, 66], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const inPrimarySheen = frame >= 71 && frame <= 80;
  const inHoldSheen = frame >= 110 && frame <= 120;
  const barSheenX = inHoldSheen
    ? interpolate(frame, [110, 120], [-20, 120], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : interpolate(frame, [71, 79], [-20, 120], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });

  const sortedMaterializePixels = useMemo(() => GRID.pixels, []);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#0E131A',
        overflow: 'hidden',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {/* Fonte pixelada local Press Start 2P */}
      <style>{`
        @font-face {
          font-family: 'Press Start 2P';
          src: url('${staticFile('fonts/PressStart2P-Regular.ttf')}') format('truetype');
          font-weight: normal;
          font-style: normal;
          font-display: block;
        }
      `}</style>

      {/* Sound Design 16-bit sincronizado com materialização, pouso e trava da barra */}
      {withAudio && (
        <>
          <Sequence from={0} durationInFrames={30}>
            <Audio src={staticFile('sfx/intro_materialize.wav')} volume={0.55} />
          </Sequence>
          <Sequence from={21} durationInFrames={36}>
            <Audio src={staticFile('sfx/intro_powerup.wav')} volume={0.48} />
          </Sequence>
          <Sequence from={70} durationInFrames={18}>
            <Audio src={staticFile('sfx/tech_hud_beep.wav')} volume={0.32} />
          </Sequence>
        </>
      )}

      {/* Grid escuro retrô #0E131A fiel ao banner do canal */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(28, 36, 52, 0.55) 1px, transparent 1px), linear-gradient(to bottom, rgba(28, 36, 52, 0.55) 1px, transparent 1px)',
          backgroundSize: '32px 32px',
          pointerEvents: 'none',
        }}
      />

      {/* Vinheta discreta nas bordas */}
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(circle at center, transparent 48%, rgba(4, 6, 10, 0.65) 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Faixa central #141923 com bordas horizontais 4px #E86F24 */}
      <div
        style={{
          position: 'relative',
          width: `${borderWidthPct}%`,
          height: stripeHeightPx,
          backgroundColor: '#141923',
          borderTop: '4px solid #E86F24',
          borderBottom: '4px solid #E86F24',
          boxShadow:
            '0 0 42px rgba(232, 111, 36, 0.16), 0 24px 64px rgba(0, 0, 0, 0.72)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          overflow: 'hidden',
        }}
      >
        {/* Grid interno sutil na faixa #141923 */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage:
              'linear-gradient(to right, rgba(255, 255, 255, 0.025) 1px, transparent 1px), linear-gradient(to bottom, rgba(255, 255, 255, 0.025) 1px, transparent 1px)',
            backgroundSize: '32px 32px',
            pointerEvents: 'none',
          }}
        />

        {/* Conteúdo centralizado fiel ao banner (Mascote à esquerda + Tipografia à direita) */}
        <div
          style={{
            position: 'relative',
            zIndex: 2,
            display: 'flex',
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 44,
            padding: '0 64px',
            opacity: stripeOpenProgress > 0.3 ? 1 : 0,
          }}
        >
          {/* SLOT DO MASCOTE (300x300 = 50x50 * 6x escala inteira exata) */}
          <div
            style={{
              position: 'relative',
              width: MASCOT_DISPLAY_SIZE,
              height: MASCOT_DISPLAY_SIZE,
              marginTop: -12,
              flexShrink: 0,
            }}
          >
            {/* FASE 1 (Frames 0-22): Materialização pixel a pixel a partir de mascot-pixels.json */}
            {isMaterializing && (
              <svg
                width={MASCOT_DISPLAY_SIZE}
                height={MASCOT_DISPLAY_SIZE}
                viewBox={`0 0 ${MASCOT_DISPLAY_SIZE} ${MASCOT_DISPLAY_SIZE}`}
                style={{
                  position: 'absolute',
                  inset: 0,
                  overflow: 'visible',
                  shapeRendering: 'crispEdges',
                }}
              >
                {/* Feixe vertical Bear Orange / Creme Fósforo descendo sobre o mascote */}
                <defs>
                  <linearGradient id="beamGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={BEAR_PIXEL_COLORS.orangeMaster} stopOpacity="0" />
                    <stop offset="70%" stopColor={BEAR_PIXEL_COLORS.orangeMaster} stopOpacity="0.3" />
                    <stop offset="100%" stopColor={BEAR_PIXEL_COLORS.creamMascot} stopOpacity="0.72" />
                  </linearGradient>
                </defs>

                {beamProgress > 0 && beamProgress < 1 && (
                  <rect
                    x={36}
                    y={0}
                    width={228}
                    height={Math.max(4, beamDisplayY)}
                    fill="url(#beamGrad)"
                  />
                )}

                {sortedMaterializePixels.map((px, idx) => {
                  // Pequeno escalonamento horizontal por coluna para visual digital 16-bit
                  const colWave = ((px.x * 3 + idx) % 5) * 0.25;
                  const threshold = px.y + colWave;
                  if (beamSpriteY < threshold) {
                    return null;
                  }
                  const age = beamSpriteY - threshold;
                  const flashMix = age < 1.8;
                  return (
                    <rect
                      key={`${px.x}-${px.y}`}
                      x={px.x * MASCOT_PIXEL_SCALE}
                      y={px.y * MASCOT_PIXEL_SCALE}
                      width={MASCOT_PIXEL_SCALE}
                      height={MASCOT_PIXEL_SCALE}
                      fill={flashMix ? BEAR_PIXEL_COLORS.creamMascot : px.color}
                      fillOpacity={flashMix ? 0.95 : px.alpha}
                    />
                  );
                })}

                {/* Linha horizontal brilhante do feixe scanline */}
                {beamProgress > 0 && beamProgress < 1 && (
                  <rect
                    x={32}
                    y={beamDisplayY}
                    width={236}
                    height={MASCOT_PIXEL_SCALE}
                    fill={BEAR_PIXEL_COLORS.creamMascot}
                  />
                )}

                {/* Partículas quadradas 16-bit quicando no chão */}
                {PARTICLES.map((pt) => {
                  if (frame < pt.spawnFrame) return null;
                  const t = frame - pt.spawnFrame;
                  const floorY = 46 * MASCOT_PIXEL_SCALE;
                  const x = pt.x0 + pt.vx * t * 1.1;
                  // Parábola simples com quique no chão após t=10
                  const bouncePhase = t % 12;
                  const decay = Math.pow(0.55, Math.floor(t / 12));
                  const arcY =
                    4 *
                    pt.peakBounce *
                    decay *
                    (bouncePhase / 12) *
                    (1 - bouncePhase / 12);
                  const baseDrop = Math.min(floorY, pt.y0 + t * 9);
                  const y = t < 8 ? baseDrop : floorY - arcY;
                  const alpha = interpolate(t, [0, 4, 22], [1, 1, 0], {
                    extrapolateRight: 'clamp',
                  });
                  if (alpha <= 0.02) return null;
                  return (
                    <rect
                      key={`pt-${pt.id}`}
                      x={Math.round(x)}
                      y={Math.round(y)}
                      width={pt.size}
                      height={pt.size}
                      fill={pt.color}
                      fillOpacity={alpha}
                    />
                  );
                })}
              </svg>
            )}

            {/* FASE 2 (Frames 22-90): Sprite Nativo Multi-Frame OU Camadas Extraídas com Secondary Motion */}
            {!isMaterializing && (
              <>
                {useNativeAnimatedSheet ? (
                  <AsepriteSprite
                    spritesheet={SPRITESHEET}
                    size={MASCOT_DISPLAY_SIZE}
                    startFrame={22}
                    style={{
                      transform: `translate3d(0, ${headY}px, 0)`,
                    }}
                  />
                ) : (
                  <div
                    style={{
                      position: 'relative',
                      width: MASCOT_DISPLAY_SIZE,
                      height: MASCOT_DISPLAY_SIZE,
                    }}
                  >
                    {/* Layer 1: Sombra pulsando no chão em resposta ao movimento */}
                    <Img
                      src={staticFile('branding/layer_sombra.png')}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: MASCOT_DISPLAY_SIZE,
                        height: MASCOT_DISPLAY_SIZE,
                        imageRendering: 'pixelated',
                        transform: `scaleX(${shadowScaleX.toFixed(3)})`,
                        transformOrigin: '50% 90%',
                        opacity: shadowOpacity,
                      }}
                    />

                    {/* Layer 2: Corpo / Cabeça / Orelhas / Focinho */}
                    <Img
                      src={staticFile('branding/layer_corpo_cabeca.png')}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: MASCOT_DISPLAY_SIZE,
                        height: MASCOT_DISPLAY_SIZE,
                        imageRendering: 'pixelated',
                        transform: `translate3d(0, ${headY}px, 0)`,
                      }}
                    />

                    {/* Layer 3: Cachecol laranja xadrez com leve balanço */}
                    <Img
                      src={staticFile('branding/layer_cachecol.png')}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: MASCOT_DISPLAY_SIZE,
                        height: MASCOT_DISPLAY_SIZE,
                        imageRendering: 'pixelated',
                        transform: `translate3d(${scarfX}px, ${scarfY}px, 0)`,
                      }}
                    />

                    {/* Layer 4: Olhos com piscada pixel-perfect + olhar para o título */}
                    <Img
                      src={staticFile(
                        isBlinking
                          ? 'branding/layer_olhos_blink.png'
                          : 'branding/layer_olhos.png'
                      )}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: MASCOT_DISPLAY_SIZE,
                        height: MASCOT_DISPLAY_SIZE,
                        imageRendering: 'pixelated',
                        transform: `translate3d(${eyeShiftX}px, ${headY}px, 0)`,
                      }}
                    />

                    {/* Layer 5: Boné xadrez laranja com secondary motion de 2 frames de atraso */}
                    <Img
                      src={staticFile('branding/layer_bone.png')}
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: MASCOT_DISPLAY_SIZE,
                        height: MASCOT_DISPLAY_SIZE,
                        imageRendering: 'pixelated',
                        transform: `translate3d(0, ${capY}px, 0)`,
                      }}
                    />
                  </div>
                )}
              </>
            )}

            {/* Flash sutil branco/dourado de encaixe ao concluir a materialização */}
            {lockFlashOpacity > 0.01 && (
              <div
                style={{
                  position: 'absolute',
                  inset: 12,
                  background:
                    'radial-gradient(circle, rgba(207,203,123,0.65) 0%, rgba(232,111,36,0) 70%)',
                  opacity: lockFlashOpacity,
                  pointerEvents: 'none',
                }}
              />
            )}
          </div>

          {/* BLOCO DE TIPOGRAFIA FIEL AO BANNER YOUTUBE */}
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'flex-start',
              justifyContent: 'center',
            }}
          >
            {/* Título BEAR PIXEL surgindo letra a letra com salto 16-bit */}
            <div
              style={{
                display: 'flex',
                flexDirection: 'row',
                alignItems: 'baseline',
                whiteSpace: 'nowrap',
                fontFamily: "'Press Start 2P', monospace",
                fontSize: 66,
                lineHeight: 1.1,
                letterSpacing: '3px',
              }}
            >
              {TITLE_TOKENS.map((tok, i) => {
                if (tok.ch === ' ') {
                  return (
                    <span
                      key={`sp-${i}`}
                      style={{ display: 'inline-block', width: 22 }}
                    />
                  );
                }
                const charStart = 16 + tok.slotIdx * 2;
                const localT = frame - charStart;
                const visible = localT >= 0;
                const hopY = !visible
                  ? -24
                  : localT < 3
                    ? -14
                    : localT < 6
                      ? -4
                      : localT < 8
                        ? 2
                        : 0;
                const charOpacity = visible ? 1 : 0;

                return (
                  <span
                    key={`ch-${i}`}
                    style={{
                      display: 'inline-block',
                      color: tok.isAccent ? '#E86F24' : '#FFFFFF',
                      opacity: charOpacity,
                      transform: `translate3d(0, ${hopY}px, 0)`,
                      textShadow: '6px 6px 0px #000000',
                    }}
                  >
                    {tok.ch}
                  </span>
                );
              })}
            </div>

            {/* Subtítulo #DFD782 com efeito de digitação e cursor █ (largura fixa sem deslocar o mascote) */}
            <div
              style={{
                position: 'relative',
                marginTop: 22,
                minHeight: 24,
                fontFamily: "'Press Start 2P', monospace",
                fontSize: 15,
                lineHeight: 1.4,
                letterSpacing: '0.5px',
                color: '#DFD782',
                textShadow: '3px 3px 0px #000000',
                whiteSpace: 'nowrap',
              }}
            >
              {/* Reserva a largura exata final do subtítulo desde o frame 0 */}
              <span style={{ visibility: 'hidden' }} aria-hidden="true">
                {`${subtitleText}█`}
              </span>
              <span style={{ position: 'absolute', left: 0, top: 0 }}>
                <span>{visibleSubtitle}</span>
                {cursorVisible && (
                  <span
                    style={{
                      color: '#DFD782',
                      marginLeft: 2,
                    }}
                  >
                    █
                  </span>
                )}
              </span>
            </div>

            {/* Barra laranja #E86F24 carregando como barra de energia 16-bit */}
            <div
              style={{
                position: 'relative',
                marginTop: 22,
                height: 46,
                minWidth: 590,
                padding: '0 22px',
                backgroundColor: '#1B1410',
                border: '3px solid #E86F24',
                borderRadius: 6,
                boxShadow: '4px 4px 0px #000000',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                overflow: 'hidden',
                opacity: frame >= 40 ? 1 : 0,
              }}
            >
              {/* Preenchimento em blocos retrô da barra de energia */}
              <div
                style={{
                  position: 'absolute',
                  left: 0,
                  top: 0,
                  bottom: 0,
                  width: `${quantizedEnergyPct}%`,
                  backgroundColor: '#E86F24',
                }}
              />

              {/* Linhas sutis segmentadas estilo HP gauge 16-bit */}
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  backgroundImage:
                    'repeating-linear-gradient(90deg, transparent, transparent 26px, rgba(0, 0, 0, 0.14) 26px, rgba(0, 0, 0, 0.14) 29px)',
                  pointerEvents: 'none',
                }}
              />

              {/* Brilho diagonal quando a barra atinge 100% + reflexo suave durante hold estendido */}
              {(inPrimarySheen || inHoldSheen) && (
                <div
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: `${barSheenX}%`,
                    width: 48,
                    background:
                      'linear-gradient(90deg, transparent, rgba(255,255,255,0.45), transparent)',
                    transform: 'skewX(-18deg)',
                    pointerEvents: 'none',
                  }}
                />
              )}

              <span
                style={{
                  position: 'relative',
                  zIndex: 2,
                  fontFamily: "'Press Start 2P', monospace",
                  fontSize: 13.5,
                  letterSpacing: '0.8px',
                  color: '#FFFFFF',
                  opacity: barTextOpacity,
                  textShadow: '2px 2px 0px rgba(0, 0, 0, 0.55)',
                  whiteSpace: 'nowrap',
                }}
              >
                {consoleBarText}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Scanlines horizontais sutis 16-bit */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          backgroundImage:
            'linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.25) 50%)',
          backgroundSize: '100% 4px',
          opacity: 0.04,
        }}
      />
    </AbsoluteFill>
  );
};
