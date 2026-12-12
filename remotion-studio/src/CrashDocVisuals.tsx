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
import { BearPixelChannelOverlay } from './BearPixelVisualV2Test';

/**
 * Coleção V2 de 8 intervenções visuais documentais para o Episódio 03 (Crash Bandicoot PS1).
 * Alinhada à skill `bear-pixel-visual-direction`:
 * - ZERO fundos pretos vazios genéricos — toda cena tem gameplay vivo ou gameplay em blur quente ao fundo.
 * - Paleta do Episódio (N. Sanity Jungle): Amarelo Wumpa (#FACC15), Verde Selva (#4ADE80), Papel Fotográfico (#F7F3E8).
 * - Tipografia limpa sem ambiguidades: Display Sans pesada para impacto + Silkscreen só em micro-etiquetas.
 * - Todas as 8 cenas individuais têm exatamente 195 frames (6.5s @ 30fps), SEM <Audio> e SEM overlay de canal
 *   próprio (pois `BearPixelCrash` já renderiza `<BearPixelChannelOverlay />` globalmente em zIndex 70).
 * - Apenas `CrashDocVisualsAll` inclui `<BearPixelChannelOverlay />`, BGM e SFX para revisão contínua.
 */

const EPISODE_PALETTE = {
  wumpaYellow: '#FACC15',
  jungleGreen: '#4ADE80',
  crashOrange: '#FF6B1A',
  photoPaper: '#F7F3E8',
  inkDark: '#111418',
  inkPure: '#FFFFFF',
  sonyRed: '#F87171',
  terminalBg: '#121814',
} as const;

const DISPLAY_SANS = "'Pixelify Sans', 'Silkscreen', monospace";
const BODY_SANS = '"Liberation Sans", "Noto Sans", "Helvetica Neue", Arial, sans-serif';
const MONO_CODE = '"Liberation Mono", "DejaVu Sans Mono", monospace';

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
 * Fundo padrão V2 com gameplay real contínuo em desfoque quente (nunca tela preta).
 */
