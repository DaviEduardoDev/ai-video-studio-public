import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { BEAR_PIXEL_COLORS } from './brandTokens';

/**
 * Protótipo do Novo Sistema Visual Documental — Bear Pixel
 * Substitui "dashboards cheios de cards/texto" por 3 dispositivos cinematográficos
 * inspirados em Digital Foundry, Vox e Ahoy:
 *   Beat 1 (0–3s): Macro real na PCB com camera tracking nos chips físicos (U1 + U2 = 64 MB)
 *   Beat 2 (3–6s): Varredura ao vivo de compressão FMV (RGB 30fps → YCbCr 1/2 brilho + 8x8) sobre vídeo real
 *   Beat 3 (6–9s): Recorte editorial de arquivo histórico (Game Developer set/2000) com marca-texto animado
 */

const FONT_CSS = `
@font-face {
  font-family: 'Silkscreen';
  src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
  font-weight: 700;
}
@font-face {
  font-family: 'PixelifySans';
  src: url('${staticFile('fonts/PixelifySans-Bold.ttf')}') format('truetype');
  font-weight: 700;
}
`;

/** Granulação sutil de filme documental (SVG determinístico sem Math.random) */
const SubtleFilmVignette: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: 'none' }}>
    <div
      style={{
        position: 'absolute',
        inset: 0,
        background:
          'radial-gradient(ellipse at 50% 48%, rgba(0,0,0,0) 52%, rgba(5,7,11,0.72) 100%)',
      }}
    />
  </AbsoluteFill>
);

/**
 * BEAT 1 (0.0s – 3.0s): PROVA REAL NA PLACA (Macro Hardware Camera)
 * Zero header, zero rodapé, zero parágrafos. Apenas a placa real NUS-04B-01,
 * câmera deslizando até os dois chips físicos de 32 MB e um único contador de escala.
 */
