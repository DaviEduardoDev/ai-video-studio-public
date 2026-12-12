import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useVideoConfig,
} from 'remotion';
import { BEAR_PIXEL_COLORS, BEAR_PIXEL_MOTION } from './brandTokens';

export interface DynamicImageFrameProps {
  src: string;
  captionLabel?: string;
  caption_label?: string;
  techCard?: string;
  tech_card?: string;
  localFrame: number;
  durationInFrames: number;
  motion?: 'zoom-in' | 'zoom-out' | 'pan-right' | 'pan-left' | string;
  camera_effect?: 'zoom-in' | 'zoom-out' | 'pan-right' | 'pan-left' | string;
  accentColor?: string;
}

export const DynamicImageFrame: React.FC<DynamicImageFrameProps> = ({
  src,
  localFrame,
  durationInFrames,
  motion = 'zoom-in',
  camera_effect,
  accentColor = '#F59E0B',
}) => {
  const { fps } = useVideoConfig();
  const safeDuration = Math.max(1, durationInFrames);
  const activeMotion = camera_effect || motion || 'zoom-in';

  // Resolve o caminho limpo para staticFile
  const cleanSrc = src.startsWith('/') ? src.slice(1) : src;

  // Fade suave de 6 frames na transição de corte
  const fadeOpacity = interpolate(
    localFrame,
    [0, 6, Math.max(7, safeDuration - 6), safeDuration],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // Efeito Ken Burns contínuo
  const floatProg = interpolate(localFrame, [0, safeDuration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  let scale = 1.0;
  let moveX = 0;
  let moveY = 0;

  if (activeMotion === 'zoom-in') {
    scale = interpolate(floatProg, [0, 1], [1.0, 1.06]);
  } else if (activeMotion === 'zoom-out') {
    scale = interpolate(floatProg, [0, 1], [1.06, 1.0]);
  } else if (activeMotion === 'pan-right') {
    scale = 1.04;
    moveX = interpolate(floatProg, [0, 1], [-20, 20]);
  } else if (activeMotion === 'pan-left') {
    scale = 1.04;
    moveX = interpolate(floatProg, [0, 1], [20, -20]);
  }

  // Verifica se é um item de arte vertical/isolada (Box Art ou Cartucho)
  const isBoxArtOrCartridge =
    cleanSrc.includes('boxart') || cleanSrc.includes('cartridge');

  if (isBoxArtOrCartridge) {
    // MODO EDITORIAL SHOWCASE (Box Arts e Cartuchos):
    // Fundo ambiente desfocado ultra-suave + grid sutil + arte flutuando com sombra realista.
    // ZERO molduras pretas artificiais nos 4 cantos!
    const artEntry = spring({
      frame: localFrame,
      fps,
      config: { damping: 16, stiffness: 100, mass: 0.9 },
    });
    const artScale = interpolate(artEntry, [0, 1], [0.90, 1.0]) * scale;

    return (
      <AbsoluteFill
        style={{
          opacity: fadeOpacity,
          overflow: 'hidden',
          backgroundColor: '#070A10',
        }}
      >
        {/* SFX intrusivo removido conforme solicitado */}

        {/* 1. Fundo ambiente com expansão desfocada da própria arte */}
        <AbsoluteFill style={{ overflow: 'hidden' }}>
          <Img
            src={staticFile(cleanSrc)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: 'blur(50px) brightness(0.22) saturate(1.2)',
              transform: `scale(1.2)`,
              transformOrigin: 'center center',
            }}
          />
          {/* Grid técnico sutil e vinheta cinematográfica */}
          <div
            style={{
              position: 'absolute',
              inset: 0,
              backgroundImage:
                'linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px)',
              backgroundSize: '40px 40px',
            }}
          />
          <AbsoluteFill
            style={{
              background:
                'radial-gradient(ellipse at center, rgba(7, 10, 16, 0.4) 0%, rgba(4, 6, 10, 0.88) 100%)',
            }}
          />
        </AbsoluteFill>

        {/* 2. Arte oficial flutuante em alta resolução com sombra profunda natural */}
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
          }}
        >
          <div
            style={{
              height: '80%',
              maxWidth: '85%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transform: `scale(${artScale}) translate(${moveX}px, ${moveY}px)`,
              transformOrigin: 'center center',
              filter:
                'drop-shadow(0 30px 60px rgba(0, 0, 0, 0.9)) drop-shadow(0 10px 20px rgba(0, 0, 0, 0.7))',
            }}
          >
            <Img
              src={staticFile(cleanSrc)}
              style={{
                height: '100%',
                width: 'auto',
                maxWidth: '100%',
                objectFit: 'contain',
                borderRadius: 8,
              }}
            />
          </div>
        </AbsoluteFill>
      </AbsoluteFill>
    );
  }

  // MODO CINEMÁTICO FULL BLEED 16:9 (Consoles, placas de circuito, chips, fotos de hardware):
  // Preenchimento total 100% da tela (1920x1080) com movimento Ken Burns suave.
  // ZERO barras pretas, ZERO caixas flutuantes, 100% tela cheia documental!
  return (
    <AbsoluteFill
      style={{
        opacity: fadeOpacity,
        overflow: 'hidden',
        backgroundColor: '#070A10',
      }}
    >
      {/* SFX intrusivo removido conforme solicitado */}

      <AbsoluteFill style={{ overflow: 'hidden' }}>
        <Img
          src={staticFile(cleanSrc)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: `scale(${scale}) translate(${moveX}px, ${moveY}px)`,
            transformOrigin: 'center center',
          }}
        />
        {/* Gradiente inferior suave para contraste com os elementos do HUD e legendas */}
        <AbsoluteFill
          style={{
            background:
              'linear-gradient(180deg, rgba(6,9,15,0.15) 0%, transparent 40%, rgba(6,9,15,0.7) 100%)',
          }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export interface FloatingImageOverlayProps {
  src: string;
  localFrame: number;
  durationInFrames: number;
  mediaType?: 'image' | 'video';
  displayMode?: 'fullscreen' | 'archival_cutout' | 'pip_left' | 'pip_right' | 'legacy';
  captionLabel?: string;
  tiltDeg?: number;
  accentColor?: string;
  v2Theme?: { accentPrimary: string; accentSecondary: string };
}

/**
 * Sobreposição V2 (Bear Pixel Visual Direction) & Legado:
 * - displayMode === 'fullscreen': vídeo/imagem 1920x1080 edge-to-edge sem moldura (fade 8f).
 * - displayMode === 'pip_left' | 'pip_right': recorte lateral flutuante sobre gameplay vivo sem blur.
 * - v2Theme ativo (archival_cutout): foto física sobre papel #F7F3E8 com inclinação orgânica e legenda impressa.
 * - Legado: moldura Obsidian/Laranja com pinos nos cantos para compatibilidade com BearPixelGBA.
 */
export const FloatingImageOverlay: React.FC<FloatingImageOverlayProps> = ({
  src,
  localFrame,
  durationInFrames,
  mediaType,
  displayMode,
  captionLabel,
  tiltDeg,
  accentColor,
  v2Theme,
}) => {
  const { fps } = useVideoConfig();
  const safeDuration = Math.max(22, durationInFrames);
  const cleanSrc = src.startsWith('/') ? src.slice(1) : src;
  const isVideoOverlay =
    mediaType === 'video' || /\.(mp4|webm|mov)$/i.test(cleanSrc);

  if (displayMode === 'fullscreen') {
    const fsOpacity = interpolate(
      localFrame,
      [0, 8, Math.max(9, safeDuration - 8), safeDuration],
      [0, 1, 1, 0],
      { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
    );
    const fullMediaStyle: React.CSSProperties = {
      width: '100%',
      height: '100%',
      objectFit: 'cover',
      display: 'block',
    };
    return (
      <AbsoluteFill
        style={{
          opacity: fsOpacity,
          pointerEvents: 'none',
          zIndex: 25,
        }}
      >
        {isVideoOverlay ? (
          <OffthreadVideo
            src={staticFile(cleanSrc)}
            transparent={cleanSrc.toLowerCase().endsWith('.webm')}
            muted
            style={fullMediaStyle}
          />
        ) : (
          <Img src={staticFile(cleanSrc)} style={fullMediaStyle} />
        )}
      </AbsoluteFill>
    );
  }

  if (displayMode === 'pip_left' || displayMode === 'pip_right') {
    const isRight = displayMode === 'pip_right';
    const pipEnter = spring({
      frame: localFrame,
      fps,
      config: { damping: 16, stiffness: 185 },
    });
    const pipFade = interpolate(
      localFrame,
      [0, 7, Math.max(8, safeDuration - 10), safeDuration],
      [0, 1, 1, 0],
      { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
    );
    const slideX = interpolate(pipEnter, [0, 1], [isRight ? 90 : -90, 0]);
    const angle = tiltDeg ?? (isRight ? 1.4 : -1.4);
    const hasCaption = Boolean(captionLabel && captionLabel.trim().length > 0);
    const resolvedAccent = accentColor || v2Theme?.accentPrimary || '#38BDF8';
    const pipMediaStyle: React.CSSProperties = {
      maxWidth: 640,
      maxHeight: 490,
      width: 'auto',
      height: 'auto',
      objectFit: 'contain',
      display: 'block',
      borderRadius: 3,
    };

    return (
      <AbsoluteFill style={{ pointerEvents: 'none', zIndex: 24 }}>
        <div
          style={{
            position: 'absolute',
            top: 130,
            bottom: 130,
            ...(isRight ? { right: 54 } : { left: 54 }),
            display: 'flex',
            alignItems: 'center',
            opacity: pipFade,
            transform: `translateX(${slideX.toFixed(1)}px)`,
          }}
        >
          <div
            style={{
              position: 'relative',
              display: 'inline-flex',
              flexDirection: 'column',
              alignItems: 'stretch',
              backgroundColor: '#F7F3E8',
              padding: hasCaption ? '8px 8px 42px 8px' : 8,
              borderRadius: 6,
              boxShadow: '0 22px 50px rgba(0, 0, 0, 0.75), 0 4px 14px rgba(0, 0, 0, 0.50)',
              transform: `rotate(${angle}deg)`,
              transformOrigin: 'center center',
            }}
          >
            <div style={{ overflow: 'hidden', borderRadius: 3, backgroundColor: '#14171a' }}>
              {isVideoOverlay ? (
                <OffthreadVideo
                  src={staticFile(cleanSrc)}
                  transparent={cleanSrc.toLowerCase().endsWith('.webm')}
                  muted
                  style={pipMediaStyle}
                />
              ) : (
                <Img src={staticFile(cleanSrc)} style={pipMediaStyle} />
              )}
            </div>

            {hasCaption && (
              <div
                style={{
                  position: 'absolute',
                  left: 14,
                  right: 14,
                  bottom: 11,
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 14,
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 14,
                  fontWeight: 700,
                  letterSpacing: '0.8px',
                  color: '#111418',
                  lineHeight: 1.1,
                }}
              >
                <span
                  style={{
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {captionLabel}
                </span>
                <span style={{ color: resolvedAccent, flexShrink: 0, textShadow: '0 1px 0 rgba(0,0,0,0.22)' }}>
                  DETALHE
                </span>
              </div>
            )}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  const fadeOpacity = interpolate(
    localFrame,
    [0, 10, Math.max(11, safeDuration - 10), safeDuration],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  const enterSpring = spring({
    frame: localFrame,
    fps,
    config: v2Theme ? { damping: 16, stiffness: 165 } : BEAR_PIXEL_MOTION.enterSpring,
  });
  const enterScale = interpolate(
    enterSpring,
    [0, 1],
    [v2Theme ? 0.92 : BEAR_PIXEL_MOTION.frameScaleFrom, 1.0]
  );

  if (v2Theme) {
    const angle = tiltDeg ?? -1.5;
    const hasCaption = Boolean(captionLabel && captionLabel.trim().length > 0);
    const resolvedAccent = accentColor || v2Theme.accentPrimary || '#c2410c';
    const archivalMediaStyle: React.CSSProperties = {
      maxWidth: 1120,
      maxHeight: 640,
      width: 'auto',
      height: 'auto',
      objectFit: 'contain',
      display: 'block',
      borderRadius: 3,
    };

    return (
      <AbsoluteFill
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          opacity: fadeOpacity,
          pointerEvents: 'none',
          zIndex: 25,
        }}
      >
        <div
          style={{
            position: 'relative',
            display: 'inline-flex',
            flexDirection: 'column',
            alignItems: 'stretch',
            backgroundColor: '#F7F3E8',
            padding: hasCaption ? '11px 11px 52px 11px' : 11,
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0, 0, 0, 0.80), 0 6px 18px rgba(0, 0, 0, 0.55)',
            transform: `scale(${enterScale}) rotate(${angle}deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div style={{ overflow: 'hidden', borderRadius: 3, backgroundColor: '#14171a' }}>
            {isVideoOverlay ? (
              <OffthreadVideo
                src={staticFile(cleanSrc)}
                transparent={cleanSrc.toLowerCase().endsWith('.webm')}
                muted
                style={archivalMediaStyle}
              />
            ) : (
              <Img src={staticFile(cleanSrc)} style={archivalMediaStyle} />
            )}
          </div>

          {hasCaption && (
            <div
              style={{
                position: 'absolute',
                left: 16,
                right: 16,
                bottom: 14,
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 20,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '1px',
                color: '#111418',
                lineHeight: 1.1,
              }}
            >
              <span
                style={{
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {captionLabel}
              </span>
              <span style={{ color: resolvedAccent, flexShrink: 0 }}>ARQUIVO</span>
            </div>
          )}
        </div>
      </AbsoluteFill>
    );
  }

  const innerMediaStyle: React.CSSProperties = {
    maxWidth: 1294,
    maxHeight: 722,
    width: 'auto',
    height: 'auto',
    objectFit: 'contain',
    display: 'block',
  };

  return (
    <AbsoluteFill
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        opacity: fadeOpacity,
        pointerEvents: 'none',
        zIndex: 20,
      }}
    >
      <div
        style={{
          position: 'relative',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 4,
          backgroundColor: BEAR_PIXEL_COLORS.surfaceBanner,
          border: `2px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          borderRadius: 2,
          boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.bgVoid}, 0 24px 60px rgba(0, 0, 0, 0.92)`,
          transform: `scale(${enterScale})`,
          transformOrigin: 'center center',
        }}
      >
        {[
          { top: -3, left: -3 },
          { top: -3, right: -3 },
          { bottom: -3, left: -3 },
          { bottom: -3, right: -3 },
        ].map((pinPos, idx) => (
          <div
            key={idx}
            style={{
              position: 'absolute',
              width: 6,
              height: 6,
              backgroundColor: BEAR_PIXEL_COLORS.creamMascot,
              zIndex: 2,
              ...pinPos,
            }}
          />
        ))}
        {isVideoOverlay ? (
          <OffthreadVideo
            src={staticFile(cleanSrc)}
            transparent={cleanSrc.toLowerCase().endsWith('.webm')}
            muted
            style={innerMediaStyle}
          />
        ) : (
          <Img src={staticFile(cleanSrc)} style={innerMediaStyle} />
        )}
      </div>
    </AbsoluteFill>
  );
};