const BlurredGameplayBackdrop: React.FC<{
  videoPath: string;
  startFrom?: number;
  brightness?: number;
  blurPx?: number;
}> = ({ videoPath, startFrom = 30, brightness = 0.54, blurPx = 14 }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: '#101812', overflow: 'hidden' }}>
      <AbsoluteFill
        style={{
          transform: 'scale(1.07)',
          filter: `blur(${blurPx}px) brightness(${brightness}) saturate(1.12)`,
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
            'radial-gradient(ellipse at 50% 48%, rgba(0,0,0,0) 42%, rgba(6,11,8,0.48) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};

/**
 * CENA 1 (6.5s / 195f): RECORTES SOBRE BLUR -> hf_diagram_ps1_ram_map.mp4
 * Foto real da placa PU-7 do PS1 sobre papel off-white com marca-texto nos 4 chips SEC (2 MB RAM),
 * flutuando sobre o gameplay da selva em desfoque + barra minimalista de 2 MB vs 32 MB (6,2%).
 */
export const CrashPS1RamMacro: React.FC = () => {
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

  const highlightPulse = interpolate(frame, [26, 48], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const barPct = interpolate(frame, [28, 72], [0, 6.7], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812' }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/crash_ps1/06_crash1_jungle_rollers_forward.mp4"
        startFrom={30}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Cartão fotográfico esquerdo com placa real PU-7 */}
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
              height: 610,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#111512',
            }}
          >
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

              {/* Marca-texto único nos 4 chips SEC Samsung (IC106-IC109) */}
              <div
                style={{
                  position: 'absolute',
                  left: '71.88%',
                  top: '75.18%',
                  width: '24.48%',
                  height: '20.0%',
                  borderRadius: 4,
                  opacity: highlightPulse,
                  backgroundColor: 'rgba(250, 204, 21, 0.26)',
                  border: `3px solid ${EPISODE_PALETTE.wumpaYellow}`,
                  boxShadow: '0 0 24px rgba(250, 204, 21, 0.45)',
                }}
              />
            </div>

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

        {/* Tipografia de impacto à direita sobre o gameplay em blur */}
        <div
          style={{
            position: 'absolute',
            left: 1000,
            top: 290,
            width: 810,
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
              fontSize: 90,
              fontWeight: 700,
              letterSpacing: '0px',
              lineHeight: 0.98,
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
            Para rodar uma fase de até 30 MB.
          </div>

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
                  width: `${barPct}%`,
                  minWidth: barPct > 0.2 ? 12 : 0,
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
              <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>6,7% CABE NA MEMÓRIA</span>
              <span style={{ color: 'rgba(255,255,255,0.8)' }}>1 FASE = ATÉ 30 MB</span>
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 2 (6.5s / 195f): ANOTAÇÃO VIVA DIRETO NO GAMEPLAY -> hf_diagram_64kb_spooling.mp4
 * Upstream rodando nítido em tela cheia no centro enquanto blocos de 64 KB atravessam
 * uma janela ativa na RAM no rodapé, sem cobrir o Crash na folha de vitória-régia.
 */
export const CrashSpooling64KB: React.FC = () => {
  const frame = useCurrentFrame();

  const hudOpacity = interpolate(frame, [0, 12, 180, 194], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Deslocamento contínuo da fita de blocos de 64 KB para a esquerda
  const beltOffset = interpolate(frame, [0, 195], [0, -540], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const blockIds = Array.from({ length: 12 }, (_, i) => i + 4); // #04 .. #15
  const pitch = 178; // 162px width + 16px gap
  const windowLeft = 610;
  const windowRight = 1310;

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      <style>{FONT_CSS}</style>

      {/* Gameplay real 100% nítido */}
      <OffthreadVideo
        src={staticFile('broll/crash_ps1/09_crash1_upstream_gameplay_no_loading.mp4')}
        startFrom={60}
        muted
        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
      />

      {/* Sombra sutil só nas bordas onde entra texto — centro 100% limpo */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: hudOpacity,
          background:
            'linear-gradient(180deg, rgba(6,12,8,0.62) 0%, rgba(6,12,8,0) 32%, rgba(6,12,8,0) 58%, rgba(6,12,8,0.86) 100%)',
        }}
      />

      {/* Chamada enxuta no topo direito */}
      <div
        style={{
          position: 'absolute',
          right: 64,
          top: 96,
          textAlign: 'right',
          opacity: hudOpacity,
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
            marginBottom: 6,
          }}
        >
          MEMÓRIA VIRTUAL VIA CD
        </div>
        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 64,
            fontWeight: 700,
            letterSpacing: '0.5px',
            lineHeight: 1.02,
            color: EPISODE_PALETTE.wumpaYellow,
            textShadow: '0 8px 24px rgba(0,0,0,0.9)',
          }}
        >
          BLOCOS DE 64 KB
        </div>
        <div
          style={{
            fontFamily: BODY_SANS,
            fontSize: 24,
            fontWeight: 700,
            color: EPISODE_PALETTE.photoPaper,
            textShadow: '0 3px 12px rgba(0,0,0,0.95)',
            marginTop: 8,
          }}
        >
          Streaming contínuo — zero loading.
        </div>
      </div>

      {/* Faixa da esteira no rodapé (bottom: 120 deixa o mascote no canto inferior direito 100% livre) */}
      <div
        style={{
          position: 'absolute',
          left: 80,
          right: 80,
          bottom: 120,
          height: 174,
          opacity: hudOpacity,
        }}
      >
        {/* Rótulo da janela ativa na RAM */}
        <div
          style={{
            position: 'absolute',
            left: windowLeft - 80,
            width: windowRight - windowLeft,
            top: 0,
            textAlign: 'center',
            fontFamily: 'Silkscreen, monospace',
            fontSize: 15,
            fontWeight: 700,
            letterSpacing: '1.5px',
            color: EPISODE_PALETTE.wumpaYellow,
            textShadow: '0 2px 8px rgba(0,0,0,0.95)',
          }}
        >
          JANELA ATIVA NA RAM • 2 MB
        </div>

        {/* Trilha recortada dos blocos */}
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: 28,
            height: 102,
            overflow: 'hidden',
            WebkitMaskImage:
              'linear-gradient(90deg, rgba(0,0,0,0) 0%, rgba(0,0,0,1) 10%, rgba(0,0,0,1) 90%, rgba(0,0,0,0) 100%)',
            maskImage:
              'linear-gradient(90deg, rgba(0,0,0,0) 0%, rgba(0,0,0,1) 10%, rgba(0,0,0,1) 90%, rgba(0,0,0,0) 100%)',
          }}
        >
          {blockIds.map((num, idx) => {
            const worldX = 310 + idx * pitch + beltOffset;
            const localX = worldX - 80;
            const centerX = worldX + 81;
            const inWindow = centerX >= windowLeft && centerX <= windowRight;
            const discarded = centerX < windowLeft;

            return (
              <div
                key={num}
                style={{
                  position: 'absolute',
                  left: localX,
                  top: 8,
                  width: 162,
                  height: 86,
                  borderRadius: 6,
                  backgroundColor: inWindow
                    ? 'rgba(250, 204, 21, 0.24)'
                    : discarded
                      ? 'rgba(15, 22, 18, 0.55)'
                      : 'rgba(15, 24, 18, 0.78)',
                  border: inWindow
                    ? `2.5px solid ${EPISODE_PALETTE.wumpaYellow}`
                    : discarded
                      ? '1.5px solid rgba(255,255,255,0.16)'
                      : `1.5px solid rgba(74, 222, 128, 0.55)`,
                  boxShadow: inWindow ? '0 8px 24px rgba(250,204,21,0.28)' : 'none',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  opacity: discarded ? 0.45 : 1,
                }}
              >
                <span
                  style={{
                    fontFamily: DISPLAY_SANS,
                    fontSize: 22,
                    fontWeight: 900,
                    color: inWindow ? EPISODE_PALETTE.wumpaYellow : EPISODE_PALETTE.inkPure,
                    lineHeight: 1.05,
                  }}
                >
                  64 KB
                </span>
                <span
                  style={{
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 12,
                    fontWeight: 700,
                    color: inWindow
                      ? EPISODE_PALETTE.photoPaper
                      : discarded
                        ? 'rgba(255,255,255,0.55)'
                        : EPISODE_PALETTE.jungleGreen,
                    marginTop: 5,
                  }}
                >
                  {`BLOCO #${num < 10 ? `0${num}` : num}`}
                </span>
              </div>
            );
          })}
        </div>

        {/* Moldura fixa da janela ativa da RAM sobre os blocos */}
        <div
          style={{
            position: 'absolute',
            left: windowLeft - 80,
            width: windowRight - windowLeft,
            top: 26,
            height: 106,
            borderRadius: 8,
            border: `3px solid ${EPISODE_PALETTE.wumpaYellow}`,
            boxShadow: '0 0 28px rgba(250, 204, 21, 0.32)',
            pointerEvents: 'none',
          }}
        />

        {/* Legenda de fluxo de 3 pontos na base da esteira */}
        <div
          style={{
            position: 'absolute',
            left: 110,
            right: 110,
            bottom: 4,
            display: 'flex',
            justifyContent: 'space-between',
            fontFamily: 'Silkscreen, monospace',
            fontSize: 14,
            fontWeight: 700,
            letterSpacing: '1.2px',
            textShadow: '0 2px 8px rgba(0,0,0,0.95)',
          }}
        >
          <span style={{ color: 'rgba(255,255,255,0.58)' }}>← DESCARTADO</span>
          <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>ATIVO NA RAM</span>
          <span style={{ color: EPISODE_PALETTE.jungleGreen }}>LÊ DO CD À FRENTE →</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/**
 * CENA 3 (6.5s / 195f): MONITOR DE HARDWARE REAL SOBRE BLUR -> hf_diagram_cd_spiral_track.mp4
 * Recorte vivo do leitor óptico de CD-ROM 2x do PS1 sobre gameplay desfocado +
 * contador 0 -> 120.000 leituras rompendo a marca de 70.000 recomendada pela Sony.
 */
export const CrashCDSpiralTrack: React.FC = () => {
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

  const rawReads = Math.round(
    interpolate(frame, [16, 128], [0, 120000], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );
  const formattedReads = rawReads.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const barPct = interpolate(rawReads, [0, 120000], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const overLimit = rawReads >= 70000;

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812' }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/crash_ps1/11_crash1_rolling_stones_path.mp4"
        startFrom={40}
        brightness={0.52}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Moldura fotográfica esquerda com vídeo real do canhão óptico do PS1 */}
        <div
          style={{
            position: 'absolute',
            left: 108,
            top: 208,
            width: 790,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: 11,
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.4deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              position: 'relative',
              width: '100%',
              height: 540,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#121514',
            }}
          >
            <OffthreadVideo
              src={staticFile('broll/crash_ps1/07_ps1_cdrom_laser_drive_close_up.mp4')}
              startFrom={30}
              muted
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                display: 'block',
              }}
            />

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
              LEITOR CD-ROM 2X • PS1
            </div>
          </div>
        </div>

        {/* Contador de impacto à direita */}
        <div
          style={{
            position: 'absolute',
            left: 982,
            top: 245,
            width: 825,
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
            TRILHA SEQUENCIAL NA ESPIRAL DO CD
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 108,
              fontWeight: 700,
              letterSpacing: '1px',
              lineHeight: 0.96,
              color: overLimit ? EPISODE_PALETTE.wumpaYellow : EPISODE_PALETTE.inkPure,
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            {formattedReads}
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 42,
              fontWeight: 700,
              letterSpacing: '1.5px',
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 4px 16px rgba(0,0,0,0.9)',
              marginTop: 8,
            }}
          >
            LEITURAS DE CD
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 28,
              fontWeight: 600,
              lineHeight: 1.32,
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 4px 16px rgba(0,0,0,0.92)',
              marginTop: 14,
            }}
          >
            Quase o dobro do limite oficial recomendado pela Sony.
          </div>

          {/* Barra comparativa 70.000 vs 120.000 */}
          <div style={{ marginTop: 34, width: 650, position: 'relative' }}>
            <div
              style={{
                position: 'relative',
                width: '100%',
                height: 16,
                borderRadius: 8,
                backgroundColor: 'rgba(255,255,255,0.2)',
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  width: `${barPct}%`,
                  height: '100%',
                  backgroundColor: overLimit
                    ? EPISODE_PALETTE.wumpaYellow
                    : EPISODE_PALETTE.jungleGreen,
                  borderRadius: 8,
                  boxShadow: '0 0 14px rgba(250, 204, 21, 0.7)',
                }}
              />
            </div>

            {/* Marcador vertical do limite oficial Sony em 58.3% (70k/120k) */}
            <div
              style={{
                position: 'absolute',
                left: '58.33%',
                top: -6,
                width: 3,
                height: 28,
                backgroundColor: EPISODE_PALETTE.sonyRed,
                boxShadow: '0 0 10px rgba(248,113,113,0.9)',
              }}
            />

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                marginTop: 12,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 13,
                fontWeight: 700,
                letterSpacing: '0.8px',
                textShadow: '0 2px 8px rgba(0,0,0,0.95)',
              }}
            >
              <span style={{ color: EPISODE_PALETTE.sonyRed }}>70.000 • LIMITE SONY</span>
              <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>120.000 • CRASH</span>
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 4 (6.5s / 195f): SILICON GRAPHICS + CORREDOR DE CÂMERA -> hf_diagram_sgi_visibility.mp4
 * Gameplay real do corredor (Boulder Chase) atrás; à esquerda, recorte da workstation SGI 1995;
 * à direita, conceito direto e cone mínimo de visibilidade pré-calculada.
 */
