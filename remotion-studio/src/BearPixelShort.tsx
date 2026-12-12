import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  continueRender,
  delayRender,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { BEAR_PIXEL_COLORS, BEAR_PIXEL_MOTION } from './brandTokens';

export interface ShortWordTiming {
  word: string;
  start_frame: number;
  end_frame: number;
}

export interface ShortSceneItem {
  id: string;
  src: string;
  media_type: 'video' | 'image';
  background_video: string;
  background_clip_frames: number;
  clip_frames: number;
  start_frame: number;
  end_frame: number;
  scene_label?: string;
}

export interface ShortSfxEvent {
  src: string;
  start_frame: number;
  duration_frames?: number;
  volume?: number;
}

export interface BearPixelShortProps {
  id: string;
  compositionId?: string;
  slot_type?: 'youtube_short' | 'tiktok_extra';
  target_platforms?: string[];
  hide_cta_arrow?: boolean;
  hook_title: string;
  audio_file: string;
  bgm_file?: string;
  bgm_volume?: number;
  cta_text?: string;
  transition_sfx?: string;
  overlay_sfx?: string;
  cta_sfx?: string;
  sfx_events?: ShortSfxEvent[];
  audio_duration_sec?: number;
  total_frames: number;
  duration_sec?: number;
  scenes: ShortSceneItem[];
  words: ShortWordTiming[];
}

interface CaptionChunk {
  words: ShortWordTiming[];
  start_frame: number;
  end_frame: number;
}

const MIN_CHUNK_WORDS = 3;
const MAX_CHUNK_WORDS = 4;
const MAX_CHUNK_CHARS = 26;

const STAGE_LEFT = 48;
const STAGE_WIDTH = 984;
const STAGE_TOP = 368;
const HUD_HEIGHT = 44;
const VIEWPORT_HEIGHT = 678;
const SAFE_COL_WIDTH = 856; // Reserva lateral direita (>= 176px) livre para botões de ação do YouTube Shorts

function buildWordChunks(words: ShortWordTiming[]): CaptionChunk[] {
  const chunks: CaptionChunk[] = [];
  let current: ShortWordTiming[] = [];
  let charCount = 0;

  const flush = () => {
    if (current.length === 0) return;
    chunks.push({
      words: current,
      start_frame: current[0].start_frame,
      end_frame: current[current.length - 1].end_frame,
    });
    current = [];
    charCount = 0;
  };

  for (const w of words) {
    const clean = w.word.trim();
    if (!clean) continue;
    const projected = charCount + (current.length > 0 ? 1 : 0) + clean.length;
    if (
      current.length >= MAX_CHUNK_WORDS ||
      (current.length >= MIN_CHUNK_WORDS && projected > MAX_CHUNK_CHARS)
    ) {
      flush();
    }
    current.push({ ...w, word: clean });
    charCount += (current.length > 1 ? 1 : 0) + clean.length;
    if (/[.!?:]$/.test(clean) && current.length >= 2) {
      flush();
    }
  }
  flush();
  return chunks;
}

function resolveSceneMeta(scene: ShortSceneItem): {
  hudTag: string;
  photoBadge: string | null;
  isAnimatedDiagram: boolean;
} {
  const cleanSrc = scene.src.startsWith('/') ? scene.src.slice(1) : scene.src;
  const isVideoOverlay =
    scene.media_type === 'image' && /\.(mp4|webm|mov)$/i.test(cleanSrc);

  if (scene.scene_label) {
    const isStaticPhoto = scene.media_type === 'image' && !isVideoOverlay;
    return {
      hudTag: isStaticPhoto
        ? 'ARQUIVO HISTÓRICO'
        : scene.scene_label.toUpperCase(),
      photoBadge: isStaticPhoto ? scene.scene_label.toUpperCase() : null,
      isAnimatedDiagram: isVideoOverlay,
    };
  }

  if (isVideoOverlay) {
    return {
      hudTag: 'DIAGRAMA ANIMADO',
      photoBadge: null,
      isAnimatedDiagram: true,
    };
  }
  if (scene.media_type === 'image') {
    return {
      hudTag: 'ARQUIVO HISTÓRICO',
      photoBadge: null,
      isAnimatedDiagram: false,
    };
  }
  if (/doc|interview|presentation/i.test(cleanSrc)) {
    return {
      hudTag: 'DOCUMENTÁRIO • BASTIDORES',
      photoBadge: null,
      isAnimatedDiagram: false,
    };
  }
  if (/cdrom|devkit|hardware|chip|board/i.test(cleanSrc)) {
    return {
      hudTag: 'HARDWARE • ENGENHARIA',
      photoBadge: null,
      isAnimatedDiagram: false,
    };
  }
  return {
    hudTag: 'GAMEPLAY REAL',
    photoBadge: null,
    isAnimatedDiagram: false,
  };
}

