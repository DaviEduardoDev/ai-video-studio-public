import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  Freeze,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

/**
 * PROTÓTIPO VISUAL V2 — BEAR PIXEL
 * Aplicando a skill `bear-pixel-visual-direction`:
 * - Regra 85/15 (fim dos slides em tela preta genérica)
 * - Assinaturas fixas: selo RenkaiBR (topo esquerdo), título + mascote discreto (rodapé direito),
 *   paleta extraída do episódio (N. Sanity Jungle: Amarelo Wumpa + Verde Selva), impacto tipográfico pontual.
 *
 * Composições:
 * 1. CrashProtoGameAnnotation (240f / 8.0s): Padrão 3 — Gameplay vivo -> Freeze + Punch-in -> Anotação direta -> Gameplay retoma
 * 2. CrashProtoBlurCutout (240f / 8.0s): Padrão 2 — Gameplay vivo contínuo em blur -> Fotos físicas reais (Placa PS1 & Gavin/Rubin 1996)
 * 3. BearPixelV2StyleTest (480f / 16.0s): Reel combinado com BGM + SFX discretos para revisão
 */

const EPISODE_PALETTE = {
  wumpaYellow: '#FACC15',
  jungleGreen: '#4ADE80',
  crashOrange: '#FF6B1A',
  photoPaper: '#F7F3E8',
  inkDark: '#111418',
  inkPure: '#FFFFFF',
  pillBg: 'rgba(10, 15, 12, 0.74)',
} as const;

const FONT_CSS = `
@font-face {
  font-family: 'Silkscreen';
  src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
  font-weight: 700;
}
`;

const DISPLAY_SANS = '"Nimbus Sans", "Liberation Sans", "Noto Sans", sans-serif';
const BODY_SANS = '"Liberation Sans", "Noto Sans", "Helvetica Neue", Arial, sans-serif';

export interface BearPixelChannelOverlayProps {
  consoleLabel?: string;
  gameTitle?: string;
  accentColor?: string;
  secondaryColor?: string;
  labelsOpacity?: number;
}

/**
 * Assinatura Bear Pixel (RenkaiBR + Jiranha):
 * - Mascote pixelado Bear Pixel permanece fixo no canto inferior direito.
 * - Rótulos contextuais (topo esquerdo "CONSOLE • ANO" e rodapé direito "JOGO / PESSOA")
 *   aparecem suavemente apenas nas transições reais de contexto (`labelsOpacity`).
 */
export const BearPixelChannelOverlay: React.FC<BearPixelChannelOverlayProps> = ({
  consoleLabel = 'PLAYSTATION • 1996',
  gameTitle = 'CRASH BANDICOOT',
  accentColor = EPISODE_PALETTE.wumpaYellow,
  secondaryColor = EPISODE_PALETTE.jungleGreen,
  labelsOpacity = 1,
}) => {
  const clampedLabelOpacity = Math.max(0, Math.min(1, labelsOpacity));

  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      {/* Selo superior esquerdo estilo RenkaiBR */}
      {clampedLabelOpacity > 0.01 && (
        <div
          style={{
            position: 'absolute',
            top: 38,
            left: 46,
            display: 'flex',
            alignItems: 'center',
            backgroundColor: EPISODE_PALETTE.pillBg,
            borderLeft: `4px solid ${accentColor}`,
            padding: '10px 18px 10px 16px',
            borderRadius: '0 6px 6px 0',
            boxShadow: '0 8px 24px rgba(0,0,0,0.42)',
            opacity: clampedLabelOpacity,
          }}
        >
          <span
            style={{
              fontFamily: "'Silkscreen', monospace",
              fontSize: 17,
              fontWeight: 700,
              letterSpacing: '1.8px',
              color: EPISODE_PALETTE.inkPure,
              lineHeight: 1,
            }}
          >
            {consoleLabel}
          </span>
        </div>
      )}

      {/* Mascote fixo + Identificação contextual discreta do jogo/arquivo */}
      <div
        style={{
          position: 'absolute',
          bottom: 30,
          right: 42,
          display: 'flex',
          alignItems: 'center',
          gap: 14,
        }}
      >
        {clampedLabelOpacity > 0.01 && (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'flex-end',
              gap: 5,
              opacity: clampedLabelOpacity,
            }}
          >
            <span
              style={{
                fontFamily: "'Silkscreen', monospace",
                fontSize: 16,
                fontWeight: 700,
                letterSpacing: '1.5px',
                color: EPISODE_PALETTE.inkPure,
                textShadow: '3px 3px 0px rgba(0,0,0,0.92), 0 2px 10px rgba(0,0,0,0.95)',
                lineHeight: 1.1,
              }}
            >
              {gameTitle}
            </span>
            <div
              style={{
                width: 54,
                height: 3,
                backgroundColor: secondaryColor,
                borderRadius: 2,
                boxShadow: '0 2px 8px rgba(0,0,0,0.8)',
              }}
            />
          </div>
        )}

        <Img
          src={staticFile('bear_mascot.png')}
          style={{
            width: 68,
            height: 68,
            imageRendering: 'pixelated',
            opacity: 0.85,
            filter: 'drop-shadow(0 6px 14px rgba(0,0,0,0.75))',
          }}
        />
      </div>
    </AbsoluteFill>
  );
};

