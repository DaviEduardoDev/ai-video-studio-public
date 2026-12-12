import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { DynamicImageFrame } from './DynamicImageFrame';

export interface ZeldaScene {
  id: string;
  file: string;
  type: 'video' | 'image';
  startFrame: number;
  durationInFrames: number;
  clipFrames?: number; // Duration of source clip (e.g. 300 for 10s @ 30fps)
  aspectRatio: '4:3' | '16:9';
  title: string;
  hasAudio?: boolean;
  specialEffect?: 'none' | 'chart_32mb' | 'silicon_geniuses';
  gameplayPeakFrames?: [number, number];
}

export const VOICE_SPEED = 1.10;
export const PAUSE_AFTER_TITLE_FRAMES = 164; // 5.42s pause at 1.10x for Zelda title screen breathing room
export const ZELDA_TOTAL_FRAMES = 9296; // 309.86s @ 30fps

export const getScaledFrame = (baseFrame: number): number => {
  const scaled = Math.round(baseFrame / VOICE_SPEED);
  if (baseFrame <= 187) {
    return scaled;
  }
  return scaled + PAUSE_AFTER_TITLE_FRAMES;
};

export const BASE_ZELDA_SCENES: ZeldaScene[] = [
  // ==========================================
  // BLOCO 1: GANCHO & NOSTALGIA (00:00:00 a 00:01:06)
  // ==========================================

  // 00:00:00 --> 00:00:06 (0 - 6.22s / frames 0 - 187)
  // Vídeo da caixa do Final Fantasy VII aberta com os múltiplos CDs
  {
    id: '01a_ffvii_cds',
    file: 'broll/01_hook_playstation_cds.mp4',
    type: 'video',
    startFrame: 0,
    durationInFrames: 187,
    clipFrames: 302,
    aspectRatio: '16:9',
    title: 'A Era dos Multi-CDs no PlayStation',
    hasAudio: false,
  },

  // 00:00:06 --> 00:00:15 (6.22s - 15.01s / frames 187 - 450)
  // Tela título original do Ocarina of Time no Nintendo 64 com respiro da logo
  {
    id: '01b_oot_title_screen',
    file: 'broll/n64_console_boot_ocarina_title.mp4',
    type: 'video',
    startFrame: 187,
    durationInFrames: 263,
    clipFrames: 405,
    aspectRatio: '16:9',
    title: 'The Legend of Zelda: Ocarina of Time',
    hasAudio: false,
  },

  // 00:00:15 --> 00:00:27 (15.01s - 28.45s / frames 450 - 853)
  // Prateleiras de locadora e TV nos anos 90
  {
    id: '02_locadora_anos_90',
    file: 'broll/02_locadora_anos_90_geral.mp4',
    type: 'video',
    startFrame: 450,
    durationInFrames: 403,
    clipFrames: 300,
    aspectRatio: '16:9',
    title: 'A Era de Ouro das Locadoras de Games',
    hasAudio: false,
  },

  // 00:00:28 --> 00:00:39 (28.45s - 39.00s / frames 853 - 1170)
  // Cena do cartucho dourado gravado/baixado pelo usuário
  {
    id: '03a_cartucho_dourado_show',
    file: 'broll/cartucho_dourado.mp4',
    type: 'video',
    startFrame: 853,
    durationInFrames: 317,
    clipFrames: 301,
    aspectRatio: '16:9',
    title: 'O Cartucho Dourado do Nintendo 64',
    hasAudio: false,
  },

  // 00:00:39 --> 00:00:49 (39.00s - 49.91s / frames 1170 - 1497)
  // Inserindo a fita no console N64 e soprando o conector
  {
    id: '03b_cartucho_console_tv',
    file: 'broll/03_locadora_anos_90_n64_cartucho.mp4',
    type: 'video',
    startFrame: 1170,
    durationInFrames: 327,
    clipFrames: 151,
    aspectRatio: '16:9',
    title: 'O Maior Salto Histórico dos Videogames',
    hasAudio: false,
  },

  // 00:00:49 --> 00:01:06 (49.91s - 69.00s / frames 1497 - 2070)
  // Link saindo da floresta Kokiri e tela clareando revelando Hyrule Field (vídeo estendido limpo sem tela preta)
  {
    id: '04_link_saindo_floresta',
    file: 'broll/04_link_saindo_floresta_hyrule_field.mp4',
    type: 'video',
    startFrame: 1497,
    durationInFrames: 573,
    clipFrames: 585,
    aspectRatio: '4:3',
    title: 'O Mundo se Abre Pela Primeira Vez',
    hasAudio: false,
  },

  // ==========================================
  // BLOCO 2: A EXPERIÊNCIA DO JOGADOR (00:01:09 a 00:02:25)
  // ==========================================

  // 00:01:09 --> 00:01:18 (69.00s - 78.00s / frames 2070 - 2340)
  // Close do analógico do N64
  {
    id: '05a_analogico_controle',
    file: 'broll/18_controle_n64_analog_stick.mp4',
    type: 'video',
    startFrame: 2070,
    durationInFrames: 270,
    clipFrames: 300,
    aspectRatio: '16:9',
    title: 'A Revolução da Alavanca Analógica',
    hasAudio: false,
  },

  // 00:01:18 --> 00:01:24 (78.00s - 84.00s / frames 2340 - 2520)
  // Super Nintendo D-pad: Contraste com as 8 direções clássicas
  {
    id: '05b_snes_dpad',
    file: 'broll/snes_controller.jpg',
    type: 'image',
    startFrame: 2340,
    durationInFrames: 180,
    aspectRatio: '16:9',
    title: 'Super Nintendo: Direcional em Cruz (8 Direções)',
  },

  // 00:01:24 --> 00:01:35 (84.00s - 95.04s / frames 2520 - 2851)
  // Gameplay mostrando Link andando, correndo e falando com Saria
  {
    id: '05c_gameplay_analogico',
    file: 'broll/05_gameplay_analogico_kokiri_saria.mp4',
    type: 'video',
    startFrame: 2520,
    durationInFrames: 331,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Controle Analógico Total em 360 Graus',
    hasAudio: false,
  },

  // 00:01:35 --> 00:01:50 (95.04s - 110.00s / frames 2851 - 3300)
  // Tomb Raider: Câmera 3D travada e controles tank nos anos 90
  {
    id: '06_camera_tomb_raider',
    file: 'broll/exemplo_de_camera_ruim_tomb_rider.mp4',
    type: 'video',
    startFrame: 2851,
    durationInFrames: 449,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Tomb Raider (1996): O Desafio da Câmera 3D',
    hasAudio: false,
  },

  // 00:01:50 --> 00:02:14 (110.00s - 134.92s / frames 3300 - 4048)
  // Mira Z e fada Navi no combate com Stalfos
  {
    id: '07_mira_z_stalfos',
    file: 'broll/07_mira_z_navi_combate_stalfos.mp4',
    type: 'video',
    startFrame: 3300,
    durationInFrames: 748,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'A Invenção da Mira Z e a Fada Navi',
    hasAudio: true,
    gameplayPeakFrames: [380, 500],
  },

  // 00:02:14 --> 00:02:25 (134.92s - 147.98s / frames 4048 - 4439)
  // Link cavalgando a Epona ao entardecer/noite
  {
    id: '08_link_epona_sunset',
    file: 'broll/link_cavalgando_na_ebona.mp4',
    type: 'video',
    startFrame: 4048,
    durationInFrames: 391,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Cavalgando com a Epona pelo Horizonte',
    hasAudio: true,
    gameplayPeakFrames: [120, 240],
  },

  // ==========================================
  // BLOCO 3: O MILAGRE NO HARDWARE (00:02:27 a 00:04:42)
  // ==========================================

  // 00:02:27 --> 00:02:38 (147.98s - 158.30s / frames 4439 - 4749)
  // Placa do cartucho aberta com o chip da Nintendo em destaque
  {
    id: '09a_placa_cartucho_chip',
    file: 'broll/image_c16902.jpg',
    type: 'image',
    startFrame: 4439,
    durationInFrames: 310,
    aspectRatio: '16:9',
    title: 'A Placa de Circuito Interna do Cartucho',
  },

  // 00:02:38 --> 00:02:47 (158.30s - 167.00s / frames 4749 - 5010)
  // Comparação: 1 Foto de Smartphone atual (48MP)
  {
    id: '09b_smartphone_camera',
    file: 'broll/smartphone_s22_rear_camera.jpg',
    type: 'image',
    startFrame: 4749,
    durationInFrames: 261,
    aspectRatio: '16:9',
    title: '1 Foto no Celular Hoje: 48 Megapixels (45 MB)',
  },

  // 00:02:47 --> 00:02:56 (167.00s - 176.00s / frames 5010 - 5280)
  // Gráfico OSD "Capacidade do Cartucho" 45MB vs 32MB
  {
    id: '09c_chart_32mb',
    file: 'broll/09_hardware_n64_chip_32mb.webp',
    type: 'image',
    startFrame: 5010,
    durationInFrames: 270,
    aspectRatio: '16:9',
    title: 'Capacidade Total: Apenas 32 Megabytes',
    specialEffect: 'chart_32mb',
  },

  // 00:02:56 --> 00:03:02 (176.00s - 182.10s / frames 5280 - 5463)
  // Cartucho oficial de desenvolvimento 256Mbit (32MB)
  {
    id: '09d_dev_cartridge',
    file: 'broll/n64_dev_cartridge_256mbit.png',
    type: 'image',
    startFrame: 5280,
    durationInFrames: 183,
    aspectRatio: '16:9',
    title: 'Cartucho MASK ROM de 256 Mbit (32 MB)',
  },

  // 00:03:02 --> 00:03:12 (182.10s - 192.00s / frames 5463 - 5760)
  // Retorno aos múltiplos CDs do Final Fantasy VII (contraste de áudio)
  {
    id: '10a_ffvii_cds_contraste',
    file: 'broll/image_c16c60.jpg',
    type: 'image',
    startFrame: 5463,
    durationInFrames: 297,
    aspectRatio: '16:9',
    title: 'Áudio em CD no PlayStation: 650 MB por Disco',
  },

  // 00:03:12 --> 00:03:21 (192.00s - 201.40s / frames 5760 - 6042)
  // Cartucho N64: Um único arquivo de CD lotaria a memória toda
  {
    id: '10b_cartucho_audio_limite',
    file: 'broll/cartucho_dourado.mp4',
    type: 'video',
    startFrame: 5760,
    durationInFrames: 282,
    clipFrames: 301,
    aspectRatio: '16:9',
    title: 'No N64, 1 Música em CD Lotaria o Cartucho Inteiro',
    hasAudio: false,
  },

  // 00:03:21 --> 00:03:28 (201.40s - 208.82s / frames 6042 - 6265)
  // Retrato de homenagem ao compositor Koji Kondo
  {
    id: '11a_koji_kondo_portrait',
    file: 'broll/koji_kondo_portrait.jpg',
    type: 'image',
    startFrame: 6042,
    durationInFrames: 223,
    aspectRatio: '16:9',
    title: 'Koji Kondo: Compositor e Diretor de Som',
  },

  // 00:03:28 --> 00:03:38 (208.82s - 218.14s / frames 6265 - 6544)
  // Roland Sound Canvas SC-88 Pro (Sintetizador MIDI dos anos 90)
  {
    id: '11b_roland_sc88_synth',
    file: 'broll/roland_sc88_midi_sound_canvas.jpg',
    type: 'image',
    startFrame: 6265,
    durationInFrames: 279,
    aspectRatio: '16:9',
    title: 'Sintetizador e Partitura Digital em MIDI',
  },

  // 00:03:38 --> 00:03:47 (218.14s - 227.00s / frames 6544 - 6810)
  // Partitura digital executada em tempo real pelo chip
  {
    id: '11c_midi_piano_roll',
    file: 'broll/11_koji_kondo_piano_midi_audio.mp4',
    type: 'video',
    startFrame: 6544,
    durationInFrames: 266,
    clipFrames: 300,
    aspectRatio: '16:9',
    title: 'Notas Executadas em Tempo Real pelo Chip',
    hasAudio: false,
  },

  // 00:03:47 --> 00:03:52 (227.00s - 232.74s / frames 6810 - 6982)
  // Arranjo de batalha adaptativo (J-Cut auditivo aos 6792)
  {
    id: '11d_battle_combat_jcut',
    file: 'broll/07_mira_z_navi_combate_stalfos.mp4',
    type: 'video',
    startFrame: 6810,
    durationInFrames: 172,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Arranjo Musical Adaptativo em Batalha',
    hasAudio: true,
  },

  // 00:03:52 --> 00:04:04 (232.74s - 244.73s / frames 6982 - 7342)
  // Chip SGI Reality Coprocessor (RCP) na placa-mãe
  {
    id: '12a_rcp_motherboard_4kb',
    file: 'broll/n64_motherboard_rcp.jpg',
    type: 'image',
    startFrame: 6982,
    durationInFrames: 360,
    aspectRatio: '16:9',
    title: 'O Gargalo de 4KB do Chip Gráfico RCP',
  },

  // 00:04:04 --> 00:04:13 (244.73s - 253.89s / frames 7342 - 7617)
  // Render wireframe da geometria 3D e polígonos
  {
    id: '12b_wireframe_geometria',
    file: 'broll/10_wireframe_geometria_hyrule.mp4',
    type: 'video',
    startFrame: 7342,
    durationInFrames: 275,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Geometria 3D e Polígonos de Hyrule',
    hasAudio: false,
  },

  // 00:04:13 --> 00:04:23 (253.89s - 264.31s / frames 7617 - 7929)
  // Market Town: Praça do castelo com cenários 2D pré-renderizados
  {
    id: '13_market_town_2d',
    file: 'broll/12_market_town_cenario_2d.mp4',
    type: 'video',
    startFrame: 7617,
    durationInFrames: 312,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Cenários 2D Pré-Renderizados',
    hasAudio: false,
  },

  // 00:04:24 --> 00:04:34 (264.31s - 274.67s / frames 7929 - 8240)
  // Imagem estática de Hyrule Field mostrando a transição de cor nos vértices
  {
    id: '14a_hyrule_fog_still',
    file: 'broll/image_c16521.jpg',
    type: 'image',
    startFrame: 7929,
    durationInFrames: 311,
    aspectRatio: '4:3',
    title: 'Sombreamento de Cores nos Vértices',
  },

  // 00:04:34 --> 00:04:42 (274.67s - 285.33s / frames 8240 - 8560)
  // Hyrule Field em movimento: corte suave quando diz "controlar a distância de renderização"
  {
    id: '14b_hyrule_fog_motion',
    file: 'broll/13_nevoa_horizonte_hyrule_fog.mp4',
    type: 'video',
    startFrame: 8240,
    durationInFrames: 320,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'A Névoa no Horizonte e a Estabilidade de FPS',
    hasAudio: false,
  },

  // ==========================================
  // BLOCO 4: CONCLUSÃO & CTA (00:04:45 a 00:05:34)
  // ==========================================

  // 00:04:45 --> 00:04:56 (285.33s - 296.67s / frames 8560 - 8900)
  // A Master Sword no Templo do Tempo (17_master_sword_temple_of_time_2.mp4)
  {
    id: '15a_master_sword',
    file: 'broll/17_master_sword_temple_of_time_2.mp4',
    type: 'video',
    startFrame: 8560,
    durationInFrames: 340,
    clipFrames: 390,
    aspectRatio: '4:3',
    title: 'A Master Sword no Templo do Tempo',
    hasAudio: false,
  },

  // 00:04:56 --> 00:05:07 (296.67s - 307.12s / frames 8900 - 9214)
  // Cerimônia final em Lon Lon Ranch
  {
    id: '15b_lon_lon_cerimonia',
    file: 'broll/14_encerramento_lon_lon_ranch.mp4',
    type: 'video',
    startFrame: 8900,
    durationInFrames: 314,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Superar Limitações com Criatividade Pura',
    hasAudio: false,
  },

  // 00:05:07 --> 00:05:21 (307.12s - 321.88s / frames 9214 - 9656)
  // Gênios do Silício: Shigeru Miyamoto e Eiji Aonuma
  {
    id: '16_genios_silicio',
    file: 'broll/15_shigeru_miyamoto.webp',
    type: 'image',
    startFrame: 9214,
    durationInFrames: 442,
    aspectRatio: '16:9',
    title: 'Gênios do Silício: Miyamoto e Aonuma',
    specialEffect: 'silicon_geniuses',
  },

  // 00:05:21 --> 00:05:29 (321.88s - 329.20s / frames 9656 - 9876)
  // Lon Lon Ranch com overlay de inscrição Bear Pixel
  {
    id: '17a_cta_lon_lon',
    file: 'broll/14_encerramento_lon_lon_ranch.mp4',
    type: 'video',
    startFrame: 9656,
    durationInFrames: 220,
    clipFrames: 300,
    aspectRatio: '4:3',
    title: 'Inscreva-se no Canal Bear Pixel',
    hasAudio: false,
  },

  // 00:05:29 --> 00:05:34 (329.20s - 334.91s / frames 9876 - 10047)
  // Controller Pak / Memory Card do N64
  {
    id: '17b_memory_card',
    file: 'broll/n64_controller_pak_memory_card.jpg',
    type: 'image',
    startFrame: 9876,
    durationInFrames: 171,
    aspectRatio: '16:9',
    title: 'Salve o Jogo no Bloco 1 do Memory Card',
  },
];

