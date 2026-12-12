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
import { BearPixelChannelOverlay } from './BearPixelVisualV2Test';

/**
 * Coleção V2 de 6 intervenções visuais documentais para o Episódio 04 (Resident Evil 2 N64).
 * Espelho direto do padrão `CrashDocVisuals.tsx` + skill `bear-pixel-visual-direction`:
 * - ZERO fundos pretos vazios genéricos — toda cena tem gameplay vivo ou gameplay em blur ao fundo.
 * - Paleta do Episódio RE2 N64: Vermelho Alerta (#EF4444), Fósforo Hospitalar (#86EFAC), Papel (#F7F3E8).
 * - Tipografia uniforme do canal: Display Sans ('Pixelify Sans') para números/títulos de impacto +
 *   Silkscreen apenas em micro-etiquetas e Body Sans limpa para linha de contexto única.
 * - Todas as 6 cenas individuais têm exatamente 195 frames (6.5s @ 30fps), SEM <Audio> e SEM overlay
 *   próprio do canal (pois `BearPixelRE2` já renderiza `<BearPixelChannelOverlay />` global em zIndex 70).
 * - Apenas `RE2DocVisualsAll` (1170f) inclui `<BearPixelChannelOverlay />`, BGM e SFX para revisão.
 */

const EPISODE_PALETTE = {
  alertRed: '#EF4444',
  alertRedDark: '#DC2626',
  phosphorGreen: '#86EFAC',
  amberCaution: '#FBBF24',
  photoPaper: '#F7F3E8',
  inkDark: '#111418',
  inkPure: '#FFFFFF',
  terminalBg: '#121815',
  backdropNight: '#120C0E',
} as const;

const DISPLAY_SANS = "'Pixelify Sans', 'Silkscreen', monospace";
const BODY_SANS = '"Liberation Sans", "Noto Sans", "Helvetica Neue", Arial, sans-serif';

const FONT_CSS = `
@font-face {
  font-family: 'Silkscreen';
  src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
  font-weight: 400 900;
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
`;

/**
 * Fundo padrão V2 com gameplay real contínuo de RE2 em desfoque atmosférico (nunca tela preta).
 */
const BlurredGameplayBackdrop: React.FC<{
  videoPath: string;
  startFrom?: number;
  brightness?: number;
  blurPx?: number;
}> = ({ videoPath, startFrom = 30, brightness = 0.68, blurPx = 12 }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight, overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          transform: 'scale(1.07)',
          filter: `blur(${blurPx}px) brightness(${brightness}) saturate(1.16)`,
        }}
      >
        <OffthreadVideo
          src={staticFile(videoPath)}
          startFrom={startFrom}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse at 50% 48%, rgba(0,0,0,0) 42%, rgba(12,6,8,0.44) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};

/**
 * CENA 1 (6.5s / 195f): RECORTES SOBRE BLUR -> hf_diagram_re2_storage_ratio.mp4
 * Foto real da PCB do cartucho (NUS-04B-01) em moldura off-white com marca-texto nos dois
 * chips Mask ROM de 32 MB (U2 e U1) sobre gameplay da delegacia em desfoque + barra 5,3%.
 */
