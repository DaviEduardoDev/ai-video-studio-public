import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { BRollClip } from './NomadArchiveEssay';
import { BearPixelIntro } from './BearPixelIntro';
import { FloatingImageOverlay } from './DynamicImageFrame';
import { BearPixelChannelOverlay } from './BearPixelVisualV2Test';
import {
  RETRO_CTA_DEFAULT_DURATION_FRAMES,
  RETRO_CTA_TAIL_OFFSET_FRAMES,
  RetroCTAOverlay,
} from './RetroCTAOverlay';
import { BEAR_PIXEL_COLORS, BEAR_PIXEL_MOTION } from './brandTokens';

export interface CaptionWord {
  word: string;
  start: number;
  end: number;
}

export interface GameEntry {
  rank: string;
  title: string;
  yearStudio: string;
  techHighlight: string;
  fileHint?: string;
}

export interface BgmTrackSpec {
  src: string;
  startFrame: number;
  durationInFrames: number;
  baseVolume?: number;
}

export interface SfxEventSpec {
  src: string;
  startFrame: number;
  durationInFrames?: number;
  volume?: number;
}

export interface EpisodeVisualTheme {
  version: 'v2';
  accentPrimary: string;
  accentSecondary: string;
  consoleLabel: string;
  gameTitle: string;
}

export interface BearPixelProps {
  episodeCode: string;
  mainTitle: string;
  consoleSpecs: string;
  audioFile?: string;
  brollTimeline?: BRollClip[];
  captions?: CaptionWord[];
  games?: GameEntry[];
  bgmTracks?: BgmTrackSpec[];
  sfxEvents?: SfxEventSpec[];
  breatherSfx?: string;
  episodeTheme?: EpisodeVisualTheme;
}

export const DEFAULT_GBA_GAMES: GameEntry[] = [
  {
    rank: '05',
    title: "Tony Hawk's Pro Skater 2",
    yearStudio: '2001  •  Vicarious Visions',
    techHighlight: 'Híbrido 2D + Ator 3D',
    fileHint: 'tony_hawk',
  },
  {
    rank: '04',
    title: 'Driver 2 Advance',
    yearStudio: '2002  •  Sennari Interactive',
    techHighlight: 'Mundo Aberto 3D em 8MB',
    fileHint: 'driver_2',
  },
  {
    rank: '03',
    title: 'V-Rally 3',
    yearStudio: '2002  •  VD-Dev / Atari',
    techHighlight: '30 FPS • Malha Poligonal Real',
    fileHint: 'v_rally',
  },
  {
    rank: '02',
    title: 'Asterix & Obelix XXL',
    yearStudio: '2004  •  VD-Dev / Atari',
    techHighlight: 'Câmera Livre 3D • 10+ Inimigos',
    fileHint: 'asterix',
  },
  {
    rank: '01',
    title: 'Wing Commander Prophecy',
    yearStudio: '2003  •  Raylight Games',
    techHighlight: 'Blue Roses • Gouraud Shading',
    fileHint: 'wing_commander',
  },
];

export const DEFAULT_PS1_GAMES: GameEntry[] = [
  {
    rank: '15',
    title: 'Ridge Racer Type 4',
    yearStudio: '1998  •  Namco',
    techHighlight: 'PlayStation 1',
    fileHint: '01_ridge_racer',
  },
];

/**
 * Respiro de Capítulo (66 frames = 2.2s @ 30fps):
 * Pausa real na locução, vídeo de gameplay em blur(20px) brightness(0.35),
 * título pixelado ('Press Start 2P') centralizado com Fade-in + Scale + Fade-out
 * e disparo de sfx/rank_transition.wav.
 */
const isBlockedChapterSubtitle = (text?: string): boolean => {
  if (!text) return true;
  const normalized = text.trim();
  if (!normalized) return true;
  return /^(bloco\s*\d*|conclus[aã]o|cap[ií]tulo\s*\d*|arquivo\s*t[eé]cnico)$/i.test(
    normalized
  );
};

/**
 * Respiro de Capítulo (estilo Beyond / 7kdQ3B3jINc&t=261s com tipografia pixelada):
 * Título centralizado flutuando livremente sem caixas/molduras sobre a gameplay embaçada.
 */
