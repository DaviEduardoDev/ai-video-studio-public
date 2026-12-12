import React from 'react';
import { Composition } from 'remotion';
import { ShowcaseVideo, ShowcaseProps } from './ShowcaseVideo';
import { FacelessShort, FacelessShortProps } from './FacelessShort';
import { NomadArchiveEssay, NomadArchiveProps, BRollClip } from './NomadArchiveEssay';
import { BearPixelCountdown, BearPixelProps, BgmTrackSpec, SfxEventSpec, DEFAULT_PS1_GAMES, DEFAULT_GBA_GAMES } from './BearPixelCountdown';
import { BearPixelIntro, BEAR_PIXEL_INTRO_FRAMES } from './BearPixelIntro';
import { BearPixelZelda, ZELDA_TOTAL_FRAMES } from './BearPixelZelda';
import { BearPixelDocPrototype } from './BearPixelDocPrototype';
import {
  RE2StorageMacro,
  RE2DiscDedup,
  RE2FMVLiveWipe,
  RE2MusyXAudio,
  RE2ZombieDynamicRes,
  RE2AngelToRockstar,
  RE2DocVisualsAll,
} from './RE2DocVisuals';
import {
  GTAPS2HardwareMacro,
  GTADvdStreamingBlocks,
  GTASharedLodFreeze,
  GTATrafficPoolFreeze,
  GTAFogTimecycSplit,
  GTAReuniaoDevsBoard,
  GTADocVisualsAll,
} from './GTADocVisuals';
import {
  GTA5MemorySplitBar,
  GTA5DualStreamingLive,
  GTA5VinewoodSatelliteZoom,
  GTA5ReflectionsMagnifier,
  GTA5DocVisualsAll,
} from './GTA5DocVisuals';
import {
  PS2PS3BusBandwidthDiagram,
  GT4Edram1080iFoldingDiagram,
  SotCPseudoHDRFurPipeline,
  GoW2Split480pVs720pShowcase,
  PS2PS3DocVisualsAll,
} from './PS2PS3DocVisuals';
import {
  CrashPS1RamMacro,
  CrashSpooling64KB,
  CrashCDSpiralTrack,
  CrashSGIVisibility,
  CrashRes320vs512,
  Crash532Triangles,
  CrashGOOLCompiler,
  CrashDirectRegisters,
  CrashDocVisualsAll,
} from './CrashDocVisuals';
import {
  CrashProtoGameAnnotation,
  CrashProtoBlurCutout,
  BearPixelV2StyleTest,
} from './BearPixelVisualV2Test';
import { BearPixelShort, BearPixelShortProps } from './BearPixelShort';
import {
  RETRO_CTA_DEFAULT_DURATION_FRAMES,
  RetroCTAPresetComposition,
} from './RetroCTAOverlay';
import defaultCaptions from './captions.json';
import videoMeta from './video-meta.json';
import brollTimelineData from './broll-timeline.json';
import zeldaShortsData from './zelda-shorts-data.json';
import gbaShortsData from './gba-shorts-data.json';
import shortsData from './shorts-data.json';
import crashCaptions from './crash-captions.json';
import crashVideoMeta from './crash-video-meta.json';
import crashTimelineData from './crash-timeline.json';
import crashBgmSfx from './crash-bgm-sfx.json';
import crashShortsData from './crash-shorts-data.json';
import re2Captions from './re2-captions.json';
import re2VideoMeta from './re2-video-meta.json';
import re2TimelineData from './re2-timeline.json';
import re2BgmSfx from './re2-bgm-sfx.json';
import re2ShortsData from './re2-shorts-data.json';
import gtaCaptions from './gta-captions.json';
import gtaVideoMeta from './gta-video-meta.json';
import gtaTimelineData from './gta-timeline.json';
import gtaBgmSfx from './gta-bgm-sfx.json';
import gtaShortsData from './gta-shorts-data.json';
import gta5Captions from './gta5-captions.json';
import gta5VideoMeta from './gta5-video-meta.json';
import gta5TimelineData from './gta5-timeline.json';
import gta5BgmSfx from './gta5-bgm-sfx.json';
import gta5ShortsData from './gta5-shorts-data.json';
import gbaCaptions from './gba-captions.json';
import gbaVideoMeta from './gba-video-meta.json';
import gbaTimelineData from './gba-timeline.json';
import gbaBgmSfx from './gba-bgm-sfx.json';