export const RE2StorageMacro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: frame - 8,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;
  const cardY = interpolate(enter, [0, 1], [38, 0]);

  const u2Pulse = interpolate(frame, [24, 46], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const u1Pulse = interpolate(frame, [42, 66], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const mbValue = Math.round(
    interpolate(frame, [22, 46, 52, 76], [0, 32, 32, 64], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  const barPct = interpolate(frame, [30, 82], [0, 5.3], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/re2_n64/06_b1_re2_n64_rpd_main_hall_arrival.mp4"
        startFrom={30}
        brightness={0.72}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Cartão fotográfico esquerdo com placa real NUS-04B-01 */}
        <div
          style={{
            position: 'absolute',
            left: 108,
            top: 185,
            width: 820,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: 11,
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.6deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              position: 'relative',
              width: '100%',
              height: 598,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#161113',
            }}
          >
            <div
              style={{
                position: 'relative',
                width: 798,
                height: 598,
                transform: 'scale(1.18)',
                transformOrigin: '80% 44%',
              }}
            >
              <Img
                src={staticFile('broll/re2_n64/re2_n64_cartridge_pcb.jpg')}
                style={{
                  width: '100%',
                  height: '100%',
                  display: 'block',
                  filter: 'contrast(1.08) brightness(0.90)',
                }}
              />

              {/* Marca-texto nos 2 Mask ROMs U2 e U1 (32 + 32 = 64 MB) */}
              <div
                style={{
                  position: 'absolute',
                  left: '55.0%',
                  top: '23.4%',
                  width: '27.6%',
                  height: '17.6%',
                  borderRadius: 4,
                  opacity: u2Pulse,
                  backgroundColor: 'rgba(239, 68, 68, 0.25)',
                  border: `3px solid ${EPISODE_PALETTE.alertRed}`,
                  boxShadow: '0 0 24px rgba(239, 68, 68, 0.5)',
                }}
              >
                <span
                  style={{
                    position: 'absolute',
                    right: 6,
                    top: -22,
                    backgroundColor: EPISODE_PALETTE.alertRed,
                    color: EPISODE_PALETTE.inkPure,
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 12,
                    fontWeight: 700,
                    padding: '2px 7px',
                    borderRadius: 3,
                  }}
                >
                  ROM U2 • 32 MB
                </span>
              </div>

              <div
                style={{
                  position: 'absolute',
                  left: '48.0%',
                  top: '47.0%',
                  width: '28.2%',
                  height: '18.2%',
                  borderRadius: 4,
                  opacity: u1Pulse,
                  backgroundColor: 'rgba(239, 68, 68, 0.25)',
                  border: `3px solid ${EPISODE_PALETTE.alertRed}`,
                  boxShadow: '0 0 24px rgba(239, 68, 68, 0.5)',
                }}
              >
                <span
                  style={{
                    position: 'absolute',
                    right: 6,
                    bottom: -22,
                    backgroundColor: EPISODE_PALETTE.alertRed,
                    color: EPISODE_PALETTE.inkPure,
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 12,
                    fontWeight: 700,
                    padding: '2px 7px',
                    borderRadius: 3,
                  }}
                >
                  ROM U1 • 32 MB
                </span>
              </div>
            </div>

            <div
              style={{
                position: 'absolute',
                left: 16,
                bottom: 16,
                backgroundColor: EPISODE_PALETTE.alertRed,
                color: EPISODE_PALETTE.inkPure,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '1px',
                padding: '6px 12px',
                borderRadius: 4,
                boxShadow: '0 6px 16px rgba(0,0,0,0.45)',
              }}
            >
              PLACA REAL NUS-04B-01 • 2× 32 MB
            </div>
          </div>
        </div>

        {/* Tipografia de impacto à direita sobre o gameplay em blur */}
        <div
          style={{
            position: 'absolute',
            left: 1000,
            top: 278,
            width: 810,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.phosphorGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 14,
            }}
          >
            APENAS 3 CARTUCHOS DE 64 MB NO N64
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 96,
              fontWeight: 700,
              lineHeight: 0.96,
              color: EPISODE_PALETTE.alertRed,
              fontVariantNumeric: 'tabular-nums',
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            {mbValue} MB
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 34,
              fontWeight: 700,
              lineHeight: 1.28,
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 4px 16px rgba(0,0,0,0.9)',
              marginTop: 18,
            }}
          >
            Para caber 2 CDs inteiros de PlayStation (1,2 GB).
          </div>

          <div style={{ marginTop: 34, width: 580 }}>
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
                  width: `${barPct}%`,
                  minWidth: barPct > 0.2 ? 14 : 0,
                  height: '100%',
                  backgroundColor: EPISODE_PALETTE.alertRed,
                  borderRadius: 7,
                  boxShadow: '0 0 14px rgba(239, 68, 68, 0.85)',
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
                textShadow: '0 2px 8px rgba(0,0,0,0.95)',
              }}
            >
              <span style={{ color: EPISODE_PALETTE.alertRed }}>5,3% DO ESPAÇO</span>
              <span style={{ color: 'rgba(255,255,255,0.82)' }}>2 CDS PS1 • 1,2 GB</span>
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 2 (6.5s / 195f): DESDUPLICAÇÃO DOS 2 CDS SOBRE BLUR -> hf_diagram_re2_disc_dedup.mp4
 * Duas polaroids físicas escalonadas (boxart 2 CDs PS1 + cartucho N64) sobre gameplay da delegacia
 * desfocada, acompanhadas de barras limpas mostrando o corte dos dados duplicados.
 */