const BreatherChapterOverlay: React.FC<{
  subtitle: string;
  title: string;
  localFrame: number;
  durationInFrames: number;
  isV2?: boolean;
  accentPrimary?: string;
  accentSecondary?: string;
  sfxSrc?: string;
}> = ({
  subtitle,
  title,
  localFrame,
  durationInFrames,
  isV2 = false,
  accentPrimary = BEAR_PIXEL_COLORS.orangeMaster,
  accentSecondary = BEAR_PIXEL_COLORS.creamMascot,
  sfxSrc,
}) => {
  const safeDur = Math.max(30, durationInFrames);
  const fadeOutStart = Math.max(15, safeDur - 14);
  const opacity = interpolate(
    localFrame,
    [0, 12, fadeOutStart, safeDur],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const scale = interpolate(localFrame, [0, 14], [0.97, 1.0], {
    easing: Easing.out(Easing.cubic),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const keepSubtitle = isBlockedChapterSubtitle(subtitle) ? '' : subtitle.trim();

  if (isV2) {
    return (
      <AbsoluteFill
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '0 140px',
          textAlign: 'center',
          opacity,
          transform: `scale(${scale.toFixed(4)})`,
          pointerEvents: 'none',
          zIndex: 60,
        }}
      >
        <Audio src={staticFile(sfxSrc || 'sfx/rank_transition.wav')} volume={0.28} />
        <div
          style={{
            width: 96,
            height: 5,
            borderRadius: 3,
            backgroundColor: accentPrimary,
            marginBottom: 22,
            boxShadow: '0 4px 16px rgba(0, 0, 0, 0.7)',
          }}
        />
        {keepSubtitle && (
          <div
            style={{
              fontFamily: "'Silkscreen', monospace",
              fontWeight: 700,
              fontSize: 22,
              lineHeight: 1.3,
              letterSpacing: '3px',
              color: accentSecondary,
              textTransform: 'uppercase',
              marginBottom: 14,
              textShadow: '0 4px 14px rgba(0, 0, 0, 0.9)',
            }}
          >
            {keepSubtitle}
          </div>
        )}
        <div
          style={{
            maxWidth: 1480,
            fontFamily: "'Silkscreen', 'Press Start 2P', monospace",
            fontWeight: 700,
            fontSize: 58,
            lineHeight: 1.22,
            letterSpacing: '2px',
            color: '#FFFFFF',
            textTransform: 'uppercase',
            textShadow: '5px 5px 0px #06080C, -2px -2px 0px #06080C, 0 12px 32px rgba(0, 0, 0, 0.92)',
          }}
        >
          {title}
        </div>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '0 130px',
        textAlign: 'center',
        opacity,
        transform: `scale(${scale.toFixed(4)})`,
        pointerEvents: 'none',
        zIndex: 60,
      }}
    >
      <Audio src={staticFile(sfxSrc || 'sfx/rank_transition.wav')} volume={0.28} />
      {keepSubtitle && (
        <div
          style={{
            fontFamily: "'Silkscreen', 'Press Start 2P', monospace",
            fontWeight: 700,
            fontSize: 28,
            lineHeight: 1.35,
            letterSpacing: '3px',
            color: BEAR_PIXEL_COLORS.creamMascot,
            textTransform: 'uppercase',
            marginBottom: 18,
            textShadow: `4px 4px 0px ${BEAR_PIXEL_COLORS.shadowHard}, 0 8px 24px rgba(0, 0, 0, 0.9)`,
          }}
        >
          {keepSubtitle}
        </div>
      )}
      <div
        style={{
          maxWidth: 1520,
          fontFamily: "'Silkscreen', 'Press Start 2P', monospace",
          fontWeight: 700,
          fontSize: 64,
          lineHeight: 1.24,
          letterSpacing: '2px',
          color: BEAR_PIXEL_COLORS.inkPrimary,
          textTransform: 'uppercase',
          textShadow: `5px 5px 0px ${BEAR_PIXEL_COLORS.shadowHard}, -2px -2px 0px ${BEAR_PIXEL_COLORS.shadowHard}, 0 14px 36px rgba(0, 0, 0, 0.92)`,
        }}
      >
        {title}
      </div>
    </AbsoluteFill>
  );
};

/**
 * Encerramento / Identidade Editorial do Canal (inspirado em Zangado / Hubf2D1Tcnc):
 * Medalhão circular + faixa chanfrada Obsidian sobre gameplay embaçada, sem quadro genérico.
 */