export const CrashSGIVisibility: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: frame - 8,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;
  const cardY = interpolate(enter, [0, 1], [36, 0]);

  const coneSweep = interpolate(frame, [20, 150], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const camX = interpolate(coneSweep, [0, 1], [110, 480]);
  const camY = interpolate(coneSweep, [0, 1], [120, 92]);

  const corridorTris = [
    { x: 140, y: 42 },
    { x: 240, y: 38 },
    { x: 345, y: 46 },
    { x: 455, y: 40 },
    { x: 565, y: 48 },
    { x: 675, y: 42 },
    { x: 775, y: 46 },
    { x: 185, y: 175 },
    { x: 295, y: 172 },
    { x: 405, y: 178 },
    { x: 515, y: 170 },
    { x: 625, y: 176 },
    { x: 735, y: 172 },
  ];

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812', overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      {/* Gameplay real do corredor Boulder Chase com leve desfoque atmosférico */}
      <AbsoluteFill
        style={{
          transform: 'scale(1.06)',
          filter: 'blur(9px) brightness(0.46) saturate(1.1)',
        }}
      >
        <OffthreadVideo
          src={staticFile('broll/crash_ps1/17_crash1_camera_corridor_chase_boulder.mp4')}
          startFrom={45}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background:
            'linear-gradient(90deg, rgba(8,14,10,0.58) 0%, rgba(8,14,10,0.42) 48%, rgba(8,14,10,0.72) 100%)',
        }}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Polaroid da estação Silicon Graphics à esquerda */}
        <div
          style={{
            position: 'absolute',
            left: 118,
            top: 162,
            width: 575,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: '11px 11px 56px 11px',
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.5deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              width: 553,
              height: 610,
              overflow: 'hidden',
              borderRadius: 3,
              backgroundColor: '#17191c',
            }}
          >
            <Img
              src={staticFile('broll/crash_ps1/sgi_workstation.jpg')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                objectPosition: '50% 34%',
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
              fontFamily: 'Silkscreen, monospace',
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: '1px',
              color: EPISODE_PALETTE.inkDark,
            }}
          >
            <span>SILICON GRAPHICS • 1995</span>
            <span style={{ color: '#c2410c' }}>PRÉ-CÁLCULO</span>
          </div>
        </div>

        {/* Texto de impacto + cone minimalista de visibilidade à direita */}
        <div
          style={{
            position: 'absolute',
            left: 775,
            top: 195,
            width: 1035,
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
            TABELA DE OCLUSÃO PRONTA
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 70,
              fontWeight: 700,
              letterSpacing: '0.5px',
              lineHeight: 1.05,
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 8px 26px rgba(0,0,0,0.88)',
            }}
          >
            SÓ O QUE A{' '}
            <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>CÂMERA VÊ</span>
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
            O PS1 não gasta CPU testando o que está escondido — a lista já vem gravada no CD.
          </div>

          {/* Diagrama linear limpo de 1 olhar: cone acende só os polígonos à frente */}
          <div style={{ marginTop: 44, width: 880 }}>
            <svg width={880} height={220} viewBox="0 0 880 220" style={{ overflow: 'visible' }}>
              <defs>
                <linearGradient id="v2FrustumBeam" x1="0%" y1="50%" x2="100%" y2="50%">
                  <stop offset="0%" stopColor={EPISODE_PALETTE.wumpaYellow} stopOpacity={0.34} />
                  <stop offset="100%" stopColor={EPISODE_PALETTE.wumpaYellow} stopOpacity={0.04} />
                </linearGradient>
              </defs>

              {/* Trilha do corredor */}
              <path
                d="M 40 120 Q 440 70 840 112"
                fill="none"
                stroke="rgba(255,255,255,0.22)"
                strokeWidth={2}
                strokeDasharray="8 8"
              />

              {/* Cone de visão acompanhando a câmera */}
              <polygon
                points={`${camX},${camY} ${camX + 275},${camY - 96} ${camX + 275},${camY + 96}`}
                fill="url(#v2FrustumBeam)"
                stroke={EPISODE_PALETTE.wumpaYellow}
                strokeWidth={2}
              />

              {corridorTris.map((t, i) => {
                const dx = t.x - camX;
                const dy = Math.abs(t.y - camY);
                const visible = dx > 12 && dx < 280 && dy < dx * 0.42;
                return (
                  <polygon
                    key={i}
                    points={`${t.x},${t.y - 11} ${t.x - 10},${t.y + 9} ${t.x + 10},${t.y + 9}`}
                    fill={visible ? EPISODE_PALETTE.wumpaYellow : 'transparent'}
                    stroke={visible ? EPISODE_PALETTE.wumpaYellow : 'rgba(255,255,255,0.24)'}
                    strokeWidth={1.6}
                    opacity={visible ? 1 : 0.45}
                  />
                );
              })}

              {/* Ponto da câmera */}
              <circle cx={camX} cy={camY} r={8} fill={EPISODE_PALETTE.inkPure} />
              <circle
                cx={camX}
                cy={camY}
                r={15}
                fill="none"
                stroke={EPISODE_PALETTE.wumpaYellow}
                strokeWidth={2.5}
              />
            </svg>

            <div
              style={{
                display: 'flex',
                gap: 34,
                marginTop: 8,
                fontFamily: 'Silkscreen, monospace',
                fontSize: 14,
                fontWeight: 700,
                letterSpacing: '1px',
                textShadow: '0 2px 8px rgba(0,0,0,0.95)',
              }}
            >
              <span style={{ color: EPISODE_PALETTE.wumpaYellow }}>▲ DESENHADO NO FRAME</span>
              <span style={{ color: 'rgba(255,255,255,0.52)' }}>△ IGNORADO ANTES DE RODAR</span>
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 5 (6.5s / 195f): MOMENTO ESPECIAL — SPLIT AO VIVO -> hf_diagram_320_vs_512.mp4
 * O único momento split-screen do episódio: gameplay real comparando 320x240 vs 512x240.
 * Margens livres no topo esquerdo e rodapé direito para respeitar o overlay do canal.
 */
