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
 * Ep. 07 ("5 Jogos Que Parecem de PS3... Mas Rodavam no PS2!")
 * 4 Intervenções Visuais Cirúrgicas (Regra 85/15 — Estilo Bear Pixel V2):
 * - Protagonismo absoluto do gameplay e do arquivo real (zero slides pretos, zero caixas UI/KPI estilo IA).
 * - Tipografia direta com sombra limpa sobre a imagem + 1 dado-chave por cena (a voz explica o contexto).
 * - Paleta do Episódio: Azul PS2 (#38BDF8) + Âmbar Ouro (#F59E0B), com Alerta (#EF4444) restrito
 *   a estouro/limite e Roxo (#A855F7) restrito à tela secreta 640×448p de God of War II.
 * - Composições individuais: 195f (6.5s @ 30fps), sem áudio e sem overlay duplicado.
 */

const EP07 = {
  blue: '#38BDF8',
  amber: '#F59E0B',
  alert: '#EF4444',
  purple: '#C084FC',
  purpleBorder: '#A855F7',
  paper: '#F7F3E8',
  ink: '#FFFFFF',
  inkDark: '#111418',
  muted: '#CBD5E1',
  darkBase: '#080B10',
} as const;

const DISPLAY_SANS = '"Nimbus Sans", "Liberation Sans", "Noto Sans", sans-serif';
const BODY_SANS = '"Liberation Sans", "Noto Sans", "Helvetica Neue", Arial, sans-serif';
const CLEAN_SHADOW = '0 4px 18px rgba(0,0,0,0.92), 0 1px 4px rgba(0,0,0,0.96)';

const FONT_CSS = `
@font-face {
  font-family: 'Silkscreen';
  src: url('${staticFile('fonts/Silkscreen-Bold.ttf')}') format('truetype');
  font-weight: 700;
}
`;

/**
 * INTERVENÇÃO 1 (6.5s / 195f): PS2 (48,0 GB/s) vs PS3 (20,8 GB/s) — Padrão 2 Editorial
 * Recorte fotográfico físico do chip Emotion Engine + GS sobre gameplay em blur suave,
 * com comparação limpa por 2 barras proporcionais diretas (zero caixas opacas / zero UI genérica).
 * -> remotion-studio/public/broll/ps2_ps3/hf_diagram_ps2_bandwidth_bus.mp4
 */
export const PS2PS3BusBandwidthDiagram: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const cardSpring = spring({ frame: frame - 4, fps, config: { damping: 16, stiffness: 165 } });
  const textFade = interpolate(frame, [4, 16], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const ps2Val = interpolate(frame, [20, 64], [0, 48.0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const ps3Val = interpolate(frame, [42, 84], [0, 20.8], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const ps2Bar = interpolate(frame, [20, 68], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  // Proporção real honesta: 20.8 / 48.0 = 43.3%
  const ps3Bar = interpolate(frame, [42, 88], [0, 43.3], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const noteFade = interpolate(frame, [98, 116], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const cardY = interpolate(cardSpring, [0, 1], [34, 0]);
  const cardOp = Math.max(0, Math.min(1, cardSpring));

  return (
    <AbsoluteFill style={{ backgroundColor: EP07.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>
      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* Gameplay vivo desfocado ao fundo (nunca tela preta vazia) */}
        <AbsoluteFill style={{ filter: 'blur(13px) brightness(0.56)', transform: 'scale(1.06)' }}>
          <OffthreadVideo
            src={staticFile('broll/ps2_ps3/02_b1_gt4_and_gow2_teasers.mp4')}
            startFrom={72}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </AbsoluteFill>

        {/* Sombra sutil à direita só para contraste da tipografia direta */}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            background: 'linear-gradient(90deg, rgba(8,11,16,0.10) 0%, rgba(8,11,16,0.52) 55%, rgba(8,11,16,0.68) 100%)',
          }}
        />

        {/* ESQUERDA: Recorte fotográfico único da placa/chip real em moldura papel off-white */}
        <div
          style={{
            position: 'absolute',
            left: 118,
            top: 210,
            width: 660,
            opacity: cardOp,
            transform: `translateY(${cardY}px) rotate(-1.5deg)`,
            transformOrigin: 'center center',
          }}
        >
          <div
            style={{
              backgroundColor: EP07.paper,
              padding: '10px 10px 44px 10px',
              borderRadius: 5,
              boxShadow: '0 26px 60px rgba(0,0,0,0.78), 0 4px 14px rgba(0,0,0,0.45)',
              position: 'relative',
            }}
          >
            <div style={{ width: '100%', height: 500, overflow: 'hidden', borderRadius: 3, backgroundColor: '#11151B' }}>
              <Img
                src={staticFile('broll/ps2_ps3/arch_ps2_emotion_engine_chip.jpg')}
                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
              />
            </div>

            <div
              style={{
                position: 'absolute',
                left: 16,
                bottom: 12,
                right: 16,
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                color: EP07.inkDark,
              }}
            >
              <span>PS2 • EMOTION ENGINE + GS</span>
              <span style={{ color: '#0369A1' }}>4 MB EDRAM ON-DIE</span>
            </div>
          </div>
        </div>

        {/* DIREITA: Tipografia direta limpa sobre a cena (sem caixas/pílulas de IA) */}
        <div
          style={{
            position: 'absolute',
            left: 880,
            top: 238,
            width: 860,
            opacity: textFade,
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 18,
              letterSpacing: '2px',
              color: EP07.amber,
              textShadow: CLEAN_SHADOW,
              marginBottom: 18,
            }}
          >
            BANDA INTERNA DE MEMÓRIA
          </div>

          {/* PS2: 48,0 GB/s */}
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 8 }}>
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 92,
                fontWeight: 900,
                letterSpacing: '-2px',
                lineHeight: 0.94,
                color: EP07.blue,
                textShadow: CLEAN_SHADOW,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {ps2Val.toFixed(1).replace('.', ',')} GB/s
            </span>
            <span
              style={{
                fontFamily: 'Silkscreen, monospace',
                fontSize: 17,
                color: EP07.ink,
                textShadow: CLEAN_SHADOW,
              }}
            >
              PS2 • 2.560 BITS
            </span>
          </div>
          <div
            style={{
              width: '100%',
              height: 15,
              borderRadius: 8,
              backgroundColor: 'rgba(255,255,255,0.16)',
              overflow: 'hidden',
              marginBottom: 40,
            }}
          >
            <div
              style={{
                width: `${ps2Bar}%`,
                height: '100%',
                borderRadius: 8,
                backgroundColor: EP07.blue,
                boxShadow: '0 0 18px rgba(56,189,248,0.55)',
              }}
            />
          </div>

          {/* PS3: 20,8 GB/s */}
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 8 }}>
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 64,
                fontWeight: 800,
                letterSpacing: '-1.5px',
                lineHeight: 0.95,
                color: EP07.paper,
                opacity: 0.9,
                textShadow: CLEAN_SHADOW,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {ps3Val.toFixed(1).replace('.', ',')} GB/s
            </span>
            <span
              style={{
                fontFamily: 'Silkscreen, monospace',
                fontSize: 17,
                color: EP07.muted,
                textShadow: CLEAN_SHADOW,
              }}
            >
              PS3 • 128 BITS GDDR3
            </span>
          </div>
          <div
            style={{
              width: '100%',
              height: 15,
              borderRadius: 8,
              backgroundColor: 'rgba(255,255,255,0.16)',
              overflow: 'hidden',
              marginBottom: 30,
            }}
          >
            <div
              style={{
                width: `${ps3Bar}%`,
                height: '100%',
                borderRadius: 8,
                backgroundColor: EP07.amber,
              }}
            />
          </div>

          <div
            style={{
              opacity: noteFade,
              fontFamily: BODY_SANS,
              fontSize: 32,
              fontWeight: 700,
              color: EP07.ink,
              textShadow: CLEAN_SHADOW,
            }}
          >
            <span style={{ color: EP07.amber }}>2,3×</span> mais banda interna — sem sair do chip.
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * INTERVENÇÃO 2 (6.5s / 195f): GRAN TURISMO 4 — O TRUQUE DO 1080i NOS 4 MB DE EDRAM
 * Gameplay vivo em tela cheia (>80% livre e cores reais!) + apenas um medidor enxuto
 * na borda direita ilustrando a dobra física: 7,91 MB (estoura 4 MB) -> 1,58 MB (576×960 16-bit).
 * -> remotion-studio/public/broll/ps2_ps3/hf_diagram_gt4_edram_1080i.mp4
 */
export const GT4Edram1080iFoldingDiagram: React.FC = () => {
  const frame = useCurrentFrame();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const gaugeFade = interpolate(frame, [8, 22], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  // Escala vertical exata 1:1 no canto direito: 4,00 MB = 280px (1 MB = 70px; 7,91 MB = 554px)
  const DIE_H = 280;
  const full1080H = 554;
  const foldT = interpolate(frame, [48, 114], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });

  const barH = interpolate(foldT, [0, 0.36, 0.72, 1], [full1080H, 332, 221, 111]);
  const mbValue = interpolate(foldT, [0, 0.36, 0.72, 1], [7.91, 4.74, 3.16, 1.58]);
  const isOverflow = mbValue > 4.01;
  const stage = frame < 48 ? 0 : frame < 78 ? 1 : frame < 110 ? 2 : 3;
  const freeOp = interpolate(frame, [118, 134], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill style={{ backgroundColor: EP07.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>
      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* Gameplay vivo 1080i em tela cheia e brilho real (>80% do quadro totalmente livre) */}
        <OffthreadVideo
          src={staticFile('broll/ps2_ps3/12_b3_gt4_heat_haze_real_hardware.mp4')}
          startFrom={10}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />

        {/* Vinheta levíssima apenas na borda extrema direita onde sobe a régua de memória */}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            background: 'linear-gradient(90deg, rgba(8,11,16,0) 60%, rgba(8,11,16,0.58) 82%, rgba(8,11,16,0.78) 100%)',
          }}
        />

        {/* Coluna vertical minimalista na extrema direita (right: 136 abre espaço à direita p/ selo 4 MB; bottom: 138 respeita mascote) */}
        <div
          style={{
            position: 'absolute',
            right: 136,
            bottom: 138,
            width: 390,
            height: 620,
            display: 'flex',
            justifyContent: 'flex-end',
            alignItems: 'flex-end',
            opacity: gaugeFade,
            pointerEvents: 'none',
          }}
        >
          {/* Número principal + micro-status flutuando limpos à esquerda da coluna */}
          <div
            style={{
              marginRight: 22,
              marginBottom: barH > DIE_H ? DIE_H + 54 : Math.max(8, barH - 72),
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'flex-end',
            }}
          >
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 72,
                fontWeight: 900,
                lineHeight: 0.92,
                letterSpacing: '-2px',
                color: isOverflow ? EP07.alert : EP07.blue,
                textShadow: CLEAN_SHADOW,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {mbValue.toFixed(2).replace('.', ',')} MB
            </span>
            <span
              style={{
                fontFamily: 'Silkscreen, monospace',
                fontSize: 15,
                color: EP07.ink,
                textShadow: CLEAN_SHADOW,
                marginTop: 6,
                whiteSpace: 'nowrap',
              }}
            >
              {stage === 0 && '1080p • 32-BIT'}
              {stage === 1 && 'LARGURA 1920→576'}
              {stage === 2 && 'CAMPOS 576×960'}
              {stage === 3 && '576×960 • 16-BIT'}
            </span>
          </div>

          {/* Contêiner da altura exata de 4,00 MB */}
          <div
            style={{
              position: 'relative',
              width: 104,
              height: DIE_H,
              borderBottom: '2px solid rgba(248,250,252,0.45)',
              borderLeft: '2px dashed rgba(248,250,252,0.28)',
              borderRight: '2px dashed rgba(248,250,252,0.28)',
              backgroundColor: 'rgba(8,11,16,0.34)',
              display: 'flex',
              alignItems: 'flex-end',
              overflow: 'visible',
            }}
          >
            {/* Linha física do teto de 4,00 MB com rótulo na direita (zero colisão com números) */}
            <div
              style={{
                position: 'absolute',
                top: -2,
                left: -18,
                right: -96,
                borderTop: `3px dashed ${isOverflow ? EP07.alert : EP07.amber}`,
                zIndex: 6,
              }}
            >
              <span
                style={{
                  position: 'absolute',
                  right: 0,
                  top: -24,
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 15,
                  color: isOverflow ? '#FCA5A5' : EP07.amber,
                  textShadow: CLEAN_SHADOW,
                  whiteSpace: 'nowrap',
                }}
              >
                TETO 4 MB
              </span>
            </div>

            {/* Rótulo direto da sobra quando o framebuffer encolhe para 1,58 MB */}
            <div
              style={{
                position: 'absolute',
                top: 22,
                right: 126,
                opacity: freeOp,
                textAlign: 'right',
                whiteSpace: 'nowrap',
              }}
            >
              <div
                style={{
                  fontFamily: DISPLAY_SANS,
                  fontSize: 36,
                  fontWeight: 900,
                  color: EP07.amber,
                  textShadow: CLEAN_SHADOW,
                }}
              >
                +2,42 MB LIVRES
              </div>
              <div
                style={{
                  fontFamily: 'Silkscreen, monospace',
                  fontSize: 14,
                  color: EP07.ink,
                  textShadow: CLEAN_SHADOW,
                }}
              >
                TEXTURAS DA PISTA
              </div>
            </div>

            {/* Coluna sólida do framebuffer (flexShrink: 0 estoura para cima antes da dobra) */}
            <div
              style={{
                position: 'relative',
                width: '100%',
                height: barH,
                flexShrink: 0,
                backgroundColor: isOverflow ? 'rgba(239,68,68,0.84)' : 'rgba(56,189,248,0.88)',
                borderTop: `4px solid ${isOverflow ? '#FCA5A5' : '#E0F2FE'}`,
                boxShadow: '0 0 28px rgba(0,0,0,0.45)',
              }}
            >
              {stage >= 2 && (
                <div
                  style={{
                    position: 'absolute',
                    inset: 0,
                    backgroundImage:
                      'repeating-linear-gradient(180deg, rgba(0,0,0,0.28) 0px, rgba(0,0,0,0.28) 2px, transparent 2px, transparent 6px)',
                  }}
                />
              )}
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * INTERVENÇÃO 3 (6.5s / 195f): SHADOW OF THE COLOSSUS — PSEUDO-HDR (64×64) + 5 CAMADAS DE PELO
 * Padrão 3 Fiel (irmão direto de CrashProtoGameAnnotation):
 * Gameplay vivo -> Freeze + Punch-in na pelagem real -> Linha ponteira limpa direto nos pelos
 * + número herói sem caixa + micro-retículo 64×64 discreto -> Retoma ao vivo.
 * -> remotion-studio/public/broll/ps2_ps3/hf_diagram_sotc_hdr_fur_layers.mp4
 */
export const SotCPseudoHDRFurPipeline: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  // 0..22f vivo -> 22..170f Freeze + punch-in suave -> 170..195f devolve gameplay vivo
  const zoom = interpolate(frame, [20, 44, 168, 190], [1, 1.18, 1.18, 1.02], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const spotlightOp = interpolate(frame, [22, 34, 166, 180], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const textFade = interpolate(frame, [28, 42, 164, 178], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const pointerDraw = interpolate(frame, [32, 56], [420, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const hdrOp = interpolate(frame, [66, 82, 164, 178], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const hdrStep = Math.floor(interpolate(frame, [68, 114], [1, 9.9], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }));
  const textX = interpolate(spring({ frame: frame - 28, fps, config: { damping: 16, stiffness: 170 } }), [0, 1], [24, 0]);

  const videoClip = (
    <OffthreadVideo
      src={staticFile('broll/ps2_ps3/15_b4_intervention_3_freeze_punchin_sotc_fur_hdr.mp4')}
      startFrom={48}
      muted
      style={{
        width: '100%',
        height: '100%',
        objectFit: 'cover',
        transform: `scale(${zoom})`,
        transformOrigin: '45% 45%',
      }}
    />
  );

  return (
    <AbsoluteFill style={{ backgroundColor: EP07.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>
      <AbsoluteFill style={{ opacity: fadeOut }}>
        {frame < 22 || frame >= 170 ? videoClip : <Freeze frame={22}>{videoClip}</Freeze>}

        {/* Vinheta lateral orgânica mantendo o colosso totalmente aceso à esquerda/centro */}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            opacity: spotlightOp,
            background:
              'linear-gradient(90deg, rgba(8,11,16,0) 40%, rgba(8,11,16,0.46) 64%, rgba(8,11,16,0.72) 100%)',
          }}
        />

        {/* Linha vetorial limpa ligando o pelo real (865, 485) à tipografia da direita */}
        <svg
          width={1920}
          height={1080}
          viewBox="0 0 1920 1080"
          style={{ position: 'absolute', inset: 0, pointerEvents: 'none', opacity: textFade }}
        >
          <circle cx={865} cy={485} r={22} fill="rgba(56,189,248,0.12)" stroke={EP07.blue} strokeWidth={2.5} strokeDasharray="7 5" />
          <circle cx={865} cy={485} r={6.5} fill={EP07.blue} stroke="#FFFFFF" strokeWidth={2} />
          <polyline
            points="886,472 958,412 1190,412"
            fill="none"
            stroke={EP07.blue}
            strokeWidth={3.5}
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray={420}
            strokeDashoffset={pointerDraw}
          />
        </svg>

        {/* Micro-indicação limpa de Pseudo-HDR 64×64 no canto inferior esquerdo calmo (longe da barra/pedra clara) */}
        <div
          style={{
            position: 'absolute',
            left: 58,
            bottom: 66,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            opacity: hdrOp,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              width: 58,
              height: 58,
              border: `2px solid ${EP07.amber}`,
              backgroundImage:
                'linear-gradient(rgba(245,158,11,0.34) 1px, transparent 1px), linear-gradient(90deg, rgba(245,158,11,0.34) 1px, transparent 1px)',
              backgroundSize: '14.5px 14.5px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 4px 16px rgba(0,0,0,0.65)',
            }}
          >
            <span style={{ fontFamily: 'Silkscreen, monospace', fontSize: 13, color: '#FEF3C7', textShadow: CLEAN_SHADOW }}>
              64²
            </span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span style={{ fontFamily: 'Silkscreen, monospace', fontSize: 16, color: EP07.amber, textShadow: CLEAN_SHADOW }}>
              PSEUDO-HDR • {hdrStep}/9 ETAPAS
            </span>
            <span style={{ fontFamily: BODY_SANS, fontSize: 21, fontWeight: 700, color: EP07.ink, textShadow: CLEAN_SHADOW }}>
              Z-buffer em 64×64 somando a luz.
            </span>
          </div>
        </div>

        {/* DIREITA: Número de impacto direto sobre o jogo (estilo 532 do Crash, sem caixas) */}
        <div
          style={{
            position: 'absolute',
            left: 1215,
            top: 280,
            width: 620,
            opacity: textFade,
            transform: `translateX(${textX}px)`,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              fontFamily: 'Silkscreen, monospace',
              fontSize: 17,
              letterSpacing: '2px',
              color: EP07.amber,
              textShadow: CLEAN_SHADOW,
              marginBottom: 10,
            }}
          >
            UNIDADE VETORIAL VU1
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 22 }}>
            <span
              style={{
                fontFamily: DISPLAY_SANS,
                fontSize: 132,
                fontWeight: 900,
                lineHeight: 0.88,
                color: EP07.blue,
                textShadow: CLEAN_SHADOW,
              }}
            >
              5
            </span>
            {/* 5 micro-traços finos discretos simbolizando as 5 passagens em camadas */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 7, paddingTop: 6 }}>
              {[0, 1, 2, 3, 4].map((layer) => (
                <div
                  key={layer}
                  style={{
                    width: 48 - layer * 3,
                    height: 4,
                    borderRadius: 2,
                    backgroundColor: layer === 0 ? EP07.amber : EP07.blue,
                    opacity: 1 - layer * 0.14,
                    boxShadow: '0 2px 6px rgba(0,0,0,0.8)',
                  }}
                />
              ))}
            </div>
          </div>

          <div
            style={{
              fontFamily: DISPLAY_SANS,
              fontSize: 42,
              fontWeight: 900,
              letterSpacing: '1px',
              color: EP07.ink,
              textShadow: CLEAN_SHADOW,
              marginTop: 8,
            }}
          >
            CAMADAS DE PELO
          </div>

          <div
            style={{
              fontFamily: BODY_SANS,
              fontSize: 25,
              fontWeight: 600,
              lineHeight: 1.32,
              color: EP07.paper,
              textShadow: CLEAN_SHADOW,
              marginTop: 10,
              maxWidth: 500,
            }}
          >
            Brilho, stencil e IK calculados na raça.
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * INTERVENÇÃO 4 (6.5s / 195f): GOD OF WAR II — COMPARATIVO PURO LADO A LADO (PS2 VS PS3)
 * Apenas as duas cenas idênticas e sincronizadas lado a lado (PS2 2007 à esquerda vs PS3 2009 à direita),
 * sem gráficos de FPS tampando a tela, sem diagramas no rodapé — revelando direto na imagem a
 * diferença de serrilhado, textura de pele e relevo na armadura.
 * -> remotion-studio/public/broll/ps2_ps3/hf_diagram_gow2_ps2_vs_ps3_collection.mp4
 */
export const GoW2Split480pVs720pShowcase: React.FC = () => {
  const frame = useCurrentFrame();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const labelOp = interpolate(frame, [8, 22], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill style={{ backgroundColor: EP07.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>
      <AbsoluteFill style={{ opacity: fadeOut }}>
        <OffthreadVideo
          src={staticFile('broll/ps2_ps3/src_gow2_ps2_vs_ps3_kratos_split.mp4')}
          startFrom={4}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />

        {/* Divisor fino central separando PS2 (esq) e PS3 (dir) */}
        <div
          style={{
            position: 'absolute',
            left: 959,
            top: 0,
            bottom: 0,
            width: 2,
            backgroundColor: EP07.amber,
            opacity: 0.9,
          }}
        />

        {/* Apenas identificação mínima das duas versões lado a lado (zero diagramas / zero texto extra) */}
        <div
          style={{
            position: 'absolute',
            left: 56,
            top: 106,
            fontFamily: 'Silkscreen, monospace',
            fontSize: 22,
            color: EP07.amber,
            textShadow: CLEAN_SHADOW,
            opacity: labelOp,
          }}
        >
          PS2 (2007) • 512×448
        </div>

        <div
          style={{
            position: 'absolute',
            right: 56,
            top: 106,
            fontFamily: 'Silkscreen, monospace',
            fontSize: 22,
            color: EP07.blue,
            textShadow: CLEAN_SHADOW,
            opacity: labelOp,
          }}
        >
          PS3 (2009) • 720p (60 FPS)
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * REEL COMBINADO DE REVISÃO (26.0s / 780f): PS2PS3DocVisualsAll
 */
export const PS2PS3DocVisualsAll: React.FC = () => {
  const frame = useCurrentFrame();
  const bgmVolume = interpolate(frame, [0, 18, 750, 780], [0, 0.16, 0.16, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scenes: Array<{ Comp: React.FC; title: string; console: string }> = [
    { Comp: PS2PS3BusBandwidthDiagram, console: 'PLAYSTATION 2 • 2000', title: '48 GB/s vs PS3 20,8 GB/s' },
    { Comp: GT4Edram1080iFoldingDiagram, console: 'PLAYSTATION 2 • 2004', title: 'GRAN TURISMO 4' },
    { Comp: SotCPseudoHDRFurPipeline, console: 'PLAYSTATION 2 • 2005', title: 'SHADOW OF THE COLOSSUS' },
    { Comp: GoW2Split480pVs720pShowcase, console: 'PLAYSTATION 2 • 2007', title: 'GOD OF WAR II' },
  ];

  const activeIdx = Math.min(3, Math.floor(frame / 195));
  const current = scenes[activeIdx];

  return (
    <AbsoluteFill style={{ backgroundColor: EP07.darkBase }}>
      {scenes.map((sc, idx) => (
        <Sequence key={idx} from={idx * 195} durationInFrames={195}>
          <sc.Comp />
        </Sequence>
      ))}

      <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
        <BearPixelChannelOverlay
          consoleLabel={current.console}
          gameTitle={current.title}
          accentColor={EP07.blue}
          secondaryColor={EP07.amber}
        />
      </AbsoluteFill>

      <Audio src={staticFile('music/ps2_ps3/bgm_01_b1_ps2_eeprom_pulse.mp3')} loop volume={bgmVolume} />
    </AbsoluteFill>
  );
};