const ChannelSignatureOverlay: React.FC<{
  localFrame: number;
  durationInFrames: number;
  fps: number;
}> = ({ localFrame, durationInFrames, fps }) => {
  const safeDur = Math.max(30, durationInFrames);
  const fadeOut = interpolate(
    localFrame,
    [0, 10, Math.max(12, safeDur - 12), safeDur],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const medallionPop = spring({
    frame: localFrame,
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const ribbonSpring = spring({
    frame: Math.max(0, localFrame - 4),
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const ribbonX = interpolate(ribbonSpring, [0, 1], [-28, 0]);
  const emblemScale = interpolate(medallionPop, [0, 1], [0.88, 1.0]);

  return (
    <AbsoluteFill
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 20,
        opacity: fadeOut,
        pointerEvents: 'none',
        zIndex: 62,
      }}
    >
      {/* Medalhao circular caracteristico estilo Hubf2D1Tcnc com mascote pixelado */}
      <div
        style={{
          width: 124,
          height: 124,
          borderRadius: '50%',
          backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
          border: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          boxShadow: `0 0 0 4px ${BEAR_PIXEL_COLORS.surfaceElev}, 0 18px 44px rgba(0, 0, 0, 0.92)`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${emblemScale.toFixed(4)})`,
        }}
      >
        <Img
          src={staticFile('branding/bear_mascot.png')}
          style={{
            width: 74,
            height: 74,
            imageRendering: 'pixelated',
            objectFit: 'contain',
          }}
        />
      </div>

      {/* Faixa horizontal chanfrada Obsidian + acento Bear Orange */}
      <div
        style={{
          opacity: ribbonSpring,
          transform: `translateX(${ribbonX.toFixed(1)}px)`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 14,
        }}
      >
        <div
          style={{
            position: 'relative',
            backgroundColor: 'rgba(13, 17, 23, 0.95)',
            clipPath: 'polygon(24px 0%, 100% 0%, calc(100% - 24px) 100%, 0% 100%)',
            padding: '18px 72px',
            borderBottom: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
            boxShadow: '0 22px 54px rgba(0, 0, 0, 0.92)',
          }}
        >
          <div
            style={{
              fontFamily: "'Silkscreen', 'Press Start 2P', monospace",
              fontWeight: 700,
              fontSize: 58,
              lineHeight: 1.05,
              letterSpacing: '3px',
              color: BEAR_PIXEL_COLORS.inkPrimary,
              textTransform: 'uppercase',
              textShadow: `4px 4px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
            }}
          >
            BEAR PIXEL
          </div>
        </div>

        {/* Filete xadrez pixelado 2-tons do mascote + Subtitulo editorial */}
        <div
          style={{
            width: 240,
            height: 6,
            backgroundImage: `repeating-conic-gradient(${BEAR_PIXEL_COLORS.orangeCapDark} 0% 25%, ${BEAR_PIXEL_COLORS.orangeCapTan} 0% 50%)`,
            backgroundSize: '6px 6px',
            imageRendering: 'pixelated',
          }}
        />

        <div
          style={{
            fontFamily: "'Silkscreen', monospace",
            fontWeight: 700,
            fontSize: 30,
            letterSpacing: '2.5px',
            color: BEAR_PIXEL_COLORS.creamMascot,
            textTransform: 'uppercase',
            textShadow: `3px 3px 0px ${BEAR_PIXEL_COLORS.shadowHard}, 0 8px 24px rgba(0, 0, 0, 0.9)`,
          }}
        >
          ENGENHARIA DOS CONSOLES
        </div>

        <div
          style={{
            fontFamily: "'Silkscreen', monospace",
            fontWeight: 400,
            fontSize: 18,
            letterSpacing: '3px',
            color: BEAR_PIXEL_COLORS.inkMuted,
            textTransform: 'uppercase',
            textShadow: `2px 2px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
          }}
        >
          PS1  •  GBA  •  SNES  •  MEGA DRIVE
        </div>
      </div>
    </AbsoluteFill>
  );
};

/**
 * Título do Ranking em Fonte Pixelada ('Press Start 2P') — Fallback para timelines legadas sem breather.
 */
const RankTitleOverlay: React.FC<{
  rankNumber: number;
  gameTitle: string;
  localFrame: number;
  durationInFrames: number;
  fps: number;
}> = ({ rankNumber, gameTitle, localFrame, durationInFrames, fps }) => {
  const safeDur = Math.max(20, durationInFrames);
  const enter = spring({
    frame: localFrame,
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const fadeOut = interpolate(
    localFrame,
    [Math.max(10, safeDur - 10), safeDur],
    [1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const offsetY = interpolate(enter, [0, 1], [-10, 0]);

  return (
    <div
      style={{
        position: 'absolute',
        top: 64,
        left: 0,
        right: 0,
        textAlign: 'center',
        padding: '0 64px',
        opacity: enter * fadeOut,
        transform: `translateY(${offsetY}px)`,
        pointerEvents: 'none',
        zIndex: 55,
      }}
    >
      <Audio src={staticFile('sfx/rank_transition.wav')} volume={0.18} />
      <div
        style={{
          fontFamily: "'Press Start 2P', monospace",
          fontSize: 28,
          lineHeight: 1.45,
          letterSpacing: '1.5px',
          textTransform: 'uppercase',
          textShadow: `4px 4px 0px ${BEAR_PIXEL_COLORS.shadowHard}, -2px -2px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
        }}
      >
        <span style={{ color: BEAR_PIXEL_COLORS.orangeMaster }}>#{rankNumber} </span>
        <span style={{ color: BEAR_PIXEL_COLORS.inkPrimary }}>{gameTitle}</span>
      </div>
    </div>
  );
};

/**
 * Legenda / Conceito Técnico Curto ('VT323' ou 'Press Start 2P'):
 * Centralizada na parte inferior (bottom: 58px) sobre placa Obsidian com filete Bear Orange.
 */
const PixelCaptionOverlay: React.FC<{
  text: string;
  font?: 'VT323' | 'Press Start 2P';
  localFrame: number;
  durationInFrames: number;
  isV2?: boolean;
  accentPrimary?: string;
  captionStyle?: 'default' | 'stat_hero';
  subLabel?: string;
}> = ({
  text,
  font = 'VT323',
  localFrame,
  durationInFrames,
  isV2 = false,
  accentPrimary = BEAR_PIXEL_COLORS.orangeMaster,
  captionStyle = 'default',
  subLabel,
}) => {
  const { fps } = useVideoConfig();
  const safeDur = Math.max(18, durationInFrames);
  const opacity = interpolate(
    localFrame,
    [0, 8, Math.max(9, safeDur - 8), safeDur],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const slideX = interpolate(localFrame, [0, 10], [-14, 0], {
    easing: Easing.out(Easing.cubic),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  if (isV2 && captionStyle === 'stat_hero') {
    const heroSpring = spring({
      frame: localFrame,
      fps,
      config: { damping: 15, stiffness: 210 },
    });
    const heroScale = interpolate(heroSpring, [0, 1], [0.92, 1.0]);
    const heroSlide = interpolate(heroSpring, [0, 1], [-22, 0]);
    return (
      <div
        style={{
          position: 'absolute',
          left: 64,
          bottom: 52,
          maxWidth: 1180,
          display: 'inline-flex',
          alignItems: 'center',
          gap: 16,
          opacity,
          transform: `translateX(${heroSlide.toFixed(1)}px) scale(${heroScale.toFixed(4)})`,
          transformOrigin: 'left center',
          pointerEvents: 'none',
          zIndex: 54,
        }}
      >
        <div
          style={{
            width: 6,
            height: subLabel ? 64 : 44,
            borderRadius: 3,
            backgroundColor: accentPrimary,
            flexShrink: 0,
            boxShadow: `0 0 18px ${accentPrimary}, 0 4px 12px rgba(0, 0, 0, 0.85)`,
          }}
        />
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div
            style={{
              fontFamily: "'Silkscreen', 'Press Start 2P', monospace",
              fontWeight: 700,
              fontSize: 38,
              lineHeight: 1.08,
              letterSpacing: '1.2px',
              color: '#FFFFFF',
              textTransform: 'uppercase',
              textShadow: '4px 4px 0px #06080C, 0 6px 20px rgba(0, 0, 0, 0.96)',
            }}
          >
            {text}
          </div>
          {subLabel && (
            <div
              style={{
                fontFamily: "'Pixelify Sans', 'VT323', monospace",
                fontWeight: 700,
                fontSize: 24,
                lineHeight: 1.15,
                letterSpacing: '0.9px',
                color: accentPrimary,
                textTransform: 'uppercase',
                textShadow: '2px 2px 0px #06080C, 0 4px 12px rgba(0, 0, 0, 0.96)',
              }}
            >
              {subLabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  if (isV2) {
    return (
      <div
        style={{
          position: 'absolute',
          left: 64,
          bottom: 52,
          maxWidth: 1180,
          display: 'inline-flex',
          alignItems: 'center',
          gap: 14,
          opacity,
          transform: `translateX(${slideX.toFixed(1)}px)`,
          pointerEvents: 'none',
          zIndex: 54,
        }}
      >
        <div
          style={{
            width: 4,
            height: 34,
            borderRadius: 2,
            backgroundColor: accentPrimary,
            flexShrink: 0,
            boxShadow: '0 2px 10px rgba(0, 0, 0, 0.8)',
          }}
        />
        <div
          style={{
            fontFamily:
              font === 'Press Start 2P'
                ? "'Silkscreen', 'Press Start 2P', monospace"
                : "'Pixelify Sans', 'VT323', monospace",
            fontWeight: 700,
            fontSize: font === 'Press Start 2P' ? 24 : 36,
            lineHeight: 1.18,
            letterSpacing: font === 'Press Start 2P' ? '1.4px' : '0.8px',
            color: '#FFFFFF',
            textTransform: 'uppercase',
            textShadow: '3px 3px 0px #06080C, 0 4px 16px rgba(0, 0, 0, 0.96)',
          }}
        >
          {text}
        </div>
      </div>
    );
  }

  const isStart2P = font === 'Press Start 2P';

  return (
    <div
      style={{
        position: 'absolute',
        bottom: 54,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        padding: '0 80px',
        opacity,
        transform: `translateX(${slideX.toFixed(1)}px)`,
        pointerEvents: 'none',
        zIndex: 54,
      }}
    >
      {/* Faixa lower-third estilo Zangado (Hubf2D1Tcnc): medalhao esquerdo + barra Obsidian chanfrada */}
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          position: 'relative',
          filter: 'drop-shadow(0 10px 24px rgba(0, 0, 0, 0.88))',
        }}
      >
        <div
          style={{
            width: 52,
            height: 52,
            borderRadius: '50%',
            backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
            border: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            marginRight: -16,
            zIndex: 2,
            flexShrink: 0,
          }}
        >
          <Img
            src={staticFile('branding/bear_mascot.png')}
            style={{
              width: 30,
              height: 30,
              imageRendering: 'pixelated',
              objectFit: 'contain',
            }}
          />
        </div>
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            padding: isStart2P ? '12px 34px 12px 32px' : '8px 34px 8px 32px',
            backgroundColor: 'rgba(13, 17, 23, 0.94)',
            borderBottom: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
            clipPath: 'polygon(0% 0%, 100% 0%, calc(100% - 16px) 100%, 0% 100%)',
          }}
        >
          <div
            style={{
              fontFamily: isStart2P ? "'Silkscreen', 'Press Start 2P', monospace" : "'VT323', monospace",
              fontWeight: isStart2P ? 700 : 400,
              fontSize: isStart2P ? 25 : 40,
              lineHeight: isStart2P ? 1.25 : 1.12,
              letterSpacing: isStart2P ? '1.5px' : '1.8px',
              color: BEAR_PIXEL_COLORS.inkPrimary,
              textTransform: 'uppercase',
              textAlign: 'center',
              textShadow: `3px 3px 0px ${BEAR_PIXEL_COLORS.shadowHard}`,
            }}
          >
            {text}
          </div>
        </div>
      </div>
    </div>
  );
};

const BackgroundVideoClipRenderer: React.FC<{
  clip: BRollClip;
  fps: number;
}> = ({ clip, fps }) => {
  const localFrame = useCurrentFrame();
  const safeDur = Math.max(1, clip.durationInFrames);
  const cleanSrc = clip.src.startsWith('/') ? clip.src.slice(1) : clip.src;

  const progress = interpolate(localFrame, [0, safeDur], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const motionType = clip.camera_effect || clip.motion || 'zoom-in';

  let scale = 1.0;
  let tx = 0;
  if (motionType === 'punch-in') {
    const punchEnd = Math.min(26, safeDur);
    if (localFrame < punchEnd) {
      scale = interpolate(localFrame, [0, punchEnd], [1.0, 1.1], {
        easing: Easing.out(Easing.cubic),
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
    } else {
      scale = interpolate(localFrame, [punchEnd, Math.max(punchEnd + 1, safeDur)], [1.1, 1.13], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
    }
  } else if (motionType === 'punch-out') {
    const punchEnd = Math.min(28, safeDur);
    scale = interpolate(localFrame, [0, punchEnd], [1.11, 1.01], {
      easing: Easing.out(Easing.cubic),
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
  } else if (motionType === 'zoom-in') {
    scale = interpolate(progress, [0, 1], [1.0, 1.04]);
  } else if (motionType === 'zoom-out') {
    scale = interpolate(progress, [0, 1], [1.04, 1.0]);
  } else if (motionType === 'pan-right') {
    scale = 1.03;
    tx = interpolate(progress, [0, 1], [-10, 10]);
  } else {
    scale = 1.03;
    tx = interpolate(progress, [0, 1], [10, -10]);
  }

  const videoDurFrames = Math.max(
    safeDur + 2,
    Math.floor((clip.video_duration_sec || 20) * fps)
  );

  const videoEl = (
    <OffthreadVideo
      src={staticFile(cleanSrc)}
      startFrom={clip.start_offset_frames || 0}
      playbackRate={clip.playback_rate || 1.0}
      muted
      style={{
        width: '100%',
        height: '100%',
        objectFit: 'cover',
        transform: `scale(${scale}) translate(${tx}px, 0px)`,
        transformOrigin: 'center center',
      }}
    />
  );

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#090B10' }}>
      {clip.loop ? <Loop durationInFrames={videoDurFrames}>{videoEl}</Loop> : videoEl}
    </AbsoluteFill>
  );
};

const SegmentedBgmTrack: React.FC<{
  track: BgmTrackSpec;
  getDuckMultiplier: (absFrame: number) => number;
}> = ({ track, getDuckMultiplier }) => {
  const localFrame = useCurrentFrame();
  const safeDur = Math.max(40, track.durationInFrames);
  const fade = 36;
  const edgeGain = interpolate(
    localFrame,
    [0, fade, Math.max(fade + 1, safeDur - fade), safeDur],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const duck = getDuckMultiplier(track.startFrame + localFrame);
  const cleanSrc = track.src.startsWith('/') ? track.src.slice(1) : track.src;
  const volMult = track.baseVolume ?? 1.0;
  return <Audio src={staticFile(cleanSrc)} volume={duck * edgeGain * volMult} />;
};

export const BearPixelCountdown: React.FC<BearPixelProps> = ({
  audioFile = 'voiceover.mp3',
  brollTimeline = [],
  bgmTracks,
  sfxEvents = [],
  breatherSfx,
  episodeTheme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const isV2 = episodeTheme?.version === 'v2';

  // Separação limpa de camadas: Vídeo contínuo + Respiros + Imagens flutuantes + Títulos/Legendas + CTA
  const backgroundClips = brollTimeline.filter(
    (c) =>
      c.layer === 'background' ||
      (!c.layer && c.type === 'video' && c.media_type !== 'image')
  );

  const breathers = brollTimeline.filter(
    (c) => c.layer === 'breather' || Boolean(c.is_breather)
  );

  const introBumpers = brollTimeline.filter(
    (c) => c.layer === 'intro_bumper' || Boolean(c.is_intro_bumper)
  );

  const isChannelOutroEntry = (c: BRollClip): boolean =>
    c.layer === 'channel_outro' ||
    (c.layer === 'image_overlay' &&
      typeof c.src === 'string' &&
      c.src.includes('bear_pixel_br_official_logo_retro'));

  const channelOutros = brollTimeline.filter(isChannelOutroEntry);

  const imageOverlays = brollTimeline.filter(
    (c) =>
      !isChannelOutroEntry(c) &&
      (c.layer === 'image_overlay' ||
        (!c.layer && (c.type === 'image' || c.media_type === 'image') && !c.is_breather && !c.is_intro_bumper))
  );

  const rankTitles = brollTimeline.filter(
    (c) =>
      c.layer === 'rank_title' ||
      (!c.layer && c.rank_number !== undefined && c.rank_number !== null)
  );

  const captionOverlays = brollTimeline.filter(
    (c) => c.layer === 'caption_overlay' && Boolean(c.caption_label)
  );

  const ctaEntries = brollTimeline.filter((c) => c.layer === 'cta_overlay');
  const activeCta =
    ctaEntries.length > 0
      ? ctaEntries
      : [
          {
            startFrame: Math.max(0, durationInFrames - RETRO_CTA_TAIL_OFFSET_FRAMES),
            durationInFrames: Math.min(RETRO_CTA_DEFAULT_DURATION_FRAMES, durationInFrames),
          },
        ];

  // Desfoque + escurecimento suave para Imagens Flutuantes e Encerramento do Canal
  // Exclui overlays fullscreen e recortes laterais PIP (gameplay vivo permanece nítido)
  let imgBlurProgress = 0;
  for (const ov of [
    ...imageOverlays.filter(
      (o) =>
        o.display_mode !== 'fullscreen' &&
        o.display_mode !== 'pip_left' &&
        o.display_mode !== 'pip_right'
    ),
    ...channelOutros,
  ]) {
    const start = ov.startFrame;
    const end = ov.startFrame + ov.durationInFrames;
    const ramp = Math.min(10, Math.floor(ov.durationInFrames / 2));
    if (frame >= start && frame <= end && ramp > 0) {
      const p = interpolate(
        frame,
        [start, start + ramp, end - ramp, end],
        [0, 1, 1, 0],
        { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
      );
      if (p > imgBlurProgress) imgBlurProgress = p;
    }
  }

  // Desfoque cinematográfico contínuo nos Respiros de Capítulo e transição pela Vinheta (blur 20px, brilho 0.35)
  let breatherBlurProgress = 0;
  for (const br of breathers) {
    const start = br.startFrame;
    const end = br.startFrame + br.durationInFrames;
    const fadeOutStart = Math.max(start + 15, end - 16);
    const followsIntro = introBumpers.some(
      (ib) => Math.abs(ib.startFrame + ib.durationInFrames - start) <= 4
    );
    if (frame >= start && frame <= end) {
      const p = interpolate(
        frame,
        [start, followsIntro ? start + 1 : start + 14, fadeOutStart, end],
        [followsIntro ? 1 : 0, 1, 1, 0],
        { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
      );
      if (p > breatherBlurProgress) breatherBlurProgress = p;
    }
  }
  for (const ib of introBumpers) {
    const s = ib.startFrame;
    const e = ib.startFrame + ib.durationInFrames;
    const leadsToBreather = breathers.some(
      (br) => Math.abs(e - br.startFrame) <= 4
    );
    if (frame >= s - 8 && frame <= e + 12) {
      const p = interpolate(
        frame,
        [s - 8, s + 4, Math.max(s + 5, e - 10), leadsToBreather ? e : e + 12],
        [0, 1, 1, leadsToBreather ? 1 : 0],
        { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
      );
      if (p > breatherBlurProgress) breatherBlurProgress = p;
    }
  }

  const blurPx = isV2
    ? Math.max(imgBlurProgress * 14, breatherBlurProgress * 16)
    : Math.max(imgBlurProgress * 18, breatherBlurProgress * 20);
  const brightnessVal = isV2
    ? Math.min(1.0 - imgBlurProgress * 0.46, 1.0 - breatherBlurProgress * 0.56)
    : Math.min(1.0 - imgBlurProgress * 0.58, 1.0 - breatherBlurProgress * 0.65);
  const blurSafeScale = isV2
    ? Math.max(1.0 + imgBlurProgress * 0.06, 1.0 + breatherBlurProgress * 0.06)
    : Math.max(1.0 + imgBlurProgress * 0.04, 1.0 + breatherBlurProgress * 0.05);

  const contextBadgeWindows = React.useMemo(() => {
    const windows: Array<{
      startFrame: number;
      endFrame: number;
      consoleLabel: string;
      gameTitle: string;
    }> = [];
    let prevKey = '';
    const lastShownAt: Record<string, number> = {};
    for (const clip of backgroundClips) {
      const cLabel = clip.console_label || episodeTheme?.consoleLabel || '';
      const gTitle = clip.game_title || episodeTheme?.gameTitle || '';
      const key = `${cLabel}||${gTitle}`;
      const isNamedSubject =
        cLabel.startsWith('ARQUIVO') ||
        cLabel.startsWith('PALESTRA') ||
        cLabel.startsWith('DIGITAL FOUNDRY') ||
        cLabel.startsWith('GDC') ||
        cLabel.startsWith('XBOX') ||
        cLabel.startsWith('PS3 DISCO') ||
        cLabel.startsWith('PS4') ||
        cLabel.startsWith('TESTE DE FPS') ||
        cLabel.startsWith('PLAYSTATION 2') ||
        cLabel.startsWith('EUPHORIA') ||
        cLabel.includes('2008') ||
        cLabel.includes('2009');
      const lastShown = lastShownAt[key];
      if (
        key !== prevKey &&
        (isNamedSubject || lastShown === undefined || clip.startFrame - lastShown >= 3000)
      ) {
        const holdDur = Math.min(clip.durationInFrames, 110);
        if (holdDur >= 28) {
          windows.push({
            startFrame: clip.startFrame,
            endFrame: clip.startFrame + holdDur,
            consoleLabel: cLabel,
            gameTitle: gTitle,
          });
          lastShownAt[key] = clip.startFrame;
        }
      }
      prevKey = key;
    }
    return windows;
  }, [backgroundClips, episodeTheme]);

  const activeContextBadge = contextBadgeWindows.find(
    (w) => frame >= w.startFrame && frame < w.endFrame
  );
  const rawContextLabelsOpacity = activeContextBadge
    ? interpolate(
        frame,
        [
          activeContextBadge.startFrame,
          activeContextBadge.startFrame + 10,
          Math.max(activeContextBadge.startFrame + 11, activeContextBadge.endFrame - 14),
          activeContextBadge.endFrame,
        ],
        [0, 1, 1, 0],
        { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
      )
    : 0;
  const hasActiveImageOverlay = imageOverlays.some(
    (ov) =>
      ov.display_mode !== 'pip_left' &&
      ov.display_mode !== 'pip_right' &&
      frame >= ov.startFrame &&
      frame < ov.startFrame + ov.durationInFrames
  );

  // Fade sutil na abertura e encerramento
  const masterFade = interpolate(
    frame,
    [0, 10, Math.max(11, durationInFrames - 20), durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // Audio Ducking na trilha sonora: sobe suavemente (0.12 -> 0.28) nos Respiros e atenua na Vinheta 16-bit
  const computeBgmVolume = (f: number): number => {
    let duckLift = 0;
    for (const br of breathers) {
      const s = br.startFrame;
      const e = br.startFrame + br.durationInFrames;
      if (f >= s - 6 && f <= e + 6) {
        const lift = interpolate(
          f,
          [s - 4, s + 10, Math.max(s + 11, e - 10), e + 4],
          [0, 1, 1, 0],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
        );
        if (lift > duckLift) duckLift = lift;
      }
    }
    let introDuck = 0;
    for (const ib of introBumpers) {
      const s = ib.startFrame;
      const e = ib.startFrame + ib.durationInFrames;
      if (f >= s - 6 && f <= e + 6) {
        const dip = interpolate(
          f,
          [s - 4, s + 6, Math.max(s + 7, e - 6), e + 6],
          [0, 1, 1, 0],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
        );
        if (dip > introDuck) introDuck = dip;
      }
    }
    const endFade = interpolate(
      f,
      [Math.max(0, durationInFrames - 30), durationInFrames],
      [1, 0],
      { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
    );
    return (0.12 + duckLift * 0.16) * (1 - introDuck * 0.78) * endFade;
  };

  const isIntroActive = introBumpers.some(
    (ib) => frame >= ib.startFrame && frame < ib.startFrame + ib.durationInFrames
  );

  const isChannelOutroActive = channelOutros.some(
    (co) => frame >= co.startFrame && frame < co.startFrame + co.durationInFrames
  );

  // Regra estrita de exclusão mútua: nunca sobrepor legendas com Vinheta, Respiro, RankTitle, Encerramento ou CTA
  const hasBlockingHud =
    isIntroActive ||
    isChannelOutroActive ||
    breathers.some(
      (b) => frame >= b.startFrame && frame < b.startFrame + b.durationInFrames
    ) ||
    rankTitles.some(
      (rt) => frame >= rt.startFrame && frame < rt.startFrame + rt.durationInFrames
    ) ||
    activeCta.some(
      (c) => frame >= c.startFrame && frame < c.startFrame + c.durationInFrames
    );

  return (
    <AbsoluteFill style={{ backgroundColor: BEAR_PIXEL_COLORS.bgVoid, opacity: masterFade }}>
      {/* Fontes pixeladas embarcadas localmente */}
      <style>{`
        @font-face {
          font-family: 'Silkscreen';
          src: url('${staticFile('fonts/Silkscreen-Regular.ttf')}') format('truetype');
          font-weight: 400;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Silkscreen';
          src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
          font-weight: 700;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Pixelify Sans';
          src: url('${staticFile('fonts/PixelifySans-Bold.ttf')}') format('truetype');
          font-weight: 400 900;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Press Start 2P';
          src: url('${staticFile('fonts/PressStart2P-Regular.ttf')}') format('truetype');
          font-weight: normal;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'VT323';
          src: url('${staticFile('fonts/VT323-Regular.ttf')}') format('truetype');
          font-weight: normal;
          font-style: normal;
          font-display: block;
        }
      `}</style>

      {/* TRILHA SONORA CONTÍNUA COM DUCKING INVERSO + VOZ PRINCIPAL + SFX TEMÁTICOS */}
      {audioFile && <Audio src={staticFile(audioFile)} volume={1} />}
      {bgmTracks && bgmTracks.length > 0 ? (
        bgmTracks.map((tr, idx) => (
          <Sequence
            key={`bgm-seg-${tr.src}-${tr.startFrame}-${idx}`}
            from={tr.startFrame}
            durationInFrames={tr.durationInFrames}
          >
            <SegmentedBgmTrack track={tr} getDuckMultiplier={computeBgmVolume} />
          </Sequence>
        ))
      ) : (
        <Audio
          src={staticFile('sfx/musica_fundo.mp3')}
          loop
          loopVolumeCurveBehavior="extend"
          volume={computeBgmVolume}
        />
      )}
      {sfxEvents.map((ev, idx) => {
        const cleanSfx = ev.src.startsWith('/') ? ev.src.slice(1) : ev.src;
        return (
          <Sequence
            key={`sfx-ev-${cleanSfx}-${ev.startFrame}-${idx}`}
            from={ev.startFrame}
            durationInFrames={Math.max(15, ev.durationInFrames ?? 180)}
          >
            <Audio src={staticFile(cleanSfx)} volume={ev.volume ?? 0.16} />
          </Sequence>
        );
      })}

      {/* CAMADA 1: GAMEPLAY CONTÍNUA (NUNCA DESAPARECE) */}
      <AbsoluteFill
        style={{
          overflow: 'hidden',
          filter:
            blurPx > 0.05
              ? `blur(${blurPx.toFixed(2)}px) brightness(${brightnessVal.toFixed(3)})${isV2 ? ' saturate(1.12)' : ''}`
              : 'none',
          transform: `scale(${blurSafeScale.toFixed(4)})`,
          transformOrigin: 'center center',
        }}
      >
        {backgroundClips.map((clip, idx) => (
          <Sequence
            key={`bg-${clip.src}-${clip.startFrame}-${idx}`}
            from={clip.startFrame}
            durationInFrames={clip.durationInFrames}
          >
            <BackgroundVideoClipRenderer clip={clip} fps={fps} />
          </Sequence>
        ))}
      </AbsoluteFill>

      {/* Vinheta cinematográfica sutil */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse at center, transparent 62%, rgba(4, 6, 10, 0.42) 100%)',
          zIndex: 15,
        }}
      />

      {/* CAMADA 2: IMAGENS FLUTUANTES CENTRALIZADAS (ESTILO NEOTRSHOW) */}
      {imageOverlays.map((ov, idx) => (
        <Sequence
          key={`img-${ov.src}-${ov.startFrame}-${idx}`}
          from={ov.startFrame}
          durationInFrames={ov.durationInFrames}
        >
          <FloatingImageOverlay
            src={ov.src}
            localFrame={frame - ov.startFrame}
            durationInFrames={ov.durationInFrames}
            mediaType={ov.media_type}
            displayMode={ov.display_mode}
            captionLabel={ov.caption_label}
            tiltDeg={ov.tilt_deg}
            accentColor={ov.accent_color}
            v2Theme={
              isV2 && episodeTheme
                ? {
                    accentPrimary: episodeTheme.accentPrimary,
                    accentSecondary: episodeTheme.accentSecondary,
                  }
                : undefined
            }
          />
        </Sequence>
      ))}

      {/* CAMADA 2B: IDENTIDADE DE ENCERRAMENTO DO CANAL (MEDALHAO + FAIXA ZANGADO OBSIDIAN) */}
      {channelOutros.map((co, idx) => (
        <Sequence
          key={`outro-${co.startFrame}-${idx}`}
          from={co.startFrame}
          durationInFrames={co.durationInFrames}
        >
          <ChannelSignatureOverlay
            localFrame={frame - co.startFrame}
            durationInFrames={co.durationInFrames}
            fps={fps}
          />
        </Sequence>
      ))}

      {/* CAMADA 3A: RESPIROS DE CAPÍTULO (66f / 2.2s NO CENTRO DA TELA) */}
      {breathers.map((br, idx) => (
        <Sequence
          key={`breather-${br.startFrame}-${idx}`}
          from={br.startFrame}
          durationInFrames={br.durationInFrames}
        >
          <BreatherChapterOverlay
            subtitle={br.breather_subtitle || ''}
            title={br.breather_title || br.game_title || ''}
            localFrame={frame - br.startFrame}
            durationInFrames={br.durationInFrames}
            isV2={isV2}
            accentPrimary={episodeTheme?.accentPrimary}
            accentSecondary={episodeTheme?.accentSecondary}
            sfxSrc={breatherSfx}
          />
        </Sequence>
      ))}

      {/* CAMADA 3B: TÍTULOS DE RANKING NO TOPO (FALLBACK LEGADO) */}
      {rankTitles.map((rt, idx) => (
        <Sequence
          key={`rank-${rt.rank_number}-${rt.startFrame}-${idx}`}
          from={rt.startFrame}
          durationInFrames={rt.durationInFrames}
        >
          <RankTitleOverlay
            rankNumber={rt.rank_number || 0}
            gameTitle={rt.game_title || rt.caption_label || ''}
            localFrame={frame - rt.startFrame}
            durationInFrames={rt.durationInFrames}
            fps={fps}
          />
        </Sequence>
      ))}

      {/* CAMADA 3C: LEGENDAS TÉCNICAS NO RODAPÉ (EXCLUSÃO MÚTUA COM RESPIRO/RANK/CTA E IMAGENS NO MODO V2) */}
      {!hasBlockingHud &&
        !(isV2 && hasActiveImageOverlay) &&
        captionOverlays.map((cap, idx) => (
          <Sequence
            key={`cap-${cap.startFrame}-${idx}`}
            from={cap.startFrame}
            durationInFrames={cap.durationInFrames}
          >
            <PixelCaptionOverlay
              text={cap.caption_label || ''}
              font={cap.caption_font || 'VT323'}
              localFrame={frame - cap.startFrame}
              durationInFrames={cap.durationInFrames}
              isV2={isV2}
              accentPrimary={cap.accent_color || episodeTheme?.accentPrimary}
              captionStyle={cap.caption_style}
              subLabel={cap.sub_label}
            />
          </Sequence>
        ))}

      {/* CAMADA 4: CALL-TO-ACTION PIXEL ART 16-BIT NO ENCERRAMENTO (LIKE + INSCREVA-SE) */}
      {activeCta.map((cta, idx) => (
        <Sequence
          key={`cta-${cta.startFrame}-${idx}`}
          from={cta.startFrame}
          durationInFrames={cta.durationInFrames}
        >
          <RetroCTAOverlay
            localFrame={frame - cta.startFrame}
            durationInFrames={cta.durationInFrames}
            fps={fps}
            includeFontFace={false}
          />
        </Sequence>
      ))}

      {/* CAMADA 4B: VINHETA 16-BIT DO CANAL (ENCADEADA PÓS-ABERTURA E PRÉ-#05 COM FADE SUAVE) */}
      {introBumpers.map((ib, idx) => {
        const localFrame = frame - ib.startFrame;
        const dur = ib.durationInFrames;
        const fadeInFrames = 10;
        const fadeOutFrames = 16;
        const rawFadeIn = interpolate(localFrame, [0, fadeInFrames], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
        const rawFadeOut = interpolate(
          localFrame,
          [Math.max(fadeInFrames + 1, dur - fadeOutFrames), dur],
          [1, 0],
          {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.inOut(Easing.cubic),
          }
        );
        const bumperOpacity = Math.min(rawFadeIn, rawFadeOut);
        return (
          <Sequence
            key={`intro-bumper-${ib.startFrame}-${idx}`}
            from={ib.startFrame}
            durationInFrames={dur}
          >
            <AbsoluteFill style={{ opacity: bumperOpacity, zIndex: 75 }}>
              <BearPixelIntro withAudio={true} />
            </AbsoluteFill>
          </Sequence>
        );
      })}

      {/* CAMADA 5: IDENTIDADE DO CANAL — V2 (MASCOTE FIXO + SELOS CONTEXTUAIS NÃO-REPETITIVOS) OU LEGADO */}
      {isV2 && episodeTheme && !isIntroActive && !isChannelOutroActive && (
        <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
          <BearPixelChannelOverlay
            consoleLabel={activeContextBadge?.consoleLabel || episodeTheme.consoleLabel}
            gameTitle={activeContextBadge?.gameTitle || episodeTheme.gameTitle}
            accentColor={episodeTheme.accentPrimary}
            secondaryColor={episodeTheme.accentSecondary}
            labelsOpacity={hasBlockingHud || hasActiveImageOverlay ? 0 : rawContextLabelsOpacity}
          />
        </AbsoluteFill>
      )}
      {!isV2 && !isIntroActive && (
        <div
          style={{
            position: 'absolute',
            top: 28,
            right: 34,
            opacity: 0.5,
            pointerEvents: 'none',
            zIndex: 70,
          }}
        >
          <Img
            src={staticFile('bear_mascot.png')}
            style={{
              width: 32,
              height: 32,
              imageRendering: 'pixelated',
            }}
          />
        </div>
      )}

      {/* Scanlines retrô quase imperceptíveis */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          backgroundImage:
            'linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.25) 50%)',
          backgroundSize: '100% 4px',
          opacity: 0.025,
          zIndex: 80,
        }}
      />
    </AbsoluteFill>
  );
};