/** Seta pixelada SVG 16-bit evitando falha de glifo ▼ em fontes bitmap no Linux */
const PixelArrowDownSVG: React.FC<{ color: string }> = ({ color }) => (
  <svg
    width="20"
    height="18"
    viewBox="0 0 10 9"
    fill="none"
    style={{
      flexShrink: 0,
      filter: 'drop-shadow(3px 3px 0px #000)',
      imageRendering: 'pixelated',
    }}
  >
    <rect x="0" y="0" width="10" height="2" fill={color} />
    <rect x="1" y="2" width="8" height="2" fill={color} />
    <rect x="2" y="4" width="6" height="2" fill={color} />
    <rect x="3" y="6" width="4" height="2" fill={color} />
    <rect x="4" y="8" width="2" height="1" fill={color} />
  </svg>
);

/** Vídeo central do palco com assentamento tátil rápido na entrada + Ken Burns suave */
const StageVideoClip: React.FC<{
  src: string;
  durationInFrames: number;
  clipFrames: number;
  punchOnEntry?: boolean;
}> = ({ src, durationInFrames, clipFrames, punchOnEntry = true }) => {
  const localFrame = useCurrentFrame();
  const loopDur = Math.max(30, clipFrames || durationInFrames);

  const entryPunch = punchOnEntry
    ? interpolate(localFrame, [0, 5], [1.035, 1.0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 1.0;

  const kenBurnsScale = interpolate(
    localFrame,
    [0, Math.max(1, durationInFrames - 1)],
    [1.0, 1.055],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  const cutFlash = punchOnEntry
    ? interpolate(localFrame, [0, 3], [0.16, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 0;

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      <Loop durationInFrames={loopDur}>
        <OffthreadVideo
          src={staticFile(src)}
          muted
          style={{
            width: STAGE_WIDTH - 8,
            height: VIEWPORT_HEIGHT - 4,
            objectFit: 'cover',
            transform: `scale(${(kenBurnsScale * entryPunch).toFixed(4)})`,
            transformOrigin: 'center center',
            display: 'block',
          }}
        />
      </Loop>
      {cutFlash > 0.005 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: BEAR_PIXEL_COLORS.inkPure,
            opacity: cutFlash,
            pointerEvents: 'none',
          }}
        />
      )}
    </div>
  );
};

/**
 * Overlay central do palco:
 * - Diagramas animados `.mp4` (HyperFrames): full-bleed limpo dentro do palco, SEM moldura dupla
 * - Retratos/fotos estáticas (`.jpg`/`.png`): moldura arquival Obsidian + etiqueta contextual
 */
const FloatingImageCard: React.FC<{
  src: string;
  durationInFrames: number;
  photoBadge: string | null;
}> = ({ src, durationInFrames, photoBadge }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cleanSrc = src.startsWith('/') ? src.slice(1) : src;
  const isVideoOverlay = /\.(mp4|webm|mov)$/i.test(cleanSrc);

  const enterSpring = spring({
    frame,
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const fadeOut = interpolate(
    frame,
    [Math.max(10, durationInFrames - 8), durationInFrames],
    [1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const floatY = isVideoOverlay ? 0 : Math.sin(frame * 0.075) * 3.5;
  const enterScale = interpolate(
    enterSpring,
    [0, 1],
    [isVideoOverlay ? 0.96 : BEAR_PIXEL_MOTION.frameScaleFrom, 1.0]
  );
  const kenBurnsScale = interpolate(
    frame,
    [0, Math.max(1, durationInFrames - 1)],
    [1.0, 1.06],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  if (isVideoOverlay) {
    return (
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 12,
          opacity: enterSpring * fadeOut,
          transform: `scale(${enterScale.toFixed(4)})`,
          pointerEvents: 'none',
          zIndex: 20,
        }}
      >
        <div
          style={{
            width: 952,
            maxWidth: '100%',
            backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
            border: `2px solid ${BEAR_PIXEL_COLORS.borderSubtle}`,
            boxShadow: '0 22px 52px rgba(0, 0, 0, 0.94)',
            overflow: 'hidden',
            display: 'flex',
          }}
        >
          <OffthreadVideo
            src={staticFile(cleanSrc)}
            muted
            style={{
              width: 952,
              maxWidth: '100%',
              maxHeight: 620,
              height: 'auto',
              objectFit: 'contain',
              display: 'block',
            }}
          />
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 24,
        opacity: enterSpring * fadeOut,
        transform: `translateY(${floatY.toFixed(1)}px) scale(${enterScale.toFixed(4)})`,
        pointerEvents: 'none',
        zIndex: 20,
      }}
    >
      <div
        style={{
          position: 'relative',
          backgroundColor: BEAR_PIXEL_COLORS.bgCanvas,
          border: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.bgVoid}, 0 22px 48px rgba(0, 0, 0, 0.95)`,
          padding: 4,
          maxWidth: '94%',
          maxHeight: '90%',
          display: 'inline-flex',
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
              width: 7,
              height: 7,
              backgroundColor: BEAR_PIXEL_COLORS.creamMascot,
              zIndex: 3,
              ...pinPos,
            }}
          />
        ))}
        <div
          style={{
            position: 'relative',
            overflow: 'hidden',
            display: 'flex',
          }}
        >
          <Img
            src={staticFile(cleanSrc)}
            style={{
              width: '100%',
              height: 'auto',
              maxHeight: 576,
              objectFit: 'contain',
              display: 'block',
              transform: `scale(${kenBurnsScale.toFixed(4)})`,
              transformOrigin: 'center center',
            }}
          />
          {photoBadge && (
            <div
              style={{
                position: 'absolute',
                left: 14,
                bottom: 14,
                backgroundColor: 'rgba(9, 12, 17, 0.92)',
                borderLeft: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
                borderTop: `1px solid ${BEAR_PIXEL_COLORS.borderSubtle}`,
                borderRight: `1px solid ${BEAR_PIXEL_COLORS.borderSubtle}`,
                borderBottom: `1px solid ${BEAR_PIXEL_COLORS.borderSubtle}`,
                padding: '6px 14px',
                boxShadow: '0 6px 18px rgba(0, 0, 0, 0.85)',
              }}
            >
              <span
                style={{
                  fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
                  fontWeight: 700,
                  fontSize: 15,
                  letterSpacing: '0.04em',
                  color: BEAR_PIXEL_COLORS.inkPrimary,
                  whiteSpace: 'nowrap',
                }}
              >
                {photoBadge}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const BearPixelShort: React.FC<BearPixelShortProps> = ({
  slot_type,
  hide_cta_arrow,
  hook_title,
  audio_file,
  bgm_file,
  bgm_volume,
  cta_text,
  transition_sfx,
  overlay_sfx,
  cta_sfx,
  sfx_events,
  scenes,
  words,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Garante que Google Fonts (Silkscreen 400/700 e Pixelify Sans 600/700) estejam prontas antes do frame 0
  const [fontHandle] = useState(() =>
    delayRender('Aguardando carregamento das fontes Silkscreen e Pixelify Sans')
  );
  useEffect(() => {
    let settled = false;
    const finish = () => {
      if (!settled) {
        settled = true;
        continueRender(fontHandle);
      }
    };
    const timer = setTimeout(finish, 4000);
    Promise.all([
      document.fonts.load('700 38px "Silkscreen"'),
      document.fonts.load('400 20px "Silkscreen"'),
      document.fonts.load('700 42px "Pixelify Sans"'),
      document.fonts.load('600 42px "Pixelify Sans"'),
      document.fonts.ready,
    ])
      .then(() => {
        clearTimeout(timer);
        finish();
      })
      .catch(() => {
        clearTimeout(timer);
        finish();
      });
    return () => clearTimeout(timer);
  }, [fontHandle]);

  const hookSpring = spring({
    frame,
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const hookSlideY = interpolate(hookSpring, [0, 1], [-14, 0]);

  const formattedHookTitle = hook_title.replace(
    /\b(\d+)\s+(MB|GB|KB|CDS?|FPS|KHZ|MHZ|GHZ|BIT|BITS)\b/gi,
    '$1\u00A0$2'
  );
  const hookFontSize = formattedHookTitle.length > 32 ? 35 : 39;

  const chunks = React.useMemo(() => buildWordChunks(words), [words]);

  // Seleção frame-exact sem atraso entre chunks consecutivos
  let activeChunk: CaptionChunk | undefined;
  for (let i = 0; i < chunks.length; i++) {
    const c = chunks[i];
    const next = chunks[i + 1];
    const gapFrames = next ? next.start_frame - c.end_frame : 300;
    const winEnd = !next
      ? Infinity
      : gapFrames > 10
        ? Math.min(c.end_frame + 10, next.start_frame - 6)
        : next.start_frame - 1;
    if (frame <= winEnd) {
      activeChunk = c;
      break;
    }
  }
  if (!activeChunk && chunks.length > 0) {
    activeChunk = chunks[chunks.length - 1];
  }

  // Índice da cena ativa para o HUD acima do palco
  let activeSceneIdx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (frame >= scenes[i].start_frame && frame < scenes[i].end_frame) {
      activeSceneIdx = i;
      break;
    }
    if (frame >= scenes[i].end_frame) {
      activeSceneIdx = i;
    }
  }
  const activeScene = scenes[activeSceneIdx];
  const activeSceneMeta = activeScene
    ? resolveSceneMeta(activeScene)
    : { hudTag: 'ENGENHARIA RETRÔ', photoBadge: null, isAnimatedDiagram: false };

  // Blur suave da gameplay central quando houver imagem ou diagrama flutuando por cima
  let stageBlurPx = 0;
  let stageBrightness = 1.0;
  for (const sc of scenes) {
    if (sc.media_type !== 'image') continue;
    const dur = Math.max(12, sc.end_frame - sc.start_frame);
    const ramp = Math.min(8, Math.floor(dur / 3));
    if (frame >= sc.start_frame && frame <= sc.end_frame && ramp > 0) {
      const p = interpolate(
        frame,
        [sc.start_frame, sc.start_frame + ramp, sc.end_frame - ramp, sc.end_frame],
        [0, 1, 1, 0],
        { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
      );
      if (p > stageBlurPx / 12) {
        stageBlurPx = p * 12;
        stageBrightness = 1 - p * 0.56;
      }
    }
  }

  // Trilha sonora retrô/synthwave de fundo calibrada com fade-out nos últimos 18 frames
  const targetBgm = bgm_volume ?? 0.1;
  const bgmFadeStart = Math.max(0, durationInFrames - 18);
  const bgmVolume = interpolate(
    frame,
    [0, 8, bgmFadeStart, durationInFrames],
    [targetBgm * 0.5, targetBgm, targetBgm, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // Banner CTA inferior nos últimos 105 frames (3.5s) respeitando zona segura do app Shorts/TikTok
  const ctaDuration = Math.min(105, durationInFrames);
  const ctaStartFrame = Math.max(0, durationInFrames - ctaDuration);
  const hideCtaArrow = hide_cta_arrow ?? slot_type === 'tiktok_extra';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
        color: BEAR_PIXEL_COLORS.inkPrimary,
        overflow: 'hidden',
        fontFamily: "'Pixelify Sans', 'Pixelify Sans Local', sans-serif",
      }}
    >
      {/* Fontes Google Fonts (Latin + Latin-Extended) + Fallback local TTF embarcado */}
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Pixelify+Sans:wght@600;700&family=Silkscreen:wght@400;700&display=swap');

        @font-face {
          font-family: 'Silkscreen Local';
          src: url('${staticFile('fonts/Silkscreen-Regular.ttf')}') format('truetype');
          font-weight: 400;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Silkscreen Local';
          src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
          font-weight: 700;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Pixelify Sans Local';
          src: url('${staticFile('fonts/PixelifySans-SemiBold.ttf')}') format('truetype');
          font-weight: 600;
          font-style: normal;
          font-display: block;
        }
        @font-face {
          font-family: 'Pixelify Sans Local';
          src: url('${staticFile('fonts/PixelifySans-Bold.ttf')}') format('truetype');
          font-weight: 700;
          font-style: normal;
          font-display: block;
        }
      `}</style>

      {/* Locução Principal */}
      <Audio src={staticFile(audio_file)} volume={1.0} />

      {/* Música Instrumental Retrô/Synthwave Contínua */}
      <Audio
        src={staticFile(bgm_file || 'sfx/bgm_retro_synthwave.mp3')}
        volume={bgmVolume}
      />

      {/* SFX nas entradas de overlays (0.12) e transições de cenas de vídeo */}
      {scenes.map((sc, idx) => {
        const cleanOverlaySfx = (overlay_sfx || 'sfx/image_pop.wav').replace(/^\/+/, '');
        const cleanTransSfx = (transition_sfx || 'sfx/rank_transition.wav').replace(/^\/+/, '');
        if (sc.media_type === 'image') {
          return (
            <Sequence
              key={`sfx-img-${sc.id}-${idx}`}
              from={sc.start_frame}
              durationInFrames={Math.min(45, sc.end_frame - sc.start_frame)}
            >
              <Audio src={staticFile(cleanOverlaySfx)} volume={0.12} />
            </Sequence>
          );
        }
        if (idx > 0) {
          return (
            <Sequence
              key={`sfx-vid-${sc.id}-${idx}`}
              from={sc.start_frame}
              durationInFrames={Math.min(45, sc.end_frame - sc.start_frame)}
            >
              <Audio src={staticFile(cleanTransSfx)} volume={0.11} />
            </Sequence>
          );
        }
        return null;
      })}
      {(sfx_events || []).map((ev, idx) => {
        const cleanEvSfx = ev.src.replace(/^\/+/, '');
        return (
          <Sequence
            key={`short-sfx-${cleanEvSfx}-${ev.start_frame}-${idx}`}
            from={Math.max(0, ev.start_frame)}
            durationInFrames={Math.max(12, ev.duration_frames ?? 45)}
          >
            <Audio src={staticFile(cleanEvSfx)} volume={ev.volume ?? 0.12} />
          </Sequence>
        );
      })}

      {/* 1. FUNDO VERTICAL 9:16 DESFOCADO + MICRO-GRID + VINHETA OBSIDIAN */}
      <AbsoluteFill style={{ overflow: 'hidden' }}>
        {scenes.map((sc, idx) => {
          const dur = Math.max(1, sc.end_frame - sc.start_frame);
          const loopDur = Math.max(30, sc.background_clip_frames || dur);
          return (
            <Sequence
              key={`bg-${sc.id}-${idx}`}
              from={sc.start_frame}
              durationInFrames={dur}
            >
              <Loop durationInFrames={loopDur}>
                <OffthreadVideo
                  src={staticFile(sc.background_video)}
                  muted
                  style={{
                    width: 1080,
                    height: 1920,
                    objectFit: 'cover',
                    transform: 'scale(1.16)',
                    filter: 'blur(20px) brightness(0.48) saturate(1.16)',
                  }}
                />
              </Loop>
            </Sequence>
          );
        })}
        {/* Micro-grid técnico discreto + vinheta Obsidian focando o olhar no palco central */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.03) 1px, transparent 1px)',
            backgroundSize: '36px 36px',
            pointerEvents: 'none',
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'radial-gradient(ellipse 880px 560px at 540px 720px, rgba(232,111,36,0.12), transparent 72%), linear-gradient(180deg, rgba(9,12,17,0.78) 0%, rgba(9,12,17,0.22) 32%, rgba(9,12,17,0.20) 58%, rgba(9,12,17,0.84) 100%)',
            pointerEvents: 'none',
          }}
        />
      </AbsoluteFill>

      {/* 2. CABEÇALHO EDITORIAL BEAR PIXEL (Estilo Hubf2D1Tcnc + Silkscreen 7kdQ3B3jINc) */}
      <div
        style={{
          position: 'absolute',
          top: 108,
          left: STAGE_LEFT,
          width: STAGE_WIDTH,
          height: 244,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 14,
          opacity: hookSpring,
          transform: `translateY(${hookSlideY.toFixed(1)}px)`,
          zIndex: 30,
          pointerEvents: 'none',
        }}
      >
        {/* Pílula chanfrada com medalhão circular do mascote pixelado */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              width: 52,
              height: 52,
              borderRadius: '50%',
              backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
              border: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
              boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.surfaceElev}, 0 8px 20px rgba(0, 0, 0, 0.88)`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 2,
              flexShrink: 0,
            }}
          >
            <Img
              src={staticFile('branding/bear_mascot.png')}
              style={{
                width: 34,
                height: 34,
                imageRendering: 'pixelated',
                objectFit: 'contain',
              }}
            />
          </div>
          <div
            style={{
              marginLeft: -14,
              backgroundColor: 'rgba(13, 17, 23, 0.94)',
              clipPath:
                'polygon(10px 0%, 100% 0%, calc(100% - 10px) 100%, 0% 100%)',
              borderBottom: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
              padding: '8px 28px 8px 26px',
              boxShadow: '0 10px 26px rgba(0, 0, 0, 0.85)',
              display: 'flex',
              alignItems: 'center',
              gap: 10,
            }}
          >
            <span
              style={{
                fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
                fontWeight: 700,
                fontSize: 16,
                letterSpacing: '0.06em',
                color: BEAR_PIXEL_COLORS.inkPrimary,
              }}
            >
              BEAR PIXEL
            </span>
            <span
              style={{
                fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
                fontWeight: 700,
                fontSize: 16,
                color: BEAR_PIXEL_COLORS.orangeMaster,
              }}
            >
              /
            </span>
            <span
              style={{
                fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
                fontWeight: 400,
                fontSize: 14,
                letterSpacing: '0.05em',
                color: BEAR_PIXEL_COLORS.creamMascot,
              }}
            >
              ENGENHARIA RETRÔ
            </span>
          </div>
        </div>

        {/* Título Hook em destaque */}
        <h1
          style={{
            margin: 0,
            maxWidth: 940,
            textAlign: 'center',
            textWrap: 'balance',
            fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
            fontWeight: 700,
            fontSize: hookFontSize,
            lineHeight: 1.24,
            letterSpacing: '0.02em',
            color: BEAR_PIXEL_COLORS.inkPrimary,
            textShadow:
              '4px 4px 0px #000, -2px -2px 0px #000, 2px -2px 0px #000, -2px 2px 0px #000, 0 10px 26px rgba(0,0,0,0.88)',
          }}
        >
          {formattedHookTitle}
        </h1>

        {/* Traço pixelado bicolor do boné como divisor arquitetural */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 4,
          }}
        >
          <div
            style={{
              width: 56,
              height: 4,
              backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
            }}
          />
          <div
            style={{
              width: 24,
              height: 4,
              backgroundColor: BEAR_PIXEL_COLORS.creamMascot,
            }}
          />
          <div
            style={{
              width: 56,
              height: 4,
              backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
            }}
          />
        </div>
      </div>

      {/* 3. MÓDULO MONITOR HARDWARE (BARRA DE TELEMETRIA + PALCO 984x678) */}
      {/* 3A. Barra HUD superior acoplada ao palco */}
      <div
        style={{
          position: 'absolute',
          top: STAGE_TOP,
          left: STAGE_LEFT,
          width: STAGE_WIDTH,
          height: HUD_HEIGHT,
          backgroundColor: BEAR_PIXEL_COLORS.bgCanvas,
          border: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          borderBottom: `2px solid ${BEAR_PIXEL_COLORS.borderSubtle}`,
          boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.bgVoid}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 16px',
          boxSizing: 'border-box',
          zIndex: 25,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            minWidth: 0,
            maxWidth: 600,
          }}
        >
          <div
            style={{
              width: 9,
              height: 9,
              backgroundColor: activeSceneMeta.isAnimatedDiagram
                ? BEAR_PIXEL_COLORS.okSignal
                : BEAR_PIXEL_COLORS.orangeMaster,
              boxShadow: '2px 2px 0px #000',
              flexShrink: 0,
            }}
          />
          <span
            style={{
              fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
              fontWeight: 700,
              fontSize: 14,
              letterSpacing: '0.04em',
              color: BEAR_PIXEL_COLORS.inkPrimary,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {activeSceneMeta.hudTag}
          </span>
        </div>

        {/* Medidor segmentado por cena + contador */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 12,
            flexShrink: 0,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 3,
              width: 220,
            }}
          >
            {scenes.map((sc, idx) => {
              const segDur = Math.max(1, sc.end_frame - sc.start_frame);
              const segPct =
                idx < activeSceneIdx
                  ? 100
                  : idx > activeSceneIdx
                    ? 0
                    : Math.min(
                        100,
                        Math.max(0, ((frame - sc.start_frame) / segDur) * 100)
                      );
              return (
                <div
                  key={`seg-${idx}`}
                  style={{
                    flex: 1,
                    height: 7,
                    backgroundColor: BEAR_PIXEL_COLORS.surfaceHi,
                    overflow: 'hidden',
                  }}
                >
                  <div
                    style={{
                      width: `${segPct.toFixed(1)}%`,
                      height: '100%',
                      backgroundColor:
                        idx === activeSceneIdx
                          ? BEAR_PIXEL_COLORS.orangeMaster
                          : BEAR_PIXEL_COLORS.orangeCapTan,
                    }}
                  />
                </div>
              );
            })}
          </div>
          <span
            style={{
              fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
              fontWeight: 700,
              fontSize: 14,
              color: BEAR_PIXEL_COLORS.creamMascot,
            }}
          >
            {String(activeSceneIdx + 1).padStart(2, '0')}/
            {String(scenes.length).padStart(2, '0')}
          </span>
        </div>
      </div>

      {/* 3B. Viewport principal nítido (top: 412px, 984x678, borda 16-bit #E86F24) */}
      <div
        style={{
          position: 'absolute',
          top: STAGE_TOP + HUD_HEIGHT,
          left: STAGE_LEFT,
          width: STAGE_WIDTH,
          height: VIEWPORT_HEIGHT,
          backgroundColor: '#000000',
          border: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          borderTop: 'none',
          borderRadius: 0,
          boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.bgVoid}, 0 26px 56px rgba(0, 0, 0, 0.92)`,
          boxSizing: 'border-box',
          overflow: 'hidden',
          zIndex: 20,
        }}
      >
        {/* Camada base do palco: gameplay contínua com punch de corte + Ken Burns */}
        <AbsoluteFill
          style={{
            overflow: 'hidden',
            filter:
              stageBlurPx > 0.1
                ? `blur(${stageBlurPx.toFixed(1)}px) brightness(${stageBrightness.toFixed(3)})`
                : 'none',
            transform: stageBlurPx > 0.1 ? 'scale(1.04)' : 'scale(1)',
          }}
        >
          {scenes.map((sc, idx) => {
            const dur = Math.max(1, sc.end_frame - sc.start_frame);
            return (
              <Sequence
                key={`stage-${sc.id}-${idx}`}
                from={sc.start_frame}
                durationInFrames={dur}
              >
                <StageVideoClip
                  src={sc.background_video}
                  durationInFrames={dur}
                  clipFrames={sc.background_clip_frames}
                  punchOnEntry={idx > 0 && sc.media_type === 'video'}
                />
              </Sequence>
            );
          })}
        </AbsoluteFill>

        {/* Overlays técnicos (.mp4 HyperFrames limpos full-bleed / retratos em moldura arquival) */}
        {scenes.map((sc, idx) => {
          if (sc.media_type !== 'image') return null;
          const dur = Math.max(1, sc.end_frame - sc.start_frame);
          const meta = resolveSceneMeta(sc);
          return (
            <Sequence
              key={`ov-img-${sc.id}-${idx}`}
              from={sc.start_frame}
              durationInFrames={dur}
            >
              <FloatingImageCard
                src={sc.src}
                durationInFrames={dur}
                photoBadge={meta.photoBadge}
              />
            </Sequence>
          );
        })}
      </div>

      {/* 4. LEGENDAS DINÂMICAS PALAVRA-POR-PALAVRA (Coluna segura esquerda [68..928], >=152px livre à direita) */}
      <div
        style={{
          position: 'absolute',
          top: 1122,
          left: 68,
          width: 860,
          minHeight: 214,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 35,
          pointerEvents: 'none',
        }}
      >
        {activeChunk && (
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'center',
              alignItems: 'center',
              gap: '12px 14px',
              width: '100%',
            }}
          >
            {activeChunk.words.map((w, idx) => {
              const nextWord = activeChunk.words[idx + 1];
              const wordEnd = nextWord
                ? Math.min(w.end_frame, nextWord.start_frame - 1)
                : w.end_frame + 2;
              const isCurrent = frame >= w.start_frame && frame <= wordEnd;
              const isPast = frame > wordEnd;
              const wordColor = isCurrent
                ? BEAR_PIXEL_COLORS.bgVoid
                : isPast
                  ? BEAR_PIXEL_COLORS.inkPrimary
                  : '#B5C0D0';

              return (
                <span
                  key={`${w.word}-${w.start_frame}-${idx}`}
                  style={{
                    display: 'inline-block',
                    padding: '4px 12px',
                    fontFamily:
                      "'Pixelify Sans', 'Pixelify Sans Local', sans-serif",
                    fontWeight: 700,
                    fontSize: 42,
                    lineHeight: 1.24,
                    letterSpacing: '0.02em',
                    color: wordColor,
                    backgroundColor: isCurrent
                      ? BEAR_PIXEL_COLORS.orangeMaster
                      : 'transparent',
                    boxShadow: isCurrent
                      ? '0 0 0 2px #000, 5px 5px 0px #000'
                      : 'none',
                    transform: isCurrent ? 'scale(1.06)' : 'scale(1)',
                    transformOrigin: 'center center',
                    textShadow: isCurrent
                      ? 'none'
                      : '4px 4px 0px #000, -2px -2px 0px #000, 2px -2px 0px #000, -2px 2px 0px #000',
                  }}
                >
                  {w.word.toUpperCase()}
                </span>
              );
            })}
          </div>
        )}
      </div>

      {/* 5. CTA FINAL ESTILO ZANGADO/BEAR PIXEL NOS ÚLTIMOS 105 FRAMES (bottom: 292px) */}
      <Sequence from={ctaStartFrame} durationInFrames={ctaDuration}>
        <CtaBottomBanner ctaText={cta_text} hideArrow={hideCtaArrow} ctaSfx={cta_sfx} />
      </Sequence>

      {/* 6. CAMADA GLOBAL CRT: SCANLINES SUTIS (opacity: 0.03) */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          backgroundImage:
            'linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.35) 50%)',
          backgroundSize: '100% 4px',
          opacity: 0.03,
          zIndex: 80,
        }}
      />
    </AbsoluteFill>
  );
};

