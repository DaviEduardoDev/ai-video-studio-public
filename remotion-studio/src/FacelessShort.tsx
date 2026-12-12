import React from 'react';
import {
  AbsoluteFill,
  Audio,
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

export interface WordTiming {
  word: string;
  start: number; // em segundos
  end: number;   // em segundos
}

export interface FacelessShortProps {
  topicBadge: string;
  hookTitle: string;
  accentColor: string;
  audioFile?: string;        // ex.: 'voiceover.mp3' dentro de public/
  backgroundVideo?: string;  // ex.: 'bg.mp4' dentro de public/
  captions: WordTiming[];
}

export const FacelessShort: React.FC<FacelessShortProps> = ({
  topicBadge,
  hookTitle,
  accentColor,
  audioFile,
  backgroundVideo,
  captions,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const currentTime = frame / fps;

  // Animação de entrada do Hook no topo
  const hookSpring = spring({
    frame,
    fps,
    config: { damping: 13, stiffness: 120 },
  });

  // Agrupa palavras em blocos de 4 para exibir estilo TikTok / Hormozi
  const CHUNK_SIZE = 4;
  const chunks: Array<{ words: WordTiming[]; start: number; end: number }> = [];
  for (let i = 0; i < captions.length; i += CHUNK_SIZE) {
    const slice = captions.slice(i, i + CHUNK_SIZE);
    chunks.push({
      words: slice,
      start: slice[0].start,
      end: slice[slice.length - 1].end,
    });
  }

  const activeChunk =
    chunks.find((c) => currentTime >= c.start && currentTime <= c.end + 0.25) ||
    chunks.find((c) => currentTime < c.start);

  // Barra de progresso inferior
  const progressWidth = interpolate(frame, [0, durationInFrames], [0, 100], {
    extrapolateRight: 'clamp',
  });

  // Movimento contínuo do fundo (quando não há vídeo externo)
  const bgPulse = Math.sin(frame / 22) * 35;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#050814',
        fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        color: '#ffffff',
        overflow: 'hidden',
      }}
    >
      {/* 1. Vídeo de Fundo (B-Roll) ou Background Procedural Animado */}
      {backgroundVideo ? (
        <AbsoluteFill>
          <OffthreadVideo
            src={staticFile(backgroundVideo)}
            style={{ width: '100%', height: '100%', objectFit: 'cover', filter: 'brightness(0.45)' }}
          />
        </AbsoluteFill>
      ) : (
        <AbsoluteFill
          style={{
            background: 'radial-gradient(circle at 50% 30%, #1e1b4b 0%, #050814 75%)',
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: -120,
              backgroundImage: `
                linear-gradient(to right, rgba(56, 189, 248, 0.08) 1px, transparent 1px),
                linear-gradient(to bottom, rgba(56, 189, 248, 0.08) 1px, transparent 1px)
              `,
              backgroundSize: '64px 64px',
              transform: `translateY(${(frame * 1.8) % 64}px) perspective(500px) rotateX(28deg)`,
            }}
          />
          <div
            style={{
              position: 'absolute',
              width: 680,
              height: 680,
              borderRadius: '50%',
              background: accentColor,
              filter: 'blur(190px)',
              opacity: 0.22,
              top: 220 + bgPulse,
              left: 'calc(50% - 340px)',
            }}
          />
        </AbsoluteFill>
      )}

      {/* 2. Narração / Áudio (se fornecido em public/) */}
      {audioFile ? <Audio src={staticFile(audioFile)} /> : null}

      {/* 3. Topo: Badge + Hook Principal (Primeiros segundos) */}
      <AbsoluteFill
        style={{
          justifyContent: 'flex-start',
          alignItems: 'center',
          paddingTop: 150,
          paddingLeft: 64,
          paddingRight: 64,
        }}
      >
        <div
          style={{
            transform: `scale(${hookSpring})`,
            background: 'rgba(15, 23, 42, 0.85)',
            border: `2px solid ${accentColor}`,
            color: accentColor,
            padding: '12px 32px',
            borderRadius: 999,
            fontSize: 28,
            fontWeight: 800,
            letterSpacing: 2,
            textTransform: 'uppercase',
            marginBottom: 32,
            boxShadow: `0 0 35px ${accentColor}44`,
          }}
        >
          {topicBadge}
        </div>

        <h1
          style={{
            transform: `scale(${hookSpring})`,
            fontSize: 70,
            fontWeight: 900,
            textAlign: 'center',
            lineHeight: 1.15,
            margin: 0,
            textShadow: '0 10px 30px rgba(0,0,0,0.8)',
          }}
        >
          {hookTitle}
        </h1>
      </AbsoluteFill>

      {/* 4. Centro Visual: Ondas de Áudio Dinâmicas */}
      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: 'center',
          paddingTop: 120,
        }}
      >
        <div style={{ display: 'flex', gap: 14, alignItems: 'center', height: 140 }}>
          {Array.from({ length: 15 }).map((_, idx) => {
            const wave = Math.abs(Math.sin(frame * 0.22 + idx * 0.65));
            const barHeight = 28 + wave * 110;
            return (
              <div
                key={idx}
                style={{
                  width: 16,
                  height: barHeight,
                  borderRadius: 999,
                  background: `linear-gradient(180deg, #ffffff 0%, ${accentColor} 100%)`,
                  boxShadow: `0 0 20px ${accentColor}66`,
                }}
              />
            );
          })}
        </div>
      </AbsoluteFill>

      {/* 5. Legendas Dinâmicas Palavra por Palavra (Estilo TikTok / Reels / Hormozi) */}
      <AbsoluteFill
        style={{
          justifyContent: 'flex-end',
          alignItems: 'center',
          paddingBottom: 260,
          paddingLeft: 56,
          paddingRight: 56,
        }}
      >
        {activeChunk && (
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'center',
              gap: '16px 22px',
              background: 'rgba(9, 13, 22, 0.82)',
              border: '1px solid rgba(255,255,255,0.14)',
              padding: '32px 44px',
              borderRadius: 32,
              boxShadow: '0 24px 60px rgba(0,0,0,0.75)',
            }}
          >
            {activeChunk.words.map((w, i) => {
              const isCurrent = currentTime >= w.start && currentTime <= w.end;
              const isPast = currentTime > w.end;
              return (
                <span
                  key={`${w.word}-${i}`}
                  style={{
                    fontSize: 64,
                    fontWeight: 900,
                    textTransform: 'uppercase',
                    letterSpacing: -1,
                    color: isCurrent ? accentColor : isPast ? '#ffffff' : '#64748b',
                    transform: isCurrent ? 'scale(1.14)' : 'scale(1.0)',
                    textShadow: isCurrent ? `0 0 28px ${accentColor}88` : '0 4px 12px rgba(0,0,0,0.9)',
                    display: 'inline-block',
                  }}
                >
                  {w.word}
                </span>
              );
            })}
          </div>
        )}
      </AbsoluteFill>

      {/* 6. Barra de Progresso no Rodapé */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          height: 18,
          width: `${progressWidth}%`,
          background: accentColor,
          boxShadow: `0 0 25px ${accentColor}`,
        }}
      />
    </AbsoluteFill>
  );
};