const Beat1HardwareMacro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Câmera macro suave: abre pegando a placa e entra nos dois Mask ROMs à direita
  const camScale = interpolate(frame, [0, 3 * fps], [1.06, 1.32], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const camX = interpolate(frame, [0, 3 * fps], [0, -145], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const camY = interpolate(frame, [0, 3 * fps], [18, 42], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  // Revelação sequencial: primeiro U2 (0.45s), depois U1 (1.05s)
  const u2Spring = spring({
    frame: frame - Math.round(0.45 * fps),
    fps,
    config: { damping: 18, stiffness: 190 },
  });
  const u1Spring = spring({
    frame: frame - Math.round(1.05 * fps),
    fps,
    config: { damping: 18, stiffness: 190 },
  });

  // Contador numérico limpo: 0 → 32 → 64 MB acompanhando os dois chips
  const mbValue = Math.round(
    interpolate(
      frame,
      [Math.round(0.45 * fps), Math.round(0.95 * fps), Math.round(1.05 * fps), Math.round(1.65 * fps)],
      [0, 32, 32, 64],
      {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
        easing: Easing.out(Easing.cubic),
      }
    )
  );

  // Barra física minimalista (64 MB = 5,3% de 1,2 GB)
  const ratioFill = interpolate(frame, [Math.round(1.25 * fps), Math.round(2.15 * fps)], [0, 5.3], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });

  const hudOpacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Saída limpa para corte no frame 90
  const fadeOut = interpolate(frame, [82, 90], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#06080d', opacity: fadeOut }}>
      {/* Camada de câmera travada na placa real (4032x3024 → 1920x1440 centralizado) */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          top: -180,
          width: 1920,
          height: 1440,
          transform: `translate(${camX}px, ${camY}px) scale(${camScale})`,
          transformOrigin: '62% 46%',
        }}
      >
        <Img
          src={staticFile('broll/re2_n64/re2_n64_cartridge_pcb.jpg')}
          style={{
            width: '100%',
            height: '100%',
            display: 'block',
            filter: 'contrast(1.12) brightness(0.76) saturate(0.92)',
          }}
        />

        {/* Spotlight sutil para destacar os dois chips Mask ROM */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'radial-gradient(ellipse 36% 34% at 66% 45%, rgba(232,111,36,0.06) 0%, rgba(5,7,11,0.58) 72%)',
          }}
        />

        {/* Anotações vetoriais travadas pixel-a-pixel sobre os chips reais U2 e U1 */}
        <svg
          width={1920}
          height={1440}
          viewBox="0 0 1920 1440"
          style={{ position: 'absolute', inset: 0, overflow: 'visible' }}
        >
          {/* Chip U2 (Mask ROM superior direito: x=1066..1582, y=342..564) */}
          <g style={{ opacity: u2Spring }}>
            <rect
              x={1066}
              y={342}
              width={516}
              height={222}
              rx={4}
              fill="rgba(232, 111, 36, 0.14)"
              stroke={BEAR_PIXEL_COLORS.orangeMaster}
              strokeWidth={4}
            />
            <polyline
              points="1582,420 1638,364 1764,364"
              fill="none"
              stroke={BEAR_PIXEL_COLORS.orangeMaster}
              strokeWidth={3}
            />
            <circle cx={1582} cy={420} r={6} fill={BEAR_PIXEL_COLORS.orangeMaster} />
            <text
              x={1646}
              y={350}
              fill={BEAR_PIXEL_COLORS.inkPure}
              fontFamily="Silkscreen, monospace"
              fontSize={24}
              fontWeight={700}
            >
              32 MB
            </text>
            <text
              x={1646}
              y={386}
              fill={BEAR_PIXEL_COLORS.creamMascot}
              fontFamily="Inter, system-ui, sans-serif"
              fontSize={16}
              fontWeight={700}
              letterSpacing="1.6"
            >
              ROM U2
            </text>
          </g>

          {/* Chip U1 (Mask ROM inferior direito: x=930..1468, y=676..900) */}
          <g style={{ opacity: u1Spring }}>
            <rect
              x={930}
              y={676}
              width={538}
              height={224}
              rx={4}
              fill="rgba(232, 111, 36, 0.14)"
              stroke={BEAR_PIXEL_COLORS.orangeMaster}
              strokeWidth={4}
            />
            <polyline
              points="1468,788 1534,848 1672,848"
              fill="none"
              stroke={BEAR_PIXEL_COLORS.orangeMaster}
              strokeWidth={3}
            />
            <circle cx={1468} cy={788} r={6} fill={BEAR_PIXEL_COLORS.orangeMaster} />
            <text
              x={1542}
              y={834}
              fill={BEAR_PIXEL_COLORS.inkPure}
              fontFamily="Silkscreen, monospace"
              fontSize={24}
              fontWeight={700}
            >
              32 MB
            </text>
            <text
              x={1542}
              y={870}
              fill={BEAR_PIXEL_COLORS.creamMascot}
              fontFamily="Inter, system-ui, sans-serif"
              fontSize={16}
              fontWeight={700}
              letterSpacing="1.6"
            >
              ROM U1
            </text>
          </g>
        </svg>
      </div>

      {/* Gradiente cinematográfico inferior-esquerdo (sem caixa/card!) */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(25deg, rgba(6,8,13,0.94) 0%, rgba(6,8,13,0.68) 28%, rgba(6,8,13,0.0) 58%)',
          pointerEvents: 'none',
        }}
      />

      {/* Leitura minimalista flutuante — 1 único número gigante + barra de proporção real */}
      <div
        style={{
          position: 'absolute',
          left: 88,
          bottom: 84,
          opacity: hudOpacity,
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
        }}
      >
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: '0.18em',
            color: BEAR_PIXEL_COLORS.creamMascot,
            textTransform: 'uppercase',
          }}
        >
          PLACA REAL • NUS-04B-01
        </div>
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 108,
            lineHeight: 0.92,
            color: BEAR_PIXEL_COLORS.inkPure,
            fontVariantNumeric: 'tabular-nums',
            textShadow: '0 8px 32px rgba(0,0,0,0.85)',
          }}
        >
          {mbValue} <span style={{ color: BEAR_PIXEL_COLORS.orangeMaster }}>MB</span>
        </div>

        {/* Régua física: 5,3% contra os 2 CDs de 1,2 GB */}
        <div style={{ width: 520, marginTop: 6 }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontSize: 16,
              fontWeight: 700,
              letterSpacing: '0.08em',
              color: BEAR_PIXEL_COLORS.inkMuted,
              marginBottom: 8,
            }}
          >
            <span style={{ color: BEAR_PIXEL_COLORS.orangeMaster }}>5,3% DO ESPAÇO</span>
            <span>2 CDS PS1 (1,2 GB)</span>
          </div>
          <div
            style={{
              height: 10,
              width: '100%',
              backgroundColor: 'rgba(255,255,255,0.14)',
              borderRadius: 2,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                height: '100%',
                width: `${ratioFill}%`,
                backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
                boxShadow: '0 0 18px rgba(232,111,36,0.9)',
              }}
            />
          </div>
        </div>
      </div>

      <SubtleFilmVignette />
    </AbsoluteFill>
  );
};