// Dynamically scale all scenes by VOICE_SPEED and pause offset (Zero gaps, zero overlaps)
export const ZELDA_SCENES: ZeldaScene[] = BASE_ZELDA_SCENES.map((scene, idx, arr) => {
  const scaledStart = getScaledFrame(scene.startFrame);
  const nextScene = arr[idx + 1];
  const scaledEnd = nextScene
    ? getScaledFrame(nextScene.startFrame)
    : ZELDA_TOTAL_FRAMES;
  return {
    ...scene,
    startFrame: scaledStart,
    durationInFrames: scaledEnd - scaledStart,
  };
});

// SFX Event definitions with tactile mechanical cartridge snap at hardware transition
const BASE_ZELDA_SFX_EVENTS = [
  { frame: 924, src: 'sfx/sfx_rupee.mp3', volume: 0.22 }, // Locadora / "grana contada"
  { frame: 3502, src: 'sfx/sfx_navi_listen.mp3', volume: 0.28 }, // "a fadinha Navi"
  { frame: 3710, src: 'sfx/sfx_z_target.mp3', volume: 0.25 }, // "câmera travava automaticamente"
  { frame: 4178, src: 'sfx/sfx_epona_neigh.mp3', volume: 0.25 }, // "cavalgar com a Epona pelo horizonte"
  { frame: 4439, src: 'sfx/sfx_cartridge_latch.wav', volume: 0.35 }, // Encaixe tátil do cartucho / corte abrupto do CRT para o silício
  { frame: 4656, src: 'sfx/sfx_secret.mp3', volume: 0.26 }, // "Apenas 32 Megabytes. Trinta e dois."
  { frame: 6047, src: 'sfx/sfx_secret.mp3', volume: 0.24 }, // "A solução brilhante do compositor Koji Kondo"
  { frame: 8560, src: 'sfx/sfx_sword_draw.mp3', volume: 0.24 }, // "A Master Sword no Templo do Tempo"
  { frame: 10000, src: 'sfx/sfx_fanfare_item.mp3', volume: 0.28 }, // Fanfarra CTA final Memory Card
];

