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
 * Coleção V3 — 5 Intervenções Visuais 100% Nativas de GTA: San Andreas (PlayStation 2, 2004).
 * Quebra total de template em relação a Crash (PS1) e RE2 (N64):
 * - ZERO Polaroids off-white inclinadas, ZERO Pixelify/Silkscreen 8-bit, ZERO círculos pontilhados repetidos.
 * - Tipografia autêntica GTA/CA: 'Anton' (títulos com contorno preto grosso), 'Pirata One'
 *   (Old English de Los Santos/San Andreas) e 'Barlow Condensed' (placas de rodovia & HUD).
 * - 5 metáforas visuais únicas e distintas entre si:
 *   1) GTAPS2HardwareMacro   -> Colagem estilo capa Stephen Bliss (gutters #090909) + Stat Bars CJ
 *   2) GTADvdStreamingBlocks -> Mapa satélite real do Pause + Radar dinâmico + blocos 2KB/4KB + Rádio
 *   3) GTASharedLodFreeze    -> Câmera 35mm do CJ + Wireframe arquitetônico diegético sobre Los Santos
 *   4) GTATrafficPoolFreeze  -> Placa rodoviária suspensa da Califórnia + setas GTA (▼) nos carros reais
 *   5) GTAFogTimecycSplit    -> Divisão estilo HQ GTA + amostras climáticas timecyc.dat (LS / SF / LV)
 */

const GTA_PALETTE = {
  inkBlack: '#090909',
  hudGreen: '#48B968',
  groveBright: '#4ADE80',
  sunsetGold: '#F59E0B',
  creamWhite: '#F7F3E8',
  steelBlue: '#7DA7D9',
  freewayGreen: '#0F5C3A',
  alertRed: '#DC2626',
  losSantosOrange: '#E8832A',
  sanFierroMist: '#8FA8B8',
  lasVenturasSand: '#D9A441',
} as const;

const DISPLAY_GTA = "'Anton', 'Barlow Condensed', Impact, sans-serif";
const GOTHIC_GTA = "'Pirata One', Georgia, serif";
const HUD_CONDENSED = "'Barlow Condensed', 'Liberation Sans', sans-serif";

const GTA_STROKE_SM =
  '-2px -2px 0 #090909, 2px -2px 0 #090909, -2px 2px 0 #090909, 2px 2px 0 #090909, 0 4px 10px rgba(0,0,0,0.85)';
const GTA_STROKE_LG =
  '-3px -3px 0 #090909, 3px -3px 0 #090909, -3px 3px 0 #090909, 3px 3px 0 #090909, -3px 0 0 #090909, 3px 0 0 #090909, 0 8px 20px rgba(0,0,0,0.92)';

const FONT_CSS = `
@font-face {
  font-family: 'Anton';
  src: url('${staticFile('fonts/Anton-Regular.ttf')}') format('truetype');
  font-weight: 400;
  font-style: normal;
  font-display: block;
}
@font-face {
  font-family: 'Pirata One';
  src: url('${staticFile('fonts/PirataOne-Regular.ttf')}') format('truetype');
  font-weight: 400;
  font-style: normal;
  font-display: block;
}
@font-face {
  font-family: 'Barlow Condensed';
  src: url('${staticFile('fonts/BarlowCondensed-Bold.ttf')}') format('truetype');
  font-weight: 700;
  font-style: normal;
  font-display: block;
}
`;

const StatBarRow: React.FC<{
  label: string;
  valueText: string;
  fillPct: number;
  barColor: string;
}> = ({ label, valueText, fillPct, barColor }) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
      <span
        style={{
          fontFamily: HUD_CONDENSED,
          fontSize: 23,
          fontWeight: 700,
          letterSpacing: '1.2px',
          color: GTA_PALETTE.creamWhite,
          textShadow: GTA_STROKE_SM,
        }}
      >
        {label}
      </span>
      <span
        style={{
          fontFamily: DISPLAY_GTA,
          fontSize: 28,
          letterSpacing: '0.8px',
          color: barColor,
          textShadow: GTA_STROKE_SM,
        }}
      >
        {valueText}
      </span>
    </div>
    <div
      style={{
        position: 'relative',
        height: 22,
        width: '100%',
        backgroundColor: '#1B1E23',
        border: `4px solid ${GTA_PALETTE.inkBlack}`,
        boxShadow: 'inset 0 2px 6px rgba(0,0,0,0.8)',
      }}
    >
      <div
        style={{
          height: '100%',
          width: `${Math.max(0, Math.min(100, fillPct))}%`,
          backgroundColor: barColor,
        }}
      />
    </div>
  </div>
);

/**
 * CENA 1 (6.5s / 195f): COLAGEM ESTILO CAPA GTA (STEPHEN BLISS) + PLACA PS2 + STAT BARS DO CJ
 * -> public/broll/gta_sa_ps2/hf_diagram_gta_ps2_hardware.mp4
 */