/**
 * BEAT 2 (3.0s – 6.0s): COMPRESSÃO FMV ACONTECENDO AO VIVO (Live Scanner Wipe)
 * Mostra a cena real da cutscene de RE2 passando ao vivo pela redução de cor/brilho YCbCr
 * e blocos 8x8 — o espectador VÊ a técnica acontecer sem ler uma única frase longa.
 */
const Beat2LiveCompressionWipe: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Varredura suave da esquerda até 68% da tela, expondo antes vs. depois ao vivo
  const wipePct = interpolate(frame, [Math.round(0.45 * fps), Math.round(2.15 * fps)], [0, 68], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const enterOpacity = interpolate(frame, [0, 8], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = interpolate(frame, [82, 90], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Simulação visual fiel da queda 30→15fps no indicador
  const isOddBeat = Math.floor(frame / 2) % 2 === 0;

  return (
    <AbsoluteFill style={{ backgroundColor: '#05070b', opacity: enterOpacity * fadeOut }}>
      {/* CAMADA BASE (DIREITA): Vídeo original brilhante — PS1 / Bruto 30 FPS */}
      <AbsoluteFill>
        <OffthreadVideo
          src={staticFile('broll/re2_n64/21_b3_re2_n64_birkin_train_explosion_fmv.mp4')}
          startFrom={115}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'brightness(1.22) saturate(1.25) contrast(1.08)',
          }}
        />
      </AbsoluteFill>

      {/* CAMADA VARRIDA (ESQUERDA): Resultado N64 (YCbCr + 1/2 brilho + grade 8x8) */}
      <AbsoluteFill
        style={{
          clipPath: `inset(0 ${100 - wipePct}% 0 0)`,
        }}
      >
        <OffthreadVideo
          src={staticFile('broll/re2_n64/21_b3_re2_n64_birkin_train_explosion_fmv.mp4')}
          startFrom={115}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'brightness(0.58) saturate(0.55) contrast(1.16) blur(1.2px)',
          }}
        />
        {/* Grade sutil de blocos 8x8 de compressão visível apenas no lado comprimido */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.06) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.06) 1px, transparent 1px)',
            backgroundSize: '24px 24px',
          }}
        />
      </AbsoluteFill>

      {/* Linha laser âmbar da varredura ao vivo */}
      {wipePct > 0.5 && (
        <div
          style={{
            position: 'absolute',
            top: 0,
            bottom: 0,
            left: `${wipePct}%`,
            width: 4,
            marginLeft: -2,
            backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
            boxShadow:
              '0 0 24px rgba(232,111,36,0.95), 0 0 60px rgba(232,111,36,0.45)',
          }}
        />
      )}

      {/* Sombreamento limpo nas bordas superior/inferior para leitura instantânea */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(5,7,11,0.72) 0%, rgba(5,7,11,0) 24%, rgba(5,7,11,0) 76%, rgba(5,7,11,0.82) 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Tag minimalista DIREITA (Vídeo Bruto) */}
      <div
        style={{
          position: 'absolute',
          top: 64,
          right: 78,
          textAlign: 'right',
          opacity: interpolate(wipePct, [58, 68], [1, 0.85], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
        }}
      >
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: '0.18em',
            color: BEAR_PIXEL_COLORS.inkMuted,
          }}
        >
          VÍDEO BRUTO • 30 FPS
        </div>
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 54,
            color: BEAR_PIXEL_COLORS.inkPure,
            textShadow: '0 4px 20px rgba(0,0,0,0.9)',
          }}
        >
          4,15 GB
        </div>
      </div>

      {/* Tag minimalista ESQUERDA (Saída N64 — surge conforme o scanner abre) */}
      <div
        style={{
          position: 'absolute',
          top: 64,
          left: 78,
          opacity: interpolate(wipePct, [12, 26], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
        }}
      >
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: '0.18em',
            color: BEAR_PIXEL_COLORS.orangeMaster,
          }}
        >
          CODEC N64 • YCbCr
        </div>
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 54,
            color: BEAR_PIXEL_COLORS.creamMascot,
            textShadow: '0 4px 20px rgba(0,0,0,0.9)',
          }}
        >
          15 FPS • 1/2 BRILHO
        </div>
      </div>

      {/* Micro-indicador de cadência no rodapé esquerdo (sem bloco/card) */}
      <div
        style={{
          position: 'absolute',
          bottom: 58,
          left: 78,
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          opacity: interpolate(wipePct, [18, 34], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
        }}
      >
        <div
          style={{
            width: 10,
            height: 10,
            borderRadius: '50%',
            backgroundColor: isOddBeat ? BEAR_PIXEL_COLORS.orangeMaster : 'rgba(232,111,36,0.3)',
          }}
        />
        <span
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: '0.16em',
            color: BEAR_PIXEL_COLORS.inkPrimary,
            textShadow: '0 2px 10px rgba(0,0,0,0.9)',
          }}
        >
          INTERPOLAÇÃO EM TEMPO REAL • SEM CHIP DE VÍDEO
        </span>
      </div>
    </AbsoluteFill>
  );
};