export const ZELDA_SFX_EVENTS = BASE_ZELDA_SFX_EVENTS.map((evt) => ({
  ...evt,
  frame: getScaledFrame(evt.frame),
}));

// Pure Matte Black Pillarbox (Clean, minimal, 1px divider, zero distracting text)
const CleanPillarbox: React.FC = () => {
  return (
    <>
      {/* Left Pillarbox (0 to 240px) */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          left: 0,
          width: 240,
          backgroundColor: '#000000',
          borderRight: '1px solid rgba(255, 255, 255, 0.08)',
          zIndex: 20,
          pointerEvents: 'none',
        }}
      />

      {/* Right Pillarbox (1680px to 1920px) */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          right: 0,
          width: 240,
          backgroundColor: '#000000',
          borderLeft: '1px solid rgba(255, 255, 255, 0.08)',
          zIndex: 20,
          pointerEvents: 'none',
        }}
      />
    </>
  );
};

// Stepped Keyframe Diagnostics Panel (Hold Keyframes - Minimalist Retro Engineering)
const Chart32MBOverlay: React.FC<{ localFrame: number }> = ({ localFrame }) => {
  if (localFrame < 6) return null;

  // Discrete quantized hold steps (8 hardware clock steps)
  const quantize = (val: number, steps: number) => Math.floor(val * steps) / steps;

  const rawProgress1 = Math.min(1, Math.max(0, (localFrame - 10) / 45));
  const steppedProgress1 = quantize(rawProgress1, 8);
  const currentMb1 = Math.round(steppedProgress1 * 45);

  const rawProgress2 = Math.min(1, Math.max(0, (localFrame - 30) / 45));
  const steppedProgress2 = quantize(rawProgress2, 8);
  const currentMb2 = Math.round(steppedProgress2 * 32);

  return (
    <div
      style={{
        position: 'absolute',
        bottom: 70,
        left: '50%',
        transform: 'translateX(-50%)',
        width: 980,
        backgroundColor: '#090D16',
        border: '1.5px solid #273147',
        borderRadius: 4,
        padding: '24px 32px',
        boxShadow: '0 20px 50px rgba(0, 0, 0, 0.9)',
        zIndex: 50,
      }}
    >
      {/* Top Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 16,
          borderBottom: '1px solid #1E293B',
          paddingBottom: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div
            style={{
              width: 8,
              height: 8,
              backgroundColor: '#F59E0B',
              boxShadow: '0 0 6px #F59E0B',
            }}
          />
          <div
            style={{
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: 2,
              color: '#F59E0B',
              fontFamily: 'monospace',
            }}
          >
            N64 HARDWARE AUDIT // CAPACIDADE DE ARMAZENAMENTO
          </div>
        </div>
        <div
          style={{
            fontSize: 11,
            fontWeight: 800,
            letterSpacing: 1,
            color: '#10B981',
            backgroundColor: '#06281E',
            border: '1px solid #059669',
            padding: '3px 10px',
            fontFamily: 'monospace',
          }}
        >
          MASK ROM: 256 Mbit (32 MB)
        </div>
      </div>

      {/* BAR 1: FOTO CELULAR */}
      <div style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 6 }}>
          <span style={{ fontSize: 13, fontWeight: 700, color: '#CBD5E1', display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 800, color: '#F43F5E', background: '#350A15', padding: '1px 6px', border: '1px solid #9F1239', fontFamily: 'monospace' }}>
              RAW 48MP
            </span>
            1 Foto de Smartphone Atual em Alta Resolução
          </span>
          <span style={{ fontSize: 16, fontWeight: 900, color: '#F43F5E', fontFamily: 'monospace' }}>
            {currentMb1} MB
          </span>
        </div>
        <div
          style={{
            width: '100%',
            height: 14,
            backgroundColor: '#0F172A',
            border: '1px solid #334155',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: `${steppedProgress1 * 100}%`,
              height: '100%',
              backgroundColor: '#E11D48',
            }}
          />
        </div>
      </div>

      {/* BAR 2: CARTUCHO ZELDA OCARINA OF TIME */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 6 }}>
          <span style={{ fontSize: 14, fontWeight: 800, color: '#FCD34D', display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 800, color: '#10B981', background: '#06281E', padding: '1px 6px', border: '1px solid #059669', fontFamily: 'monospace' }}>
              N64 CART
            </span>
            Hyrule Inteira • The Legend of Zelda: Ocarina of Time (1998)
          </span>
          <span style={{ fontSize: 18, fontWeight: 900, color: '#10B981', fontFamily: 'monospace' }}>
            {currentMb2} MB
          </span>
        </div>
        <div
          style={{
            width: '100%',
            height: 18,
            backgroundColor: '#0F172A',
            border: '1.5px solid #059669',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: `${(steppedProgress2 * 32 / 45) * 100}%`,
              height: '100%',
              backgroundColor: '#10B981',
            }}
          />
        </div>
      </div>

      <div
        style={{
          marginTop: 14,
          fontSize: 12,
          color: '#94A3B8',
          textAlign: 'center',
          fontFamily: 'monospace',
          letterSpacing: 0.5,
        }}
      >
        MUNDO 3D, DUNGEONS E ORQUESTRA INTEIRA COUBERAM EM MENOS DE 1 FOTO MODERNA.
      </div>
    </div>
  );
};

