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
 * Coleção V4 — 4 Intervenções Dinâmicas Nativas de GTA V (PlayStation 3 / Xbox 360, 2013).
 *
 * Princípios rigorosos (bear-pixel-visual-direction + hyperframes/explainer):
 * - ZERO telas pretas/azuis vazias genéricas, ZERO cabeçalhos/rodapés tipo slide, ZERO parágrafos.
 * - Gameplay vivo 1080p liderando >80% do quadro em TODAS as cenas.
 * - Identidade cromática exclusiva Ep. 06 (3 protagonistas de Los Santos):
 *   Michael / Blu-ray (#38BDF8), Franklin / Dólar (#22C55E), Trevor (#F97316) + Alerta (#EF4444).
 * - Tipografia tabular/condensada moderna (Anton + Barlow Condensed), máxima concisão (2–6 palavras/selo).
 * - Cada cena individual dura exatamente 195f (6.5s @ 30fps) sem Audio e sem BearPixelChannelOverlay.
 */

const GTA5_PALETTE = {
  cyan: '#38BDF8',
  dollar: '#22C55E',
  amber: '#F97316',
  alert: '#EF4444',
  ink: '#F8FAFC',
  glass: 'rgba(8, 13, 20, 0.80)',
  glassStrong: 'rgba(8, 13, 20, 0.90)',
  darkBase: '#070A10',
} as const;

const DISPLAY_CONDENSED = "'Anton', 'Barlow Condensed', Impact, sans-serif";
const HUD_SANS = "'Barlow Condensed', 'Liberation Sans', sans-serif";

const CLEAN_SHADOW = '0 4px 18px rgba(0,0,0,0.92), 0 1px 4px rgba(0,0,0,0.95)';

const FONT_CSS = `
@font-face {
  font-family: 'Anton';
  src: url('${staticFile('fonts/Anton-Regular.ttf')}') format('truetype');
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

const GlassPill: React.FC<{
  text: string;
  accent?: string;
  textColor?: string;
  fontSize?: number;
}> = ({ text, accent = GTA5_PALETTE.cyan, textColor = GTA5_PALETTE.ink, fontSize = 27 }) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 10,
      backgroundColor: GTA5_PALETTE.glassStrong,
      borderLeft: `5px solid ${accent}`,
      padding: '8px 18px',
      borderRadius: 4,
      boxShadow: '0 8px 26px rgba(0,0,0,0.65)',
      fontFamily: HUD_SANS,
      fontSize,
      fontWeight: 700,
      letterSpacing: '1.1px',
      color: textColor,
      whiteSpace: 'nowrap',
    }}
  >
    {text}
  </div>
);

/**
 * CENA 1 (6.5s / 195f): 17,4 GB CORTADOS NA BARREIRA 256+256 MB DO PS3
 * -> public/broll/gta5_ps3/hf_diagram_gta5_mem_split.mp4
 */
export const GTA5MemorySplitBar: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Beat 1: Barra principal de 17,4 GB desenhada suavemente
  const gaugeFill = interpolate(frame, [6, 44], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const gbCount = interpolate(frame, [6, 44], [0, 17.4], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Beat 2: Trava central (barreira rígida XDR | GDDR3) + lentes de chip nos cantos
  const wallSpring = spring({ frame: frame - 52, fps, config: { damping: 15, stiffness: 210 } });
  const chipsSpring = spring({ frame: frame - 66, fps, config: { damping: 17, stiffness: 175 } });

  // Beat 3: Impacto no topo livre (432-480 MB úteis = 37x a 41x menor)
  const heroSpring = spring({ frame: frame - 114, fps, config: { damping: 16, stiffness: 185 } });
  const ramRatioPct = interpolate(frame, [118, 152], [0, 2.7], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA5_PALETTE.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* Gameplay vivo ocupando 100% do quadro */}
        <OffthreadVideo
          src={staticFile('broll/gta5_ps3/05_b1_gta5_ps3_highway_sunset_chase.mp4')}
          startFrom={25}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />

        {/* Scrim sutil apenas nas bordas para contraste limpo sobre o céu e asfalto */}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            background:
              'linear-gradient(180deg, rgba(7,10,16,0.52) 0%, rgba(7,10,16,0.0) 34%, rgba(7,10,16,0.0) 64%, rgba(7,10,16,0.82) 100%)',
          }}
        />

        {/* Beat 1 (Topo Esquerdo — abaixo do selo do canal): Volume real de GTA V em disco */}
        <div
          style={{
            position: 'absolute',
            top: 108,
            left: 56,
            display: 'flex',
            flexDirection: 'column',
            gap: 4,
          }}
        >
          <span
            style={{
              fontFamily: HUD_SANS,
              fontSize: 28,
              fontWeight: 700,
              letterSpacing: '1.6px',
              color: GTA5_PALETTE.cyan,
              textShadow: CLEAN_SHADOW,
            }}
          >
            GTA V EM DISCO (PS3)
          </span>
          <span
            style={{
              fontFamily: DISPLAY_CONDENSED,
              fontSize: 78,
              lineHeight: 0.96,
              color: GTA5_PALETTE.ink,
              textShadow: CLEAN_SHADOW,
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {gbCount.toFixed(1).replace('.', ',')} GB
          </span>
        </div>

        {/* Beat 3 (Topo Direito aberto no céu): Escala real pós-XMB */}
        <div
          style={{
            position: 'absolute',
            top: 104,
            right: 56,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-end',
            gap: 10,
            opacity: Math.max(0, Math.min(1, heroSpring)),
            transform: `translateY(${interpolate(heroSpring, [0, 1], [-24, 0])}px)`,
          }}
        >
          <span
            style={{
              fontFamily: DISPLAY_CONDENSED,
              fontSize: 72,
              lineHeight: 0.96,
              color: GTA5_PALETTE.dollar,
              textShadow: CLEAN_SHADOW,
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            432–480 MB ÚTEIS
          </span>
          <div style={{ display: 'flex', gap: 12 }}>
            <GlassPill text="37× A 41× MENOR QUE O JOGO" accent={GTA5_PALETTE.dollar} fontSize={28} />
          </div>
        </div>

        {/* Lentes de chip flutuando nos cantos inferiores sem cobrir o carro ao centro */}
        <div
          style={{
            position: 'absolute',
            left: 56,
            bottom: 146,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            backgroundColor: GTA5_PALETTE.glassStrong,
            border: `2px solid ${GTA5_PALETTE.cyan}`,
            borderRadius: 6,
            padding: '10px 16px 10px 10px',
            boxShadow: '0 10px 28px rgba(0,0,0,0.72)',
            opacity: Math.max(0, Math.min(1, chipsSpring)),
            transform: `translateX(${interpolate(chipsSpring, [0, 1], [-40, 0])}px)`,
          }}
        >
          <Img
            src={staticFile('broll/gta5_ps3/03_b1_ps3_fat_motherboard_xdr_gddr3_blur.jpg')}
            style={{ width: 92, height: 68, objectFit: 'cover', borderRadius: 4 }}
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span style={{ fontFamily: DISPLAY_CONDENSED, fontSize: 34, color: GTA5_PALETTE.cyan, lineHeight: 1 }}>
              256 MB XDR
            </span>
            <span style={{ fontFamily: HUD_SANS, fontSize: 24, color: GTA5_PALETTE.ink }}>
              CELL 3,2 GHZ • SISTEMA
            </span>
          </div>
        </div>

        <div
          style={{
            position: 'absolute',
            right: 56,
            bottom: 146,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            backgroundColor: GTA5_PALETTE.glassStrong,
            border: `2px solid ${GTA5_PALETTE.dollar}`,
            borderRadius: 6,
            padding: '10px 10px 10px 16px',
            boxShadow: '0 10px 28px rgba(0,0,0,0.72)',
            opacity: Math.max(0, Math.min(1, chipsSpring)),
            transform: `translateX(${interpolate(chipsSpring, [0, 1], [40, 0])}px)`,
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 2 }}>
            <span style={{ fontFamily: DISPLAY_CONDENSED, fontSize: 34, color: GTA5_PALETTE.dollar, lineHeight: 1 }}>
              256 MB GDDR3
            </span>
            <span style={{ fontFamily: HUD_SANS, fontSize: 24, color: GTA5_PALETTE.ink }}>
              GPU RSX • VÍDEO
            </span>
          </div>
          <Img
            src={staticFile('broll/gta5_ps3/07_b2_intervention_1_dual_streaming_blur.jpg')}
            style={{ width: 92, height: 68, objectFit: 'cover', borderRadius: 4 }}
          />
        </div>

        {/* Barra inferior única integrada sobre o asfalto */}
        <div
          style={{
            position: 'absolute',
            left: 56,
            right: 56,
            bottom: 58,
            height: 54,
            backgroundColor: GTA5_PALETTE.glassStrong,
            borderRadius: 6,
            border: '2px solid rgba(255,255,255,0.18)',
            overflow: 'hidden',
            boxShadow: '0 10px 30px rgba(0,0,0,0.78)',
          }}
        >
          {/* Barra cheia 17,4 GB */}
          <div
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              bottom: 0,
              width: `${gaugeFill}%`,
              background: 'linear-gradient(90deg, rgba(56,189,248,0.22) 0%, rgba(56,189,248,0.42) 100%)',
            }}
          />
          {/* Filete real 2.7% da RAM livre */}
          <div
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              bottom: 0,
              width: `${ramRatioPct}%`,
              backgroundColor: GTA5_PALETTE.dollar,
              boxShadow: '0 0 18px rgba(34,197,94,0.9)',
            }}
          />
          {/* Divisor rígido vermelho no meio */}
          <div
            style={{
              position: 'absolute',
              left: '50%',
              top: 0,
              bottom: 0,
              width: 5,
              marginLeft: -2,
              backgroundColor: GTA5_PALETTE.alert,
              opacity: Math.max(0, Math.min(1, wallSpring)),
              transform: `scaleY(${Math.max(0, wallSpring)})`,
            }}
          />
          {/* Selo central de bloqueio */}
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '0 22px',
            }}
          >
            <span style={{ fontFamily: HUD_SANS, fontSize: 26, color: GTA5_PALETTE.ink, textShadow: CLEAN_SHADOW }}>
              RAM LIVRE NO PS3: ~2,7% DOS DADOS DO JOGO
            </span>
            <span
              style={{
                fontFamily: HUD_SANS,
                fontSize: 26,
                color: '#FCA5A5',
                opacity: Math.max(0, Math.min(1, wallSpring)),
              }}
            >
              SEM TROCA LIVRE ENTRE BLOCOS
            </span>
            <span style={{ fontFamily: HUD_SANS, fontSize: 26, color: '#BAE6FD' }}>
              360: 512 MB UNIFICADOS + 10 MB EDRAM
            </span>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 2 (6.5s / 195f): LEITURA DUPLA EM 2 VIAS VS GARGALO DO DISCO ÚNICO (LIVE POP-IN)
 * -> public/broll/gta5_ps3/hf_diagram_gta5_dual_streaming.mp4
 */
export const GTA5DualStreamingLive: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Fluxos paralelos contínuos na metade esquerda
  const packet1 = (frame * 18) % 620;
  const packet2 = ((frame + 17) * 18) % 620;

  // Beat 2: Conflito na metade direita onde a roda-gigante/corrimãos desaparecem
  const crashSpring = spring({ frame: frame - 68, fps, config: { damping: 14, stiffness: 200 } });
  const shakeX = crashSpring > 0.2 ? Math.sin(frame * 1.9) * 4.5 : 0;

  // Beat 3: Card oficial da Rockstar + solução USB
  const warnSpring = spring({ frame: frame - 126, fps, config: { damping: 16, stiffness: 175 } });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA5_PALETTE.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* Comparação real Digital Foundry: X360 Disc (esq) vs X360 HDD Install (dir) */}
        <OffthreadVideo
          src={staticFile('broll/gta5_ps3/08_b2_gta5_360_missing_pier_ferris_wheel_popin.mp4')}
          startFrom={0}
          muted
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />

        {/* Degradê leve apenas no terço inferior */}
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            background:
              'linear-gradient(180deg, rgba(7,10,16,0.18) 0%, rgba(7,10,16,0.0) 35%, rgba(7,10,16,0.0) 62%, rgba(7,10,16,0.80) 100%)',
          }}
        />

        {/* Linha divisória luminosa exatamente no split x=960 */}
        <div
          style={{
            position: 'absolute',
            left: 958,
            top: 0,
            bottom: 0,
            width: 4,
            backgroundColor: 'rgba(255,255,255,0.45)',
          }}
        />

        {/* LADO ESQUERDO (2 vias separadas funcionando no píer íntegro, abaixo do selo do canal) */}
        <div style={{ position: 'absolute', top: 108, left: 48 }}>
          <GlassPill text="2 VIAS PARALELAS • ZERO BRIGA" accent={GTA5_PALETTE.dollar} fontSize={29} />
        </div>

        <svg
          width={860}
          height={175}
          viewBox="0 0 860 175"
          style={{ position: 'absolute', left: 48, bottom: 86, pointerEvents: 'none' }}
        >
          {/* Fundo vidro limpo das 2 trilhas */}
          <rect x={0} y={0} width={860} height={175} rx={6} fill={GTA5_PALETTE.glassStrong} />
          <line x1={18} y1={52} x2={640} y2={52} stroke="rgba(56,189,248,0.42)" strokeWidth={6} strokeLinecap="round" />
          <line x1={18} y1={122} x2={640} y2={122} stroke="rgba(34,197,94,0.42)" strokeWidth={6} strokeLinecap="round" />
          {/* Pacotes de dados deslizando em paralelo sem colisão */}
          <rect x={18 + packet1} y={44} width={68} height={16} rx={8} fill={GTA5_PALETTE.cyan} />
          <rect x={18 + packet2} y={114} width={68} height={16} rx={8} fill={GTA5_PALETTE.dollar} />
          <text x={20} y={34} fill="#BAE6FD" fontFamily={HUD_SANS} fontSize={25} fontWeight={700}>
            BLU-RAY 9 MB/S (OU DVD DISCO 2)
          </text>
          <text x={20} y={104} fill="#86EFAC" fontFamily={HUD_SANS} fontSize={25} fontWeight={700}>
            HD INTERNO: 8,3 GB PS3 • 7,7 GB 360
          </text>
          <rect x={662} y={32} width={178} height={110} rx={5} fill="#0F2434" stroke={GTA5_PALETTE.cyan} strokeWidth={3} />
          <text x={751} y={82} textAnchor="middle" fill={GTA5_PALETTE.ink} fontFamily={DISPLAY_CONDENSED} fontSize={32}>
            MOTOR RAGE
          </text>
          <text x={751} y={118} textAnchor="middle" fill={GTA5_PALETTE.dollar} fontFamily={HUD_SANS} fontSize={24} fontWeight={700}>
            LEITURA FLUIDA
          </text>
        </svg>

        {/* LADO DIREITO: Colchete vermelho travado exatamente no píer com pop-in */}
        <svg
          width={1920}
          height={1080}
          viewBox="0 0 1920 1080"
          style={{
            position: 'absolute',
            inset: 0,
            pointerEvents: 'none',
            opacity: Math.max(0, Math.min(1, crashSpring)),
          }}
        >
          <g transform={`translate(${shakeX}, 0)`}>
            {/* Colchete alvo no píer e horizonte onde corrimãos e roda-gigante sumiram */}
            <rect
              x={1170}
              y={275}
              width={660}
              height={260}
              fill="rgba(239, 68, 68, 0.12)"
              stroke={GTA5_PALETTE.alert}
              strokeWidth={4}
              strokeDasharray="16 10"
              rx={6}
            />
            <circle cx={1495} cy={385} r={14} fill={GTA5_PALETTE.alert} stroke="#000" strokeWidth={3} />
          </g>
        </svg>

        <div
          style={{
            position: 'absolute',
            top: 205,
            left: 1170,
            opacity: Math.max(0, Math.min(1, crashSpring)),
            transform: `translateY(${interpolate(crashSpring, [0, 1], [-18, 0])}px)`,
          }}
        >
          <GlassPill text="MESMO HD = AGULHA EM CONFLITO (POP-IN!)" accent={GTA5_PALETTE.alert} textColor="#FECACA" fontSize={27} />
        </div>

        {/* Beat 3: Recorte compacto oficial da Rockstar + saída via USB (livre do mascote no canto) */}
        <div
          style={{
            position: 'absolute',
            right: 136,
            bottom: 84,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-end',
            gap: 10,
            opacity: Math.max(0, Math.min(1, warnSpring)),
            transform: `translateY(${interpolate(warnSpring, [0, 1], [32, 0])}px)`,
          }}
        >
          <Img
            src={staticFile('broll/gta5_ps3/rockstar_hd_warning_2013.png')}
            style={{
              width: 490,
              height: 'auto',
              borderRadius: 4,
              border: '3px solid #F7F3E8',
              boxShadow: '0 14px 34px rgba(0,0,0,0.88)',
            }}
          />
          <GlassPill text="PENDRIVE USB RESOLVIA NO 360" accent={GTA5_PALETTE.dollar} fontSize={26} />
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 3 (6.5s / 195f): RAIO-X EM VINEWOOD HILLS + RODA DOS 3 PROTAGONISTAS NO ZOOM DO CÉU
 * -> public/broll/gta5_ps3/hf_diagram_gta5_vinewood_lod.mp4
 */
export const GTA5VinewoodSatelliteZoom: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Beat 1 (0..108f): Raio-X em movimento revelando captura Courrèges sobre skyline noturna real
  const scanX = interpolate(frame, [10, 62], [0, 1920], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const tag1Spring = spring({ frame: frame - 22, fps, config: { damping: 16, stiffness: 185 } });
  const loupeSpring = spring({ frame: frame - 58, fps, config: { damping: 16, stiffness: 185 } });

  // Beat 2 (108..195f): Flash + troca de personagem ao vivo com roda GTA V + barra de flush RAM
  const wheelSpring = spring({ frame: frame - 112, fps, config: { damping: 15, stiffness: 190 } });
  const activeSector = Math.floor(interpolate(frame, [118, 178], [0, 2.99], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }));
  const ramFlushPct = interpolate(frame, [114, 150, 182], [90, 8, 92], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const flashOp = interpolate(frame, [106, 108, 114], [0, 0.45, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA5_PALETTE.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* Sub-cena A (0..108f): Los Santos iluminada à noite + scanner Raio-X Courrèges */}
        <Sequence from={0} durationInFrames={108}>
          <AbsoluteFill>
            <OffthreadVideo
              src={staticFile('broll/gta5_ps3/12_b3_intervention_2_freeze_punchin_vinewood_lod.mp4')}
              startFrom={15}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />

            {/* Faixa Raio-X revelando a malha wireframe amarela de 1 draw call (Adrian Courrèges) */}
            <div
              style={{
                position: 'absolute',
                left: 0,
                top: 90,
                width: Math.max(0, scanX),
                height: 430,
                overflow: 'hidden',
                borderTop: `2px solid rgba(56,189,248,0.65)`,
                borderBottom: `2px solid rgba(56,189,248,0.65)`,
                opacity: 0.72,
              }}
            >
              <Img
                src={staticFile('broll/gta5_ps3/courreges_vinewood_terrain.jpg')}
                style={{ width: 1920, height: 1080, objectFit: 'cover', transform: 'translateY(-90px)' }}
              />
            </div>

            {/* Feixe scanner vertical */}
            {frame >= 10 && frame <= 70 && (
              <div
                style={{
                  position: 'absolute',
                  left: scanX - 3,
                  top: 70,
                  height: 470,
                  width: 6,
                  backgroundColor: GTA5_PALETTE.cyan,
                  boxShadow: '0 0 28px rgba(56,189,248,0.95)',
                }}
              />
            )}

            {/* Chamada única de Vinewood */}
            <div
              style={{
                position: 'absolute',
                top: 120,
                left: 60,
                opacity: Math.max(0, Math.min(1, tag1Spring)),
                transform: `translateY(${interpolate(tag1Spring, [0, 1], [-18, 0])}px)`,
              }}
            >
              <GlassPill text="VINEWOOD HILLS = 1 ÚNICA DRAW CALL" accent="#FACC15" fontSize={30} />
            </div>

            {/* Lupa compacta dos quads 32x32 + Z invertido sobre as luzes da cidade */}
            <div
              style={{
                position: 'absolute',
                right: 70,
                bottom: 96,
                display: 'flex',
                alignItems: 'center',
                gap: 16,
                backgroundColor: GTA5_PALETTE.glassStrong,
                border: `2px solid ${GTA5_PALETTE.cyan}`,
                borderRadius: 6,
                padding: '14px 18px',
                boxShadow: '0 12px 32px rgba(0,0,0,0.82)',
                opacity: Math.max(0, Math.min(1, loupeSpring)),
                transform: `scale(${interpolate(loupeSpring, [0, 1], [0.88, 1])})`,
              }}
            >
              <Img
                src={staticFile('broll/gta5_ps3/courreges_reversed_z_depth.jpg')}
                style={{ width: 146, height: 86, objectFit: 'cover', borderRadius: 4, border: '1px solid #38BDF8' }}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span style={{ fontFamily: DISPLAY_CONDENSED, fontSize: 34, color: GTA5_PALETTE.cyan, lineHeight: 1 }}>
                  Z-BUFFER INVERTIDO
                </span>
                <span style={{ fontFamily: HUD_SANS, fontSize: 25, color: GTA5_PALETTE.ink }}>
                  LUZES DISTANTES EM QUADS 32×32
                </span>
              </div>
            </div>
          </AbsoluteFill>
        </Sequence>

        {/* Sub-cena B (108..195f): Zoom real de satélite + Roda dos 3 Protagonistas */}
        <Sequence from={108} durationInFrames={87}>
          <AbsoluteFill>
            <OffthreadVideo
              src={staticFile('broll/gta5_ps3/14_b3_gta5_ps3_character_switch_satellite_zoom.mp4')}
              startFrom={75}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />

            <AbsoluteFill
              style={{
                pointerEvents: 'none',
                background: 'linear-gradient(180deg, rgba(7,10,16,0.45) 0%, rgba(7,10,16,0.0) 35%, rgba(7,10,16,0.68) 100%)',
              }}
            />

            {/* Selo superior conciso sobre a subida ao céu (abaixo do selo do canal) */}
            <div style={{ position: 'absolute', top: 108, left: 56 }}>
              <GlassPill
                text={frame < 152 ? 'SOBE AO SATÉLITE → ESVAZIA BAIRRO ANTIGO' : 'MERGULHA NO NOVO SETOR → ZERO TELA PRETA'}
                accent={frame < 152 ? GTA5_PALETTE.amber : GTA5_PALETTE.dollar}
                fontSize={30}
              />
            </div>

            {/* Roda diegética GTA V de troca + medidor circular da RAM esvaziando e recarregando */}
            <div
              style={{
                position: 'absolute',
                right: 140,
                bottom: 92,
                display: 'flex',
                alignItems: 'center',
                gap: 20,
                backgroundColor: GTA5_PALETTE.glassStrong,
                border: '2px solid rgba(255,255,255,0.22)',
                borderRadius: 10,
                padding: '16px 24px',
                boxShadow: '0 14px 36px rgba(0,0,0,0.85)',
                opacity: Math.max(0, Math.min(1, wheelSpring)),
                transform: `scale(${interpolate(wheelSpring, [0, 1], [0.85, 1])})`,
              }}
            >
              <svg width={132} height={132} viewBox="0 0 132 132">
                <circle cx={66} cy={66} r={54} fill="rgba(15,23,42,0.9)" stroke="rgba(255,255,255,0.2)" strokeWidth={3} />
                {/* 3 arcos dos protagonistas */}
                <path
                  d="M66 12 A54 54 0 0 1 112 94"
                  fill="none"
                  stroke={GTA5_PALETTE.cyan}
                  strokeWidth={activeSector === 0 ? 12 : 6}
                  opacity={activeSector === 0 ? 1 : 0.4}
                />
                <path
                  d="M112 94 A54 54 0 0 1 20 94"
                  fill="none"
                  stroke={GTA5_PALETTE.dollar}
                  strokeWidth={activeSector === 1 ? 12 : 6}
                  opacity={activeSector === 1 ? 1 : 0.4}
                />
                <path
                  d="M20 94 A54 54 0 0 1 66 12"
                  fill="none"
                  stroke={GTA5_PALETTE.amber}
                  strokeWidth={activeSector === 2 ? 12 : 6}
                  opacity={activeSector === 2 ? 1 : 0.4}
                />
                <text x={66} y={73} textAnchor="middle" fill={GTA5_PALETTE.ink} fontFamily={DISPLAY_CONDENSED} fontSize={26}>
                  {['MICHAEL', 'FRANKLIN', 'TREVOR'][activeSector]}
                </text>
              </svg>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, width: 280 }}>
                <span style={{ fontFamily: DISPLAY_CONDENSED, fontSize: 34, color: GTA5_PALETTE.ink, lineHeight: 1 }}>
                  LOADING DISFARÇADO
                </span>
                <span style={{ fontFamily: HUD_SANS, fontSize: 23, color: '#CBD5E1' }}>
                  BUFFER DA RAM: {Math.round(ramFlushPct)}%
                </span>
                <div style={{ height: 12, width: '100%', backgroundColor: '#1E293B', borderRadius: 6, overflow: 'hidden' }}>
                  <div
                    style={{
                      height: '100%',
                      width: `${ramFlushPct}%`,
                      backgroundColor: frame < 152 ? GTA5_PALETTE.amber : GTA5_PALETTE.dollar,
                    }}
                  />
                </div>
              </div>
            </div>
          </AbsoluteFill>
        </Sequence>

        {flashOp > 0.01 && <AbsoluteFill style={{ backgroundColor: '#FFFFFF', opacity: flashOp, pointerEvents: 'none' }} />}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * CENA 4 (6.5s / 195f): 3 ILUSÕES ÓTICAS AO VIVO — CUBEMAP SEM CARROS, ÁGUA 240x120 E ESPELHO RSX
 * -> public/broll/gta5_ps3/hf_diagram_gta5_reflexos_240x120.mp4
 */
export const GTA5ReflectionsMagnifier: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeOut = interpolate(frame, [182, 194], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Beat 1 (0..65f): Punch-in na pintura do carro + bolha Cubemap de Courrèges
  const carZoom = interpolate(frame, [0, 48], [1, 1.24], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const cubeSpring = spring({ frame: frame - 8, fps, config: { damping: 16, stiffness: 185 } });

  // Beat 2 (65..130f): Moldura 1280x720 encolhe até escala proporcional 240x120 (3,1% dos pixels) sobre o mar real
  const localF2 = frame - 65;
  const shrinkScale = interpolate(localF2, [8, 34], [1, 0.24], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const waterBadgeSpring = spring({ frame: localF2 - 14, fps, config: { damping: 16, stiffness: 185 } });

  // Beat 3 (130..195f): Zoom suave no espelho do Franklin (PS3 lado direito)
  const localF3 = frame - 130;
  const mirrorSpring = spring({ frame: localF3 - 6, fps, config: { damping: 16, stiffness: 185 } });

  return (
    <AbsoluteFill style={{ backgroundColor: GTA5_PALETTE.darkBase, overflow: 'hidden' }}>
      <style>{FONT_CSS}</style>

      <AbsoluteFill style={{ opacity: fadeOut }}>
        {/* BEAT 1 (0..65f): Cubemap na lataria sem carros nem pedestres */}
        <Sequence from={0} durationInFrames={65}>
          <AbsoluteFill>
            <AbsoluteFill style={{ transform: `scale(${carZoom})`, transformOrigin: '50% 72%' }}>
              <OffthreadVideo
                src={staticFile('broll/gta5_ps3/17_b4_intervention_3_freeze_punchin_reflections.mp4')}
                startFrom={20}
                muted
                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
              />
            </AbsoluteFill>

            {/* Linha guia ligando a bolha do cubemap diretamente à lataria brilhante do carro */}
            <svg
              width={1920}
              height={1080}
              viewBox="0 0 1920 1080"
              style={{ position: 'absolute', inset: 0, pointerEvents: 'none', opacity: Math.max(0, Math.min(1, cubeSpring)) }}
            >
              <line x1={430} y1={415} x2={875} y2={690} stroke={GTA5_PALETTE.cyan} strokeWidth={4} strokeDasharray="10 8" />
              <circle cx={875} cy={690} r={11} fill={GTA5_PALETTE.cyan} stroke="#000" strokeWidth={3} />
            </svg>

            <div
              style={{
                position: 'absolute',
                left: 64,
                top: 120,
                display: 'flex',
                alignItems: 'center',
                gap: 18,
                backgroundColor: GTA5_PALETTE.glassStrong,
                border: `2px solid ${GTA5_PALETTE.cyan}`,
                borderRadius: 8,
                padding: 16,
                boxShadow: '0 14px 36px rgba(0,0,0,0.85)',
                opacity: Math.max(0, Math.min(1, cubeSpring)),
                transform: `translateY(${interpolate(cubeSpring, [0, 1], [-22, 0])}px)`,
              }}
            >
              <Img
                src={staticFile('broll/gta5_ps3/courreges_cubemap_static.png')}
                style={{ width: 220, height: 175, objectFit: 'contain', backgroundColor: '#111827', borderRadius: 4, padding: 6 }}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <GlassPill text="CUBEMAP: ~30 DRAW CALLS/FACE" accent={GTA5_PALETTE.cyan} fontSize={26} />
                <GlassPill text="SEM CARROS NEM PEDESTRES" accent={GTA5_PALETTE.alert} textColor="#FECACA" fontSize={26} />
              </div>
            </div>
          </AbsoluteFill>
        </Sequence>

        {/* BEAT 2 (65..130f): Mar real + moldura 1280x720 encolhendo para 240x120 */}
        <Sequence from={65} durationInFrames={65}>
          <AbsoluteFill>
            <OffthreadVideo
              src={staticFile('broll/gta5_ps3/06_b2_gta5_ps3_beach_pier_opening.mp4')}
              startFrom={10}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />

            {/* Comparação visual de escala: quadro 1280x720 fantasma e buffer real 240x120 encolhendo */}
            <div
              style={{
                position: 'absolute',
                left: 72,
                top: 230,
                width: 640,
                height: 360,
                border: '3px dashed rgba(255,255,255,0.55)',
                backgroundColor: 'rgba(7,10,16,0.28)',
                borderRadius: 6,
                display: 'flex',
                alignItems: 'flex-end',
                justifyContent: 'flex-end',
                padding: 12,
              }}
            >
              <span style={{ fontFamily: HUD_SANS, fontSize: 25, color: '#E2E8F0', textShadow: CLEAN_SHADOW }}>
                TELA NATIVA 1280×720
              </span>

              <div
                style={{
                  position: 'absolute',
                  left: 16,
                  top: 16,
                  width: 608,
                  height: 328,
                  transformOrigin: 'top left',
                  transform: `scale(${shrinkScale})`,
                  border: `8px solid ${GTA5_PALETTE.dollar}`,
                  boxShadow: '0 0 36px rgba(34,197,94,0.85)',
                  overflow: 'hidden',
                  backgroundColor: '#090C11',
                }}
              >
                <Img
                  src={staticFile('broll/gta5_ps3/courreges_water_240x120.png')}
                  style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                />
              </div>
            </div>

            <div
              style={{
                position: 'absolute',
                left: 752,
                top: 240,
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
                opacity: Math.max(0, Math.min(1, waterBadgeSpring)),
                transform: `translateX(${interpolate(waterBadgeSpring, [0, 1], [32, 0])}px)`,
              }}
            >
              <span
                style={{
                  fontFamily: DISPLAY_CONDENSED,
                  fontSize: 78,
                  lineHeight: 0.96,
                  color: GTA5_PALETTE.dollar,
                  textShadow: CLEAN_SHADOW,
                }}
              >
                ÁGUA: 240×120 PX
              </span>
              <GlassPill text="APENAS 3,1% DOS PIXELS • REFLEXO INVERTIDO" accent={GTA5_PALETTE.dollar} fontSize={27} />
            </div>
          </AbsoluteFill>
        </Sequence>

        {/* BEAT 3 (130..195f): Espelho do quarto do Franklin (X360 vs PS3) */}
        <Sequence from={130} durationInFrames={65}>
          <AbsoluteFill>
            <OffthreadVideo
              src={staticFile('broll/gta5_ps3/18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4')}
              startFrom={345}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />

            <AbsoluteFill
              style={{
                pointerEvents: 'none',
                background: 'linear-gradient(180deg, rgba(7,10,16,0.52) 0%, rgba(7,10,16,0.0) 35%, rgba(7,10,16,0.55) 100%)',
              }}
            />

            {/* Destaque direto na moldura exata do espelho do Franklin no PS3 (lado direito) */}
            <svg
              width={1920}
              height={1080}
              viewBox="0 0 1920 1080"
              style={{ position: 'absolute', inset: 0, pointerEvents: 'none', opacity: Math.max(0, Math.min(1, mirrorSpring)) }}
            >
              <rect
                x={1105}
                y={120}
                width={225}
                height={760}
                fill="none"
                stroke={GTA5_PALETTE.amber}
                strokeWidth={5}
                rx={6}
              />
            </svg>

            <div
              style={{
                position: 'absolute',
                left: 64,
                top: 108,
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
                opacity: Math.max(0, Math.min(1, mirrorSpring)),
                transform: `translateY(${interpolate(mirrorSpring, [0, 1], [-18, 0])}px)`,
              }}
            >
              <GlassPill text="ESPELHO APAGADO DE LONGE" accent={GTA5_PALETTE.amber} fontSize={30} />
              <GlassPill text="PIXELADO NO PS3 PARA POUPAR 256 MB RSX" accent={GTA5_PALETTE.cyan} fontSize={27} />
            </div>
          </AbsoluteFill>
        </Sequence>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * REEL COMBINADO DE REVISÃO (26.0s / 780f): GTA5DocVisualsAll
 */
export const GTA5DocVisualsAll: React.FC = () => {
  const frame = useCurrentFrame();

  const bgmVolume = interpolate(frame, [0, 18, 750, 780], [0, 0.16, 0.16, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scenes: React.ComponentType[] = [
    GTA5MemorySplitBar,
    GTA5DualStreamingLive,
    GTA5VinewoodSatelliteZoom,
    GTA5ReflectionsMagnifier,
  ];

  return (
    <AbsoluteFill style={{ backgroundColor: GTA5_PALETTE.darkBase }}>
      {scenes.map((SceneComp, idx) => (
        <Sequence key={idx} from={idx * 195} durationInFrames={195}>
          <SceneComp />
        </Sequence>
      ))}

      <AbsoluteFill style={{ zIndex: 70, pointerEvents: 'none' }}>
        <BearPixelChannelOverlay
          consoleLabel="PLAYSTATION 3 • 2013"
          gameTitle="GRAND THEFT AUTO V"
          accentColor={GTA5_PALETTE.cyan}
          secondaryColor={GTA5_PALETTE.dollar}
        />
      </AbsoluteFill>

      <Audio src={staticFile('music/gta5_ps3/bgm_02_b2_streaming_data_drive.mp3')} loop volume={bgmVolume} />
    </AbsoluteFill>
  );
};