/**
 * BEAT 3 (6.0s – 9.0s): ARQUIVO HISTÓRICO VIVO (Estilo Vox / Ahoy)
 * Página real da Game Developer Magazine (set/2000) com profundidade de mesa editorial,
 * movimento lento de câmera e marca-texto âmbar grifando o título original.
 */
const Beat3ArchivalPrint: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enterOpacity = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Câmera desliza e aproxima do título "Mission: Compressible"
  const pageScale = interpolate(frame, [0, 3 * fps], [1.02, 1.24], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const pageY = interpolate(frame, [0, 3 * fps], [80, 165], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const pageRotate = interpolate(frame, [0, 3 * fps], [-2.2, -0.4], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  // Marca-texto âmbar riscando "Mission: Compressible" e "todd meynink"
  const hlAuthor = interpolate(frame, [Math.round(0.55 * fps), Math.round(1.05 * fps)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const hlTitle = interpolate(frame, [Math.round(0.95 * fps), Math.round(1.65 * fps)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });

  const stampSpring = spring({
    frame: frame - Math.round(1.15 * fps),
    fps,
    config: { damping: 18, stiffness: 170 },
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#090b10',
        opacity: enterOpacity,
        overflow: 'hidden',
      }}
    >
      {/* Luz quente de luminária de bancada editorial */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 62% 72% at 38% 42%, rgba(232,111,36,0.14) 0%, rgba(12,16,24,0.88) 65%, rgba(6,8,12,1) 100%)',
        }}
      />

      {/* Textura discreta de mesa de arquivo */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage:
            'radial-gradient(rgba(255,255,255,0.035) 1px, transparent 1px)',
          backgroundSize: '28px 28px',
        }}
      />

      {/* Página real da revista (1200x1632 → 824x1120 mantendo aspect ratio exato) */}
      <div
        style={{
          position: 'absolute',
          left: 110,
          top: -20,
          width: 824,
          height: 1120,
          transform: `translateY(${pageY}px) scale(${pageScale}) rotate(${pageRotate}deg)`,
          transformOrigin: '50% 24%',
          boxShadow: '0 40px 90px rgba(0,0,0,0.85), 0 0 0 1px rgba(255,255,255,0.08)',
          borderRadius: 3,
          overflow: 'hidden',
        }}
      >
        <Img
          src={staticFile('broll/re2_n64/gdm_sept2000_todd_meynink_article.jpg')}
          style={{
            width: '100%',
            height: '100%',
            display: 'block',
            filter: 'contrast(1.06)',
          }}
        />

        {/* Marca-texto âmbar sobre "todd meynink" */}
        <div
          style={{
            position: 'absolute',
            left: '44.5%',
            top: '4.1%',
            width: '27.5%',
            height: '2.9%',
            backgroundColor: 'rgba(232, 111, 36, 0.45)',
            transformOrigin: 'left center',
            transform: `scaleX(${hlAuthor})`,
            mixBlendMode: 'screen',
            borderRadius: 2,
          }}
        />

        {/* Sublinhado âmbar limpo sob "Mission: Compressible" (livre da perna do 'p') */}
        <div
          style={{
            position: 'absolute',
            left: '6%',
            top: '21.3%',
            width: '88%',
            height: '0.85%',
            backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
            transformOrigin: 'left center',
            transform: `scaleX(${hlTitle})`,
            boxShadow: '0 0 18px rgba(232,111,36,0.9)',
          }}
        />
      </div>

      {/* Carimbo documental minimalista na direita — só 3 linhas curtas, zero card */}
      <div
        style={{
          position: 'absolute',
          right: 110,
          top: '50%',
          width: 640,
          transform: `translateY(${interpolate(stampSpring, [0, 1], [-24, -50])}%)`,
          opacity: stampSpring,
          display: 'flex',
          flexDirection: 'column',
          gap: 18,
        }}
      >
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: '0.22em',
            color: BEAR_PIXEL_COLORS.orangeMaster,
            textTransform: 'uppercase',
          }}
        >
          GAME DEVELOPER • SET 2000
        </div>
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 64,
            lineHeight: 1.04,
            color: BEAR_PIXEL_COLORS.inkPure,
            textShadow: '0 6px 28px rgba(0,0,0,0.85)',
          }}
        >
          27.000 QUADROS
        </div>
        <div
          style={{
            width: 120,
            height: 4,
            backgroundColor: BEAR_PIXEL_COLORS.orangeMaster,
          }}
        />
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            fontSize: 28,
            fontWeight: 600,
            color: BEAR_PIXEL_COLORS.creamMascot,
            letterSpacing: '0.02em',
          }}
        >
          Todd Meynink • Angel Studios
        </div>
      </div>

      <SubtleFilmVignette />
    </AbsoluteFill>
  );
};