// Ken Burns subtle cinematic motion for still archival photos
const getKenBurnsTransform = (
  sceneId: string,
  localFrame: number,
  durationInFrames: number
) => {
  const charCodeSum = sceneId.split('').reduce((acc, c) => acc + c.charCodeAt(0), 0);
  const zoomIn = charCodeSum % 2 === 0;
  const startScale = zoomIn ? 1.0 : 1.06;
  const endScale = zoomIn ? 1.06 : 1.0;

  const scale = interpolate(
    localFrame,
    [0, durationInFrames],
    [startScale, endScale],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  return `scale(${scale})`;
};

// Silicon Geniuses Tribute Montage
const SiliconGeniusesMontage: React.FC<{
  localFrame: number;
  durationInFrames: number;
}> = ({ localFrame, durationInFrames }) => {
  const step1 = Math.round(durationInFrames * (150 / 442));
  const step2 = Math.round(durationInFrames * (300 / 442));

  if (localFrame < step1) {
    const miyamotoScale = interpolate(localFrame, [0, step1], [1.0, 1.05], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill style={{ backgroundColor: '#000', overflow: 'hidden' }}>
        <div style={{ width: '100%', height: '100%', overflow: 'hidden' }}>
          <Img
            src={staticFile('broll/15_shigeru_miyamoto.webp')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center 20%',
              imageRendering: 'pixelated',
              transform: `scale(${miyamotoScale})`,
              transformOrigin: 'center center',
            }}
          />
        </div>
        <div
          style={{
            position: 'absolute',
            bottom: 80,
            left: 60,
            backgroundColor: '#090D16',
            borderLeft: '4px solid #F59E0B',
            borderTop: '1px solid #1E293B',
            borderRight: '1px solid #1E293B',
            borderBottom: '1px solid #1E293B',
            padding: '12px 24px',
            boxShadow: '0 12px 30px rgba(0,0,0,0.85)',
          }}
        >
          <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 2, color: '#F59E0B', fontFamily: 'monospace' }}>
            PRODUTOR GERAL & DIRETOR
          </div>
          <div style={{ fontSize: 24, fontWeight: 800, color: '#FFF' }}>Shigeru Miyamoto</div>
        </div>
      </AbsoluteFill>
    );
  }

  if (localFrame < step2) {
    const aonumaScale = interpolate(localFrame, [step1, step2], [1.0, 1.05], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    return (
      <AbsoluteFill style={{ backgroundColor: '#000', overflow: 'hidden' }}>
        <div style={{ width: '100%', height: '100%', overflow: 'hidden' }}>
          <Img
            src={staticFile('broll/16_eiji_aonuma.png')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center 8%',
              imageRendering: 'pixelated',
              transform: `scale(${aonumaScale})`,
              transformOrigin: 'center 25%',
            }}
          />
        </div>
        <div
          style={{
            position: 'absolute',
            bottom: 80,
            left: 60,
            backgroundColor: '#090D16',
            borderLeft: '4px solid #10B981',
            borderTop: '1px solid #1E293B',
            borderRight: '1px solid #1E293B',
            borderBottom: '1px solid #1E293B',
            padding: '12px 24px',
            boxShadow: '0 12px 30px rgba(0,0,0,0.85)',
          }}
        >
          <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 2, color: '#10B981', fontFamily: 'monospace' }}>
            DIRETOR DE DESIGN DE DUNGEONS
          </div>
          <div style={{ fontSize: 24, fontWeight: 800, color: '#FFF' }}>Eiji Aonuma</div>
        </div>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#05070B',
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        padding: 80,
        fontFamily: 'monospace',
        color: '#10B981',
      }}
    >
      <div style={{ fontSize: 22, lineHeight: 1.6, opacity: 0.95 }}>
        <div style={{ color: '#38BDF8', marginBottom: 8 }}>// N64 REALITY CO-PROCESSOR // MICROCODE ASM</div>
        <div>gSPTexture(glistp++, 0x8000, 0x8000, 0, G_TX_RENDERTILE, G_ON);</div>
        <div>gDPSetCombineMode(glistp++, G_CC_MODULATEIA, G_CC_MODULATEIA);</div>
        <div>gSPVertex(glistp++, &(hyrule_field_vtx[0]), 32, 0);</div>
        <div>gSP2Triangles(glistp++, 0, 1, 2, 0, 0, 2, 3, 0);</div>
        <div style={{ color: '#F59E0B', marginTop: 14 }}>
          // VERDADEIROS GÊNIOS DO SILÍCIO (32 MEGABYTES)
        </div>
      </div>
    </AbsoluteFill>
  );
};