export const RE2DiscDedup: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enterMain = spring({
    frame: frame - 6,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const enterCart = spring({
    frame: frame - 24,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const mainOp = Math.min(1, Math.max(0, enterMain)) * fadeOut;
  const cartOp = Math.min(1, Math.max(0, enterCart)) * fadeOut;
  const mainY = interpolate(enterMain, [0, 1], [34, 0]);
  const cartY = interpolate(enterCart, [0, 1], [40, 0]);

  const cutProgress = interpolate(frame, [52, 92], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const romSpring = spring({
    frame: frame - 74,
    fps,
    config: { damping: 17, stiffness: 175 },
  });

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/re2_n64/08_b2_re2_ps1_rpd_main_hall_claire.mp4"
        startFrom={30}
        brightness={0.72}
      />

      {/* Polaroid #1: Edição de 2 CDs do PlayStation 1 */}
      <div
        style={{
          position: 'absolute',
          left: 104,
          top: 148,
          width: 630,
          backgroundColor: EPISODE_PALETTE.photoPaper,
          padding: '10px 10px 46px 10px',
          borderRadius: 6,
          boxShadow: '0 26px 58px rgba(0,0,0,0.82), 0 6px 18px rgba(0,0,0,0.55)',
          opacity: mainOp,
          transform: `translateY(${mainY}px) rotate(-1.9deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            width: 610,
            height: 440,
            overflow: 'hidden',
            borderRadius: 3,
            backgroundColor: '#1a1516',
          }}
        >
          <Img
            src={staticFile('broll/re2_n64/re2_ps1_boxart_2discs.jpg')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: '50% 52%',
            }}
          />
        </div>
        <div
          style={{
            position: 'absolute',
            left: 14,
            right: 14,
            bottom: 14,
            display: 'flex',
            justifyContent: 'space-between',
            fontFamily: 'Silkscreen, monospace',
            fontSize: 14,
            fontWeight: 700,
            letterSpacing: '1px',
            color: EPISODE_PALETTE.inkDark,
          }}
        >
          <span>PLAYSTATION 1 • 2 CDS (~1,2 GB)</span>
          <span style={{ color: EPISODE_PALETTE.alertRedDark }}>LEON + CLAIRE</span>
        </div>
      </div>

      {/* Polaroid #2: Cartucho N64 64 MB embaixo */}
      <div
        style={{
          position: 'absolute',
          left: 365,
          top: 560,
          width: 356,
          backgroundColor: EPISODE_PALETTE.photoPaper,
          padding: '10px 10px 44px 10px',
          borderRadius: 6,
          boxShadow: '0 28px 64px rgba(0,0,0,0.86), 0 6px 18px rgba(0,0,0,0.6)',
          opacity: cartOp,
          transform: `translateY(${cartY}px) rotate(2.1deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            width: 336,
            height: 236,
            overflow: 'hidden',
            borderRadius: 3,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Img
            src={staticFile('broll/re2_n64/re2_n64_cartridge.jpg')}
            style={{
              width: '92%',
              height: '92%',
              objectFit: 'contain',
            }}
          />
        </div>
        <div
          style={{
            position: 'absolute',
            left: 14,
            right: 14,
            bottom: 13,
            display: 'flex',
            justifyContent: 'space-between',
            fontFamily: 'Silkscreen, monospace',
            fontSize: 13,
            fontWeight: 700,
            letterSpacing: '0.8px',
            color: EPISODE_PALETTE.inkDark,
          }}
        >
          <span>NINTENDO 64</span>
          <span style={{ color: EPISODE_PALETTE.alertRedDark }}>1 ROM • 64 MB</span>
        </div>
      </div>

      {/* Impacto e desduplicação limpa à direita */}
      <div
        style={{
          position: 'absolute',
          left: 820,
          top: 215,
          width: 970,
          opacity: mainOp,
        }}
      >
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: '2px',
            color: EPISODE_PALETTE.phosphorGreen,
            textShadow: '0 3px 12px rgba(0,0,0,0.9)',
            marginBottom: 14,
          }}
        >
          ERRO DE CÁLCULO DA PRÓPRIA CAPCOM
        </div>

        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 78,
            fontWeight: 700,
            lineHeight: 1.02,
            color: EPISODE_PALETTE.inkPure,
            textShadow: '0 10px 28px rgba(0,0,0,0.88)',
          }}
        >
          2 CDS → <span style={{ color: EPISODE_PALETTE.alertRed }}>1 CARTUCHO</span>
        </div>

        <div
          style={{
            fontFamily: BODY_SANS,
            fontSize: 30,
            fontWeight: 600,
            lineHeight: 1.35,
            color: EPISODE_PALETTE.photoPaper,
            textShadow: '0 4px 16px rgba(0,0,0,0.92)',
            marginTop: 18,
            maxWidth: 860,
          }}
        >
          Delegacia, inimigos, músicas e cutscenes gravados duas vezes no PS1.
        </div>

        {/* Faixas comparativas diretas sobre blur (sem quadros pesados) */}
        <div style={{ marginTop: 42, width: 840, display: 'flex', flexDirection: 'column', gap: 24 }}>
          {/* Faixa 1: PS1 com duplicação */}
          <div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontFamily: 'Silkscreen, monospace',
                fontSize: 14,
                fontWeight: 700,
                letterSpacing: '1px',
                color: EPISODE_PALETTE.photoPaper,
                marginBottom: 8,
                textShadow: '0 2px 8px rgba(0,0,0,0.95)',
              }}
            >
              <span>PLAYSTATION • CD 1 + CD 2</span>
              <span style={{ color: EPISODE_PALETTE.alertRed }}>CÓPIAS REPETIDAS CORTADAS</span>
            </div>
            <div style={{ display: 'flex', gap: 8, height: 50 }}>
              <div
                style={{
                  flex: 4,
                  backgroundColor: 'rgba(247, 243, 232, 0.22)',
                  border: `2px solid ${EPISODE_PALETTE.photoPaper}`,
                  borderRadius: 5,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 14,
                  fontWeight: 700,
                  color: EPISODE_PALETTE.inkPure,
                }}
              >
                BASE + LEON
              </div>
              <div
                style={{
                  flex: 4,
                  position: 'relative',
                  backgroundColor: `rgba(239, 68, 68, ${interpolate(cutProgress, [0, 1], [0.22, 0.10])})`,
                  border: `2px dashed ${EPISODE_PALETTE.alertRed}`,
                  borderRadius: 5,
                  opacity: interpolate(cutProgress, [0, 1], [1, 0.42]),
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 14,
                  fontWeight: 700,
                  color: EPISODE_PALETTE.alertRed,
                  overflow: 'hidden',
                }}
              >
                BASE DUPLICADA
                <div
                  style={{
                    position: 'absolute',
                    left: 10,
                    right: 10,
                    top: '50%',
                    height: 3,
                    backgroundColor: EPISODE_PALETTE.alertRed,
                    transformOrigin: 'left center',
                    transform: `scaleX(${cutProgress})`,
                  }}
                />
              </div>
              <div
                style={{
                  flex: 2,
                  backgroundColor: 'rgba(247, 243, 232, 0.22)',
                  border: `2px solid ${EPISODE_PALETTE.photoPaper}`,
                  borderRadius: 5,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 14,
                  fontWeight: 700,
                  color: EPISODE_PALETTE.inkPure,
                }}
              >
                CLAIRE
              </div>
            </div>
          </div>

          {/* Faixa 2: N64 unificado em 1 ROM */}
          <div
            style={{
              opacity: Math.min(1, Math.max(0, romSpring)),
              transform: `translateY(${interpolate(romSpring, [0, 1], [14, 0])}px)`,
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontFamily: 'Silkscreen, monospace',
                fontSize: 14,
                fontWeight: 700,
                letterSpacing: '1px',
                color: EPISODE_PALETTE.phosphorGreen,
                marginBottom: 8,
                textShadow: '0 2px 8px rgba(0,0,0,0.95)',
              }}
            >
              <span>NINTENDO 64 • CARTUCHO ÚNICO</span>
              <span>ZERO DUPLICAÇÃO</span>
            </div>
            <div
              style={{
                width: '62%',
                height: 54,
                backgroundColor: 'rgba(134, 239, 172, 0.22)',
                border: `2.5px solid ${EPISODE_PALETTE.phosphorGreen}`,
                boxShadow: '0 8px 26px rgba(134, 239, 172, 0.24)',
                borderRadius: 5,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontFamily: 'Silkscreen, monospace',
                fontSize: 16,
                fontWeight: 700,
                color: EPISODE_PALETTE.inkPure,
                letterSpacing: '0.8px',
              }}
            >
              BASE ÚNICA + LEON + CLAIRE • 64 MB
            </div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

const FMV_LAYERS = [
  '01 • YCbCr + ½ BRILHO',
  '02 • BITRATE VARIÁVEL',
  '03 • 30 → 15 FPS',
  '04 • QUADRO REPETIDO',
  '05 • ESCALA NO RCP',
  '06 • CENAS UNIFICADAS',
] as const;

/**
 * CENA 3 (6.5s / 195f): REVISTA GAME DEVELOPER + 6 CAMADAS FMV -> hf_diagram_re2_fmv_pipeline.mp4
 * Página real da Game Developer Magazine (set/2000, Todd Meynink) em Polaroid sobre a cutscene
 * do trem explodindo em blur, com os 6 pilares táticos surgindo à direita (estilo CrashGOOLCompiler).
 */
export const RE2FMVLiveWipe: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: frame - 6,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;
  const cardY = interpolate(enter, [0, 1], [36, 0]);

  const hlAuthor = interpolate(frame, [24, 42], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const hlTitle = interpolate(frame, [34, 56], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/re2_n64/21_b3_re2_n64_birkin_train_explosion_fmv.mp4"
        startFrom={80}
        brightness={0.62}
        blurPx={11}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Polaroid esquerda com página real de set/2000 da Game Developer (aspecto exato 1200x1632) */}
        <div
          style={{
            position: 'absolute',
            left: 112,
            top: 122,
            width: 552,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '11px 11px 52px 11px',
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.82), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.5deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              position: 'relative',
              width: 530,
              height: 720,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#121316',
            }}
          >
            <Img
              src={staticFile('broll/re2_n64/gdm_sept2000_todd_meynink_article.jpg')}
              style={{
                width: '100%',
                height: '100%',
                display: 'block',
                objectFit: 'cover',
                filter: 'contrast(1.06)',
              }}
            />

            {/* Marca-texto no crédito do autor "todd meynink" */}
            <div
              style={{
                position: 'absolute',
                left: '44.5%',
                top: '4.1%',
                width: '27.5%',
                height: '2.9%',
                backgroundColor: 'rgba(239, 68, 68, 0.44)',
                transformOrigin: 'left center',
                transform: `scaleX(${hlAuthor})`,
                mixBlendMode: 'screen',
                borderRadius: 2,
              }}
            />

            {/* Sublinhado vermelho no subtítulo do artigo */}
            <div
              style={{
                position: 'absolute',
                left: '6%',
                top: '21.3%',
                width: '88%',
                height: '0.85%',
                backgroundColor: EPISODE_PALETTE.alertRed,
                transformOrigin: 'left center',
                transform: `scaleX(${hlTitle})`,
                boxShadow: '0 0 18px rgba(239, 68, 68, 0.9)',
              }}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 16,
              right: 16,
              bottom: 15,
              display: 'flex',
              justifyContent: 'space-between',
              fontFamily: 'Silkscreen, monospace',
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: '0.9px',
              color: EPISODE_PALETTE.inkDark,
            }}
          >
            <span>GAME DEVELOPER • SET 2000</span>
            <span style={{ color: EPISODE_PALETTE.alertRedDark }}>TODD MEYNINK</span>
          </div>
        </div>

        {/* Impacto + 6 pilares compactos à direita */}
        <div
          style={{
            position: 'absolute',
            left: 745,
            top: 200,
            width: 1050,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.phosphorGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 12,
            }}
          >
            SEM CHIP DEDICADO DE VÍDEO
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'baseline',
              gap: 18,
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 96,
                fontWeight: 700,
                lineHeight: 0.96,
                color: EPISODE_PALETTE.alertRed,
              }}
            >
              4,15 GB
            </span>
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 56,
                fontWeight: 700,
                color: EPISODE_PALETTE.inkPure,
              }}
            >
              → 64 MB
            </span>
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 30,
              fontWeight: 600,
              lineHeight: 1.34,
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 4px 16px rgba(0,0,0,0.92)',
              marginTop: 18,
              maxWidth: 880,
            }}
          >
            27.000 quadros em 15 minutos espremidos em 6 camadas na CPU.
          </div>

          {/* Grade 2x3 de pílulas táteis entrando em cascata */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
              gap: 14,
              maxWidth: 860,
              marginTop: 34,
            }}
          >
            {FMV_LAYERS.map((label, idx) => {
              const startF = 36 + idx * 12;
              const pillShow = interpolate(frame, [startF, startF + 14], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              const isAccent = idx === 0 || idx === 2 || idx === 5;
              const accent = isAccent ? EPISODE_PALETTE.alertRed : EPISODE_PALETTE.phosphorGreen;
              return (
                <div
                  key={label}
                  style={{
                    opacity: pillShow,
                    transform: `translateY(${interpolate(pillShow, [0, 1], [12, 0])}px)`,
                    backgroundColor: isAccent
                      ? 'rgba(239, 68, 68, 0.20)'
                      : 'rgba(134, 239, 172, 0.14)',
                    border: `2px solid ${accent}`,
                    borderRadius: 6,
                    padding: '13px 18px',
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 17,
                    fontWeight: 700,
                    letterSpacing: '0.8px',
                    color: EPISODE_PALETTE.inkPure,
                    boxShadow: '0 10px 24px rgba(0,0,0,0.48)',
                    textShadow: '0 2px 6px rgba(0,0,0,0.85)',
                  }}
                >
                  {label}
                </div>
              );
            })}
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const MUSYX_SAMPLE_BLOCKS = [
  { x: 40, row: 3, w: 96 },
  { x: 162, row: 1, w: 124 },
  { x: 312, row: 2, w: 82 },
  { x: 422, row: 0, w: 140 },
  { x: 588, row: 2, w: 98 },
  { x: 712, row: 4, w: 118 },
  { x: 854, row: 1, w: 74 },
] as const;

/**
 * CENA 4 (6.5s / 195f): MUSYX & CHRIS HÜLSBECK SOBRE BLUR -> hf_diagram_re2_musyx_audio.mp4
 * Polaroid real de Chris Hülsbeck (Factor 5) à esquerda e sequenciador retrô em tempo real
 * à direita sobre gameplay de RE2 em blur — substituindo a antiga tela preta por completo.
 */
export const RE2MusyXAudio: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: frame - 6,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;
  const cardY = interpolate(enter, [0, 1], [34, 0]);

  const playheadX = interpolate(frame, [26, 178], [24, 938], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const staffTop = 36;
  const rowGap = 32;

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/re2_n64/22_b4_re2_n64_dialogue_radio_marvin_claire.mp4"
        startFrom={20}
        brightness={0.68}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Polaroid física com retrato colorido de Chris Hülsbeck */}
        <div
          style={{
            position: 'absolute',
            left: 108,
            top: 156,
            width: 500,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '11px 11px 54px 11px',
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.82), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.8deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              width: 478,
              height: 585,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#191416',
            }}
          >
            <Img
              src={staticFile('broll/re2_n64/chris_hulsbeck_portrait.jpg')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                objectPosition: '50% 18%',
              }}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 16,
              right: 16,
              bottom: 15,
              display: 'flex',
              justifyContent: 'space-between',
              fontFamily: 'Silkscreen, monospace',
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: '1px',
              color: EPISODE_PALETTE.inkDark,
            }}
          >
            <span>CHRIS HÜLSBECK</span>
            <span style={{ color: EPISODE_PALETTE.alertRedDark }}>FACTOR 5</span>
          </div>
        </div>

        {/* Coluna direita: Impacto + Janela sequenciador MusyX estilo CrashGOOLCompiler */}
        <div
          style={{
            position: 'absolute',
            left: 690,
            top: 166,
            width: 1080,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.phosphorGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 10,
            }}
          >
            SEM CHIP DE SOM DEDICADO NO N64
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'baseline',
              gap: 22,
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 96,
                fontWeight: 700,
                lineHeight: 0.94,
                color: EPISODE_PALETTE.alertRed,
              }}
            >
              MUSYX
            </span>
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 38,
                fontWeight: 700,
                color: EPISODE_PALETTE.inkPure,
              }}
            >
              200 MIN AO VIVO NO CARTUCHO
            </span>
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 28,
              fontWeight: 600,
              lineHeight: 1.34,
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 4px 16px rgba(0,0,0,0.92)',
              marginTop: 14,
              maxWidth: 920,
            }}
          >
            Partitura digital + bancos compactos tocando ao vivo com Dolby Surround.
          </div>

          {/* Janela tátil MusyX DSP em moldura off-white */}
          <div
            style={{
              marginTop: 28,
              width: 970,
              backgroundColor: EPISODE_PALETTE.photoPaper,
              padding: 9,
              borderRadius: 6,
              boxShadow: '0 26px 58px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
              transform: 'rotate(-0.6deg)',
              transformOrigin: 'center center',
            }}
          >
            <div
              style={{
                backgroundColor: EPISODE_PALETTE.terminalBg,
                borderRadius: 3,
                overflow: 'hidden',
                border: '1px solid #26362c',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '11px 18px',
                  backgroundColor: '#1a261f',
                  borderBottom: '1px solid #2d4235',
                }}
              >
                <span
                  style={{
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 15,
                    fontWeight: 700,
                    letterSpacing: '1.2px',
                    color: EPISODE_PALETTE.phosphorGreen,
                  }}
                >
                  FACTOR 5 — MUSYX DSP • PARTITURA N64
                </span>
                <span
                  style={{
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 13,
                    fontWeight: 700,
                    color: EPISODE_PALETTE.alertRed,
                  }}
                >
                  DOLBY SURROUND
                </span>
              </div>

              <svg width={952} height={212} viewBox="0 0 952 212" style={{ display: 'block' }}>
                {[0, 1, 2, 3, 4].map((row) => (
                  <line
                    key={row}
                    x1={24}
                    x2={928}
                    y1={staffTop + row * rowGap}
                    y2={staffTop + row * rowGap}
                    stroke="rgba(255,255,255,0.20)"
                    strokeWidth={1.8}
                  />
                ))}

                {MUSYX_SAMPLE_BLOCKS.map((blk, idx) => {
                  const pop = spring({
                    frame: frame - (16 + idx * 4),
                    fps: 30,
                    config: { damping: 16, stiffness: 200 },
                  });
                  const isActive = frame >= 26 && playheadX >= blk.x && playheadX <= blk.x + blk.w;
                  const y = staffTop + blk.row * rowGap - 11;
                  return (
                    <rect
                      key={idx}
                      x={blk.x}
                      y={y}
                      width={blk.w * pop}
                      height={22}
                      rx={4}
                      fill={
                        isActive
                          ? EPISODE_PALETTE.inkPure
                          : idx % 2 === 0
                            ? EPISODE_PALETTE.alertRed
                            : EPISODE_PALETTE.phosphorGreen
                      }
                      stroke={EPISODE_PALETTE.phosphorGreen}
                      strokeWidth={isActive ? 2.5 : 0}
                    />
                  );
                })}

                <line
                  x1={playheadX}
                  x2={playheadX}
                  y1={16}
                  y2={188}
                  stroke={EPISODE_PALETTE.alertRed}
                  strokeWidth={3}
                  opacity={0.9}
                />
              </svg>
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 5 (6.5s / 195f): MOMENTO ESPECIAL — SPLIT AO VIVO -> hf_diagram_re2_dynamic_res.mp4
 * Espelho direto de `CrashRes320vs512`: o ÚNICO split-screen do episódio rodando sobre
 * gameplay real em tela cheia comparando 240p (zumbis na sala) vs 480i (Expansion Pak).
 */
