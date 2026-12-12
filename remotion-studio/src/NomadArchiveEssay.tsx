import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { WordTiming } from './FacelessShort';

export interface ChapterItem {
  code: string;
  title: string;
  subtitle: string;
  startFrame: number;
  durationInFrames: number;
}

export interface BRollClip {
  src: string;
  type: 'video' | 'image' | 'intro';
  layer?: 'background' | 'image_overlay' | 'rank_title' | 'caption_overlay' | 'breather' | 'intro_bumper' | 'cta_overlay' | 'channel_outro';
  startFrame: number;
  durationInFrames: number;
  motion: 'zoom-in' | 'zoom-out' | 'pan-right' | 'pan-left' | string;
  camera_effect?: 'zoom-in' | 'zoom-out' | 'pan-right' | 'pan-left' | string;
  media_type?: 'video' | 'image';
  caption_label?: string;
  caption_font?: 'VT323' | 'Press Start 2P';
  is_breather?: boolean;
  is_intro_bumper?: boolean;
  breather_title?: string;
  breather_subtitle?: string;
  tech_card?: string;
  filename?: string;
  search_query?: string;
  zoom_intensity?: number;
  transition?: string;
  motion_card?: boolean | string;
  highlight_text?: string;
  rank_number?: number;
  game_title?: string;
  chapter_title?: string;
  display_mode?: 'fullscreen' | 'archival_cutout' | 'pip_left' | 'pip_right' | 'legacy';
  console_label?: string;
  tilt_deg?: number;
  accent_color?: string;
  caption_style?: 'default' | 'stat_hero';
  sub_label?: string;
  loop?: boolean;
  playback_rate?: number;
  video_duration_sec?: number;
  start_offset_frames?: number;
  total_frames?: number;
}

export interface NomadArchiveProps {
  archiveId: string;
  channelTag: string;
  mainTitle: string;
  stoicQuote: string;
  quoteAuthor: string;
  accentColor: string;
  secondaryColor: string;
  audioFile?: string;
  backgroundVideo?: string;
  brollTimeline?: BRollClip[];
  chapters: ChapterItem[];
  captions: WordTiming[];
}

const BRollScene: React.FC<{ clip: BRollClip }> = ({ clip }) => {
  const frame = useCurrentFrame(); // Relativo ao início da Sequence deste clipe!
  const dur = Math.max(1, clip.durationInFrames);

  // Fade-in suave na troca de B-Roll (12 frames = 0.4s)
  const opacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Efeito Ken Burns cinematográfico
  let scale = 1.08;
  let tx = 0;
  let ty = 0;

  if (clip.motion === 'zoom-in') {
    scale = interpolate(frame, [0, dur], [1.0, 1.18], { extrapolateRight: 'clamp' });
  } else if (clip.motion === 'zoom-out') {
    scale = interpolate(frame, [0, dur], [1.18, 1.02], { extrapolateRight: 'clamp' });
  } else if (clip.motion === 'pan-right') {
    scale = 1.14;
    tx = interpolate(frame, [0, dur], [-45, 45], { extrapolateRight: 'clamp' });
  } else if (clip.motion === 'pan-left') {
    scale = 1.14;
    tx = interpolate(frame, [0, dur], [45, -45], { extrapolateRight: 'clamp' });
    ty = interpolate(frame, [0, dur], [-15, 15], { extrapolateRight: 'clamp' });
  }

  return (
    <AbsoluteFill style={{ opacity, overflow: 'hidden', backgroundColor: '#05070c' }}>
      <div
        style={{
          width: '100%',
          height: '100%',
          transform: `scale(${scale}) translate(${tx}px, ${ty}px)`,
          transformOrigin: 'center center',
        }}
      >
        {clip.type === 'video' ? (
          <OffthreadVideo
            src={staticFile(clip.src)}
            muted
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: 'contrast(1.15) saturate(0.8) brightness(0.55)',
            }}
          />
        ) : (
          <Img
            src={staticFile(clip.src)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: 'contrast(1.15) saturate(0.85) brightness(0.6)',
            }}
          />
        )}
      </div>
    </AbsoluteFill>
  );
};