export const CrashRes320vs512: React.FC = () => {
  const frame = useCurrentFrame();

  const wipeX = interpolate(frame, [32, 128], [76, 30], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.25, 1, 0.35, 1),
  });

  const fade = interpolate(frame, [0, 10, 182, 194], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const leftOp = interpolate(wipeX, [24, 48], [0.45, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const rightOp = interpolate(wipeX, [58, 86], [1, 0.35], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const videoSrc = staticFile('broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4');

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      <style>{FONT_CSS}</style>

      {/* Lado Esquerdo: simulação 320x240 padrão da época */}
      <AbsoluteFill style={{ opacity: fade }}>
        <OffthreadVideo
          src={videoSrc}
          startFrom={40}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'blur(2.4px) contrast(0.94)',
          }}
        />
      </AbsoluteFill>

      {/* Lado Direito: nitidez nativa 512x240 da Naughty Dog revelada pelo wipe */}
      <AbsoluteFill
        style={{
          opacity: fade,
          clipPath: `inset(0 0 0 ${wipeX}%)`,
        }}
      >
        <OffthreadVideo
          src={videoSrc}
          startFrom={40}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
          }}
        />
      </AbsoluteFill>

      {/* Gradiente sutil topo/rodapé esquerdo para legibilidade */}
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          opacity: fade,
          background:
            'linear-gradient(180deg, rgba(6,12,8,0.68) 0%, rgba(6,12,8,0) 32%, rgba(6,12,8,0) 76%, rgba(6,12,8,0.72) 100%)',
        }}
      />

      {/* Linha divisória luminosa Amarelo Wumpa */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          left: `${wipeX}%`,
          width: 4,
          marginLeft: -2,
          backgroundColor: EPISODE_PALETTE.wumpaYellow,
          boxShadow: '0 0 22px rgba(250, 204, 21, 0.92)',
          opacity: fade,
        }}
      />

      {/* Título Esquerdo (abaixo do selo PLAYSTATION • 1996) */}
      <div
        style={{
          position: 'absolute',
          left: 64,
          top: 118,
          opacity: fade * leftOp,
        }}
      >
        <div
          style={{
            fontFamily: 'Silkscreen, monospace',
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: '1.8px',
            color: EPISODE_PALETTE.photoPaper,
            textShadow: '0 2px 8px rgba(0,0,0,0.95)',
            marginBottom: 6,
          }}
        >
          PADRÃO PS1 • 1996
        </div>
        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 58,
            fontWeight: 700,
            letterSpacing: '1px',
            color: EPISODE_PALETTE.inkPure,
            textShadow: '0 6px 20px rgba(0,0,0,0.95)',
          }}
        >
          320 × 240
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
            color: EPISODE_PALETTE.jungleGreen,
            textShadow: '0 2px 8px rgba(0,0,0,0.95)',
            marginBottom: 6,
          }}
        >
          NAUGHTY DOG • +60% DETALHE
        </div>
        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 58,
            fontWeight: 700,
            letterSpacing: '1px',
            color: EPISODE_PALETTE.wumpaYellow,
            textShadow: '0 6px 20px rgba(0,0,0,0.95)',
          }}
        >
          512 × 240
        </div>
      </div>

      {/* Nota discreta no canto inferior esquerdo (longe do mascote) */}
      <div
        style={{
          position: 'absolute',
          left: 64,
          bottom: 58,
          opacity: fade,
          fontFamily: 'Silkscreen, monospace',
          fontSize: 15,
          fontWeight: 700,
          letterSpacing: '1.5px',
          color: EPISODE_PALETTE.photoPaper,
          textShadow: '0 2px 8px rgba(0,0,0,0.95)',
        }}
      >
        MODO DE VÍDEO ALTERNATIVO • HORIZONTAL EM ALTA
      </div>
    </AbsoluteFill>
  );
};

