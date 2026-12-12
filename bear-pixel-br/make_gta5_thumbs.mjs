#!/usr/bin/env node
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..');
const require = createRequire(path.join(REPO_ROOT, 'hyperframes-studio/package.json'));
const puppeteer = require('puppeteer-core');
const sharp = require('sharp');

const CHROME_BIN =
  process.env.CHROME_BIN ||
  path.join(REPO_ROOT, 'remotion-studio/node_modules/.remotion/chrome-headless-shell/linux64/chrome-headless-shell-linux64/chrome-headless-shell');
const FONTS_DIR = path.join(REPO_ROOT, 'remotion-studio/public/fonts');
const PLATES_DIR = process.env.GTA5_PLATES_DIR || path.join(__dirname, 'plates/gta5_v2');
const OUT_DIR = path.join(REPO_ROOT, 'remotion-studio/out/thumbnails');
const QA_169_PATH = '/tmp/gta5_ps3_long_thumbs_qa.png';
const QA_916_PATH = '/tmp/gta5_ps3_shorts_thumbs_qa.png';
const MAX_PNG_BYTES = 1900 * 1024;

fs.mkdirSync(OUT_DIR, { recursive: true });

const PLATE_PATHS = {
  A: path.join(PLATES_DIR, 'plate_a_256mb.jpg'),
  B: path.join(PLATES_DIR, 'plate_b_disco_hd.jpg'),
  C: path.join(PLATES_DIR, 'plate_c_reflexo_ps3.jpg'),
  S01: path.join(PLATES_DIR, 'plate_s01_nao_instale.jpg'),
  S02: path.join(PLATES_DIR, 'plate_s02_reflexos.jpg'),
  S03: path.join(PLATES_DIR, 'plate_s03_ps3_vs_360.jpg'),
  TT01: path.join(PLATES_DIR, 'plate_tt01_256mb.jpg'),
  TT02: path.join(PLATES_DIR, 'plate_tt02_zoom_sky.jpg'),
};

const GRADIENT_WHITE_SILVER = 'linear-gradient(180deg, #FFFFFF 0%, #E2E8F0 100%)';
const GRADIENT_CYAN = 'linear-gradient(180deg, #E0F7FF 0%, #7DD3FC 44%, #0284C7 100%)';
const GRADIENT_GREEN = 'linear-gradient(180deg, #DCFCE7 0%, #4ADE80 48%, #16A34A 100%)';
const GRADIENT_GOLD_ORANGE = 'linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%)';
const GRADIENT_ALERT_RED = 'linear-gradient(180deg, #FEE2E2 0%, #F87171 45%, #DC2626 100%)';