const ScanlinesAndHUD: React.FC<{
  frame: number;
  fps: number;
  archiveId: string;
  channelTag: string;
  accentColor: string;
}> = ({ frame, fps, archiveId, channelTag, accentColor }) => {
  const totalSeconds = Math.floor(frame / fps);
  const mins = String(Math.floor(totalSeconds / 60)).padStart(2, '0');
  const secs = String(totalSeconds % 60).padStart(2, '0');
  const framesRem = String(frame % fps).padStart(2, '0');
  const recBlink = Math.floor(frame / 18) % 2 === 0;

  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      {/* VHS / CRT Scanline Overlay */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'repeating-linear-gradient(0deg, rgba(0,0,0,0.24) 0px, rgba(0,0,0,0.24) 2px, transparent 2px, transparent 4px)',
          opacity: 0.6,
        }}
      />

      {/* Vignette Dark Wasteland */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: 'radial-gradient(circle at 50% 50%, transparent 55%, rgba(0,0,0,0.85) 100%)',
        }}
      />

      {/* Corner Brackets HUD */}
      <div
        style={{
          position: 'absolute',
          inset: 42,
          border: '1px solid rgba(255, 255, 255, 0.12)',
        }}
      >
        <div
          style={{
            position: 'absolute',
            top: 20,
            left: 26,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            fontFamily: 'monospace',
            fontSize: 20,
            letterSpacing: 3,
            color: '#e2e8f0',
          }}
        >
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: accentColor,
              opacity: recBlink ? 1 : 0.2,
              boxShadow: `0 0 12px ${accentColor}`,
            }}
          />
          <span>REC // {archiveId}</span>
        </div>

        <div
          style={{
            position: 'absolute',
            top: 20,
            right: 26,
            fontFamily: 'monospace',
            fontSize: 20,
            letterSpacing: 3,
            color: '#94a3b8',
          }}
        >
          {channelTag}
        </div>

        <div
          style={{
            position: 'absolute',
            bottom: 20,
            left: 26,
            fontFamily: 'monospace',
            fontSize: 18,
            letterSpacing: 2,
            color: '#64748b',
          }}
        >
          STATUS: GEARLESS // NO SHORTCUTS // JUST INSTINCT
        </div>

        <div
          style={{
            position: 'absolute',
            bottom: 20,
            right: 26,
            fontFamily: 'monospace',
            fontSize: 20,
            letterSpacing: 3,
            color: accentColor,
          }}
        >
          TC 00:{mins}:{secs}:{framesRem}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const NomadArchiveEssay: React.FC<NomadArchiveProps> = ({
  archiveId,
  channelTag,
  mainTitle,
  stoicQuote,
  quoteAuthor,
  accentColor,
  secondaryColor,
  audioFile,
  backgroundVideo,
  brollTimeline,
  chapters,
  captions,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const currentTime = frame / fps;

  const CHUNK_SIZE = 6;
  const chunks: Array<{ words: WordTiming[]; start: number; end: number }> = [];
  for (let i = 0; i < captions.length; i += CHUNK_SIZE) {
    const slice = captions.slice(i, i + CHUNK_SIZE);
    chunks.push({
      words: slice,
      start: slice[0].start,
      end: slice[slice.length - 1].end,
    });
  }

  const activeChunk = chunks.find(
    (c) => currentTime >= c.start && currentTime <= c.end + 0.3
  );

  const progressWidth = interpolate(frame, [0, durationInFrames], [0, 100], {
    extrapolateRight: 'clamp',
  });

  const hasBRollList = Array.isArray(brollTimeline) && brollTimeline.length > 0;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#07080c',
        color: '#f8fafc',
        fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        overflow: 'hidden',
      }}
    >
      {/* 1. CAMADA DE FUNDO: Timeline de B-Roll (Vídeos + Imagens Ken Burns) */}
      {hasBRollList ? (
        brollTimeline.map((clip, index) => (
          <Sequence
            key={`${clip.src}-${index}`}
            from={clip.startFrame}
            durationInFrames={clip.durationInFrames}
          >
            <BRollScene clip={clip} />
          </Sequence>
        ))
      ) : backgroundVideo ? (
        <AbsoluteFill>
          <OffthreadVideo
            src={staticFile(backgroundVideo)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              filter: 'contrast(1.15) saturate(0.75) brightness(0.45)',
            }}
          />
        </AbsoluteFill>
      ) : (
        <AbsoluteFill
          style={{
            background: 'radial-gradient(circle at 50% 42%, #18121e 0%, #06070a 80%)',
          }}
        />
      )}

      {/* 2. Áudio de Narração */}
      {audioFile ? <Audio src={staticFile(audioFile)} /> : null}

      {/* 3. CENA DE ABERTURA: Título do Arquivo + Citação Estoica (Frames 0 a 90) */}
      <Sequence from={0} durationInFrames={90}>
        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 180px',
            backgroundColor: 'rgba(5, 7, 12, 0.55)',
          }}
        >
          {(() => {
            const enter = spring({ frame, fps, config: { damping: 15, stiffness: 100 } });
            const fadeOut = interpolate(frame, [72, 90], [1, 0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            return (
              <div style={{ opacity: fadeOut, textAlign: 'center', transform: `scale(${0.92 + 0.08 * enter})` }}>
                <div
                  style={{
                    fontFamily: 'monospace',
                    fontSize: 22,
                    color: accentColor,
                    letterSpacing: 6,
                    textTransform: 'uppercase',
                    marginBottom: 20,
                  }}
                >
                  [ VISUAL ARCHIVE // {archiveId} ]
                </div>
                <h1
                  style={{
                    fontSize: 84,
                    fontWeight: 900,
                    letterSpacing: -2,
                    textTransform: 'uppercase',
                    margin: 0,
                    lineHeight: 1.05,
                    textShadow: '0 12px 40px rgba(0,0,0,0.9)',
                  }}
                >
                  {mainTitle}
                </h1>
                <div
                  style={{
                    width: 140,
                    height: 4,
                    backgroundColor: accentColor,
                    margin: '34px auto',
                    boxShadow: `0 0 20px ${accentColor}`,
                  }}
                />
                <p
                  style={{
                    fontSize: 30,
                    fontStyle: 'italic',
                    color: '#cbd5e1',
                    maxWidth: 1100,
                    margin: '0 auto 14px',
                  }}
                >
                  "{stoicQuote}"
                </p>
                <span
                  style={{
                    fontFamily: 'monospace',
                    fontSize: 20,
                    color: secondaryColor,
                    letterSpacing: 3,
                  }}
                >
                  — {quoteAuthor}
                </span>
              </div>
            );
          })()}
        </AbsoluteFill>
      </Sequence>

      {/* 4. TRANSIÇÕES DE CAPÍTULO: Aparece como Card central nos primeiros 4.5s (135 frames)
          do Ato e depois vira um selo discreto no canto superior para deixar o B-Roll brilhar! */}
      {chapters.map((ch) => (
        <Sequence
          key={ch.code}
          from={ch.startFrame}
          durationInFrames={ch.durationInFrames}
        >
          {(() => {
            const localFrame = frame - ch.startFrame;
            const CARD_SHOW_FRAMES = 135; // 4.5 segundos de cartão de título de capítulo

            if (localFrame <= CARD_SHOW_FRAMES) {
              const cardIn = spring({
                frame: localFrame,
                fps,
                config: { damping: 14, stiffness: 115 },
              });
              const cardOut = interpolate(
                localFrame,
                [CARD_SHOW_FRAMES - 20, CARD_SHOW_FRAMES],
                [1, 0],
                { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
              );

              return (
                <AbsoluteFill
                  style={{
                    justifyContent: 'center',
                    alignItems: 'center',
                    padding: '0 160px',
                  }}
                >
                  <div
                    style={{
                      opacity: cardOut,
                      transform: `translateY(${(1 - cardIn) * 35}px)`,
                      width: '100%',
                      maxWidth: 1280,
                      background: 'rgba(8, 10, 16, 0.84)',
                      borderLeft: `6px solid ${accentColor}`,
                      borderTop: '1px solid rgba(255,255,255,0.14)',
                      borderRight: '1px solid rgba(255,255,255,0.14)',
                      borderBottom: '1px solid rgba(255,255,255,0.14)',
                      padding: '48px 64px',
                      boxShadow: '0 30px 80px rgba(0,0,0,0.85)',
                    }}
                  >
                    <div
                      style={{
                        fontFamily: 'monospace',
                        fontSize: 22,
                        color: accentColor,
                        letterSpacing: 5,
                        marginBottom: 12,
                      }}
                    >
                      {ch.code}
                    </div>
                    <h2
                      style={{
                        fontSize: 64,
                        fontWeight: 900,
                        margin: '0 0 14px 0',
                        textTransform: 'uppercase',
                        letterSpacing: -1,
                      }}
                    >
                      {ch.title}
                    </h2>
                    <p
                      style={{
                        fontSize: 28,
                        color: '#cbd5e1',
                        margin: 0,
                        lineHeight: 1.4,
                      }}
                    >
                      {ch.subtitle}
                    </p>
                  </div>
                </AbsoluteFill>
              );
            }

            // Após os 4.5s iniciais do Ato, mostra apenas uma etiqueta discreta no topo esquerdo
            // deixando 100% da imagem/vídeo B-Roll visível!
            const pillIn = interpolate(
              localFrame,
              [CARD_SHOW_FRAMES, CARD_SHOW_FRAMES + 15],
              [0, 1],
              { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
            );
            return (
              <div
                style={{
                  position: 'absolute',
                  top: 105,
                  left: 68,
                  opacity: pillIn,
                  background: 'rgba(8, 10, 16, 0.78)',
                  borderLeft: `4px solid ${accentColor}`,
                  padding: '10px 22px',
                  fontFamily: 'monospace',
                  fontSize: 18,
                  letterSpacing: 3,
                  color: '#e2e8f0',
                }}
              >
                {ch.code} — <span style={{ color: accentColor }}>{ch.title}</span>
              </div>
            );
          })()}
        </Sequence>
      ))}

      {/* 5. Legenda Cinematográfica Inferior */}
      <AbsoluteFill
        style={{
          justifyContent: 'flex-end',
          alignItems: 'center',
          paddingBottom: 105,
          paddingLeft: 140,
          paddingRight: 140,
        }}
      >
        {activeChunk && (
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'center',
              gap: '10px 16px',
              background: 'rgba(5, 7, 12, 0.88)',
              border: '1px solid rgba(255, 255, 255, 0.15)',
              padding: '18px 36px',
              borderRadius: 12,
              boxShadow: '0 12px 35px rgba(0,0,0,0.8)',
            }}
          >
            {activeChunk.words.map((w, idx) => {
              const isCurrent = currentTime >= w.start && currentTime <= w.end;
              return (
                <span
                  key={`${w.word}-${idx}`}
                  style={{
                    fontSize: 40,
                    fontWeight: isCurrent ? 800 : 600,
                    color: isCurrent ? accentColor : '#f1f5f9',
                    textShadow: isCurrent ? `0 0 18px ${accentColor}88` : 'none',
                  }}
                >
                  {w.word}
                </span>
              );
            })}
          </div>
        )}
      </AbsoluteFill>

      {/* 6. HUD Cyberpunk / VHS Scanlines */}
      <ScanlinesAndHUD
        frame={frame}
        fps={fps}
        archiveId={archiveId}
        channelTag={channelTag}
        accentColor={accentColor}
      />

      {/* 7. Barra de Progresso Minimalista */}
      <div
        style={{
          position: 'absolute',
          bottom: 42,
          left: 42,
          right: 42,
          height: 4,
          backgroundColor: 'rgba(255,255,255,0.08)',
        }}
      >
        <div
          style={{
            height: '100%',
            width: `${progressWidth}%`,
            backgroundColor: accentColor,
            boxShadow: `0 0 12px ${accentColor}`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