export const GTAPS2HardwareMacro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const p1Spring = spring({ frame, fps, config: { damping: 16, stiffness: 185 } });
  const p2Spring = spring({ frame: frame - 8, fps, config: { damping: 16, stiffness: 185 } });
  const p3Spring = spring({ frame: frame - 14, fps, config: { damping: 16, stiffness: 185 } });
  const fadeOut = interpolate(frame, [180, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const ramCount = Math.round(
    interpolate(frame, [24, 62], [0, 32], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );
  const vramCount = Math.round(
    interpolate(frame, [42, 76], [0, 4], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );
  const chipPulse = interpolate(frame, [30, 56], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const p1X = interpolate(p1Spring, [0, 1], [-80, 0]);
  const p2Y = interpolate(p2Spring, [0, 1], [70, 0]);
  const p3X = interpolate(p3Spring, [0, 1], [80, 0]);

  return (
    <AbsoluteFill style={{ backgroundColor: GTA_PALETTE.inkBlack, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* QUADRO 1 (Topo Esquerdo): Gameplay pôr do sol Los Santos + Caligrafia San Andreas */}
        <div
          style={{
            position: 'absolute',
            left: 22,
            top: 22,
            width: 1012,
            height: 588,
            border: `9px solid ${GTA_PALETTE.inkBlack}`,
            backgroundColor: '#16110B',
            overflow: 'hidden',
            transform: `translateX(${p1X}px)`,
            opacity: Math.min(1, p1Spring),
          }}
        >
          <OffthreadVideo
            src={staticFile('broll/gta_sa_ps2/04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4')}
            startFrom={45}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background:
                'linear-gradient(180deg, rgba(9,9,9,0.08) 38%, rgba(9,9,9,0.88) 100%)',
            }}
          />
          <div style={{ position: 'absolute', left: 34, bottom: 26, right: 34 }}>
            <div
              style={{
                fontFamily: GOTHIC_GTA,
                fontSize: 104,
                lineHeight: 0.94,
                color: GTA_PALETTE.creamWhite,
                textShadow: GTA_STROKE_LG,
              }}
            >
              San Andreas
            </div>
            <div
              style={{
                display: 'inline-block',
                marginTop: 10,
                backgroundColor: GTA_PALETTE.sunsetGold,
                color: GTA_PALETTE.inkBlack,
                border: `4px solid ${GTA_PALETTE.inkBlack}`,
                padding: '4px 16px',
                fontFamily: HUD_CONDENSED,
                fontSize: 25,
                fontWeight: 700,
                letterSpacing: '1.4px',
              }}
            >
              3 CIDADES • 38 KM² • SEM LOADING ENTRE REGIÕES
            </div>
          </div>
        </div>

        {/* QUADRO 2 (Inferior Esquerdo): Grove Street ao vivo + HUD Verde Clássico ($00032MB) */}
        <div
          style={{
            position: 'absolute',
            left: 22,
            top: 626,
            width: 1012,
            height: 432,
            border: `9px solid ${GTA_PALETTE.inkBlack}`,
            backgroundColor: '#0E140E',
            overflow: 'hidden',
            transform: `translateY(${p2Y}px)`,
            opacity: Math.min(1, Math.max(0, p2Spring)),
          }}
        >
          <OffthreadVideo
            src={staticFile('broll/gta_sa_ps2/05_b1_gta_sa_ps2_grove_street_afternoon_cruise.mp4')}
            startFrom={30}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background:
                'linear-gradient(90deg, rgba(9,9,9,0.86) 0%, rgba(9,9,9,0.48) 58%, rgba(9,9,9,0.18) 100%)',
            }}
          />
          <div style={{ position: 'absolute', left: 34, top: 34, right: 34 }}>
            <div
              style={{
                fontFamily: HUD_CONDENSED,
                fontSize: 23,
                fontWeight: 700,
                letterSpacing: '1.6px',
                color: GTA_PALETTE.sunsetGold,
                textShadow: GTA_STROKE_SM,
              }}
            >
              ORÇAMENTO DE HARDWARE • PLAYSTATION 2 (2000)
            </div>
            <div
              style={{
                fontFamily: DISPLAY_GTA,
                fontSize: 120,
                lineHeight: 0.96,
                letterSpacing: '2px',
                color: GTA_PALETTE.hudGreen,
                textShadow: GTA_STROKE_LG,
                marginTop: 8,
              }}
            >
              {`${String(ramCount).padStart(3, '0')} MB RAM`}
            </div>
            <div
              style={{
                fontFamily: DISPLAY_GTA,
                fontSize: 42,
                letterSpacing: '1px',
                color: GTA_PALETTE.creamWhite,
                textShadow: GTA_STROKE_SM,
                marginTop: 6,
              }}
            >
              1 ÚNICO DVD5 (4,7 GB) • MENOR QUE 1 APP HOJE
            </div>
          </div>
        </div>

        {/* QUADRO 3 (Coluna Direita Inteira): Placa GH-013 real + Stat Bars estilo GTA SA */}
        <div
          style={{
            position: 'absolute',
            left: 1050,
            top: 22,
            width: 848,
            height: 1036,
            border: `9px solid ${GTA_PALETTE.inkBlack}`,
            backgroundColor: '#12151A',
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            transform: `translateX(${p3X}px)`,
            opacity: Math.min(1, Math.max(0, p3Spring)),
          }}
        >
          {/* Topo 63%: Placa-mãe real GH-013 enquadrada nos chips reais */}
          <div
            style={{
              position: 'relative',
              width: 830,
              height: 642,
              overflow: 'hidden',
              backgroundColor: '#0E1410',
              borderBottom: `9px solid ${GTA_PALETTE.inkBlack}`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <div
              style={{
                position: 'relative',
                width: 830,
                height: 541,
                transform: 'scale(1.88)',
                transformOrigin: '14% 34%',
              }}
            >
              <Img
                src={staticFile('broll/gta_sa_ps2/ps2_motherboard_top.jpg')}
                style={{ width: '100%', height: '100%', display: 'block' }}
              />

              {/* 2x16 MB RDRAM */}
              <div
                style={{
                  position: 'absolute',
                  left: '7.1%',
                  top: '41.5%',
                  width: '8.8%',
                  height: '31.9%',
                  border: `2.5px solid ${GTA_PALETTE.groveBright}`,
                  backgroundColor: 'rgba(74, 222, 128, 0.24)',
                  opacity: chipPulse,
                }}
              >
                <span
                  style={{
                    position: 'absolute',
                    left: -2,
                    top: -21,
                    backgroundColor: GTA_PALETTE.groveBright,
                    color: GTA_PALETTE.inkBlack,
                    border: `2px solid ${GTA_PALETTE.inkBlack}`,
                    fontFamily: HUD_CONDENSED,
                    fontSize: 10,
                    fontWeight: 700,
                    padding: '1px 5px',
                    whiteSpace: 'nowrap',
                  }}
                >
                  RDRAM 32 MB
                </span>
              </div>

              {/* GS 4 MB eDRAM */}
              <div
                style={{
                  position: 'absolute',
                  left: '21.7%',
                  top: '19.5%',
                  width: '15.5%',
                  height: '24.7%',
                  border: `2.5px solid ${GTA_PALETTE.sunsetGold}`,
                  backgroundColor: 'rgba(245, 158, 11, 0.25)',
                  opacity: chipPulse,
                }}
              >
                <span
                  style={{
                    position: 'absolute',
                    right: -2,
                    top: -21,
                    backgroundColor: GTA_PALETTE.sunsetGold,
                    color: GTA_PALETTE.inkBlack,
                    border: `2px solid ${GTA_PALETTE.inkBlack}`,
                    fontFamily: HUD_CONDENSED,
                    fontSize: 10,
                    fontWeight: 700,
                    padding: '1px 5px',
                    whiteSpace: 'nowrap',
                  }}
                >
                  GS 4 MB eDRAM
                </span>
              </div>

              {/* Emotion Engine 300 MHz */}
              <div
                style={{
                  position: 'absolute',
                  left: '19.4%',
                  top: '47.3%',
                  width: '15.8%',
                  height: '24.3%',
                  border: `2px solid ${GTA_PALETTE.creamWhite}`,
                  backgroundColor: 'rgba(247, 243, 232, 0.14)',
                  opacity: chipPulse,
                }}
              >
                <span
                  style={{
                    position: 'absolute',
                    left: 0,
                    bottom: -21,
                    backgroundColor: GTA_PALETTE.inkBlack,
                    color: GTA_PALETTE.creamWhite,
                    border: `2px solid ${GTA_PALETTE.creamWhite}`,
                    fontFamily: HUD_CONDENSED,
                    fontSize: 10,
                    fontWeight: 700,
                    padding: '1px 5px',
                    whiteSpace: 'nowrap',
                  }}
                >
                  EE • 300 MHz
                </span>
              </div>
            </div>
          </div>

          {/* Rodapé 37%: Stat Bars do CJ adaptadas para Hardware PS2 */}
          <div
            style={{
              flex: 1,
              padding: '24px 34px',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
              backgroundColor: '#14171D',
            }}
          >
            <StatBarRow
              label="MEMÓRIA RAM PRINCIPAL (RDRAM)"
              valueText={`${ramCount} MB`}
              fillPct={interpolate(frame, [24, 70], [0, 32], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })}
              barColor={GTA_PALETTE.hudGreen}
            />
            <StatBarRow
              label="MEMÓRIA DE VÍDEO (eDRAM)"
              valueText={`${vramCount} MB`}
              fillPct={interpolate(frame, [38, 80], [0, 14], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })}
              barColor={GTA_PALETTE.sunsetGold}
            />
            <StatBarRow
              label="CLOCK EMOTION ENGINE + 11 RÁDIOS"
              valueText="300 MHz"
              fillPct={interpolate(frame, [48, 90], [0, 48], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })}
              barColor={GTA_PALETTE.steelBlue}
            />
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const STREAM_SECTORS = [
  { label: '4 KB', sub: 'APAGADO', x: -195, y: 125, state: 'evict' },
  { label: '2 KB', sub: 'RUA ATUAL', x: -55, y: 40, state: 'active' },
  { label: '4 KB', sub: 'TRÁFEGO', x: 70, y: -35, state: 'active' },
  { label: '4 KB', sub: 'NOVO SETOR', x: 195, y: -115, state: 'load' },
  { label: '2 KB', sub: 'RÁDIO STREAM', x: -110, y: -115, state: 'active' },
] as const;

const RADIO_STATIONS = [
  'RADIO LOS SANTOS',
  'K-DST • THE DUST',
  'BOUNCE FM',
  'RADIO X • 150+ FAIXAS',
] as const;

/**
 * CENA 2 (6.5s / 195f): MAPA SATÉLITE REAL DO PAUSE + ANEL DE STREAMING 2 KB / 4 KB + RÁDIO
 * -> public/broll/gta_sa_ps2/hf_diagram_gta_dvd_blocks.mp4
 */
export const GTADvdStreamingBlocks: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({ frame: frame - 4, fps, config: { damping: 16, stiffness: 165 } });
  const fadeOut = interpolate(frame, [179, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const opacity = Math.min(1, Math.max(0, enter)) * fadeOut;

  // Pan cinematográfico no mapa real de San Andreas: Los Santos (LS) -> Red County / Centro
  const mapX = interpolate(frame, [0, 194], [-420, -240]);
  const mapY = interpolate(frame, [0, 194], [-680, -450]);
  const ringRot = interpolate(frame, [0, 194], [0, 42]);
  const stationIdx = Math.min(3, Math.floor(frame / 48));

  return (
    <AbsoluteFill style={{ backgroundColor: '#0A0D10', overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      {/* Mapa real completo de GTA San Andreas (1536x1536 escalado) */}
      <AbsoluteFill style={{ opacity }}>
        <Img
          src={staticFile('broll/gta_sa_ps2/gta_sa_san_andreas_full_map.png')}
          style={{
            position: 'absolute',
            left: 0,
            top: 0,
            width: 2450,
            height: 2450,
            transform: `translate(${mapX}px, ${mapY}px)`,
            filter: 'brightness(0.72) contrast(1.12) saturate(1.15)',
          }}
        />
        {/* Vinheta e contraste Pause Menu */}
        <AbsoluteFill
          style={{
            background:
              'radial-gradient(circle at 52% 54%, rgba(10,14,18,0.12) 22%, rgba(9,11,14,0.80) 85%)',
          }}
        />
      </AbsoluteFill>

      {/* Anel Móvel RenderWare / Adam Fowler centrado na janela de streaming */}
      <div
        style={{
          position: 'absolute',
          left: 980,
          top: 565,
          width: 0,
          height: 0,
          opacity,
        }}
      >
        {/* Círculo externo rotativo do buffer em tempo real */}
        <div
          style={{
            position: 'absolute',
            left: -305,
            top: -305,
            width: 610,
            height: 610,
            borderRadius: '50%',
            border: `4px dashed ${GTA_PALETTE.hudGreen}`,
            backgroundColor: 'rgba(9, 15, 12, 0.28)',
            boxShadow: '0 0 40px rgba(72, 185, 104, 0.35), inset 0 0 40px rgba(0,0,0,0.5)',
            transform: `rotate(${ringRot}deg)`,
          }}
        />

        {/* Blocos fixos de 2 KB e 4 KB dentro da janela móvel no mapa */}
        {STREAM_SECTORS.map((sec, idx) => {
          const isEvict = sec.state === 'evict';
          const isLoad = sec.state === 'load';
          const bg = isEvict
            ? 'rgba(220, 38, 38, 0.88)'
            : isLoad
              ? GTA_PALETTE.sunsetGold
              : GTA_PALETTE.hudGreen;
          const shift = isEvict
            ? interpolate(frame, [45, 125], [0, -35], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
            : isLoad
              ? interpolate(frame, [45, 125], [35, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
              : 0;
          const blkOp = isEvict
            ? interpolate(frame, [55, 130], [1, 0.32], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
            : 1;
          return (
            <div
              key={idx}
              style={{
                position: 'absolute',
                left: sec.x - 74 + shift,
                top: sec.y - 42,
                width: 148,
                padding: '8px 10px',
                backgroundColor: bg,
                border: `4px solid ${GTA_PALETTE.inkBlack}`,
                boxShadow: '0 8px 20px rgba(0,0,0,0.75)',
                opacity: blkOp,
                textAlign: 'center',
              }}
            >
              <div
                style={{
                  fontFamily: DISPLAY_GTA,
                  fontSize: 34,
                  lineHeight: 1,
                  color: isEvict ? GTA_PALETTE.creamWhite : GTA_PALETTE.inkBlack,
                }}
              >
                {sec.label}
              </div>
              <div
                style={{
                  fontFamily: HUD_CONDENSED,
                  fontSize: 16,
                  fontWeight: 700,
                  letterSpacing: '0.8px',
                  marginTop: 2,
                  color: isEvict ? GTA_PALETTE.creamWhite : GTA_PALETTE.inkBlack,
                }}
              >
                {sec.sub}
              </div>
            </div>
          );
        })}

        {/* Seta branca do Jogador / Câmera no Radar GTA */}
        <svg
          width={56}
          height={56}
          viewBox="-28 -28 56 56"
          style={{
            position: 'absolute',
            left: -28,
            top: -28,
            transform: 'rotate(-52deg)',
            filter: 'drop-shadow(0 4px 10px rgba(0,0,0,0.9))',
          }}
        >
          <polygon
            points="0,-22 18,18 0,9 -18,18"
            fill={GTA_PALETTE.creamWhite}
            stroke={GTA_PALETTE.inkBlack}
            strokeWidth={4}
            strokeLinejoin="round"
          />
        </svg>
      </div>

      {/* Cabeçalho estilo Pause Menu GTA (Superior Esquerdo) */}
      <div style={{ position: 'absolute', left: 56, top: 44, maxWidth: 820, opacity }}>
        <div
          style={{
            display: 'inline-block',
            backgroundColor: GTA_PALETTE.inkBlack,
            borderLeft: `6px solid ${GTA_PALETTE.steelBlue}`,
            padding: '7px 18px',
            fontFamily: HUD_CONDENSED,
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: '1.8px',
            color: GTA_PALETTE.steelBlue,
            marginBottom: 10,
          }}
        >
          PAUSE MAP • GERENCIADOR DE ADAM FOWLER (RENDERWARE)
        </div>
        <div
          style={{
            fontFamily: DISPLAY_GTA,
            fontSize: 74,
            lineHeight: 0.96,
            color: GTA_PALETTE.creamWhite,
            textShadow: GTA_STROKE_LG,
          }}
        >
          BLOCOS FIXOS DE <span style={{ color: GTA_PALETTE.hudGreen }}>2 KB</span> &{' '}
          <span style={{ color: GTA_PALETTE.sunsetGold }}>4 KB</span>
        </div>
        <div
          style={{
            fontFamily: HUD_CONDENSED,
            fontSize: 29,
            fontWeight: 700,
            color: GTA_PALETTE.creamWhite,
            textShadow: GTA_STROKE_SM,
            marginTop: 8,
          }}
        >
          Setor atrás sai sem deixar buraco • 0% fragmentação na RAM de 32 MB
        </div>
      </div>

      {/* Rótulo de Localização Old English no Canto Inferior Esquerdo */}
      <div
        style={{
          position: 'absolute',
          left: 56,
          bottom: 42,
          fontFamily: GOTHIC_GTA,
          fontSize: 64,
          color: GTA_PALETTE.creamWhite,
          textShadow: GTA_STROKE_LG,
          opacity,
        }}
      >
        Los Santos → Red County
      </div>

      {/* Card compacto da Rádio do Carro (Canto Inferior Direito) */}
      <div
        style={{
          position: 'absolute',
          right: 52,
          bottom: 48,
          backgroundColor: 'rgba(12, 14, 18, 0.92)',
          border: `4px solid ${GTA_PALETTE.inkBlack}`,
          borderTop: `5px solid ${GTA_PALETTE.sunsetGold}`,
          padding: '14px 24px',
          minWidth: 420,
          boxShadow: '0 14px 36px rgba(0,0,0,0.85)',
          opacity,
        }}
      >
        <div
          style={{
            fontFamily: HUD_CONDENSED,
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: '1.6px',
            color: GTA_PALETTE.sunsetGold,
          }}
        >
          DVD5 (4,7 GB) • LEITOR 4X • 11 RÁDIOS AO VIVO
        </div>
        <div
          style={{
            fontFamily: DISPLAY_GTA,
            fontSize: 38,
            letterSpacing: '1px',
            color: GTA_PALETTE.hudGreen,
            textShadow: GTA_STROKE_SM,
            marginTop: 4,
          }}
        >
          {RADIO_STATIONS[stationIdx]}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/**
 * CENA 3 (6.5s / 195f): CÂMERA 35MM DO CJ + WIREFRAME LOW-POLY DIRETAMENTE NOS PRÉDIOS DISTANTES
 * -> public/broll/gta_sa_ps2/hf_diagram_gta_shared_lod.mp4
 */
export const GTASharedLodFreeze: React.FC = () => {
  const frame = useCurrentFrame();

  const videoSrc = staticFile('broll/gta_sa_ps2/50_b3_gta_sa_los_santos_distant_skyline_lod.mp4');

  const camScale = interpolate(frame, [42, 60, 144, 158], [1, 1.38, 1.38, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const hudOp = interpolate(frame, [0, 10, 180, 194], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const wireDraw = interpolate(frame, [46, 86, 142, 154], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  // Flash rápido de obturador de 4 frames quando CJ bate a foto do LOD em frame 44
  const flashOp = interpolate(frame, [43, 45, 49], [0, 0.55, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const zoomRatio = interpolate(camScale, [1, 1.38], [18, 84]);

  return (
    <AbsoluteFill style={{ backgroundColor: '#0A0D10', overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      {/* Camada do gameplay + SVG Wireframe no MESMO container com zoom para travar pixel a pixel */}
      <AbsoluteFill
        style={{
          transform: `scale(${camScale})`,
          transformOrigin: '24% 34%',
        }}
      >
        <Sequence from={0} durationInFrames={44}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={22}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>
        <Sequence from={44} durationInFrames={112}>
          <Freeze frame={0}>
            <OffthreadVideo
              src={videoSrc}
              startFrom={66}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
          </Freeze>
        </Sequence>
        <Sequence from={156} durationInFrames={39}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={66}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>

        {/* Malha wireframe diegética traçada sobre as torres distantes e o bloco do bairro */}
        <svg
          width={1920}
          height={1080}
          viewBox="0 0 1920 1080"
          style={{
            position: 'absolute',
            inset: 0,
            pointerEvents: 'none',
            opacity: wireDraw,
          }}
        >
          {/* Silhueta fundida dos arranha-céus do centro (50_b3 frame 66: bloco baixo x=78..268 + torre x=268..388) */}
          <polygon
            points="78,458 78,350 268,350 268,200 368,200 388,458"
            fill="rgba(245, 158, 11, 0.20)"
            stroke={GTA_PALETTE.sunsetGold}
            strokeWidth={3.5}
          />
          <polyline
            points="78,458 268,350 268,458 368,200 388,458"
            fill="none"
            stroke={GTA_PALETTE.sunsetGold}
            strokeWidth={2}
            strokeDasharray="6 4"
          />

          {/* Malha única do bloco urbano conectado à direita dos arranha-céus */}
          <polygon
            points="40,590 40,462 420,458 960,462 1560,468 1880,478 1880,602 960,596"
            fill="rgba(72, 185, 104, 0.14)"
            stroke={GTA_PALETTE.groveBright}
            strokeWidth={3}
          />
          <polyline
            points="40,590 420,458 680,594 960,462 1260,598 1560,468 1880,602"
            fill="none"
            stroke={GTA_PALETTE.groveBright}
            strokeWidth={2}
            strokeDasharray="7 5"
          />

          {/* Vértices da malha */}
          {[
            [78, 350],
            [268, 200],
            [368, 200],
            [388, 458],
            [960, 462],
            [1560, 468],
          ].map(([cx, cy], idx) => (
            <circle
              key={idx}
              cx={cx}
              cy={cy}
              r={5.5}
              fill={idx < 3 ? GTA_PALETTE.sunsetGold : GTA_PALETTE.groveBright}
              stroke={GTA_PALETTE.inkBlack}
              strokeWidth={2}
            />
          ))}

          {/* Rótulo diegético preso à silhueta (posicionado abaixo da barra CAM 35MM) */}
          <line x1={380} y1={296} x2={466} y2={282} stroke={GTA_PALETTE.sunsetGold} strokeWidth={3} />
          <rect
            x={466}
            y={248}
            width={436}
            height={62}
            fill="rgba(9,9,9,0.90)"
            stroke={GTA_PALETTE.sunsetGold}
            strokeWidth={3}
          />
          <text
            x={486}
            y={290}
            fill={GTA_PALETTE.sunsetGold}
            fontFamily="Anton, sans-serif"
            fontSize={30}
            letterSpacing="1"
          >
            1 ÚNICA MALHA COMPARTILHADA
          </text>
        </svg>
      </AbsoluteFill>

      {/* Cantoneiras verdes do Visor da Câmera 35mm do CJ + barra de zoom no topo */}
      <svg
        width={1920}
        height={1080}
        viewBox="0 0 1920 1080"
        style={{ position: 'absolute', inset: 0, pointerEvents: 'none', opacity: hudOp }}
      >
        <polyline points="56,142 56,56 168,56" fill="none" stroke={GTA_PALETTE.hudGreen} strokeWidth={6} />
        <polyline points="1752,56 1864,56 1864,142" fill="none" stroke={GTA_PALETTE.hudGreen} strokeWidth={6} />
        <polyline points="56,826 56,912 168,912" fill="none" stroke={GTA_PALETTE.hudGreen} strokeWidth={6} />
        <polyline points="1752,912 1864,912 1864,826" fill="none" stroke={GTA_PALETTE.hudGreen} strokeWidth={6} />

        {/* Mira sutil no centro do visor */}
        <line x1={932} y1={540} x2={988} y2={540} stroke="rgba(72,185,104,0.45)" strokeWidth={2} />
        <line x1={960} y1={512} x2={960} y2={568} stroke="rgba(72,185,104,0.45)" strokeWidth={2} />
      </svg>

      {/* Medidor de Telefoto superior central estilo câmera do jogo */}
      <div
        style={{
          position: 'absolute',
          left: '50%',
          top: 52,
          transform: 'translateX(-50%)',
          display: 'flex',
          alignItems: 'center',
          gap: 18,
          backgroundColor: 'rgba(9,9,9,0.78)',
          border: `3px solid ${GTA_PALETTE.inkBlack}`,
          padding: '8px 24px',
          opacity: hudOp,
        }}
      >
        <span style={{ fontFamily: HUD_CONDENSED, fontSize: 22, color: GTA_PALETTE.hudGreen }}>
          CAM 35MM • TELEFOTO
        </span>
        <div style={{ position: 'relative', width: 220, height: 10, backgroundColor: '#252B31' }}>
          <div
            style={{
              height: '100%',
              width: `${zoomRatio}%`,
              backgroundColor: GTA_PALETTE.sunsetGold,
            }}
          />
        </div>
        <span style={{ fontFamily: DISPLAY_GTA, fontSize: 24, color: GTA_PALETTE.creamWhite }}>
          {`${camScale.toFixed(1)}X`}
        </span>
      </div>

      {/* Flash breve do clique da câmera */}
      <AbsoluteFill style={{ backgroundColor: '#FFFFFF', opacity: flashOp, pointerEvents: 'none' }} />

      {/* Faixa inferior horizontal de comparação (estilo planta técnica sobre gameplay) */}
      <div
        style={{
          position: 'absolute',
          left: 40,
          right: 40,
          bottom: 28,
          backgroundColor: 'rgba(9, 9, 9, 0.90)',
          border: `5px solid ${GTA_PALETTE.inkBlack}`,
          borderTop: `5px solid ${GTA_PALETTE.sunsetGold}`,
          padding: '16px 32px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 28,
          opacity: hudOp,
          boxShadow: '0 16px 36px rgba(0,0,0,0.85)',
        }}
      >
        <div
          style={{
            fontFamily: HUD_CONDENSED,
            fontSize: 24,
            fontWeight: 700,
            color: 'rgba(247,243,232,0.68)',
            textDecoration: 'line-through',
            textDecorationColor: GTA_PALETTE.alertRed,
            textDecorationThickness: '3px',
          }}
        >
          GTA 3 / VICE CITY: 1 ARQUIVO POR PRÉDIO
        </div>

        <div
          style={{
            fontFamily: DISPLAY_GTA,
            fontSize: 40,
            letterSpacing: '0.8px',
            color: GTA_PALETTE.creamWhite,
          }}
        >
          BAIRRO INTEIRO FUNDIDO EM <span style={{ color: GTA_PALETTE.sunsetGold }}>BLOCO ÚNICO</span>
        </div>

        <div
          style={{
            backgroundColor: GTA_PALETTE.hudGreen,
            color: GTA_PALETTE.inkBlack,
            border: `3px solid ${GTA_PALETTE.inkBlack}`,
            padding: '6px 18px',
            fontFamily: DISPLAY_GTA,
            fontSize: 28,
            whiteSpace: 'nowrap',
          }}
        >
          4 MB eDRAM POUPADOS
        </div>
      </div>
    </AbsoluteFill>
  );
};

const HIGHWAY_SLOTS = [
  { id: '01', label: 'POLÍCIA', state: 'locked' },
  { id: '02', label: 'AMBUL.', state: 'locked' },
  { id: '03', label: 'BOMBEIRO', state: 'locked' },
  { id: '04', label: 'MISSÃO', state: 'locked' },
  { id: '05–07', label: 'TRÂNSITO', state: 'pool' },
  { id: '08', label: 'SEU CARRO → ×5', state: 'player' },
] as const;

/**
 * CENA 4 (6.5s / 195f): PLACA AÉREA INTERESTADUAL DA CALIFÓRNIA + SETAS DE MISSÃO GTA NOS CARROS
 * -> public/broll/gta_sa_ps2/hf_diagram_gta_traffic_pool.mp4
 */
export const GTATrafficPoolFreeze: React.FC = () => {
  const frame = useCurrentFrame();

  const videoSrc = staticFile('broll/gta_sa_ps2/46_b4_gta_sa_ps2_highway_traffic_cars.mp4');

  const camScale = interpolate(frame, [32, 54, 146, 160], [1, 1.12, 1.12, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });

  const signY = interpolate(frame, [32, 46, 148, 162], [-250, 0, 0, -250], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const arrowsOp = interpolate(frame, [34, 46, 146, 158], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const bouncePx = Math.sin(frame * 0.25) * 9;

  return (
    <AbsoluteFill style={{ backgroundColor: '#11100A', overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      {/* Pista cheia + Setas GTA (▼) travadas diretamente acima dos carros reais do frame 66 */}
      <AbsoluteFill
        style={{
          transform: `scale(${camScale})`,
          transformOrigin: '45% 50%',
        }}
      >
        <Sequence from={0} durationInFrames={32}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={34}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>
        <Sequence from={32} durationInFrames={126}>
          <Freeze frame={0}>
            <OffthreadVideo
              src={videoSrc}
              startFrom={66}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
          </Freeze>
        </Sequence>
        <Sequence from={158} durationInFrames={37}>
          <OffthreadVideo
            src={videoSrc}
            startFrom={66}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </Sequence>

        {/* Setas flutuantes de missão GTA sobre os carros reais (coords verificadas no frame 66) */}
        <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', opacity: arrowsOp }}>
          {/* Carro do jogador (centro-meio da faixa em x=870, teto ~535) */}
          <div
            style={{
              position: 'absolute',
              left: 870,
              top: 412 + bouncePx,
              transform: 'translateX(-50%)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
            }}
          >
            <div
              style={{
                backgroundColor: GTA_PALETTE.hudGreen,
                color: GTA_PALETTE.inkBlack,
                border: `4px solid ${GTA_PALETTE.inkBlack}`,
                padding: '4px 14px',
                fontFamily: DISPLAY_GTA,
                fontSize: 28,
                letterSpacing: '0.8px',
                whiteSpace: 'nowrap',
                boxShadow: '0 8px 20px rgba(0,0,0,0.85)',
              }}
            >
              VAGA #08 • SEU CARRO
            </div>
            <svg width={54} height={48} viewBox="0 0 54 48" style={{ marginTop: 4 }}>
              <polygon
                points="6,6 48,6 27,42"
                fill={GTA_PALETTE.groveBright}
                stroke={GTA_PALETTE.inkBlack}
                strokeWidth={5}
                strokeLinejoin="round"
              />
            </svg>
          </div>

          {/* Clone / Tráfego #1 à frente na faixa esquerda (x=702, teto ~355) */}
          <div
            style={{
              position: 'absolute',
              left: 690,
              top: 266 + bouncePx * 0.85,
              transform: 'translateX(-50%)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
            }}
          >
            <div
              style={{
                backgroundColor: GTA_PALETTE.sunsetGold,
                color: GTA_PALETTE.inkBlack,
                border: `3px solid ${GTA_PALETTE.inkBlack}`,
                padding: '2px 12px',
                fontFamily: DISPLAY_GTA,
                fontSize: 22,
                whiteSpace: 'nowrap',
              }}
            >
              CLONE #1
            </div>
            <svg width={40} height={36} viewBox="0 0 40 36" style={{ marginTop: 2 }}>
              <polygon
                points="5,4 35,4 20,31"
                fill={GTA_PALETTE.sunsetGold}
                stroke={GTA_PALETTE.inkBlack}
                strokeWidth={4}
                strokeLinejoin="round"
              />
            </svg>
          </div>

          {/* Clone / Tráfego #2 na faixa direita (x=768, teto ~330) */}
          <div
            style={{
              position: 'absolute',
              left: 792,
              top: 214 + bouncePx * 0.85,
              transform: 'translateX(-50%)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
            }}
          >
            <div
              style={{
                backgroundColor: GTA_PALETTE.sunsetGold,
                color: GTA_PALETTE.inkBlack,
                border: `3px solid ${GTA_PALETTE.inkBlack}`,
                padding: '2px 12px',
                fontFamily: DISPLAY_GTA,
                fontSize: 22,
                whiteSpace: 'nowrap',
              }}
            >
              CLONE #2
            </div>
            <svg width={40} height={36} viewBox="0 0 40 36" style={{ marginTop: 2 }}>
              <polygon
                points="5,4 35,4 20,31"
                fill={GTA_PALETTE.sunsetGold}
                stroke={GTA_PALETTE.inkBlack}
                strokeWidth={4}
                strokeLinejoin="round"
              />
            </svg>
          </div>
        </div>
      </AbsoluteFill>

      {/* Placa Aérea Verde Interestadual da Califórnia (Gantry Sign pendurado no topo) */}
      <div
        style={{
          position: 'absolute',
          left: 84,
          right: 84,
          top: 16,
          transform: `translateY(${signY}px)`,
          pointerEvents: 'none',
        }}
      >
        {/* Suportes metálicos ligando a placa ao topo da tela */}
        <div
          style={{
            position: 'absolute',
            left: 160,
            top: -22,
            width: 14,
            height: 26,
            backgroundColor: '#525860',
            border: `3px solid ${GTA_PALETTE.inkBlack}`,
          }}
        />
        <div
          style={{
            position: 'absolute',
            right: 160,
            top: -22,
            width: 14,
            height: 26,
            backgroundColor: '#525860',
            border: `3px solid ${GTA_PALETTE.inkBlack}`,
          }}
        />

        <div
          style={{
            backgroundColor: GTA_PALETTE.freewayGreen,
            border: `6px solid ${GTA_PALETTE.inkBlack}`,
            outline: `3.5px solid ${GTA_PALETTE.creamWhite}`,
            outlineOffset: -10,
            padding: '13px 24px 14px 24px',
            boxShadow: '0 18px 40px rgba(0,0,0,0.85)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              <div
                style={{
                  backgroundColor: GTA_PALETTE.alertRed,
                  border: `3px solid ${GTA_PALETTE.creamWhite}`,
                  padding: '2px 10px',
                  fontFamily: DISPLAY_GTA,
                  fontSize: 20,
                  color: GTA_PALETTE.creamWhite,
                }}
              >
                I-5 LS
              </div>
              <span
                style={{
                  fontFamily: DISPLAY_GTA,
                  fontSize: 33,
                  letterSpacing: '0.8px',
                  color: GTA_PALETTE.creamWhite,
                  textShadow: GTA_STROKE_SM,
                }}
              >
                ~80 MODELOS NO DISCO  →  SÓ 7 A 8 VAGAS ATIVAS NA RAM
              </span>
            </div>
            <span
              style={{
                fontFamily: HUD_CONDENSED,
                fontSize: 20,
                fontWeight: 700,
                color: GTA_PALETTE.sunsetGold,
              }}
            >
              POOL FIXO DO TRÂNSITO
            </span>
          </div>

          {/* 6 blocos horizontais das 8 vagas da pista */}
          <div style={{ display: 'flex', gap: 10 }}>
            {HIGHWAY_SLOTS.map((sl) => {
              const isPlayer = sl.state === 'player';
              const isLocked = sl.state === 'locked';
              return (
                <div
                  key={sl.id}
                  style={{
                    flex: isPlayer ? 1.7 : isLocked ? 1 : 1.35,
                    backgroundColor: isPlayer
                      ? GTA_PALETTE.groveBright
                      : isLocked
                        ? '#093B25'
                        : '#144930',
                    border: isPlayer
                      ? `3px solid ${GTA_PALETTE.inkBlack}`
                      : '2px solid rgba(247,243,232,0.55)',
                    padding: '6px 8px',
                    textAlign: 'center',
                  }}
                >
                  <div
                    style={{
                      fontFamily: HUD_CONDENSED,
                      fontSize: 14,
                      fontWeight: 700,
                      color: isPlayer ? GTA_PALETTE.inkBlack : GTA_PALETTE.sunsetGold,
                    }}
                  >
                    VAGA #{sl.id}
                  </div>
                  <div
                    style={{
                      fontFamily: DISPLAY_GTA,
                      fontSize: 21,
                      color: isPlayer ? GTA_PALETTE.inkBlack : GTA_PALETTE.creamWhite,
                    }}
                  >
                    {sl.label}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Nota rodoviária compacta no canto inferior esquerdo */}
      <div
        style={{
          position: 'absolute',
          left: 56,
          bottom: 36,
          backgroundColor: 'rgba(9, 9, 9, 0.88)',
          borderLeft: `6px solid ${GTA_PALETTE.groveBright}`,
          padding: '10px 22px',
          fontFamily: HUD_CONDENSED,
          fontSize: 27,
          fontWeight: 700,
          letterSpacing: '1px',
          color: GTA_PALETTE.creamWhite,
          opacity: arrowsOp,
        }}
      >
        ALGORITMO CLONAVA O SEU CARRO PARA ENCHER A RUA SEM GASTAR 1 BYTE A MAIS NA RAM
      </div>
    </AbsoluteFill>
  );
};

const TIMECYC_SWATCHES = [
  { city: 'Los Santos', mood: 'AR ALARANJADO', color: GTA_PALETTE.losSantosOrange },
  { city: 'San Fierro', mood: 'NÉVOA COSTEIRA', color: GTA_PALETTE.sanFierroMist },
  { city: 'Las Venturas', mood: 'CALOR SECO', color: GTA_PALETTE.lasVenturasSand },
] as const;

/**
 * CENA 5 (6.5s / 195f): DIVISÃO EM HQ GTA + AMOSTRAS DE COR DO `timecyc.dat` (LS / SF / LV)
 * -> public/broll/gta_sa_ps2/hf_diagram_gta_fog_split.mp4
 */
export const GTAFogTimecycSplit: React.FC = () => {
  const frame = useCurrentFrame();

  const fade = interpolate(frame, [0, 10, 180, 194], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const stripY = interpolate(frame, [16, 36], [140, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA_PALETTE.inkBlack, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fade }}>
        {/* Comparação ao vivo PC (esq.) vs PS2 timecyc (dir.) dentro da moldura HQ preta */}
        <div
          style={{
            position: 'absolute',
            left: 16,
            right: 16,
            top: 16,
            bottom: 186,
            border: `8px solid ${GTA_PALETTE.inkBlack}`,
            overflow: 'hidden',
          }}
        >
          <OffthreadVideo
            src={staticFile('broll/gta_sa_ps2/48_b5_gta_sa_ps2_vs_pc_orange_haze_skygfx.mp4')}
            startFrom={45}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background:
                'linear-gradient(180deg, rgba(9,9,9,0.58) 0%, rgba(9,9,9,0) 28%, rgba(9,9,9,0.22) 100%)',
            }}
          />

          {/* Divisor sólido estilo HQ preto com filete dourado (zero laser neon!) */}
          <div
            style={{
              position: 'absolute',
              left: '50%',
              top: 0,
              bottom: 0,
              width: 14,
              marginLeft: -7,
              backgroundColor: GTA_PALETTE.inkBlack,
              display: 'flex',
              justifyContent: 'center',
            }}
          >
            <div style={{ width: 2, height: '100%', backgroundColor: GTA_PALETTE.sunsetGold }} />
          </div>

          {/* Carimbos centrais superiores em cada metade */}
          <div
            style={{
              position: 'absolute',
              left: '25%',
              top: 42,
              transform: 'translateX(-50%)',
              backgroundColor: GTA_PALETTE.creamWhite,
              color: GTA_PALETTE.inkBlack,
              border: `5px solid ${GTA_PALETTE.inkBlack}`,
              padding: '8px 26px',
              textAlign: 'center',
              boxShadow: '0 10px 26px rgba(0,0,0,0.75)',
            }}
          >
            <div style={{ fontFamily: HUD_CONDENSED, fontSize: 19, fontWeight: 700, letterSpacing: '1.4px' }}>
              SEM NEBLINA • MAPA EXPOSTO
            </div>
            <div style={{ fontFamily: DISPLAY_GTA, fontSize: 48, lineHeight: 1.02 }}>
              PC / XBOX
            </div>
          </div>

          <div
            style={{
              position: 'absolute',
              left: '75%',
              top: 42,
              transform: 'translateX(-50%)',
              backgroundColor: GTA_PALETTE.sunsetGold,
              color: GTA_PALETTE.inkBlack,
              border: `5px solid ${GTA_PALETTE.inkBlack}`,
              padding: '8px 26px',
              textAlign: 'center',
              boxShadow: '0 10px 26px rgba(0,0,0,0.75)',
            }}
          >
            <div style={{ fontFamily: HUD_CONDENSED, fontSize: 19, fontWeight: 700, letterSpacing: '1.4px' }}>
              ARQUIVO TIMECYC.DAT • CORTINA DE ENGENHARIA
            </div>
            <div style={{ fontFamily: GOTHIC_GTA, fontSize: 52, lineHeight: 0.96 }}>
              PlayStation 2
            </div>
          </div>
        </div>

        {/* Faixa inferior com as 3 amostras climáticas do timecyc.dat + ganho de VRAM */}
        <div
          style={{
            position: 'absolute',
            left: 16,
            right: 16,
            bottom: 16,
            height: 158,
            backgroundColor: '#121214',
            border: `8px solid ${GTA_PALETTE.inkBlack}`,
            padding: '0 28px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 24,
            transform: `translateY(${stripY}px)`,
          }}
        >
          <div style={{ display: 'flex', gap: 18 }}>
            {TIMECYC_SWATCHES.map((sw) => (
              <div
                key={sw.city}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 14,
                  backgroundColor: '#1B1D22',
                  border: `4px solid ${GTA_PALETTE.inkBlack}`,
                  padding: '10px 18px',
                }}
              >
                <div
                  style={{
                    width: 44,
                    height: 62,
                    backgroundColor: sw.color,
                    border: `3px solid ${GTA_PALETTE.inkBlack}`,
                    boxShadow: `0 0 14px ${sw.color}55`,
                  }}
                />
                <div>
                  <div
                    style={{
                      fontFamily: GOTHIC_GTA,
                      fontSize: 38,
                      lineHeight: 0.95,
                      color: GTA_PALETTE.creamWhite,
                    }}
                  >
                    {sw.city}
                  </div>
                  <div
                    style={{
                      fontFamily: HUD_CONDENSED,
                      fontSize: 18,
                      fontWeight: 700,
                      letterSpacing: '1px',
                      color: sw.color,
                      marginTop: 4,
                    }}
                  >
                    {sw.mood}
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div style={{ textAlign: 'right' }}>
            <div
              style={{
                fontFamily: DISPLAY_GTA,
                fontSize: 40,
                lineHeight: 1.0,
                color: GTA_PALETTE.groveBright,
                textShadow: GTA_STROKE_SM,
              }}
            >
              DISTÂNCIA ENCURTADA = 4 MB VRAM LIVRES
            </div>
            <div
              style={{
                fontFamily: HUD_CONDENSED,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: '1px',
                color: GTA_PALETTE.creamWhite,
                marginTop: 6,
              }}
            >
              FÃS CRIARAM O MOD SKYGFX PARA RESTAURAR O CLIMA ORIGINAL DO PS2
            </div>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

interface DevMemberCard {
  name: string;
  role: string;
  imageFile: string;
  enterFrame: number;
  nextFrame: number;
  tag: string;
  subtitle?: string;
  objectPosition?: string;
  isCreditCard?: boolean;
}

const REUNIAO_DEVS: DevMemberCard[] = [
  {
    name: 'OBBE VERMEIJ',
    role: 'DIRETOR TÉCNICO',
    imageFile: 'broll/gta_sa_ps2/obbe_vermeij_portrait.jpg',
    enterFrame: 36,
    nextFrame: 70,
    tag: 'ROCKSTAR NORTH',
    subtitle: 'ARQUIVO • ENTREVISTA',
    objectPosition: 'center 22%',
  },
  {
    name: 'LESLIE BENZIES',
    role: 'PRODUTOR',
    imageFile: 'broll/gta_sa_ps2/leslie_benzies_rockstar_north.jpg',
    enterFrame: 70,
    nextFrame: 110,
    tag: 'ROCKSTAR NORTH',
    subtitle: 'LEAD PRODUCER',
    objectPosition: 'center 12%',
  },
  {
    name: 'AARON GARBUT',
    role: 'DIRETOR DE ARTE',
    imageFile: 'broll/gta_sa_ps2/aaron_garbut_rockstar_north.jpg',
    enterFrame: 110,
    nextFrame: 141,
    tag: 'BAFTA 2014',
    subtitle: 'ART DIRECTOR',
    objectPosition: 'center 15%',
  },
  {
    name: 'ADAM FOWLER',
    role: 'DIRETOR TÉCNICO',
    imageFile: 'broll/gta_sa_ps2/adam_fowler_rockstar_north.jpg',
    enterFrame: 141,
    nextFrame: 181,
    tag: 'MOTOR / STREAMING',
    subtitle: 'TECHNICAL DIRECTOR',
    objectPosition: 'center 20%',
  },
  {
    name: 'SANDY ROGER',
    role: 'PROGRAMADOR SÊNIOR',
    imageFile: 'broll/gta_sa_ps2/gta_sa_credits_alexander_roger.jpg',
    enterFrame: 181,
    nextFrame: 270,
    tag: 'CRÉDITO OFICIAL • PS2',
    subtitle: 'ALEXANDER ROGER • SEM FOTO PÚBLICA',
    objectPosition: 'center center',
    isCreditCard: true,
  },
];

/**
 * 6) Quadro Documental (9s / 270f): GTAReuniaoDevsBoard
 * Mostra os 5 nomes citados na reunião decisiva da Rockstar North entrando em sincronia com a locução.
 */
export const GTAReuniaoDevsBoard: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const envelopeOpacity =
    interpolate(frame, [0, 10], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) *
    interpolate(frame, [256, 270], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const headerIn = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 190 },
  });

  const decisionIn = spring({
    frame: Math.max(0, frame - 195),
    fps,
    config: { damping: 16, stiffness: 180 },
  });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA_PALETTE.inkBlack, opacity: envelopeOpacity }}>
      <style>{FONT_CSS}</style>

      {/* Backdrop do estúdio em Edimburgo desfocado */}
      <AbsoluteFill style={{ overflow: 'hidden' }}>
        <OffthreadVideo
          src={staticFile('broll/gta_sa_ps2/52_b1_rockstar_north_studio_doc_archive.mp4')}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'blur(9px) brightness(0.30) saturate(0.75)',
            transform: 'scale(1.06)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'radial-gradient(ellipse at center, rgba(9,9,9,0.28) 0%, rgba(9,9,9,0.82) 100%)',
          }}
        />
      </AbsoluteFill>

      {/* Cabeçalho estilo GTA comic/documentário */}
      <div
        style={{
          position: 'absolute',
          top: 42,
          left: 64,
          right: 64,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          opacity: interpolate(headerIn, [0, 1], [0, 1]),
          transform: `translateY(${interpolate(headerIn, [0, 1], [-18, 0])}px)`,
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
            <span
              style={{
                backgroundColor: GTA_PALETTE.hudGreen,
                color: GTA_PALETTE.inkBlack,
                fontFamily: HUD_CONDENSED,
                fontSize: 18,
                fontWeight: 700,
                letterSpacing: '1.8px',
                padding: '4px 12px',
                border: `2px solid ${GTA_PALETTE.inkBlack}`,
              }}
            >
              ROCKSTAR NORTH • EDIMBURGO • 2003–2004
            </span>
          </div>
          <div
            style={{
              fontFamily: DISPLAY_GTA,
              fontSize: 52,
              lineHeight: 1.0,
              letterSpacing: '1.2px',
              color: GTA_PALETTE.creamWhite,
              textShadow: GTA_STROKE_LG,
            }}
          >
            A REUNIÃO DECISIVA DOS <span style={{ color: GTA_PALETTE.sunsetGold }}>3 MAPAS</span>
          </div>
        </div>
      </div>

      {/* Grid de 5 personalidades em painéis estilo HQ GTA */}
      <div
        style={{
          position: 'absolute',
          top: 174,
          left: 64,
          right: 64,
          height: 586,
          display: 'grid',
          gridTemplateColumns: 'repeat(5, 1fr)',
          gap: 18,
        }}
      >
        {REUNIAO_DEVS.map((dev) => {
          const localF = frame - dev.enterFrame;
          const visible = localF >= 0;
          const pop = visible
            ? spring({
                frame: localF,
                fps,
                config: { damping: 14, stiffness: 220 },
              })
            : 0;
          const isSpeakingNow = frame >= dev.enterFrame && frame < dev.nextFrame;
          const borderColor = isSpeakingNow ? GTA_PALETTE.sunsetGold : 'rgba(247,243,232,0.28)';

          return (
            <div
              key={dev.name}
              style={{
                display: 'flex',
                flexDirection: 'column',
                backgroundColor: '#101216',
                border: `4px solid ${GTA_PALETTE.inkBlack}`,
                outline: `3px solid ${borderColor}`,
                boxShadow: isSpeakingNow
                  ? '0 0 28px rgba(245, 158, 11, 0.42), 0 18px 40px rgba(0,0,0,0.88)'
                  : '0 14px 32px rgba(0,0,0,0.82)',
                overflow: 'hidden',
                opacity: visible ? interpolate(pop, [0, 1], [0, 1]) : 0,
                transform: visible
                  ? `translateY(${interpolate(pop, [0, 1], [48, 0])}px) scale(${interpolate(
                      pop,
                      [0, 1],
                      [0.92, isSpeakingNow ? 1.02 : 1.0]
                    )})`
                  : 'translateY(48px) scale(0.92)',
              }}
            >
              {/* Retrato / Crédito */}
              <div
                style={{
                  position: 'relative',
                  flex: 1,
                  backgroundColor: dev.isCreditCard ? '#262218' : '#14171D',
                  overflow: 'hidden',
                }}
              >
                <Img
                  src={staticFile(dev.imageFile)}
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: dev.isCreditCard ? 'contain' : 'cover',
                    objectPosition: dev.objectPosition ?? 'center 20%',
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    top: 10,
                    left: 10,
                    backgroundColor: 'rgba(9,9,9,0.86)',
                    border: `1.5px solid ${isSpeakingNow ? GTA_PALETTE.sunsetGold : GTA_PALETTE.hudGreen}`,
                    padding: '3px 8px',
                    fontFamily: HUD_CONDENSED,
                    fontSize: 13,
                    fontWeight: 700,
                    letterSpacing: '1.1px',
                    color: isSpeakingNow ? GTA_PALETTE.sunsetGold : GTA_PALETTE.creamWhite,
                  }}
                >
                  {dev.tag}
                </div>
              </div>

              {/* Placa inferior fixa com cargo e nome */}
              <div
                style={{
                  minHeight: 130,
                  padding: '12px 14px 14px',
                  backgroundColor: '#0B0C10',
                  borderTop: `3px solid ${isSpeakingNow ? GTA_PALETTE.sunsetGold : GTA_PALETTE.inkBlack}`,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  gap: 4,
                }}
              >
                <div
                  style={{
                    fontFamily: HUD_CONDENSED,
                    fontSize: 18,
                    fontWeight: 700,
                    letterSpacing: '1.3px',
                    color: isSpeakingNow ? GTA_PALETTE.sunsetGold : GTA_PALETTE.groveBright,
                    lineHeight: 1.05,
                  }}
                >
                  {dev.role}
                </div>
                <div
                  style={{
                    fontFamily: DISPLAY_GTA,
                    fontSize: 31,
                    lineHeight: 1.02,
                    letterSpacing: '0.6px',
                    color: GTA_PALETTE.creamWhite,
                    textShadow: GTA_STROKE_SM,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {dev.name}
                </div>
                {dev.subtitle && (
                  <div
                    style={{
                      fontFamily: HUD_CONDENSED,
                      fontSize: 14,
                      fontWeight: 700,
                      letterSpacing: '0.8px',
                      color: 'rgba(247,243,232,0.68)',
                      lineHeight: 1.1,
                      marginTop: 2,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {dev.subtitle}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Faixa inferior com a decisão da reunião */}
      <div
        style={{
          position: 'absolute',
          top: 800,
          left: 64,
          right: 64,
          opacity: frame >= 195 ? interpolate(decisionIn, [0, 1], [0, 1]) : 0,
          transform: `translateY(${frame >= 195 ? interpolate(decisionIn, [0, 1], [24, 0]) : 24}px)`,
        }}
      >
        <div
          style={{
            backgroundColor: 'rgba(9,9,9,0.94)',
            border: `4px solid ${GTA_PALETTE.inkBlack}`,
            borderLeft: `10px solid ${GTA_PALETTE.groveBright}`,
            padding: '16px 24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            boxShadow: '0 14px 30px rgba(0,0,0,0.85)',
          }}
        >
          <div
            style={{
              fontFamily: HUD_CONDENSED,
              fontSize: 27,
              fontWeight: 700,
              letterSpacing: '1.2px',
              color: GTA_PALETTE.creamWhite,
            }}
          >
            <span style={{ color: GTA_PALETTE.groveBright }}>DECISÃO UNÂNIME:</span> DERRUBAR AS
            PAREDES — 1 ESTADO CONTÍNUO SEM TELAS DE LOADING
          </div>
          <div
            style={{
              fontFamily: DISPLAY_GTA,
              fontSize: 26,
              color: GTA_PALETTE.sunsetGold,
              letterSpacing: '1px',
              whiteSpace: 'nowrap',
              marginLeft: 20,
            }}
          >
            38 KM² • 32 MB RAM
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/**
 * REEL COMBINADO DE REVISÃO (32.5s / 975f): GTADocVisualsAll
 */
export const GTADocVisualsAll: React.FC = () => {
  const frame = useCurrentFrame();

  const bgmVolume = interpolate(frame, [0, 18, 945, 975], [0, 0.16, 0.16, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scenes: React.ComponentType[] = [
    GTAPS2HardwareMacro,
    GTADvdStreamingBlocks,
    GTASharedLodFreeze,
    GTATrafficPoolFreeze,
    GTAFogTimecycSplit,
  ];

  const sfxCues = [
    { from: 8, file: 'sfx/gta_sa_ps2/sfx_hardware_chip_ping.wav', vol: 0.28 },
    { from: 205, file: 'sfx/gta_sa_ps2/sfx_data_sector_snap.wav', vol: 0.28 },
    { from: 400, file: 'sfx/gta_sa_ps2/sfx_camera_punchin_click.wav', vol: 0.26 },
    { from: 595, file: 'sfx/gta_sa_ps2/sfx_car_door_lock_alert.wav', vol: 0.24 },
    { from: 790, file: 'sfx/gta_sa_ps2/sfx_film_split_whoosh.wav', vol: 0.28 },
  ] as const;

  return (
    <AbsoluteFill style={{ backgroundColor: GTA_PALETTE.inkBlack }}>
      {scenes.map((SceneComp, idx) => (
        <Sequence key={idx} from={idx * 195} durationInFrames={195}>
          <SceneComp />
        </Sequence>
      ))}

      <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
        <BearPixelChannelOverlay
          consoleLabel="PLAYSTATION 2 • 2004"
          gameTitle="GTA: SAN ANDREAS"
          accentColor={GTA_PALETTE.sunsetGold}
          secondaryColor={GTA_PALETTE.hudGreen}
        />
      </AbsoluteFill>

      <Audio
        src={staticFile('music/gta_sa_ps2/bgm_02_b2_dvd_streaming_pulse.mp3')}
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