export const RemotionRoot: React.FC = () => {
  const clips = (Array.isArray(brollTimelineData)
    ? brollTimelineData
    : (brollTimelineData as any)?.scenes || []) as BRollClip[];

  const maxClipEnd = clips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );

  const dynamicTotalFrames =
    (Array.isArray(brollTimelineData)
      ? (brollTimelineData[0] as any)?.total_frames
      : (brollTimelineData as any)?.total_frames) ||
    maxClipEnd ||
    videoMeta.durationInFrames ||
    19443;

  const totalFrames = Math.max(360, dynamicTotalFrames);

  const gbaClips = (Array.isArray(gbaTimelineData)
    ? gbaTimelineData
    : (gbaTimelineData as any)?.scenes || []) as BRollClip[];
  const gbaMaxClipEnd = gbaClips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );
  const gbaTotalFrames = Math.max(
    360,
    (Array.isArray(gbaTimelineData)
      ? (gbaTimelineData[0] as any)?.total_frames
      : (gbaTimelineData as any)?.total_frames) ||
      gbaMaxClipEnd ||
      gbaVideoMeta.durationInFrames ||
      18254
  );

  const crashClips = (Array.isArray(crashTimelineData)
    ? crashTimelineData
    : (crashTimelineData as any)?.scenes || []) as BRollClip[];
  const crashMaxClipEnd = crashClips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );
  const crashTotalFrames = Math.max(
    360,
    (Array.isArray(crashTimelineData)
      ? (crashTimelineData[0] as any)?.total_frames
      : (crashTimelineData as any)?.total_frames) ||
      crashMaxClipEnd ||
      crashVideoMeta.durationInFrames ||
      19344
  );

  const re2Clips = (Array.isArray(re2TimelineData)
    ? re2TimelineData
    : (re2TimelineData as any)?.scenes || []) as BRollClip[];
  const re2MaxClipEnd = re2Clips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );
  const re2TotalFrames = Math.max(
    360,
    (Array.isArray(re2TimelineData)
      ? (re2TimelineData[0] as any)?.total_frames
      : (re2TimelineData as any)?.total_frames) ||
      re2MaxClipEnd ||
      re2VideoMeta.durationInFrames ||
      18900
  );

  const gtaClips = (Array.isArray(gtaTimelineData)
    ? gtaTimelineData
    : (gtaTimelineData as any)?.scenes || []) as BRollClip[];
  const gtaMaxClipEnd = gtaClips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );
  const gtaTotalFrames = Math.max(
    360,
    (Array.isArray(gtaTimelineData)
      ? (gtaTimelineData[0] as any)?.total_frames
      : (gtaTimelineData as any)?.total_frames) ||
      gtaMaxClipEnd ||
      gtaVideoMeta.durationInFrames ||
      18733
  );

  const gta5Clips = (Array.isArray(gta5TimelineData)
    ? gta5TimelineData
    : (gta5TimelineData as any)?.scenes || []) as BRollClip[];
  const gta5MaxClipEnd = gta5Clips.reduce(
    (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
    0
  );
  const gta5TotalFrames = Math.max(
    360,
    (Array.isArray(gta5TimelineData)
      ? (gta5TimelineData[0] as any)?.total_frames
      : (gta5TimelineData as any)?.total_frames) ||
      gta5MaxClipEnd ||
      gta5VideoMeta.durationInFrames ||
      19642
  );

  const introFrames = 90;
  const remainingFrames = totalFrames - introFrames;
  const actDuration = Math.floor(remainingFrames / 4);

  return (
    <>
      <Composition
        id="BearPixelGTA"
        component={BearPixelCountdown as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={gtaTotalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || gtaClips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            gtaTotalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: gtaVideoMeta.episodeCode,
          mainTitle: gtaVideoMeta.mainTitle,
          consoleSpecs: gtaVideoMeta.consoleSpecs,
          audioFile: gtaVideoMeta.audioFile,
          brollTimeline: gtaClips,
          captions: gtaCaptions,
          bgmTracks: gtaBgmSfx.bgmTracks as BgmTrackSpec[],
          sfxEvents: gtaBgmSfx.sfxEvents as SfxEventSpec[],
          breatherSfx: 'sfx/gta_sa_ps2/sfx_gta_sa_menu_select.wav',
          episodeTheme: {
            version: 'v2',
            accentPrimary: '#F59E0B',
            accentSecondary: '#4ADE80',
            consoleLabel: 'PLAYSTATION 2 • 2004',
            gameTitle: 'GTA: SAN ANDREAS',
          },
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelGTA5"
        component={BearPixelCountdown as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={gta5TotalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || gta5Clips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            gta5TotalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: gta5VideoMeta.episodeCode,
          mainTitle: gta5VideoMeta.mainTitle,
          consoleSpecs: gta5VideoMeta.consoleSpecs,
          audioFile: gta5VideoMeta.audioFile,
          brollTimeline: gta5Clips,
          captions: gta5Captions,
          bgmTracks: gta5BgmSfx.bgmTracks as BgmTrackSpec[],
          sfxEvents: gta5BgmSfx.sfxEvents as SfxEventSpec[],
          breatherSfx: 'sfx/gta5_ps3/sfx_gta5_ui_confirm.wav',
          episodeTheme: {
            version: 'v2',
            accentPrimary: '#38BDF8',
            accentSecondary: '#22C55E',
            consoleLabel: 'PLAYSTATION 3 • 2013',
            gameTitle: 'GRAND THEFT AUTO V',
          },
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelRE2"
        component={BearPixelCountdown as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={re2TotalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || re2Clips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            re2TotalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: re2VideoMeta.episodeCode,
          mainTitle: re2VideoMeta.mainTitle,
          consoleSpecs: re2VideoMeta.consoleSpecs,
          audioFile: re2VideoMeta.audioFile,
          brollTimeline: re2Clips,
          captions: re2Captions,
          bgmTracks: re2BgmSfx.bgmTracks as BgmTrackSpec[],
          sfxEvents: re2BgmSfx.sfxEvents as SfxEventSpec[],
          episodeTheme: {
            version: 'v2',
            accentPrimary: '#EF4444',
            accentSecondary: '#86EFAC',
            consoleLabel: 'NINTENDO 64 • 1999',
            gameTitle: 'RESIDENT EVIL 2',
          },
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelCrash"
        component={BearPixelCountdown as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={crashTotalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || crashClips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            crashTotalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: crashVideoMeta.episodeCode,
          mainTitle: crashVideoMeta.mainTitle,
          consoleSpecs: crashVideoMeta.consoleSpecs,
          audioFile: crashVideoMeta.audioFile,
          brollTimeline: crashClips,
          captions: crashCaptions,
          bgmTracks: crashBgmSfx.bgmTracks as BgmTrackSpec[],
          sfxEvents: crashBgmSfx.sfxEvents as SfxEventSpec[],
          episodeTheme: {
            version: 'v2',
            accentPrimary: '#FACC15',
            accentSecondary: '#4ADE80',
            consoleLabel: 'PLAYSTATION • 1996',
            gameTitle: 'CRASH BANDICOOT',
          },
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelGBA"
        component={BearPixelCountdown as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={gbaTotalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || gbaClips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            gbaTotalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: gbaVideoMeta.episodeCode,
          mainTitle: gbaVideoMeta.mainTitle,
          consoleSpecs: gbaVideoMeta.consoleSpecs,
          audioFile: gbaVideoMeta.audioFile,
          brollTimeline: gbaClips,
          captions: gbaCaptions,
          games: DEFAULT_GBA_GAMES,
          bgmTracks: gbaBgmSfx.bgmTracks as BgmTrackSpec[],
          sfxEvents: gbaBgmSfx.sfxEvents as SfxEventSpec[],
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelCountdown"
        component={BearPixelCountdown}
        durationInFrames={totalFrames}
        fps={30}
        width={1920}
        height={1080}
        calculateMetadata={({ props }) => {
          const pClips = (Array.isArray(props.brollTimeline)
            ? props.brollTimeline
            : (props.brollTimeline as any)?.scenes || clips) as BRollClip[];
          const pMax = pClips.reduce(
            (max, c) => Math.max(max, (c.startFrame || 0) + (c.durationInFrames || 0)),
            0
          );
          const dur =
            (pClips[0] as any)?.total_frames ||
            (props.brollTimeline as any)?.total_frames ||
            pMax ||
            totalFrames;
          return {
            durationInFrames: Math.max(360, dur),
          };
        }}
        defaultProps={{
          episodeCode: 'ARQUIVO 32-BITS • EPISÓDIO #02',
          mainTitle: 'COMO ENFIARAM JOGOS 3D NUM PORTÁTIL SEM PLACA 3D?',
          consoleSpecs: 'GBA • ARM7 16.78MHz • 256KB RAM',
          audioFile: 'voiceover.mp3',
          brollTimeline: clips,
          captions: defaultCaptions,
          games: DEFAULT_GBA_GAMES,
        } satisfies BearPixelProps}
      />

      <Composition
        id="BearPixelZelda"
        component={BearPixelZelda}
        durationInFrames={ZELDA_TOTAL_FRAMES}
        fps={30}
        width={1920}
        height={1080}
      />

      <Composition
        id="NomadArchiveEssay"
        component={NomadArchiveEssay}
        durationInFrames={totalFrames}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          archiveId: 'ARCHIVE #01 // GEARLESS',
          channelTag: 'JOE NOMAD // WASTELAND LOGS',
          mainTitle: 'THE GEARLESS PHILOSOPHY',
          stoicQuote: 'No machine will fight for you. True power is what you endure when stripped of your armor.',
          quoteAuthor: 'NOMAD DOCTRINE',
          accentColor: '#f97316',
          secondaryColor: '#38bdf8',
          audioFile: 'voiceover.mp3',
          backgroundVideo: undefined,
          brollTimeline: brollTimelineData as BRollClip[],
          chapters: [
            {
              code: 'ACT I // THE ILLUSION OF READINESS',
              title: 'STOP WAITING FOR THE ARMOR',
              subtitle: 'Everyone is preparing, yet no one is stepping into the ring. When you strip away the gear, the excuses die with it.',
              startFrame: introFrames,
              durationInFrames: actDuration,
            },
            {
              code: 'ACT II // THE CRUTCH OF MODERN GEAR',
              title: 'THE DOPAMINE OF PREPARATION',
              subtitle: 'If your strength comes from your tools or your comfort, the second life strips them away, you break.',
              startFrame: introFrames + actDuration,
              durationInFrames: actDuration,
            },
            {
              code: 'ACT III // THE UNDERDOG EDGE',
              title: 'FIGHTING BARE-HANDED',
              subtitle: 'Armor is heavy and rusts. Scars become part of who you are. The Nomad with nothing to lose fights free.',
              startFrame: introFrames + actDuration * 2,
              durationInFrames: actDuration,
            },
            {
              code: 'ACT IV // THE GEARLESS PROTOCOL',
              title: '1. START UGLY  •  2. VOLUNTARY FRICTION  •  3. WALK ALONE',
              subtitle: 'Begin with what you have in your hands today. Build in the shadows. Let your scars speak in the ring.',
              startFrame: introFrames + actDuration * 3,
              durationInFrames: remainingFrames - actDuration * 3,
            },
          ],
          captions: defaultCaptions,
        } satisfies NomadArchiveProps}
      />

      <Composition
        id="ShowcaseVideo"
        component={ShowcaseVideo}
        durationInFrames={180}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          title: 'IA Local + Vídeos Animados',
          subtitle: 'Qwen3-Coder 30B • OpenCode • Aider • Remotion',
          accentColor: '#38bdf8',
          stats: [
            { label: 'Parâmetros Totais', value: '30B MoE' },
            { label: 'Ativos por Token', value: '3.3B' },
            { label: 'Processador', value: 'Ryzen 7 5700U' },
          ],
        } satisfies ShowcaseProps}
      />

      <Composition
        id="FacelessShort"
        component={FacelessShort}
        durationInFrames={totalFrames}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          topicBadge: 'IA Local • Segredo Dev',
          hookTitle: 'Como criar vídeos Faceless 100% no seu PC!',
          accentColor: '#38bdf8',
          audioFile: 'voiceover.mp3',
          backgroundVideo: undefined,
          captions: defaultCaptions,
        } satisfies FacelessShortProps}
      />

      <Composition
        id="BearPixelIntro"
        component={BearPixelIntro}
        durationInFrames={BEAR_PIXEL_INTRO_FRAMES}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          withAudio: true,
        }}
      />

      <Composition
        id="RetroCTAPreset"
        component={RetroCTAPresetComposition}
        durationInFrames={RETRO_CTA_DEFAULT_DURATION_FRAMES}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          likeLabel: 'DEIXE O LIKE',
          subscribeLabel: 'INSCREVA-SE NO BEAR PIXEL',
          previewBackground: true,
        }}
      />

      {zeldaShortsData.map((short) => (
        <Composition
          key={short.id}
          id={short.compositionId}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              zeldaShortsData.find((item) => item.id === typed.id) || short;
            const totalFrames =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalFrames,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}

      {shortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `BearPixelShort0${idx + 1}`}
          id={short.compositionId || `BearPixelShort0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              shortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalFrames =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalFrames,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      {gbaShortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `GBAShort0${idx + 1}`}
          id={short.compositionId || `GBAShort0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              gbaShortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalFrames =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalFrames,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      {crashShortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `CrashShort0${idx + 1}`}
          id={short.compositionId || `CrashShort0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              crashShortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalF =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalF,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      {re2ShortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `RE2Short0${idx + 1}`}
          id={short.compositionId || `RE2Short0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              re2ShortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalF =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalF,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      {gtaShortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `GTAShort0${idx + 1}`}
          id={short.compositionId || `GTAShort0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              gtaShortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalF =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalF,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      {gta5ShortsData.map((short, idx) => (
        <Composition
          key={short.compositionId || `GTA5Short0${idx + 1}`}
          id={short.compositionId || `GTA5Short0${idx + 1}`}
          component={BearPixelShort as unknown as React.FC<Record<string, unknown>>}
          durationInFrames={short.total_frames}
          fps={30}
          width={1080}
          height={1920}
          defaultProps={short as unknown as BearPixelShortProps}
          calculateMetadata={({ props }) => {
            const typed = props as unknown as BearPixelShortProps;
            const entry =
              gta5ShortsData.find(
                (item) =>
                  item.id === typed.id ||
                  item.compositionId === typed.compositionId
              ) || short;
            const totalF =
              typeof typed.total_frames === 'number' && typed.total_frames > 0
                ? typed.total_frames
                : entry.total_frames;
            return {
              durationInFrames: totalF,
              fps: 30,
              width: 1080,
              height: 1920,
            };
          }}
        />
      ))}
      <Composition
        id="BearPixelDocPrototype"
        component={BearPixelDocPrototype}
        durationInFrames={270}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2StorageMacro"
        component={RE2StorageMacro}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2DiscDedup"
        component={RE2DiscDedup}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2FMVLiveWipe"
        component={RE2FMVLiveWipe}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2MusyXAudio"
        component={RE2MusyXAudio}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2ZombieDynamicRes"
        component={RE2ZombieDynamicRes}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2AngelToRockstar"
        component={RE2AngelToRockstar}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="RE2DocVisualsAll"
        component={RE2DocVisualsAll}
        durationInFrames={1170}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTAPS2HardwareMacro"
        component={GTAPS2HardwareMacro}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTADvdStreamingBlocks"
        component={GTADvdStreamingBlocks}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTASharedLodFreeze"
        component={GTASharedLodFreeze}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTATrafficPoolFreeze"
        component={GTATrafficPoolFreeze}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTAFogTimecycSplit"
        component={GTAFogTimecycSplit}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTAReuniaoDevsBoard"
        component={GTAReuniaoDevsBoard}
        durationInFrames={270}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTADocVisualsAll"
        component={GTADocVisualsAll}
        durationInFrames={975}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTA5MemorySplitBar"
        component={GTA5MemorySplitBar}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTA5DualStreamingLive"
        component={GTA5DualStreamingLive}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTA5VinewoodSatelliteZoom"
        component={GTA5VinewoodSatelliteZoom}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTA5ReflectionsMagnifier"
        component={GTA5ReflectionsMagnifier}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GTA5DocVisualsAll"
        component={GTA5DocVisualsAll}
        durationInFrames={780}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashPS1RamMacro"
        component={CrashPS1RamMacro}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashSpooling64KB"
        component={CrashSpooling64KB}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashCDSpiralTrack"
        component={CrashCDSpiralTrack}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashSGIVisibility"
        component={CrashSGIVisibility}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashRes320vs512"
        component={CrashRes320vs512}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="Crash532Triangles"
        component={Crash532Triangles}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashGOOLCompiler"
        component={CrashGOOLCompiler}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashDirectRegisters"
        component={CrashDirectRegisters}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashDocVisualsAll"
        component={CrashDocVisualsAll}
        durationInFrames={1560}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashProtoGameAnnotation"
        component={CrashProtoGameAnnotation}
        durationInFrames={240}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="CrashProtoBlurCutout"
        component={CrashProtoBlurCutout}
        durationInFrames={240}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="BearPixelV2StyleTest"
        component={BearPixelV2StyleTest}
        durationInFrames={480}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="PS2PS3BusBandwidthDiagram"
        component={PS2PS3BusBandwidthDiagram}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GT4Edram1080iFoldingDiagram"
        component={GT4Edram1080iFoldingDiagram}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="SotCPseudoHDRFurPipeline"
        component={SotCPseudoHDRFurPipeline}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="GoW2Split480pVs720pShowcase"
        component={GoW2Split480pVs720pShowcase}
        durationInFrames={195}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="PS2PS3DocVisualsAll"
        component={PS2PS3DocVisualsAll}
        durationInFrames={780}
        fps={30}
        width={1920}
        height={1080}
      />
    </>
  );
};