/**
 * CENA 6 (6.5s / 195f): FREEZE + PUNCH-IN NO GAMEPLAY -> hf_diagram_532_triangles.mp4
 * Crash correndo -> congela exatamente no frame 120 -> zoom + holofote orgânico ->
 * 532 TRIÂNGULOS + recorte da malha original -> descongela e segue correndo.
 */
export const Crash532Triangles: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const videoSrc = staticFile('broll/crash_ps1/26_crash1_native_512_crisp_beach.mp4');

  const camScale = interpolate(frame, [36, 52, 144, 158], [1, 1.26, 1.26, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const camX = interpolate(frame, [36, 52, 144, 158], [0, -155, -155, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const spotlightOpacity = interpolate(frame, [36, 48, 144, 156], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const textInOut = interpolate(frame, [40, 52, 142, 154], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const pointerProgress = interpolate(frame, [42, 62], [320, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const pointerFade = interpolate(frame, [40, 48, 142, 154], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const ringScale = spring({
    frame: frame - 38,
    fps,
    config: { damping: 16, stiffness: 180 },
  });

  const triangleCount = Math.round(
    interpolate(frame, [44, 72], [0, 532], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  const cutoutEnter = spring({
    frame: frame - 68,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const cutoutExit = interpolate(frame, [142, 154], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const cutoutOpacity = Math.min(1, Math.max(0, cutoutEnter)) * cutoutExit;
  const cutoutY = interpolate(cutoutEnter, [0, 1], [28, 0]);

  const textTranslateX = interpolate(frame, [40, 54], [24, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill
        style={{
          transform: `translateX(${camX}px) scale(${camScale})`,
          transformOrigin: '48% 58%',
        }}
      >
        <Sequence from={0} durationInFrames={36}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={84}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>

        <Sequence from={36} durationInFrames={122}>
          <Freeze frame={0}>
            <OffthreadVideo
              src={videoSrc}
              startFrom={120}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
          </Freeze>
        </Sequence>

        <Sequence from={158} durationInFrames={37}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={120}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>
      </AbsoluteFill>

      {/* Holofote suave mantendo a selva viva ao redor */}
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

      {/* Retículo centrado do corpo às botas + ponteira */}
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

      {/* Texto direto sobre o holofote */}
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
            fontSize: 132,
            fontWeight: 700,
            letterSpacing: '1px',
            lineHeight: 0.94,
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
            fontWeight: 700,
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

      {/* Mini polaroid tátil da malha original */}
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
    </AbsoluteFill>
  );
};

/**
 * CENA 7 (6.5s / 195f): TERMINAL UNIX / LISP 1995 SOBRE BLUR -> hf_diagram_gool_compiler.mp4
 * Recorte de janela IRIX 5.3 compilando código GOOL em bytecode ultraleve (< 64 KB)
 * sobre o gameplay do ataque giratório em blur.
 */
export const CrashGOOLCompiler: React.FC = () => {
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

  const codeLines = [
    '(state spin',
    '  (hit-crate)',
    '  (spawn-wumpa)',
    '  (next-frame))',
  ];
  const fullText = codeLines.join('\n');
  const typedChars = Math.round(
    interpolate(frame, [12, 92], [0, fullText.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );

  const hexTokens = ['1A', '04', 'FF', '2C', '08'];

  let offsetAcc = 0;
  const renderedLines = codeLines.map((ln) => {
    const startIdx = offsetAcc;
    offsetAcc += ln.length + 1;
    const count = Math.max(0, Math.min(ln.length, typedChars - startIdx));
    return ln.slice(0, count);
  });

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812' }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/crash_ps1/27_crash1_spin_attack_crates_beach.mp4"
        startFrom={30}
        brightness={0.50}
      />

      <AbsoluteFill style={{ opacity }}>
        {/* Moldura física retrô com janela SGI IRIX 5.3 */}
        <div
          style={{
            position: 'absolute',
            left: 108,
            top: 220,
            width: 790,
            backgroundColor: EPISODE_PALETTE.photoPaper,
            padding: 10,
            borderRadius: 6,
            boxShadow: '0 28px 64px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
            transform: `translateY(${cardY}px) rotate(-1.2deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              backgroundColor: EPISODE_PALETTE.terminalBg,
              borderRadius: 3,
              overflow: 'hidden',
              border: '1px solid #263329',
            }}
          >
            {/* Barra superior UNIX IRIX */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '12px 18px',
                backgroundColor: '#1a241d',
                borderBottom: '1px solid #2d3e32',
              }}
            >
              <span
                style={{
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 15,
                  fontWeight: 700,
                  letterSpacing: '1.2px',
                  color: EPISODE_PALETTE.wumpaYellow,
                }}
              >
                IRIX 5.3 — goolc.lisp
              </span>
              <span
                style={{
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 13,
                  color: EPISODE_PALETTE.jungleGreen,
                }}
              >
                LISP → PS1
              </span>
            </div>

            {/* Código GOOL digitando ao vivo */}
            <div
              style={{
                padding: '44px 36px 52px 36px',
                minHeight: 330,
                fontFamily: MONO_CODE,
                fontSize: 34,
                fontWeight: 700,
                lineHeight: 1.62,
                color: EPISODE_PALETTE.inkPure,
              }}
            >
              {renderedLines.map((line, i) => (
                <div
                  key={i}
                  style={{
                    color: i === 0 ? EPISODE_PALETTE.wumpaYellow : EPISODE_PALETTE.photoPaper,
                    whiteSpace: 'pre',
                    minHeight: 54,
                  }}
                >
                  {line}
                  {i === Math.min(codeLines.length - 1, Math.floor(typedChars / 15)) &&
                    frame % 16 < 9 && (
                      <span style={{ color: EPISODE_PALETTE.jungleGreen }}>▌</span>
                    )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Texto de impacto à direita */}
        <div
          style={{
            position: 'absolute',
            left: 980,
            top: 255,
            width: 825,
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
              marginBottom: 12,
            }}
          >
            CRIADA POR ANDY GAVIN
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 112,
              fontWeight: 700,
              letterSpacing: '2px',
              lineHeight: 0.96,
              color: EPISODE_PALETTE.wumpaYellow,
              textShadow: '0 10px 28px rgba(0,0,0,0.88)',
            }}
          >
            GOOL
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 38,
              fontWeight: 700,
              letterSpacing: '0.5px',
              color: EPISODE_PALETTE.inkPure,
              textShadow: '0 4px 16px rgba(0,0,0,0.9)',
              marginTop: 10,
            }}
          >
            Game Oriented Object LISP
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 28,
              fontWeight: 600,
              lineHeight: 1.35,
              color: EPISODE_PALETTE.photoPaper,
              textShadow: '0 4px 16px rgba(0,0,0,0.92)',
              marginTop: 18,
              maxWidth: 740,
            }}
          >
            Compilava direto em bytecode ultraleve (&lt; 64 KB) que cabia dentro dos blocos do CD.
          </div>

          {/* Pílulas enxutas de bytecode entrando sequencialmente */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              marginTop: 32,
            }}
          >
            {hexTokens.map((hex, i) => {
              const show = interpolate(frame, [60 + i * 10, 74 + i * 10], [0, 1], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              return (
                <div
                  key={hex}
                  style={{
                    opacity: show,
                    transform: `translateY(${interpolate(show, [0, 1], [10, 0])}px)`,
                    backgroundColor: 'rgba(250, 204, 21, 0.16)',
                    border: `2px solid ${EPISODE_PALETTE.wumpaYellow}`,
                    color: EPISODE_PALETTE.wumpaYellow,
                    fontFamily: 'Silkscreen, monospace',
                    fontSize: 22,
                    fontWeight: 700,
                    padding: '10px 16px',
                    borderRadius: 6,
                    boxShadow: '0 8px 20px rgba(0,0,0,0.45)',
                  }}
                >
                  {hex}
                </div>
              );
            })}
            <span
              style={{
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                fontWeight: 700,
                color: EPISODE_PALETTE.jungleGreen,
                marginLeft: 8,
                textShadow: '0 2px 8px rgba(0,0,0,0.9)',
              }}
            >
              BYTECODE
            </span>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 8 (6.5s / 195f): RETRATOS REAIS DE ANDY GAVIN & DAVE BAGGETT SOBRE BLUR -> hf_diagram_direct_registers.mp4
 * Duas polaroids sobrepostas de Andy Gavin e Dave Baggett sobre o gameplay em desfoque.
 */
export const CrashDirectRegisters: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enterAndy = spring({
    frame: frame - 6,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const enterDave = spring({
    frame: frame - 16,
    fps,
    config: { damping: 16, stiffness: 165 },
  });
  const fadeOut = interpolate(frame, [178, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const andyOp = Math.min(1, Math.max(0, enterAndy)) * fadeOut;
  const daveOp = Math.min(1, Math.max(0, enterDave)) * fadeOut;
  const andyY = interpolate(enterAndy, [0, 1], [38, 0]);
  const daveY = interpolate(enterDave, [0, 1], [44, 0]);

  return (
    <AbsoluteFill style={{ backgroundColor: '#101812' }}>
      <style>{FONT_CSS}</style>
      <BlurredGameplayBackdrop
        videoPath="broll/crash_ps1/06_crash1_jungle_rollers_forward.mp4"
        startFrom={70}
      />

      {/* Polaroid #1: Andy Gavin */}
      <div
        style={{
          position: 'absolute',
          left: 104,
          top: 132,
          width: 390,
          backgroundColor: EPISODE_PALETTE.photoPaper,
          padding: '10px 10px 46px 10px',
          borderRadius: 6,
          boxShadow: '0 26px 56px rgba(0,0,0,0.80), 0 6px 18px rgba(0,0,0,0.55)',
          opacity: andyOp,
          transform: `translateY(${andyY}px) rotate(-2.2deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            width: 370,
            height: 360,
            overflow: 'hidden',
            borderRadius: 3,
            backgroundColor: '#19191c',
          }}
        >
          <Img
            src={staticFile('broll/crash_ps1/andy_gavin_portrait.jpg')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: '50% 25%',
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
          <span>ANDY GAVIN</span>
          <span style={{ color: '#c2410c' }}>GOOL / ENGINE</span>
        </div>
      </div>

      {/* Polaroid #2: Dave Baggett (abaixo sem cobrir a legenda de cima) */}
      <div
        style={{
          position: 'absolute',
          left: 268,
          top: 562,
          width: 470,
          backgroundColor: EPISODE_PALETTE.photoPaper,
          padding: '10px 10px 46px 10px',
          borderRadius: 6,
          boxShadow: '0 28px 64px rgba(0,0,0,0.86), 0 6px 18px rgba(0,0,0,0.6)',
          opacity: daveOp,
          transform: `translateY(${daveY}px) rotate(2.1deg)`,
          transformOrigin: 'center center',
        }}
      >
        <div
          style={{
            width: 450,
            height: 276,
            overflow: 'hidden',
            borderRadius: 3,
            backgroundColor: '#19191c',
          }}
        >
          <Img
            src={staticFile('broll/crash_ps1/dave_baggett_portrait.jpg')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: '42% 22%',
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
          <span>DAVE BAGGETT</span>
          <span style={{ color: '#c2410c' }}>LOW-LEVEL PS1</span>
        </div>
      </div>

      {/* Texto de impacto à direita */}
      <div
        style={{
          position: 'absolute',
          left: 810,
          top: 315,
          width: 970,
          opacity: andyOp,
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
            fontSize: 70,
            fontWeight: 700,
            letterSpacing: '0.5px',
            lineHeight: 1.06,
            color: EPISODE_PALETTE.inkPure,
            textShadow: '0 8px 26px rgba(0,0,0,0.88)',
          }}
        >
          ANDY GAVIN &amp;
        </div>

        <div
          style={{
            fontFamily: DISPLAY_SANS,
            fontSize: 70,
            fontWeight: 700,
            letterSpacing: '0.5px',
            lineHeight: 1.06,
            color: EPISODE_PALETTE.wumpaYellow,
            textShadow: '0 8px 26px rgba(0,0,0,0.88)',
            marginBottom: 24,
          }}
        >
          DAVE BAGGETT
        </div>

        <div
          style={{
            fontFamily: BODY_SANS,
            fontSize: 32,
            fontWeight: 600,
            lineHeight: 1.36,
            color: EPISODE_PALETTE.photoPaper,
            textShadow: '0 4px 16px rgba(0,0,0,0.92)',
            maxWidth: 850,
          }}
        >
          Ignoraram as bibliotecas oficiais e falaram direto com os registradores do PlayStation.
        </div>
      </div>
    </AbsoluteFill>
  );
};

/**
 * COMPOSIÇÃO DE REVISÃO CONTÍNUA (52s / 1560f @ 30fps)
 * Reúne as 8 cenas V2 + selo/mascote do canal por cima + BGM e SFX discretos para audição/inspeção.
 */
export const CrashDocVisualsAll: React.FC = () => {
  const frame = useCurrentFrame();

  const bgmVolume = interpolate(frame, [0, 18, 1525, 1560], [0, 0.14, 0.14, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scenes: React.ComponentType[] = [
    CrashPS1RamMacro,
    CrashSpooling64KB,
    CrashCDSpiralTrack,
    CrashSGIVisibility,
    CrashRes320vs512,
    Crash532Triangles,
    CrashGOOLCompiler,
    CrashDirectRegisters,
  ];

  const sfxCues = [
    { from: 8, src: 'sfx/crash_ps1/sfx_ps1_lid_latch_snap.wav', vol: 0.25 },
    { from: 215, src: 'sfx/crash_ps1/sfx_crash_bounce_crate.wav', vol: 0.24 },
    { from: 405, src: 'sfx/crash_ps1/sfx_cdrom_disc_spinup_seek.wav', vol: 0.24 },
    { from: 605, src: 'sfx/crash_ps1/sfx_sgi_occlusion_scan.wav', vol: 0.22 },
    { from: 812, src: 'sfx/crash_ps1/sfx_crash_crystal_collect.wav', vol: 0.24 },
    { from: 1011, src: 'sfx/crash_ps1/sfx_crash_wumpa_collect.wav', vol: 0.28 },
    { from: 1188, src: 'sfx/crash_ps1/sfx_crash_spin_attack.wav', vol: 0.24 },
    { from: 1372, src: 'sfx/crash_ps1/sfx_crash_crystal_collect.wav', vol: 0.24 },
  ];

  return (
    <AbsoluteFill style={{ backgroundColor: '#0e1710' }}>
      {scenes.map((SceneComp, idx) => (
        <Sequence key={idx} from={idx * 195} durationInFrames={195}>
          <SceneComp />
        </Sequence>
      ))}

      {/* Overlay global de canal para representar exatamente como entra em BearPixelCrash */}
      <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
        <BearPixelChannelOverlay
          consoleLabel="PLAYSTATION • 1996"
          gameTitle="CRASH BANDICOOT"
          accentColor={EPISODE_PALETTE.wumpaYellow}
          secondaryColor={EPISODE_PALETTE.jungleGreen}
        />
      </AbsoluteFill>

      <Audio
        src={staticFile('music/crash_ps1/bgm_04_b4_vibrant_retro_pixel_groove.mp3')}
        loop
        volume={bgmVolume}
      />

      {sfxCues.map((ev, idx) => (
        <Sequence key={idx} from={ev.from} durationInFrames={60}>
          <Audio src={staticFile(ev.src)} volume={ev.vol} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
