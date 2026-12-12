import React, { useMemo } from 'react';
import { Img, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import defaultBearSpritesheet from '../../public/branding/bear_spritesheet.json';

export interface AsepriteRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface AsepriteFrameEntry {
  frame: AsepriteRect;
  rotated?: boolean;
  trimmed?: boolean;
  spriteSourceSize?: AsepriteRect;
  sourceSize: { w: number; h: number };
  duration: number;
  filename?: string;
}

export interface AsepriteTag {
  name: string;
  from: number;
  to: number;
  direction?: 'forward' | 'reverse' | 'pingpong' | 'pingpong_reverse' | string;
  repeat?: string;
  color?: string;
}

export interface AsepriteLayerMeta {
  name: string;
  slug?: string;
  file?: string;
  opacity?: number;
  blendMode?: number | string;
  source?: string;
}

export interface AsepriteSpritesheet {
  frames: Record<string, AsepriteFrameEntry> | AsepriteFrameEntry[];
  meta: {
    app?: string;
    image: string;
    format?: string;
    canvasSize?: { w: number; h: number };
    size: { w: number; h: number };
    frameSize?: { w: number; h: number };
    scale?: string;
    bpp?: number;
    frameTags?: AsepriteTag[];
    layers?: AsepriteLayerMeta[];
    semanticLayers?: Array<{ name: string; file: string; role?: string }>;
  };
}

export interface AsepriteSpriteProps {
  /** JSON exportado pelo Aseprite (ou pelo `export_aseprite_mascot.py`). */
  spritesheet?: AsepriteSpritesheet;
  /** Caminho relativo em `public/` para a imagem PNG do spritesheet. */
  imagePath?: string;
  /** Nome da tag (`frameTags`) a ser reproduzida. Se omitido, toca todos os frames. */
  tag?: string;
  /** Tamanho final em pixels na tela (quadrado se largura=altura); sobrescreve `scale`. */
  size?: number;
  /** Multiplicador sobre o tamanho do frame no spritesheet (padrão: 1). */
  scale?: number;
  /** Deslocamento inicial de frames da timeline (útil fora de `<Sequence>`). */
  startFrame?: number;
  /** Velocidade da animação (1 = tempo exato em ms do Aseprite). */
  playbackRate?: number;
  /** Repetir em loop quando atingir o fim da tag/timeline (padrão: true). */
  loop?: boolean;
  /** Congelar em um frame específico do spritesheet. */
  pausedFrame?: number;
  /** Espelhar horizontalmente. */
  flipX?: boolean;
  style?: React.CSSProperties;
}

export function normalizeAsepriteFrames(
  frames: AsepriteSpritesheet['frames']
): AsepriteFrameEntry[] {
  if (Array.isArray(frames)) {
    return frames;
  }
  return Object.keys(frames)
    .sort()
    .map((key) => ({ ...frames[key], filename: key }));
}

export function hasAsepriteAnimation(sheet: AsepriteSpritesheet): boolean {
  const frames = normalizeAsepriteFrames(sheet.frames);
  return frames.length > 1 || (sheet.meta.frameTags?.length ?? 0) > 0;
}

function buildTagSequence(from: number, to: number, direction: string): number[] {
  const lo = Math.max(0, Math.min(from, to));
  const hi = Math.max(lo, to);
  const forward: number[] = [];
  for (let i = lo; i <= hi; i += 1) {
    forward.push(i);
  }

  if (direction === 'reverse') {
    return [...forward].reverse();
  }
  if (direction === 'pingpong' && forward.length > 2) {
    return [...forward, ...forward.slice(1, -1).reverse()];
  }
  if (direction === 'pingpong_reverse' && forward.length > 2) {
    const rev = [...forward].reverse();
    return [...rev, ...rev.slice(1, -1).reverse()];
  }
  return forward;
}

function resolveFrameIndex(
  frames: AsepriteFrameEntry[],
  tags: AsepriteTag[] | undefined,
  tagName: string | undefined,
  elapsedMs: number,
  loop: boolean
): number {
  if (frames.length <= 1) {
    return 0;
  }

  const matchedTag = tagName
    ? tags?.find((t) => t.name.toLowerCase() === tagName.toLowerCase())
    : undefined;

  const from = matchedTag ? matchedTag.from : 0;
  const to = matchedTag ? Math.min(frames.length - 1, matchedTag.to) : frames.length - 1;
  const direction = matchedTag?.direction || 'forward';
  const sequence = buildTagSequence(from, to, direction);

  const totalCycleMs = sequence.reduce(
    (sum, idx) => sum + Math.max(16, frames[idx]?.duration || 100),
    0
  );
  if (totalCycleMs <= 0) {
    return sequence[0] ?? 0;
  }

  const safeElapsed = Math.max(0, elapsedMs);
  if (!loop && safeElapsed >= totalCycleMs) {
    return sequence[sequence.length - 1] ?? 0;
  }

  let cursor = safeElapsed % totalCycleMs;
  for (const idx of sequence) {
    const stepMs = Math.max(16, frames[idx]?.duration || 100);
    if (cursor < stepMs) {
      return idx;
    }
    cursor -= stepMs;
  }
  return sequence[0] ?? 0;
}

/**
 * Renderiza sprites e animações exportadas do Aseprite (`bear_spritesheet.json` / `.png`)
 * sincronizados deterministicamente com o `useCurrentFrame()` do Remotion.
 */
export const AsepriteSprite: React.FC<AsepriteSpriteProps> = ({
  spritesheet = defaultBearSpritesheet as unknown as AsepriteSpritesheet,
  imagePath,
  tag,
  size,
  scale = 1,
  startFrame = 0,
  playbackRate = 1,
  loop = true,
  pausedFrame,
  flipX = false,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const frameList = useMemo(
    () => normalizeAsepriteFrames(spritesheet.frames),
    [spritesheet.frames]
  );

  const localFrame = Math.max(0, frame - startFrame);
  const elapsedMs = (localFrame / Math.max(1, fps)) * 1000 * Math.max(0.05, playbackRate);

  const activeIdx =
    pausedFrame !== undefined
      ? Math.max(0, Math.min(frameList.length - 1, pausedFrame))
      : resolveFrameIndex(frameList, spritesheet.meta.frameTags, tag, elapsedMs, loop);

  const active = frameList[activeIdx] || frameList[0];
  if (!active) {
    return null;
  }

  const rect = active.frame;
  const sourceW = active.sourceSize?.w || rect.w;
  const sourceH = active.sourceSize?.h || rect.h;
  const renderScale = size ? size / sourceW : scale;
  const outW = sourceW * renderScale;
  const outH = sourceH * renderScale;
  const sheetW = (spritesheet.meta.size?.w || rect.w) * renderScale;
  const sheetH = (spritesheet.meta.size?.h || rect.h) * renderScale;
  const resolvedImagePath = imagePath || `branding/${spritesheet.meta.image}`;
  const offX = (active.spriteSourceSize?.x || 0) * renderScale;
  const offY = (active.spriteSourceSize?.y || 0) * renderScale;

  return (
    <div
      style={{
        width: outW,
        height: outH,
        overflow: 'hidden',
        position: 'relative',
        flexShrink: 0,
        transform: flipX ? 'scaleX(-1)' : undefined,
        ...style,
      }}
    >
      <Img
        src={staticFile(resolvedImagePath)}
        style={{
          position: 'absolute',
          left: offX - rect.x * renderScale,
          top: offY - rect.y * renderScale,
          width: sheetW,
          height: sheetH,
          maxWidth: 'none',
          maxHeight: 'none',
          imageRendering: 'pixelated',
          pointerEvents: 'none',
        }}
      />
    </div>
  );
};