// Scene Visual Item with Clean 4:3 Pillarboxing & Pixel Integrity
const SceneVisualItem: React.FC<{
  scene: ZeldaScene;
  getGameplayAudioVolume: (scene: ZeldaScene, localFrame: number) => number;
}> = ({ scene, getGameplayAudioVolume }) => {
  const localFrame = useCurrentFrame();
  const is4x3 = scene.aspectRatio === '4:3';

  if (scene.type === 'video') {
    return (
      <AbsoluteFill style={{ backgroundColor: '#000000', overflow: 'hidden' }}>
        {is4x3 ? (
          <>
            <CleanPillarbox />
            <div
              style={{
                position: 'absolute',
                top: 0,
                bottom: 0,
                left: 240,
                width: 1440,
                height: 1080,
                overflow: 'hidden',
                backgroundColor: '#000000',
              }}
            >
              <Loop durationInFrames={scene.clipFrames || 300}>
                <OffthreadVideo
                  src={staticFile(scene.file)}
                  volume={(f) => getGameplayAudioVolume(scene, f)}
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'cover',
                    imageRendering: 'pixelated',
                    transformOrigin: 'center center',
                  }}
                />
              </Loop>
            </div>
          </>
        ) : (
          <Loop durationInFrames={scene.clipFrames || 300}>
            <OffthreadVideo
              src={staticFile(scene.file)}
              volume={(f) => getGameplayAudioVolume(scene, f)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                imageRendering: 'pixelated',
                transformOrigin: 'center center',
              }}
            />
          </Loop>
        )}
      </AbsoluteFill>
    );
  }

  if (scene.specialEffect === 'silicon_geniuses') {
    return (
      <SiliconGeniusesMontage
        localFrame={localFrame}
        durationInFrames={scene.durationInFrames}
      />
    );
  }

  // Archival Photos rendered with DynamicImageFrame (Blurred 16:9 duplicate background, contained sharp foreground, elegant retro frame)
  return (
    <AbsoluteFill style={{ backgroundColor: '#000000', overflow: 'hidden' }}>
      <DynamicImageFrame
        src={scene.file}
        captionLabel={scene.title}
        localFrame={localFrame}
        durationInFrames={scene.durationInFrames}
        motion="zoom-in"
        accentColor="#F59E0B"
      />
      {scene.specialEffect === 'chart_32mb' && (
        <Chart32MBOverlay localFrame={localFrame} />
      )}
    </AbsoluteFill>
  );
};

