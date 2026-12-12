import React from 'react';
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
  Sequence,
} from 'remotion';

export interface ShowcaseProps {
  title: string;
  subtitle: string;
  accentColor: string;
  stats: Array<{ label: string; value: string }>;
}

const BackgroundGrid: React.FC<{ frame: number; accentColor: string }> = ({
  frame,
  accentColor,
}) => {
  const offset = (frame * 1.2) % 60;
  return (
    <AbsoluteFill
      style={{
        background: 'radial-gradient(circle at 50% 35%, #111827 0%, #030712 85%)',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: -100,
          backgroundImage: `
            linear-gradient(to right, rgba(56, 189, 248, 0.07) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(56, 189, 248, 0.07) 1px, transparent 1px)
          `,
          backgroundSize: '60px 60px',
          transform: `translateY(${offset}px) perspective(600px) rotateX(25deg)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 700,
          height: 700,
          borderRadius: '50%',
          background: accentColor,
          filter: 'blur(180px)',
          opacity: 0.16,
          top: -150,
          left: 'calc(50% - 350px)',
        }}
      />
    </AbsoluteFill>
  );
};

export const ShowcaseVideo: React.FC<ShowcaseProps> = ({
  title,
  subtitle,
  accentColor,
  stats,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const titleScale = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 110 },
  });

  const subtitleOpacity = interpolate(frame, [18, 40], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const subtitleY = interpolate(frame, [18, 40], [30, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const exitOpacity = interpolate(
    frame,
    [durationInFrames - 20, durationInFrames],
    [1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  return (
    <AbsoluteFill
      style={{
        fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        color: '#f8fafc',
        opacity: exitOpacity,
      }}
    >
      <BackgroundGrid frame={frame} accentColor={accentColor} />

      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: 'center',
          padding: 96,
        }}
      >
        {/* Badge */}
        <div
          style={{
            transform: `scale(${titleScale})`,
            padding: '10px 26px',
            borderRadius: 999,
            border: `1px solid ${accentColor}66`,
            background: 'rgba(15, 23, 42, 0.75)',
            color: accentColor,
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: 2,
            textTransform: 'uppercase',
            marginBottom: 28,
          }}
        >
          Estúdio de Animação Programática
        </div>

        {/* Main Title */}
        <h1
          style={{
            transform: `scale(${titleScale})`,
            fontSize: 92,
            fontWeight: 900,
            margin: 0,
            textAlign: 'center',
            letterSpacing: -2,
            background: `linear-gradient(135deg, #ffffff 30%, ${accentColor} 100%)`,
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
          }}
        >
          {title}
        </h1>

        {/* Subtitle */}
        <p
          style={{
            opacity: subtitleOpacity,
            transform: `translateY(${subtitleY}px)`,
            fontSize: 34,
            color: '#94a3b8',
            marginTop: 22,
            marginBottom: 68,
            fontWeight: 500,
          }}
        >
          {subtitle}
        </p>

        {/* Animated Stat Cards */}
        <Sequence from={35}>
          <div
            style={{
              display: 'flex',
              gap: 36,
              justifyContent: 'center',
              width: '100%',
              maxWidth: 1400,
            }}
          >
            {stats.map((stat, i) => {
              const cardSpring = spring({
                frame: frame - 35 - i * 10,
                fps,
                config: { damping: 13, stiffness: 120 },
              });
              return (
                <div
                  key={stat.label}
                  style={{
                    flex: 1,
                    transform: `scale(${cardSpring}) translateY(${(1 - cardSpring) * 40}px)`,
                    opacity: cardSpring,
                    background: 'rgba(15, 23, 42, 0.85)',
                    border: '1px solid rgba(148, 163, 184, 0.2)',
                    borderRadius: 24,
                    padding: '38px 32px',
                    textAlign: 'center',
                    boxShadow: '0 20px 50px rgba(0, 0, 0, 0.45)',
                  }}
                >
                  <div
                    style={{
                      fontSize: 56,
                      fontWeight: 800,
                      color: accentColor,
                      marginBottom: 12,
                    }}
                  >
                    {stat.value}
                  </div>
                  <div
                    style={{
                      fontSize: 24,
                      color: '#cbd5e1',
                      fontWeight: 600,
                    }}
                  >
                    {stat.label}
                  </div>
                </div>
              );
            })}
          </div>
        </Sequence>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