export const RE2ZombieDynamicRes: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const wipeX = interpolate(frame, [32, 128], [76, 30], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.25, 1, 0.35, 1),
  });

  const fade = interpolate(frame, [0, 10, 180, 194], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const leftOp = interpolate(wipeX, [24, 48], [0.5, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const rightOp = interpolate(wipeX, [58, 86], [1, 0.4], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const pakSpring = spring({
    frame: frame - 34,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const pakY = interpolate(pakSpring, [0, 1], [26, 0]);

  const videoSrc = staticFile('broll/re2_n64/32_b5_re2_n64_high_res_vs_low_res_zombies_scene.mp4');
  const enemyThresholds = [70, 52, 36];

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>

      {/* Lado Esquerdo: 240p travado + grade 8x8 */}
      <AbsoluteFill style={{ opacity: fade }}>
        <OffthreadVideo
          src={videoSrc}
          startFrom={70}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'blur(2.3px) contrast(0.95)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.065) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.065) 1px, transparent 1px)',
            backgroundSize: '26px 26px',
          }}
        />
      </AbsoluteFill>

      {/* Lado Direito: 480i entrelaçado revelado pelo wipe */}
      <AbsoluteFill
        style={{
          opacity: fade,
          clipPath: `inset(0 0 0 ${wipeX}%)`,
        }}
      >
        <OffthreadVideo
          src={videoSrc}
          startFrom={70}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'contrast(1.12) saturate(1.08)',
          }}
        />
      </AbsoluteFill>

      {/* Gradiente sutil topo/rodapé esquerdo */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: fade,
          background:
            'linear-gradient(180deg, rgba(12,6,8,0.82) 0%, rgba(12,6,8,0) 30%, rgba(12,6,8,0) 72%, rgba(12,6,8,0.78) 100%)',
        }}
      />

      {/* Laser vertical Vermelho Alerta */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          left: `${wipeX}%`,
          width: 4,
          marginLeft: -2,
          backgroundColor: EPISODE_PALETTE.alertRed,
          boxShadow: '0 0 22px rgba(239, 68, 68, 0.92)',
          opacity: fade,
        }}
      />

      {/* Título Esquerdo (abaixo do selo NINTENDO 64 • 1999) */}
      <div
        style={{
          position: 'absolute',
          left: 64,
          top: 118,
          opacity: fade * leftOp,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 6 }}>
          <span
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 16,
              fontWeight: 700,
              letterSpacing: '1.8px',
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 2px 8px rgba(0,0,0,0.95)',
            }}
          >
            COM ZUMBIS NA SALA
          </span>
          <div style={{ display: 'flex', gap: 8 }}>
            {enemyThresholds.map((_, idx) => (
              <div
                key={idx}
                style={{
                  width: 9,
                  height: 9,
                  backgroundColor: EPISODE_PALETTE.alertRed,
                  transform: 'rotate(45deg)',
                  opacity: 1,
                  boxShadow: '0 0 8px rgba(239,68,68,0.85)',
                }}
              />
            ))}
          </div>
        </div>
        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 64,
            fontWeight: 700,
            letterSpacing: '1px',
            color: EPISODE_PALETTE.inkPure,
            textShadow: '0 6px 20px rgba(0,0,0,0.95)',
          }}
        >
          240p
        </div>
      </div>

      {/* Título Direito */}
      <div
        style={{
          position: 'absolute',
          right: 64,
          top: 118,
          textAlign: 'right',
          opacity: fade * rightOp,
        }}
      >
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: '1.8px',
            color: EPISODE_PALETTE.phosphorGreen,
            textShadow: '0 2px 8px rgba(0,0,0,0.95)',
            marginBottom: 6,
          }}
        >
          SALA LIMPA • EXPANSION PAK
        </div>
        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 64,
            fontWeight: 700,
            letterSpacing: '1px',
            color: EPISODE_PALETTE.alertRed,
            textShadow: '0 6px 20px rgba(0,0,0,0.95)',
          }}
        >
          480i
        </div>
      </div>

      {/* Mini polaroid tátil do Expansion Pak no canto inferior esquerdo */}
      <div
        style={{
          position: 'absolute',
          left: 64,
          bottom: 104,
          opacity: Math.min(1, Math.max(0, pakSpring)) * fade,
          transform: `translateY(${pakY}px) rotate(-2deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 268,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '7px 7px 34px 7px',
            borderRadius: 5,
            boxShadow: '0 22px 45px rgba(0,0,0,0.72), 0 4px 12px rgba(0,0,0,0.55)',
          }}
        >
          <div
            style={{
              width: 254,
              height: 130,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: EPISODE_PALETTE.photoPaper,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Img
              src={staticFile('broll/re2_n64/n64_expansion_pak.jpg')}
              style={{
                width: '94%',
                height: '94%',
                objectFit: 'contain',
              }}
            />
          </div>
          <div
            style={{
              position: 'absolute',
              left: 12,
              bottom: 8,
              backgroundColor: EPISODE_PALETTE.alertRed,
              color: EPISODE_PALETTE.inkPure,
              fontFamily: 'Silkscreen, monospace',
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: '0.8px',
              padding: '3px 8px',
              borderRadius: 3,
            }}
          >
            EXPANSION PAK • 8 MB
          </div>
        </div>
      </div>

      {/* Nota discreta no canto inferior esquerdo (longe do mascote) */}
      <div
        style={{
          position: 'absolute',
          left: 64,
          bottom: 50,
          opacity: fade,
          fontFamily: 'Silkscreen, monospace',
          fontSize: 15,
          fontWeight: 700,
          letterSpacing: '1.5px',
          color: EPISODE_PALETTE.photoPaper,
          textShadow: '0 2px 8px rgba(0,0,0,0.95)',
        }}
      >
        RESOLUÇÃO DINÂMICA EM TEMPO REAL • Z-BUFFER EM HARDWARE
      </div>
    </AbsoluteFill>
  );
};

interface LegacyStep {
  year: string;
  label: string;
  sub: string;
  delay: number;
  highlight?: boolean;
}

const LEGACY_STEPS: readonly LegacyStep[] = [
  {
    year: '1997',
    label: 'ANGEL STUDIOS',
    sub: 'Meta na parede: 9 programadores fixos + 1 contratado',
    delay: 20,
  },
  {
    year: '1999',
    label: 'RESIDENT EVIL 2 (N64)',
    sub: '2 CDs inteiros em 64 MB • Zero espera do leitor',
    delay: 44,
    highlight: true,
  },
  {
    year: '2002',
    label: 'ROCKSTAR SAN DIEGO',
    sub: 'Comprada pela Take-Two • Midnight Club & Red Dead',
    delay: 68,
  },
];

/**
 * CENA 6 (6.5s / 195f): LEGADO ANGEL -> ROCKSTAR SAN DIEGO SOBRE BLUR -> hf_diagram_re2_legacy_extras.mp4
 * Cartão fotográfico completo na caixa do RE2 N64 à esquerda sobre créditos finais em blur;
 * à direita, marcos limpos 1997 -> 1999 -> 2002 com logo real da Rockstar San Diego (sem logo errada).
 */
export const RE2AngelToRockstar: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: frame - 6,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;
  const cardY = interpolate(enter, [0, 1], [34, 0]);

  const railProgress = interpolate(frame, [18, 92], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/re2_n64/40_b6_re2_n64_ending_credits_and_cartridge_archive.mp4"
        startFrom={30}
        brightness={0.68}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Cartão fotográfico esquerdo: Completo na Caixa RE2 N64 (recorte limpo removendo faixas brancas originais) */}
        <div
          style={{
            position: 'absolute',
            left: 108,
            top: 215,
            width: 590,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '11px 11px 54px 11px',
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.82), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.6deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              width: 568,
              height: 416,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#191416',
            }}
          >
            <Img
              src={staticFile('broll/re2_n64/re2_n64_complete_in_box.jpg')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                objectPosition: '50% 50%',
                transform: 'scale(1.03)',
              }}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 16,
              right: 16,
              bottom: 15,
              display: 'flex',
              justifyContent: 'space-between',
              fontFamily: 'Silkscreen, monospace',
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: '0.9px',
              color: EPISODE_PALETTE.inkDark,
            }}
          >
            <span>LANÇAMENTO N64 • 16 NOV 1999</span>
            <span style={{ color: EPISODE_PALETTE.alertRedDark }}>64 MB</span>
          </div>
        </div>

        {/* Coluna direita: Cabeçalho + Marcos 1997 -> 1999 -> 2002 */}
        <div
          style={{
            position: 'absolute',
            left: 775,
            top: 175,
            width: 1030,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '2px',
              color: EPISODE_PALETTE.phosphorGreen,
              textShadow: '0 3px 12px rgba(0,0,0,0.9)',
              marginBottom: 14,
            }}
          >
            LEGADO DE ENGENHARIA • SAN DIEGO
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 26, marginBottom: 34 }}>
            <div style={{ textShadow: '0 10px 28px rgba(0,0,0,0.88)' }}>
              <div
                style={{
                  fontFamily: DISPLAY_SANS,
                  fontSize: 54,
                  fontWeight: 700,
                  lineHeight: 1.0,
                  color: EPISODE_PALETTE.inkPure,
                }}
              >
                ANGEL STUDIOS →
              </div>
              <div
                style={{
                  fontFamily: DISPLAY_SANS,
                  fontSize: 64,
                  fontWeight: 700,
                  lineHeight: 1.02,
                  color: EPISODE_PALETTE.alertRed,
                  marginTop: 4,
                }}
              >
                ROCKSTAR SAN DIEGO
              </div>
            </div>

            {/* Selo fotográfico pequeno com o logo oficial Rockstar San Diego */}
            <div
              style={{
                backgroundColor: EPISODE_PALETTE.photoPaper,
                padding: 8,
                borderRadius: 6,
                boxShadow: '0 18px 40px rgba(0,0,0,0.75)',
                transform: 'rotate(2.4deg)',
                flexShrink: 0,
              }}
            >
              <Img
                src={staticFile('broll/re2_n64/rockstar_san_diego_logo.png')}
                style={{
                  width: 98,
                  height: 90,
                  objectFit: 'contain',
                  display: 'block',
                }}
              />
            </div>
          </div>

          {/* Lista editorial com trilho vertical contínuo */}
          <div style={{ position: 'relative', paddingLeft: 38, display: 'flex', flexDirection: 'column', gap: 28 }}>
            <div
              style={{
                position: 'absolute',
                left: 11,
                top: 12,
                bottom: 12,
                width: 4,
                backgroundColor: 'rgba(255,255,255,0.16)',
                borderRadius: 2,
              }}
            />
            <div
              style={{
                position: 'absolute',
                left: 11,
                top: 12,
                bottom: 12,
                width: 4,
                borderRadius: 2,
                background: `linear-gradient(180deg, ${EPISODE_PALETTE.phosphorGreen}, ${EPISODE_PALETTE.alertRed})`,
                transformOrigin: 'top center',
                transform: `scaleY(${railProgress})`,
              }}
            />

            {LEGACY_STEPS.map((st) => {
              const sSpring = spring({
                frame: frame - st.delay,
                fps,
                config: { damping: 17, stiffness: 175 },
              });
              const sOp = Math.min(1, Math.max(0, sSpring));
              const sX = interpolate(sOp, [0, 1], [18, 0]);
              return (
                <div
                  key={st.year}
                  style={{
                    position: 'relative',
                    opacity: sOp,
                    transform: `translateX(${sX}px)`,
                  }}
                >
                  <div
                    style={{
                      position: 'absolute',
                      left: -34,
                      top: 11,
                      width: 18,
                      height: 18,
                      borderRadius: '50%',
                      backgroundColor: st.highlight
                        ? EPISODE_PALETTE.alertRed
                        : EPISODE_PALETTE.phosphorGreen,
                      border: `3px solid ${EPISODE_PALETTE.photoPaper}`,
                      boxShadow: '0 0 14px rgba(0,0,0,0.8)',
                    }}
                  />
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: 18 }}>
                    <span
                      style={{
                        fontFamily: DISPLAY_SANS,
                        fontSize: 44,
                        fontWeight: 700,
                        lineHeight: 1.0,
                        color: st.highlight ? EPISODE_PALETTE.alertRed : EPISODE_PALETTE.inkPure,
                        textShadow: '0 4px 16px rgba(0,0,0,0.9)',
                      }}
                    >
                      {st.year}
                    </span>
                    <span
                      style={{
                        fontFamily: 'Silkscreen, monospace',
                        fontSize: 20,
                        fontWeight: 700,
                        letterSpacing: '1px',
                        color: st.highlight ? EPISODE_PALETTE.inkPure : EPISODE_PALETTE.phosphorGreen,
                        textShadow: '0 3px 12px rgba(0,0,0,0.9)',
                      }}
                    >
                      {st.label}
                    </span>
                  </div>
                  <div
                    style={{
                      fontFamily: BODY_SANS,
                      fontSize: 25,
                      fontWeight: 600,
                      color: EPISODE_PALETTE.photoPaper,
                      textShadow: '0 3px 12px rgba(0,0,0,0.95)',
                      marginTop: 4,
                    }}
                  >
                    {st.sub}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * REEL COMBINADO DE REVISÃO (39.0s / 1170f): RE2DocVisualsAll
 * Encadeia as 6 micro-cenas V2 (195f / 6.5s cada) + assinatura do canal Bear Pixel por cima.
 */
export const RE2DocVisualsAll: React.FC = () => {
  const frame = useCurrentFrame();

  const bgmVolume = interpolate(frame, [0, 18, 1140, 1170], [0, 0.16, 0.16, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scenes: React.ComponentType[] = [
    RE2StorageMacro,
    RE2DiscDedup,
    RE2FMVLiveWipe,
    RE2MusyXAudio,
    RE2ZombieDynamicRes,
    RE2AngelToRockstar,
  ];

  const sfxCues = [
    { from: 8, file: 'sfx/re2_n64/sfx_n64_cartridge_insert.wav', vol: 0.28 },
    { from: 205, file: 'sfx/re2_n64/sfx_re2_compression_scan.wav', vol: 0.26 },
    { from: 400, file: 'sfx/re2_n64/sfx_re2_page_turn_ex_file.wav', vol: 0.26 },
    { from: 595, file: 'sfx/re2_n64/sfx_re2_menu_cursor_select.wav', vol: 0.24 },
    { from: 790, file: 'sfx/re2_n64/sfx_n64_expansion_pak_snap.wav', vol: 0.28 },
    { from: 985, file: 'sfx/re2_n64/sfx_re2_typewriter_hit.wav', vol: 0.28 },
  ] as const;

  return (
    <AbsoluteFill style={{ backgroundColor: EPISODE_PALETTE.backdropNight }}>
      {scenes.map((SceneComp, idx) => (
        <Sequence key={idx} from={idx * 195} durationInFrames={195}>
          <SceneComp />
        </Sequence>
      ))}

      <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
        <BearPixelChannelOverlay
          consoleLabel="NINTENDO 64 • 1999"
          gameTitle="RESIDENT EVIL 2"
          accentColor={EPISODE_PALETTE.alertRed}
          secondaryColor={EPISODE_PALETTE.phosphorGreen}
        />
      </AbsoluteFill>

      <Audio
        src={staticFile('music/re2_n64/bgm_03_b3_fmv_tension_escalation.mp3')}
        loop
        volume={bgmVolume}
      />
      {sfxCues.map((cue) => (
        <Sequence key={cue.from} from={cue.from} durationInFrames={60}>
          <Audio src={staticFile(cue.file)} volume={cue.vol} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