// Stepped Retro Lower-Third (Anchored cleanly inside 4:3 safe zone when in 4:3 mode)
const LowerThirdTitle: React.FC<{
  title: string;
  localFrame: number;
  is4x3: boolean;
}> = ({ title, localFrame, is4x3 }) => {
  // Stepped Hold Keyframe: snaps on at frame 6, holds until frame 130
  if (localFrame < 6 || localFrame > 130) return null;

  return (
    <div
      style={{
        position: 'absolute',
        top: 36,
        left: is4x3 ? 268 : 44,
        display: 'flex',
        alignItems: 'center',
        backgroundColor: '#0A0E17',
        border: '1px solid #222C40',
        borderRadius: 2,
        boxShadow: '0 8px 24px rgba(0, 0, 0, 0.85)',
        zIndex: 60,
        pointerEvents: 'none',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          width: 4,
          alignSelf: 'stretch',
          backgroundColor: '#F59E0B',
        }}
      />
      <div
        style={{
          padding: '9px 18px 9px 14px',
        }}
      >
        <div
          style={{
            fontSize: 15,
            fontWeight: 800,
            color: '#FFFFFF',
            letterSpacing: 0.6,
            textTransform: 'uppercase',
            fontFamily: "'Inter', -apple-system, system-ui, sans-serif",
          }}
        >
          {title}
        </div>
      </div>
    </div>
  );
};