const LONG_SPECS = [
  {
    id: 'A',
    outName: 'gta5_ps3_thumb_A_256mb.png',
    posStyle: 'left: 48px; top: 196px;',
    maxW: 540,
    kicker: 'GTA 5 • PS3 (2006)',
    kickerSize: 25,
    barWidth: 465,
    barGradient: 'linear-gradient(90deg, #38BDF8 0%, #22C55E 65%, rgba(34,197,94,0) 100%)',
    headlineLines: ['256 MB DE RAM', 'COMO RODOU?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GOLD_ORANGE],
    headlineSize: 74,
    minHeadlineSize: 48,
    letterSpacing: -2.5,
    scrimCss:
      'linear-gradient(90deg, rgba(6,10,16,0.94) 0%, rgba(6,10,16,0.70) 38%, rgba(6,10,16,0.0) 58%)',
    pinColors: ['rgba(56, 189, 248, 0.78)', 'rgba(34, 197, 94, 0.74)'],
    mockTitle: 'GTA 5 no PS3: Como Rodou em Apenas 256 MB de RAM?!',
  },
  {
    id: 'B',
    outName: 'gta5_ps3_thumb_B_disco_hd.png',
    posStyle: 'left: 48px; top: 186px;',
    maxW: 550,
    kicker: 'AVISO DA ROCKSTAR',
    kickerSize: 25,
    barWidth: 475,
    barGradient: 'linear-gradient(90deg, #EF4444 0%, #38BDF8 62%, rgba(56,189,248,0) 100%)',
    headlineLines: ['NÃO INSTALE', 'NO HD?!'],
    lineGradients: [GRADIENT_ALERT_RED, GRADIENT_GOLD_ORANGE],
    headlineSize: 78,
    minHeadlineSize: 50,
    letterSpacing: -2.2,
    scrimCss:
      'linear-gradient(90deg, rgba(6,10,16,0.92) 0%, rgba(6,10,16,0.68) 38%, rgba(6,10,16,0.0) 58%)',
    pinColors: ['rgba(239, 68, 68, 0.78)', 'rgba(56, 189, 248, 0.75)'],
    mockTitle: 'Por Que a Rockstar Proibiu Instalar GTA 5 Inteiro no HD?!',
  },
  {
    id: 'C',
    outName: 'gta5_ps3_thumb_C_reflexo_ps3.png',
    posStyle: 'left: 48px; top: 196px;',
    maxW: 555,
    kicker: '17,4 GB NUM PS3',
    kickerSize: 25,
    barWidth: 470,
    barGradient: 'linear-gradient(90deg, #38BDF8 0%, #22C55E 62%, rgba(34,197,94,0) 100%)',
    headlineLines: ['ISSO É PS3', 'DE 2006?!'],
    lineGradients: [GRADIENT_WHITE_SILVER, GRADIENT_GREEN],
    headlineSize: 78,
    minHeadlineSize: 50,
    letterSpacing: -2.2,
    scrimCss:
      'linear-gradient(90deg, rgba(6,10,16,0.90) 0%, rgba(6,10,16,0.64) 38%, rgba(6,10,16,0.0) 58%)',
    pinColors: ['rgba(56, 189, 248, 0.76)', 'rgba(34, 197, 94, 0.76)'],
    mockTitle: 'Como 17 GB de GTA 5 Couberam num PS3 de 2006?!',
  },
];

const SHORT_SPECS = [
  {
    id: 'S01',
    outName: 'gta5_short_01_thumb_nao_instale.png',
    kicker: 'AVISO DA ROCKSTAR',
    headlineLines: ['NÃO INSTALE', 'NO HD?!'],
    lineGradients: [GRADIENT_ALERT_RED, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(239,68,68,0) 0%, #EF4444 28%, #38BDF8 58%, #22C55E 82%, rgba(34,197,94,0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.72)',
    headlineSize: 100,
    titleMock: 'Por Que a Rockstar Proibiu Instalar o Disco 2 de GTA 5 no HD?! #shorts',
  },
  {
    id: 'S02',
    outName: 'gta5_short_02_thumb_reflexos.png',
    kicker: 'REFLEXO NO PS3',
    headlineLines: ['SUMIRAM DO', 'REFLEXO?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(56,189,248,0) 0%, #38BDF8 28%, #22C55E 60%, #FFE66D 82%, rgba(255,230,109,0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.72)',
    headlineSize: 98,
    titleMock: 'Por Que Carros e Pessoas Somem dos Reflexos em GTA 5 no PS3?! #shorts',
  },
  {
    id: 'S03',
    outName: 'gta5_short_03_thumb_ps3_vs_360.png',
    kicker: 'PS3 VS XBOX 360',
    headlineLines: ['QUEM RODAVA', 'MELHOR?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GREEN],
    barGradient:
      'linear-gradient(90deg, rgba(56,189,248,0) 0%, #38BDF8 30%, #FFFFFF 50%, #22C55E 70%, rgba(34,197,94,0) 100%)',
    pinColor: 'rgba(34, 197, 94, 0.72)',
    headlineSize: 94,
    titleMock: 'PS3 vs Xbox 360: Qual Console Rodava GTA 5 Melhor?! #shorts',
  },
  {
    id: 'TT01',
    outName: 'gta5_tiktok_01_thumb_256mb.png',
    kicker: 'GTA 5 NO PS3',
    headlineLines: ['17 GB EM', '256+256 MB?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_CYAN],
    barGradient:
      'linear-gradient(90deg, rgba(56,189,248,0) 0%, #38BDF8 30%, #22C55E 70%, rgba(34,197,94,0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.72)',
    headlineSize: 90,
    titleMock: 'Como 17 GB de GTA 5 Couberam em 256 MB de RAM no PS3?!',
  },
  {
    id: 'TT02',
    outName: 'gta5_tiktok_02_thumb_zoom_sky.png',
    kicker: 'TRUQUE DE MEMÓRIA',
    headlineLines: ['ZOOM ERA', 'LOADING?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GREEN],
    barGradient:
      'linear-gradient(90deg, rgba(56,189,248,0) 0%, #38BDF8 28%, #22C55E 72%, rgba(34,197,94,0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.72)',
    headlineSize: 100,
    titleMock: 'O Truque Escondido no Zoom dos 3 Protagonistas em GTA 5!',
  },
];

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

const FONT_REGULAR_B64 = fs
  .readFileSync(path.join(FONTS_DIR, 'Silkscreen-Regular.ttf'))
  .toString('base64');
const FONT_BOLD_B64 = fs
  .readFileSync(path.join(FONTS_DIR, 'Silkscreen-Bold.ttf'))
  .toString('base64');

function buildFontCss() {
  return `
@font-face {
  font-family: 'Silkscreen';
  src: url('data:font/ttf;base64,${FONT_REGULAR_B64}') format('truetype');
  font-weight: 400;
  font-style: normal;
}
@font-face {
  font-family: 'Silkscreen';
  src: url('data:font/ttf;base64,${FONT_BOLD_B64}') format('truetype');
  font-weight: 700;
  font-style: normal;
}
`;
}

function renderDualHeadlineHtml(lines, lineGradients) {
  return lines
    .map((line, idx) => {
      const safe = escapeHtml(line);
      const grad = (lineGradients && lineGradients[idx]) || GRADIENT_GOLD_ORANGE;
      return `<div class="hl-line"><span class="hl-back" aria-hidden="true">${safe}</span><span class="hl-front" style="background:${grad};-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;">${safe}</span></div>`;
    })
    .join('\n');
}

async function preparePlates() {
  const toUri = (buf) => `data:image/png;base64,${buf.toString('base64')}`;

  // 16:9 Plates A, B, C
  const longUris = {};
  for (const key of ['A', 'B', 'C']) {
    const buf = await sharp(PLATE_PATHS[key])
      .resize(1280, 720, { fit: 'cover', position: 'centre' })
      .modulate({ saturation: 1.07 })
      .sharpen({ sigma: 0.5 })
      .png()
      .toBuffer();
    longUris[key] = toUri(buf);
  }

  // Vertical 9:16 Plates S01..TT02
  const shortUris = {};
  for (const key of ['S01', 'S02', 'S03', 'TT01', 'TT02']) {
    const buf = await sharp(PLATE_PATHS[key])
      .resize(1080, 1920, { fit: 'cover', position: 'centre' })
      .modulate({ saturation: 1.08 })
      .sharpen({ sigma: 0.5 })
      .png()
      .toBuffer();
    shortUris[key] = toUri(buf);
  }

  return { longUris, shortUris };
}

function buildLongHtml(spec, plateUri) {
  return `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
${buildFontCss()}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1280px; height: 720px; overflow: hidden; position: relative;
  background: #060A10; font-family: 'Silkscreen', monospace;
}
.bg-img { position: absolute; inset: 0; width: 1280px; height: 720px; object-fit: cover; display: block; }
.scrim { position: absolute; inset: 0; background: ${spec.scrimCss}; pointer-events: none; }
.pin { position: absolute; width: 26px; height: 26px; border-style: solid; pointer-events: none; }
.pin-tl { top: 24px; left: 24px; border-width: 3px 0 0 3px; border-color: ${spec.pinColors[0]}; }
.pin-tr { top: 24px; right: 24px; border-width: 3px 3px 0 0; border-color: ${spec.pinColors[1]}; }
.copy-block {
  position: absolute; ${spec.posStyle} width: ${spec.maxW}px; text-align: left;
  display: flex; flex-direction: column; align-items: flex-start;
}
.kicker {
  display: inline-block; font-family: 'Silkscreen', monospace; font-weight: 700;
  font-size: ${spec.kickerSize}px; line-height: 1.08; letter-spacing: 1.5px;
  color: #F5F7FA; white-space: nowrap;
  text-shadow: 3px 3px 0 #000000, -1px -1px 0 #000000, 1px -1px 0 #000000, -1px 1px 0 #000000, 0 4px 16px rgba(0,0,0,0.96);
}
.glow-bar {
  width: ${spec.barWidth}px; max-width: ${spec.maxW}px; height: 6px;
  margin: 12px auto 18px 0; background: ${spec.barGradient};
  box-shadow: 0 0 18px rgba(56,189,248,0.55);
}
.headline-wrap { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; }
.hl-line {
  position: relative; display: inline-block; font-family: 'Silkscreen', monospace;
  font-weight: 700; font-size: ${spec.headlineSize}px; line-height: 0.95;
  letter-spacing: ${spec.letterSpacing}px; white-space: nowrap;
}
.hl-back {
  position: relative; display: inline-block; color: #000000; -webkit-text-stroke: 5px #000000;
  text-shadow: 6px 6px 0 #000000, 0 10px 24px rgba(0,0,0,0.95); user-select: none;
}
.hl-front { position: absolute; inset: 0; display: inline-block; }
</style>
</head>
<body>
  <img class="bg-img" src="${plateUri}" />
  <div class="scrim"></div>
  <div class="pin pin-tl"></div>
  <div class="pin pin-tr"></div>
  <div class="copy-block">
    <div class="kicker">${escapeHtml(spec.kicker)}</div>
    <div class="glow-bar"></div>
    <div class="headline-wrap">
      ${renderDualHeadlineHtml(spec.headlineLines, spec.lineGradients)}
    </div>
  </div>
</body>
</html>`;
}

function buildShortHtml(spec, bgUri) {
  const scrimBg = spec.softHorizonScrim
    ? 'linear-gradient(180deg, rgba(4,7,13,0.96) 0%, rgba(4,7,13,0.94) 30%, rgba(4,7,13,0.92) 39%, rgba(4,7,13,0.55) 45%, rgba(4,7,13,0.0) 53%)'
    : 'linear-gradient(180deg, rgba(5,8,13,0.94) 0%, rgba(5,8,13,0.82) 27%, rgba(5,8,13,0.32) 41%, transparent 52%)';

  return `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
${buildFontCss()}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px; height: 1920px; overflow: hidden; position: relative;
  background: #05080F; font-family: 'Silkscreen', monospace;
}
.bg-img { position: absolute; inset: 0; width: 1080px; height: 1920px; object-fit: cover; display: block; }
.scrim { position: absolute; inset: 0; background: ${scrimBg}; pointer-events: none; }
.pin { position: absolute; width: 32px; height: 32px; border-color: ${spec.pinColor}; border-style: solid; pointer-events: none; }
.pin-tl { top: 42px; left: 42px; border-width: 3px 0 0 3px; }
.pin-tr { top: 42px; right: 42px; border-width: 3px 3px 0 0; }
.copy-block {
  position: absolute; left: 56px; right: 56px; top: 185px; max-height: 410px;
  text-align: center; display: flex; flex-direction: column; align-items: center;
}
.kicker {
  font-family: 'Silkscreen', monospace; font-weight: 700; font-size: 42px;
  line-height: 1.06; letter-spacing: 2.5px; color: #FFFFFF; white-space: nowrap;
  text-shadow: 4px 4px 0 #000000, -1px -1px 0 #000000, 1px -1px 0 #000000, -1px 1px 0 #000000, 0 5px 18px rgba(0,0,0,0.95);
}
.glow-bar {
  width: 680px; height: 8px; margin: 16px auto 30px auto; background: ${spec.barGradient};
  box-shadow: 0 0 22px rgba(56,189,248,0.65);
}
.headline-wrap { display: flex; flex-direction: column; align-items: center; gap: 8px; width: 100%; }
.hl-line {
  position: relative; display: inline-block; font-family: 'Silkscreen', monospace;
  font-weight: 700; font-size: ${spec.headlineSize}px; line-height: 0.96;
  letter-spacing: -1px; white-space: nowrap;
}
.hl-back {
  position: relative; display: inline-block; color: #000000; -webkit-text-stroke: 5px #000000;
  text-shadow: 6px 6px 0 #000000, 0 10px 24px rgba(0,0,0,0.95); user-select: none;
}
.hl-front { position: absolute; inset: 0; display: inline-block; }
</style>
</head>
<body>
  <img class="bg-img" src="${bgUri}" />
  ${spec.extraOverlayHtml || ''}
  <div class="scrim"></div>
  <div class="pin pin-tl"></div>
  <div class="pin pin-tr"></div>
  <div class="copy-block">
    <div class="kicker">${escapeHtml(spec.kicker)}</div>
    <div class="glow-bar"></div>
    <div class="headline-wrap">
      ${renderDualHeadlineHtml(spec.headlineLines, spec.lineGradients)}
    </div>
  </div>
</body>
</html>`;
}

async function encodeWithinLimit(rawPngBuffer) {
  let out = await sharp(rawPngBuffer).removeAlpha().png({ compressionLevel: 9 }).toBuffer();
  if (out.length > MAX_PNG_BYTES) {
    out = await sharp(rawPngBuffer)
      .removeAlpha()
      .png({ palette: true, quality: 92, compressionLevel: 9 })
      .toBuffer();
  }
  return out;
}

async function renderLong(browser, spec, plateUri) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
  await page.setContent(buildLongHtml(spec, plateUri), { waitUntil: 'domcontentloaded' });

  const layout = await page.evaluate(
    async ({ maxW, minHl }) => {
      await document.fonts.ready;
      const kickerEl = document.querySelector('.kicker');
      let kSize = parseFloat(getComputedStyle(kickerEl).fontSize);
      while (kickerEl.getBoundingClientRect().width > maxW && kSize > 18) {
        kSize -= 1;
        kickerEl.style.fontSize = `${kSize}px`;
      }
      const hlEls = [...document.querySelectorAll('.hl-line')];
      const rawSizes = hlEls.map((el) => {
        let fs = parseFloat(getComputedStyle(el).fontSize);
        while (el.getBoundingClientRect().width > maxW && fs > minHl) {
          fs -= 2;
          el.style.fontSize = `${fs}px`;
        }
        return fs;
      });
      const cap = Math.min(...rawSizes) + 6;
      const hlSizes = hlEls.map((el, i) => {
        const balanced = Math.min(rawSizes[i], cap);
        el.style.fontSize = `${balanced}px`;
        return balanced;
      });
      const rects = [kickerEl, ...hlEls].map((el) => el.getBoundingClientRect());
      return {
        kSize,
        hlSizes,
        box: {
          top: Math.round(Math.min(...rects.map((r) => r.top))),
          bottom: Math.round(Math.max(...rects.map((r) => r.bottom))),
          left: Math.round(Math.min(...rects.map((r) => r.left))),
          right: Math.round(Math.max(...rects.map((r) => r.right))),
        },
      };
    },
    { maxW: spec.maxW, minHl: spec.minHeadlineSize }
  );

  if (layout.box.right > 1020 && layout.box.bottom > 590) {
    throw new Error(`Thumb ${spec.id} invadiu zona da duração: ${JSON.stringify(layout.box)}`);
  }

  const shot = await page.screenshot({ type: 'png' });
  await page.close();
  const finalBuf = await encodeWithinLimit(shot);
  const outPath = path.join(OUT_DIR, spec.outName);
  fs.writeFileSync(outPath, finalBuf);
  console.log(
    `✅ 16:9 ${spec.outName} | ${(finalBuf.length / 1024).toFixed(1)} KB | kicker=${layout.kSize}px hl=${layout.hlSizes.join('/')}px | box x:${layout.box.left}..${layout.box.right}, y:${layout.box.top}..${layout.box.bottom}`
  );
  return { outPath, spec };
}

async function renderShort(browser, spec, bgUri) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.setContent(buildShortHtml(spec, bgUri), { waitUntil: 'domcontentloaded' });

  const layout = await page.evaluate(async () => {
    await document.fonts.ready;
    const kickerEl = document.querySelector('.kicker');
    let kSize = parseFloat(getComputedStyle(kickerEl).fontSize);
    while (kickerEl.getBoundingClientRect().width > 950 && kSize > 28) {
      kSize -= 2;
      kickerEl.style.fontSize = `${kSize}px`;
    }
    const hlEls = [...document.querySelectorAll('.hl-line')];
    const hlSizes = hlEls.map((el) => {
      let fs = parseFloat(getComputedStyle(el).fontSize);
      while (el.getBoundingClientRect().width > 960 && fs > 58) {
        fs -= 2;
        el.style.fontSize = `${fs}px`;
      }
      return fs;
    });
    const rects = [kickerEl, ...hlEls].map((el) => el.getBoundingClientRect());
    return {
      kSize,
      hlSizes,
      box: {
        top: Math.round(Math.min(...rects.map((r) => r.top))),
        bottom: Math.round(Math.max(...rects.map((r) => r.bottom))),
      },
    };
  });

  const shot = await page.screenshot({ type: 'png' });
  await page.close();
  const finalBuf = await encodeWithinLimit(shot);
  const outPath = path.join(OUT_DIR, spec.outName);
  fs.writeFileSync(outPath, finalBuf);
  console.log(
    `✅ 9:16 ${spec.outName} | ${(finalBuf.length / 1024).toFixed(1)} KB | kicker=${layout.kSize}px hl=${layout.hlSizes.join('/')}px | y:${layout.box.top}..${layout.box.bottom}`
  );
  return { outPath, spec };
}

async function buildQaSheets(browser, renderedLong, renderedShorts) {
  const cardsHtml = renderedLong
    .map(({ outPath, spec }) => {
      const uri = `data:image/png;base64,${fs.readFileSync(outPath).toString('base64')}`;
      const mkCard = (w, label) => {
        const h = Math.round((w * 9) / 16);
        return `<div class="item"><div class="card" style="width:${w}px;height:${h}px"><img src="${uri}" /><div class="dur">10:54</div></div><div class="meta" style="width:${w}px">${escapeHtml(spec.mockTitle)}<br/><span>Bear Pixel BR · ${label}</span></div></div>`;
      };
      return `<div class="row-group"><div class="g-title">Thumb ${spec.id}: ${spec.outName}</div><div class="cards"><div class="bg-box dark">${mkCard(320, 'Dark 320px')}${mkCard(180, 'Dark 180px')}${mkCard(120, 'Dark 120px')}</div><div class="bg-box light">${mkCard(320, 'Light 320px')}${mkCard(180, 'Light 180px')}${mkCard(120, 'Light 120px')}</div></div></div>`;
    })
    .join('');

  const p1 = await browser.newPage();
  await p1.setViewport({ width: 1420, height: 900, deviceScaleFactor: 1 });
  await p1.setContent(
    `<!DOCTYPE html><html><head><meta charset="UTF-8"><style>*{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}body{width:1420px;background:#181818;color:#eee;padding:18px}.g-title{font-size:14px;font-weight:700;margin:12px 0 8px;color:#38BDF8}.cards{display:flex;gap:14px}.bg-box{display:flex;gap:12px;padding:12px;border-radius:8px;align-items:flex-start}.dark{background:#0F0F0F;color:#ddd}.light{background:#FFFFFF;color:#222;border:1px solid #ddd}.item{display:flex;flex-direction:column;gap:5px}.card{position:relative;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.4)}.card img{width:100%;height:100%;object-fit:cover;display:block}.dur{position:absolute;right:5px;bottom:5px;background:rgba(0,0,0,0.82);color:#fff;font-size:10px;font-weight:700;padding:2px 4px;border-radius:3px}.meta{font-size:10px;font-weight:700;line-height:1.25}.meta span{font-weight:400;opacity:0.72;font-size:9px}</style></head><body>${cardsHtml}</body></html>`,
    { waitUntil: 'domcontentloaded' }
  );
  const h1 = await p1.evaluate(() => document.body.scrollHeight);
  await p1.setViewport({ width: 1420, height: h1, deviceScaleFactor: 1 });
  await p1.screenshot({ path: QA_169_PATH });
  await p1.close();

  const shortCards = renderedShorts
    .map(({ outPath, spec }) => {
      const uri = `data:image/png;base64,${fs.readFileSync(outPath).toString('base64')}`;
      return `<div class="sc"><img src="${uri}" /><div class="cap">${escapeHtml(spec.outName)}</div></div>`;
    })
    .join('');
  const p2 = await browser.newPage();
  await p2.setViewport({ width: 1400, height: 600, deviceScaleFactor: 1 });
  await p2.setContent(
    `<!DOCTYPE html><html><head><meta charset="UTF-8"><style>*{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}body{width:1400px;background:#12151C;color:#eee;padding:18px;display:flex;gap:16px;justify-content:center}.sc{width:255px;display:flex;flex-direction:column;gap:6px}.sc img{width:255px;height:453px;object-fit:cover;border-radius:10px;box-shadow:0 4px 16px rgba(0,0,0,0.6)}.cap{font-size:11px;color:#9CA7B8;text-align:center;word-break:break-all}</style></head><body>${shortCards}</body></html>`,
    { waitUntil: 'domcontentloaded' }
  );
  await p2.screenshot({ path: QA_916_PATH });
  await p2.close();
  console.log(`📋 QA sheets salvos em ${QA_169_PATH} e ${QA_916_PATH}`);
}

async function main() {
  const { longUris, shortUris } = await preparePlates();
  const browser = await puppeteer.launch({
    executablePath: CHROME_BIN,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files'],
  });
  try {
    const renderedLong = [];
    for (const spec of LONG_SPECS) {
      renderedLong.push(await renderLong(browser, spec, longUris[spec.id]));
    }
    const renderedShorts = [];
    for (const spec of SHORT_SPECS) {
      renderedShorts.push(await renderShort(browser, spec, shortUris[spec.id]));
    }
    await buildQaSheets(browser, renderedLong, renderedShorts);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('❌ Erro ao gerar thumbnails Ep.06:', err);
  process.exit(1);
});