export const BearPixelDocPrototype: React.FC = () => {
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: '#05070b' }}>
      <style>{FONT_CSS}</style>

      {/* Cama sonora documental discreta + SFX táteis nos 3 beats */}
      <Audio
        src={staticFile('music/re2_n64/bgm_03_b3_fmv_tension_escalation.mp3')}
        volume={(f) =>
          interpolate(f, [0, 18, 248, 270], [0, 0.2, 0.2, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />
      <Sequence from={0} durationInFrames={45}>
        <Audio src={staticFile('sfx/re2_n64/sfx_n64_cartridge_insert.wav')} volume={0.42} />
      </Sequence>
      <Sequence from={3 * fps} durationInFrames={60}>
        <Audio src={staticFile('sfx/re2_n64/sfx_re2_compression_scan.wav')} volume={0.4} />
      </Sequence>
      <Sequence from={6 * fps} durationInFrames={45}>
        <Audio src={staticFile('sfx/re2_n64/sfx_re2_typewriter_hit.wav')} volume={0.44} />
      </Sequence>

      <Sequence from={0} durationInFrames={3 * fps}>
        <Beat1HardwareMacro />
      </Sequence>
      <Sequence from={3 * fps} durationInFrames={3 * fps}>
        <Beat2LiveCompressionWipe />
      </Sequence>
      <Sequence from={6 * fps} durationInFrames={3 * fps}>
        <Beat3ArchivalPrint />
      </Sequence>
    </AbsoluteFill>
  );
};