/**
 * CENA TESTE A (240f / 8.0s): Padrão 3 — Anotação Direta no Gameplay
 * Gameplay limpo -> Congela exatamente no frame 120 -> Zoom suave para destacar Crash ->
 * Anotação "532 TRIÂNGULOS" + recorte físico da malha original -> Descongela e segue correndo.
 */
export const CrashProtoGameAnnotation: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const videoSrc = staticFile('broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4');

  // Câmera dá punch-in entre os frames 54..72, sustenta até 170 e retorna até 186
  const camScale = interpolate(frame, [54, 72, 170, 186], [1, 1.26, 1.26, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const camX = interpolate(frame, [54, 72, 170, 186], [0, -155, -155, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const spotlightOpacity = interpolate(frame, [54, 68, 170, 184], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const textInOut = interpolate(frame, [58, 72, 168, 182], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const pointerProgress = interpolate(frame, [62, 82], [320, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const pointerFade = interpolate(frame, [60, 68, 168, 182], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const ringScale = spring({
    frame: frame - 56,
    fps,
    config: { damping: 16, stiffness: 180 },
  });

  const triangleCount = Math.round(
    interpolate(frame, [64, 94], [0, 532], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  const cutoutEnter = spring({
    frame: frame - 90,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const cutoutExit = interpolate(frame, [168, 182], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const cutoutOpacity = Math.min(1, Math.max(0, cutoutEnter)) * cutoutExit;
  const cutoutY = interpolate(cutoutEnter, [0, 1], [28, 0]);

  const textTranslateX = interpolate(frame, [58, 74], [26, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      <style>{FONT_CSS}</style>

      {/* Container com câmera dinâmica envolvendo o mesmo clipe contínuo */}
      <AbsoluteFill
        style={{
          transform: `translateX(${camX}px) scale(${camScale})`,
          transformOrigin: '48% 58%',
        }}
      >
        {/* 0..53: gameplay correndo até o frame 119 */}
        <Sequence from={0} durationInFrames={54}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={66}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>

        {/* 54..185: congela exatamente no frame 120 */}
        <Sequence from={54} durationInFrames={132}>
          <Freeze frame={0}>
            <OffthreadVideo
              src={videoSrc}
              startFrom={120}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
          </Freeze>
        </Sequence>

        {/* 186..239: continua correndo do frame 120 em diante */}
        <Sequence from={186} durationInFrames={54}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={120}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>
      </AbsoluteFill>

      {/* Vinheta-holofote orgânica: mantém Crash e selva iluminados à esquerda e cria contraste limpo à direita */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: spotlightOpacity,
          background:
            'radial-gradient(ellipse 42% 54% at 39% 57%, rgba(0,0,0,0) 28%, rgba(7,12,9,0.58) 72%, rgba(7,12,9,0.78) 100%)',
        }}
      />
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: spotlightOpacity,
          background:
            'linear-gradient(90deg, rgba(7,12,9,0) 36%, rgba(7,12,9,0.56) 56%, rgba(7,12,9,0.82) 100%)',
        }}
      />

      {/* Retículo fino no Crash + linha ponteira amarela Wumpa */}
      <svg
        width={1920}
        height={1080}
        viewBox="0 0 1920 1080"
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          opacity: pointerFade,
        }}
      >
        <g transform={`translate(765, 632) scale(${ringScale})`}>
          <circle
            cx={0}
            cy={0}
            r={168}
            fill="rgba(250, 204, 21, 0.05)"
            stroke={EPISODE_PALETTE.wumpaYellow}
            strokeWidth={3}
            strokeDasharray="12 8"
          />
          <circle cx={121} cy={-117} r={7} fill={EPISODE_PALETTE.wumpaYellow} />
        </g>

        <polyline
          points="886,515 955,435 1045,435"
          fill="none"
          stroke={EPISODE_PALETTE.wumpaYellow}
          strokeWidth={3.5}
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeDasharray={320}
          strokeDashoffset={pointerProgress}
        />
      </svg>

      {/* Tipografia de impacto direta sobre a cena (sem caixa/card opaco) */}
      <div
        style={{
          position: 'absolute',
          left: 1068,
          top: 232,
          width: 740,
          opacity: textInOut,
          transform: `translateX(${textTranslateX}px)`,
        }}
      >
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 17,
            fontWeight: 700,
            letterSpacing: '2px',
            color: EPISODE_PALETTE.jungleGreen,
            textShadow: '0 2px 10px rgba(0,0,0,0.9)',
            marginBottom: 12,
          }}
        >
          JASON RUBIN • MODELO REAL NO PS1
        </div>

        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 138,
            fontWeight: 900,
            letterSpacing: '-3px',
            lineHeight: 0.9,
            color: EPISODE_PALETTE.wumpaYellow,
            textShadow: '0 10px 30px rgba(0,0,0,0.85), 0 2px 4px rgba(0,0,0,0.95)',
          }}
        >
          {triangleCount}
        </div>

        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 46,
            fontWeight: 800,
            letterSpacing: '2px',
            color: EPISODE_PALETTE.inkPure,
            textShadow: '0 6px 18px rgba(0,0,0,0.85)',
            marginTop: 8,
          }}
        >
          TRIÂNGULOS
        </div>

        <div
          style={{
            fontFamily: BODY_SANS,
            fontSize: 25,
            fontWeight: 600,
            lineHeight: 1.32,
            color: EPISODE_PALETTE.photoPaper,
            textShadow: '0 3px 12px rgba(0,0,0,0.9)',
            marginTop: 14,
            maxWidth: 620,
          }}
        >
          Zero textura na pele — só cor nos vértices.
        </div>
      </div>

      {/* Pequeno recorte tátil de referência abaixo do número */}
      <div
        style={{
          position: 'absolute',
          left: 1072,
          top: 602,
          opacity: cutoutOpacity,
          transform: `translateY(${cutoutY}px) rotate(-2deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 266,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '7px 7px 34px 7px',
            borderRadius: 5,
            boxShadow: '0 22px 45px rgba(0,0,0,0.72), 0 4px 12px rgba(0,0,0,0.55)',
          }}
        >
          <div
            style={{
              width: 252,
              height: 196,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#1b1d21',
            }}
          >
            <Img
              src={staticFile('broll/crash_ps1/crash1_wireframe_model.jpg')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                objectPosition: '50% 42%',
                transform: 'scale(1.48)',
                transformOrigin: '50% 44%',
              }}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 12,
              bottom: 8,
              backgroundColor: EPISODE_PALETTE.wumpaYellow,
              color: EPISODE_PALETTE.inkDark,
              fontFamily: 'Silkscreen, monospace',
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: '0.8px',
              padding: '3px 8px',
              borderRadius: 3,
            }}
          >
            MALHA ORIGINAL • 30 FPS
          </div>
        </div>
      </div>

      <BearPixelChannelOverlay
        consoleLabel="PLAYSTATION • 1996"
        gameTitle="CRASH BANDICOOT"
        accentColor={EPISODE_PALETTE.wumpaYellow}
        secondaryColor={EPISODE_PALETTE.jungleGreen}
      />
    </AbsoluteFill>
  );
};

/**
 * CENA TESTE B (240f / 8.0s): Padrão 2 — Recortes Físicos sobre Gameplay Desfocado
 * Gameplay real contínuo ao fundo recebe blur suave (zero tela preta):
 * - Beat 1: Foto real da placa-mãe do PS1 com marca-texto nos chips de RAM + impacto "2 MB DE RAM".
 * - Beat 2: Foto polaroid/arquivo E3 1996 de Andy Gavin & Jason Rubin + impacto limpo.
 */
export const CrashProtoBlurCutout: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const videoSrc = staticFile('broll/crash_ps1/06_crash1_jungle_rollers_forward.mp4');

  // Gameplay entra nítido (0..28), desfoca (28..42), sustenta vivo até 204 e volta nítido (204..220)
  const bgBlur = interpolate(frame, [28, 42, 204, 220], [0, 14, 14, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const bgBrightness = interpolate(frame, [28, 42, 204, 220], [1, 0.54, 0.54, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const bgScale = interpolate(frame, [28, 42, 204, 220], [1, 1.07, 1.07, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Beat 1: Foto da placa PS1 (frames 36..126)
  const b1Spring = spring({
    frame: frame - 36,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const b1Exit = interpolate(frame, [116, 128], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const b1Opacity = Math.min(1, Math.max(0, b1Spring)) * b1Exit;
  const b1CardY = interpolate(b1Spring, [0, 1], [48, 0]);
  const b1ExitX = interpolate(frame, [116, 128], [0, -60], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const b1BarPct = interpolate(frame, [48, 86], [0, 6.2], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Beat 2: Foto E3 1996 Andy Gavin & Jason Rubin (frames 126..208)
  const b2Spring = spring({
    frame: frame - 126,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const b2Exit = interpolate(frame, [196, 208], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const b2Opacity = Math.min(1, Math.max(0, b2Spring)) * b2Exit;
  const b2CardY = interpolate(b2Spring, [0, 1], [48, 0]);
  const b2ExitX = interpolate(frame, [196, 208], [0, -50], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812' }}>
      <style>{FONT_CSS}</style>

      {/* Gameplay contínuo em movimento real durante todos os 240 frames */}
      <AbsoluteFill
        style={{
          transform: `scale(${bgScale})`,
          filter: `blur(${bgBlur}px) brightness(${bgBrightness}) saturate(1.12)`,
        }}
      >
        <OffthreadVideo
          src={videoSrc}
          startFrom={30}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />
      </AbsoluteFill>

      {/* BEAT 1: Foto física da placa PU-7 do PS1 com marca-texto nos chips RAM */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: b1Opacity,
        }}
      >
        {/* Recorte fotográfico esquerdo */}
        <div
          style={{
            position: 'absolute',
            left: 112,
            top: 188,
            width: 820,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: 11,
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.78), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translate(${b1ExitX}px, ${b1CardY}px) rotate(-1.6deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              position: 'relative',
              width: '100%',
              height: 610,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#111512',
            }}
          >
            {/* Imagem em proporção 1920:1700 (800 x 708) com zoom na metade inferior direita (chips IC106-IC109 2MB RAM) */}
            <div
              style={{
                position: 'relative',
                width: 798,
                height: 707,
                transform: 'scale(1.36)',
                transformOrigin: '94% 94%',
                marginTop: -97,
              }}
            >
              <Img
                src={staticFile('broll/crash_ps1/ps1_motherboard_scph1000.jpg')}
                style={{
                  width: '100%',
                  height: '100%',
                  display: 'block',
                  filter: 'contrast(1.08) brightness(0.92)',
                }}
              />

              {/* Marca-texto único sobre os 4 chips Samsung (IC106-IC109, coordenadas calibradas do PCB PU-7) */}
              <div
                style={{
                  position: 'absolute',
                  left: '71.88%',
                  top: '75.18%',
                  width: '24.48%',
                  height: '20.0%',
                  borderRadius: 4,
                  backgroundColor: 'rgba(250, 204, 21, 0.25)',
                  border: `3px solid ${EPISODE_PALETTE.wumpaYellow}`,
                  boxShadow: '0 0 24px rgba(250, 204, 21, 0.45)',
                }}
              />
            </div>

            {/* Etiqueta estilo fita adesiva no canto inferior esquerdo do recorte */}
            <div
              style={{
                position: 'absolute',
                left: 16,
                bottom: 16,
                backgroundColor: EPISODE_PALETTE.wumpaYellow,
                color: EPISODE_PALETTE.inkDark,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '1px',
                padding: '6px 12px',
                borderRadius: 4,
                boxShadow: '0 6px 16px rgba(0,0,0,0.45)',
              }}
            >
              PLACA REAL PS1 • 4 CHIPS DE RAM
            </div>
          </div>
        </div>

        {/* Texto de impacto limpo à direita sobre o gameplay desfocado */}
        <div
          style={{
            position: 'absolute',
            left: 1005,
            top: 295,
            width: 810,
            transform: `translateX(${b1ExitX * 0.6}px)`,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.jungleGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 14,
            }}
          >
            O TETO FÍSICO DO HARDWARE
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 96,
              fontWeight: 900,
              letterSpacing: '-2px',
              lineHeight: 0.95,
              color: EPISODE_PALETTE.wumpaYellow,
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            2 MB DE RAM
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 36,
              fontWeight: 700,
              lineHeight: 1.25,
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 4px 16px rgba(0,0,0,0.9)',
              marginTop: 18,
            }}
          >
            Para rodar uma fase de 32 MB.
          </div>

          {/* Barra visual enxuta (6,2% vs 100%) sem virar gráfico de dashboard */}
          <div style={{ marginTop: 34, width: 560 }}>
            <div
              style={{
                width: '100%',
                height: 14,
                borderRadius: 7,
                backgroundColor: 'rgba(255,255,255,0.22)',
                overflow: 'hidden',
                boxShadow: 'inset 0 2px 6px rgba(0,0,0,0.45)',
              }}
            >
              <div
                style={{
                  width: `${b1BarPct}%`,
                  minWidth: b1BarPct > 0.2 ? 12 : 0,
                  height: '100%',
                  backgroundColor: EPISODE_PALETTE.wumpaYellow,
                  borderRadius: 7,
                  boxShadow: '0 0 14px rgba(250, 204, 21, 0.8)',
                }}
              />
            </div>

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                marginTop: 10,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 14,
                fontWeight: 700,
                letterSpacing: '1px',
                textShadow: '0 2px 8px rgba(0,0,0,0.9)',
              }}
            >
              <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>6,2% CABE NA MEMÓRIA</span>
              <span style={{ color: 'rgba(255,255,255,0.78)' }}>1 FASE = 32 MB</span>
            </div>
          </div>
        </div>
      </AbsoluteFill>

      {/* BEAT 2: Foto histórica de 1996 (Andy Gavin & Jason Rubin) estilo arquivo físico */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: b2Opacity,
        }}
      >
        {/* Foto polaroid vertical com ambos inteiros e legenda impressa na base branca */}
        <div
          style={{
            position: 'absolute',
            left: 175,
            top: 112,
            width: 540,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '12px 12px 58px 12px',
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translate(${b2ExitX}px, ${b2CardY}px) rotate(1.5deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              width: 516,
              height: 730,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#19191c',
            }}
          >
            <Img
              src={staticFile('broll/crash_ps1/naughty_dog_gavin_rubin.jpg')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                objectPosition: '50% 10%',
              }}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 18,
              right: 18,
              bottom: 16,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              fontFamily: 'Silkscreen, monospace',
              fontSize: 15,
              fontWeight: 700,
              letterSpacing: '1.1px',
              color: EPISODE_PALETTE.inkDark,
            }}
          >
            <span>E3 1996 • NAUGHTY DOG</span>
            <span style={{ color: '#c2410c' }}>ARQUIVO REAL</span>
          </div>
        </div>

        {/* Texto de impacto à direita sobre gameplay em blur */}
        <div
          style={{
            position: 'absolute',
            left: 810,
            top: 325,
            width: 960,
            transform: `translateX(${b2ExitX * 0.6}px)`,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.jungleGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 16,
            }}
          >
            SEM CÓDIGO SECRETO DA SONY
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 72,
              fontWeight: 900,
              letterSpacing: '-1.5px',
              lineHeight: 1.03,
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 8px 26px rgba(0,0,0,0.88)',
            }}
          >
            JASON RUBIN &
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 72,
              fontWeight: 900,
              letterSpacing: '-1.5px',
              lineHeight: 1.03,
              color: EPISODE_PALETTE.wumpaYellow,
              textShadow: '0 8px 26px rgba(0,0,0,0.88)',
              marginBottom: 24,
            }}
          >
            ANDY GAVIN
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 32,
              fontWeight: 600,
              lineHeight: 1.36,
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 4px 16px rgba(0,0,0,0.92)',
              maxWidth: 840,
            }}
          >
            Ignoraram as bibliotecas oficiais e falaram direto com o silício do PlayStation.
          </div>
        </div>
      </AbsoluteFill>

      <BearPixelChannelOverlay
        consoleLabel="PLAYSTATION • 1996"
        gameTitle="CRASH BANDICOOT"
        accentColor={EPISODE_PALETTE.wumpaYellow}
        secondaryColor={EPISODE_PALETTE.jungleGreen}
      />
    </AbsoluteFill>
  );
};

/**
 * REEL COMBINADO DE REVISÃO (480f / 16.0s @ 30fps)
 * Junta Cena Teste A (0..240) + Cena Teste B (240..480) com BGM e SFX discretos.
 */
export const BearPixelV2StyleTest: React.FC = () => {
  const frame = useCurrentFrame();

  const bgmVolume = interpolate(frame, [0, 15, 455, 480], [0, 0.14, 0.14, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      <Sequence from={0} durationInFrames={240}>
        <CrashProtoGameAnnotation />
      </Sequence>

      <Sequence from={240} durationInFrames={240}>
        <CrashProtoBlurCutout />
      </Sequence>

      <Audio
        src={staticFile('music/crash_ps1/bgm_04_b4_vibrant_retro_pixel_groove.mp3')}
        volume={bgmVolume}
      />

      <Sequence from={54} durationInFrames={45}>
        <Audio
          src={staticFile('sfx/crash_ps1/sfx_crash_wumpa_collect.wav')}
          volume={0.28}
        />
      </Sequence>

      <Sequence from={276} durationInFrames={45}>
        <Audio
          src={staticFile('sfx/crash_ps1/sfx_ps1_lid_latch_snap.wav')}
          volume={0.28}
        />
      </Sequence>

      <Sequence from={366} durationInFrames={45}>
        <Audio
          src={staticFile('sfx/crash_ps1/sfx_crash_crystal_collect.wav')}
          volume={0.24}
        />
      </Sequence>
    </AbsoluteFill>
  );
};