// Background Music Track with clean start & crossfades
const BgmTrackInner: React.FC<{
  src: string;
  durationInFrames: number;
  baseVolume: number;
}> = ({ src, durationInFrames, baseVolume }) => {
  const localFrame = useCurrentFrame();
  const volume = interpolate(
    localFrame,
    [0, 45, durationInFrames - 45, durationInFrames],
    [0, baseVolume, baseVolume, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  return <Audio src={staticFile(src)} volume={volume} />;
};

const BgmTrack: React.FC<{
  src: string;
  from: number;
  durationInFrames: number;
  baseVolume?: number;
}> = ({ src, from, durationInFrames, baseVolume = 0.06 }) => {
  return (
    <Sequence from={from} durationInFrames={durationInFrames}>
      <BgmTrackInner src={src} durationInFrames={durationInFrames} baseVolume={baseVolume} />
    </Sequence>
  );
};

export const BearPixelZelda: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  // Active scene calculation
  const currentScene =
    ZELDA_SCENES.find(
      (s) => frame >= s.startFrame && frame < s.startFrame + s.durationInFrames
    ) || ZELDA_SCENES[0];
  const sceneLocalFrame = Math.max(0, frame - currentScene.startFrame);
  const isCurrent4x3 = currentScene.aspectRatio === '4:3';

  // Key timing marks scaled by VOICE_SPEED and pause offset
  const hardwareTransitionFrame = getScaledFrame(4439);
  const battleAudioStartFrame = getScaledFrame(6810) - 18;
  const ctaStartFrame = getScaledFrame(9656); // 05:22 in base timeline (CTA overlay)

  // Video Gameplay Audio Dynamic Volume (Ambient 0.03, swells to max 0.16 during narration pauses)
  const getGameplayAudioVolume = (scene: ZeldaScene, localF: number) => {
    if (!scene.hasAudio) return 0;
    if (!scene.gameplayPeakFrames) return 0.03;
    const [peakStart, peakEnd] = scene.gameplayPeakFrames;
    const scaledPeakStart = Math.round(peakStart / VOICE_SPEED);
    const scaledPeakEnd = Math.round(peakEnd / VOICE_SPEED);
    if (localF < scaledPeakStart - 15 || localF > scaledPeakEnd + 15) return 0.03;
    return interpolate(
      localF,
      [scaledPeakStart - 12, scaledPeakStart, scaledPeakEnd, scaledPeakEnd + 12],
      [0.03, 0.16, 0.16, 0.03],
      { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
    );
  };

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#000000',
        fontFamily: "'Inter', 'DejaVu Sans', system-ui, sans-serif",
        color: '#FFFFFF',
        overflow: 'hidden',
      }}
    >
      {/* 1. MASTER VOICEOVER NARRATION (ACCELERATED 1.10x WITH STUDIO PITCH PRESERVATION) */}
      <Audio src={staticFile('voiceover_1.10.mp3')} volume={1.0} />

      {/* 2. DYNAMIC SOUNDTRACK (OST) LAYERS WITH SMOOTH CROSSFADES */}
      <BgmTrack
        src="music/bgm_01_title_theme.mp3"
        from={0}
        durationInFrames={getScaledFrame(1497)}
        baseVolume={0.06}
      />
      <BgmTrack
        src="music/bgm_03_hyrule_field.mp3"
        from={getScaledFrame(1497)}
        durationInFrames={getScaledFrame(2070) - getScaledFrame(1497)}
        baseVolume={0.055}
      />
      <BgmTrack
        src="music/bgm_02_kokiri_forest.mp3"
        from={getScaledFrame(2070)}
        durationInFrames={getScaledFrame(4048) - getScaledFrame(2070)}
        baseVolume={0.05}
      />
      <BgmTrack
        src="music/bgm_04_epona_ranch.mp3"
        from={getScaledFrame(4048)}
        durationInFrames={hardwareTransitionFrame - getScaledFrame(4048)}
        baseVolume={0.055}
      />
      <BgmTrack
        src="music/bgm_06_gerudo_valley.mp3"
        from={hardwareTransitionFrame}
        durationInFrames={getScaledFrame(8560) - hardwareTransitionFrame}
        baseVolume={0.05}
      />
      <BgmTrack
        src="music/bgm_07_finale_credits.mp3"
        from={getScaledFrame(8560)}
        durationInFrames={durationInFrames - getScaledFrame(8560)}
        baseVolume={0.065}
      />

      {/* 3. SOUND EFFECT (SFX) TRIGGERS - CALIBRATED SYNC & COMFORTABLE VOLUME */}
      {ZELDA_SFX_EVENTS.map((evt, idx) => (
        <Sequence
          key={idx}
          from={evt.frame}
          durationInFrames={Math.round(90 / VOICE_SPEED)}
        >
          <Audio src={staticFile(evt.src)} volume={evt.volume} />
        </Sequence>
      ))}

      {/* 4. J-CUT: DYNAMIC BATTLE AUDIO ENTERS 18 FRAMES BEFORE THE VISUAL CUT */}
      <Sequence
        from={battleAudioStartFrame}
        durationInFrames={Math.round(190 / VOICE_SPEED)}
      >
        <Audio
          src={staticFile('broll/07_mira_z_navi_combate_stalfos.mp4')}
          volume={(f) =>
            interpolate(
              f,
              [
                0,
                Math.round(18 / VOICE_SPEED),
                Math.round(172 / VOICE_SPEED),
                Math.round(190 / VOICE_SPEED),
              ],
              [0.04, 0.18, 0.18, 0.04],
              {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              }
            )
          }
        />
      </Sequence>

      {/* 5. SCENE VISUALS (HARD CUTS, 4:3 LETTERBOXING & NEAREST-NEIGHBOR PIXELS) */}
      {ZELDA_SCENES.map((scene) => (
        <Sequence
          key={scene.id}
          from={scene.startFrame}
          durationInFrames={scene.durationInFrames}
        >
          <SceneVisualItem
            scene={scene}
            getGameplayAudioVolume={getGameplayAudioVolume}
          />
        </Sequence>
      ))}

      {/* 6. VINTAGE CRT OVERLAY (ACTIVE ONLY BEFORE THE HARDWARE AUDIT) */}
      {frame < hardwareTransitionFrame && (
        <AbsoluteFill style={{ pointerEvents: 'none', opacity: 0.18 }}>
          <Img
            src={staticFile('backgrounds/crt_overlay.png')}
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </AbsoluteFill>
      )}

      {/* 7. H-SYNC SIGNAL GLITCH AT TRANSITION TO HARDWARE */}
      {frame >= hardwareTransitionFrame && frame < hardwareTransitionFrame + 6 && (
        <AbsoluteFill
          style={{
            pointerEvents: 'none',
            backgroundColor:
              frame % 2 === 0
                ? 'rgba(0, 0, 0, 0.92)'
                : 'rgba(255, 255, 255, 0.12)',
            zIndex: 100,
          }}
        >
          <div
            style={{
              position: 'absolute',
              top: `${((frame - hardwareTransitionFrame) % 3) * 33}%`,
              left: 0,
              right: 0,
              height: 4,
              backgroundColor: '#FFFFFF',
              opacity: 0.85,
            }}
          />
        </AbsoluteFill>
      )}

      {/* 8. DISCREET BEAR PIXEL WATERMARK (POSITIONED INSIDE CONTENT SAFE AREA) */}
      <div
        style={{
          position: 'absolute',
          top: 32,
          right: isCurrent4x3 ? 268 : 36,
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          backgroundColor: '#090D16',
          border: '1px solid #222C40',
          borderRadius: 3,
          padding: '5px 12px',
          pointerEvents: 'none',
          zIndex: 60,
        }}
      >
        <Img
          src={staticFile('bear_mascot.png')}
          style={{ width: 20, height: 20, imageRendering: 'pixelated' }}
        />
        <span
          style={{
            fontSize: 10,
            fontWeight: 800,
            letterSpacing: 2,
            color: '#FFFFFF',
            textTransform: 'uppercase',
            fontFamily: 'monospace',
          }}
        >
          BEAR PIXEL
        </span>
      </div>

      {/* 9. CTA SUBSCRIBE OVERLAY (FROM 05:22 ONWARDS UNTIL THE END OF THE VIDEO) */}
      {frame >= ctaStartFrame && (
        <div
          style={{
            position: 'absolute',
            bottom: 80,
            left: '50%',
            transform: 'translateX(-50%)',
            display: 'flex',
            alignItems: 'center',
            gap: 16,
            backgroundColor: '#0A0E17',
            border: '1.5px solid #222C40',
            borderRadius: 4,
            padding: '14px 28px',
            boxShadow: '0 20px 40px rgba(0,0,0,0.9)',
            zIndex: 55,
            pointerEvents: 'none',
          }}
        >
          <Img
            src={staticFile('bear_mascot.png')}
            style={{ width: 44, height: 44, imageRendering: 'pixelated' }}
          />
          <div>
            <div
              style={{
                fontSize: 17,
                fontWeight: 900,
                color: '#FFFFFF',
                letterSpacing: 1,
              }}
            >
              BEAR PIXEL
            </div>
            <div
              style={{
                fontSize: 12,
                color: '#94A3B8',
                marginTop: 2,
                fontFamily: 'monospace',
              }}
            >
              INSCREVA-SE NO CANAL // ATIVE AS NOTIFICAÇÕES
            </div>
          </div>
          <div
            style={{
              marginLeft: 16,
              backgroundColor: '#E11D48',
              color: '#FFFFFF',
              fontWeight: 800,
              fontSize: 12,
              padding: '8px 16px',
              borderRadius: 2,
              letterSpacing: 1.5,
              textTransform: 'uppercase',
            }}
          >
            INSCREVER-SE
          </div>
        </div>
      )}

      {/* 10. CINEMATIC RETRO LOWER-THIRD TITLE (SUPPRESSED DURING FINAL CTA) */}
      {currentScene && frame < ctaStartFrame && (
        <LowerThirdTitle
          title={currentScene.title}
          localFrame={sceneLocalFrame}
          is4x3={isCurrent4x3}
        />
      )}
    </AbsoluteFill>
  );
};