const CtaBottomBanner: React.FC<{ ctaText?: string; hideArrow?: boolean; ctaSfx?: string }> = ({
  ctaText,
  hideArrow = false,
  ctaSfx,
}) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: localFrame,
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });
  const ribbonSpring = spring({
    frame: Math.max(0, localFrame - 3),
    fps,
    config: BEAR_PIXEL_MOTION.enterSpring,
  });

  // Bounce suave e orgânico na seta apontando para o link relacionado do Shorts
  const arrowBobY = Math.sin(localFrame * 0.28) * 3.5;
  const arrowGlow = (Math.sin(localFrame * 0.28) + 1) * 0.5;
  const arrowColor =
    arrowGlow > 0.5
      ? BEAR_PIXEL_COLORS.orangeMaster
      : BEAR_PIXEL_COLORS.creamMascot;

  return (
    <div
      style={{
        position: 'absolute',
        bottom: 292,
        left: STAGE_LEFT,
        width: SAFE_COL_WIDTH,
        display: 'flex',
        alignItems: 'center',
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [18, 0]).toFixed(1)}px)`,
        zIndex: 40,
        pointerEvents: 'none',
      }}
    >
      <Audio src={staticFile((ctaSfx || 'sfx/tech_hud_beep.wav').replace(/^\/+/, ''))} volume={0.14} />

      {/* Medalhão circular característico estilo Hubf2D1Tcnc */}
      <div
        style={{
          width: 78,
          height: 78,
          borderRadius: '50%',
          backgroundColor: BEAR_PIXEL_COLORS.bgVoid,
          border: `3px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          boxShadow: `0 0 0 3px ${BEAR_PIXEL_COLORS.surfaceElev}, 0 14px 32px rgba(0, 0, 0, 0.92)`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
          zIndex: 2,
        }}
      >
        <Img
          src={staticFile('branding/bear_mascot.png')}
          style={{
            width: 50,
            height: 50,
            imageRendering: 'pixelated',
            objectFit: 'contain',
          }}
        />
      </div>

      {/* Faixa chanfrada Obsidian sobreposta ao medalhão */}
      <div
        style={{
          marginLeft: -22,
          flex: 1,
          backgroundColor: 'rgba(13, 17, 23, 0.96)',
          clipPath: 'polygon(0 0, 100% 0, calc(100% - 16px) 100%, 0 100%)',
          borderTop: `2px solid ${BEAR_PIXEL_COLORS.orangeCapTan}`,
          borderBottom: `4px solid ${BEAR_PIXEL_COLORS.orangeMaster}`,
          boxShadow: '0 18px 40px rgba(0, 0, 0, 0.9)',
          padding: hideArrow ? '18px 28px 18px 36px' : '18px 34px 18px 42px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: hideArrow ? 'center' : 'space-between',
          gap: 14,
          opacity: ribbonSpring,
          transform: `translateX(${interpolate(ribbonSpring, [0, 1], [-14, 0]).toFixed(1)}px)`,
        }}
      >
        <span
          style={{
            fontFamily: "'Silkscreen', 'Silkscreen Local', monospace",
            fontWeight: 700,
            fontSize: 21,
            lineHeight: 1.25,
            letterSpacing: '0.03em',
            textAlign: hideArrow ? 'center' : 'left',
            color: BEAR_PIXEL_COLORS.inkPrimary,
            textShadow: '3px 3px 0px #000',
          }}
        >
          {ctaText || 'VÍDEO COMPLETO NO LINK ABAIXO'}
        </span>
        {!hideArrow && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              transform: `translateY(${arrowBobY.toFixed(1)}px)`,
              flexShrink: 0,
            }}
          >
            <PixelArrowDownSVG color={arrowColor} />
          </div>
        )}
      </div>
    </div>
  );
};
