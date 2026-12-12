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
const PLATES_DIR = process.env.GTA_PLATES_DIR || path.join(__dirname, 'plates/gta_sa_v1');
const OUT_DIR =
  process.env.GTA_THUMB_OUT_DIR ||
  path.join(REPO_ROOT, 'remotion-studio/out/thumbnails');
const QA_169_PATH = '/tmp/gta_long_thumbs_qa.png';
const MAX_PNG_BYTES = 1900 * 1024;

const ASSETS = {
  carsRam16x9: path.join(PLATES_DIR, 'cars_ram_16x9.jpg'),
  fogSplit: path.join(PLATES_DIR, 'fog_split.jpg'),
  lodSplit: path.join(PLATES_DIR, 'lod_split.jpg'),
  islandsKeyArt: path.join(PLATES_DIR, 'islands_9x16.jpg'),
  ps2Board: path.join(REPO_ROOT, 'remotion-studio/public/broll/gta_sa_ps2/ps2_motherboard_top.jpg'),
};

fs.mkdirSync(OUT_DIR, { recursive: true });

const GRADIENT_GOLD_ORANGE = 'linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%)';
const GRADIENT_GREEN = 'linear-gradient(180deg, #DCFCE7 0%, #4ADE80 48%, #16A34A 100%)';

const LONG_SPECS = [
  {
    id: 'A',
    outName: 'gta_sa_thumb_A_32mb_ps2.png',
    kicker: 'GTA SAN ANDREAS • PS2',
    headlineLines: ['32 MB DE RAM', 'COMO COUBE?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GREEN],
    headlineSize: 64,
    barWidth: 460,
    mockTitle: 'GTA San Andreas no PS2: Como Coube Tudo em 32 MB?!',
  },
  {
    id: 'B',
    outName: 'gta_sa_thumb_B_carros_ram.png',
    kicker: '8 VAGAS NA RAM DO PS2',
    headlineLines: ['CARROS IGUAIS', 'NÃO ERA BUG?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GREEN],
    headlineSize: 64,
    barWidth: 470,
    mockTitle: 'O Segredo da Memória do PS2 Que Explicava os Carros Repetidos',
  },
  {
    id: 'C',
    outName: 'gta_sa_thumb_C_neblina_4mb.png',
    kicker: 'PS2 VS PC • NEBLINA',
    headlineLines: ['4 MB DE VRAM', 'O TRUQUE!'],
    lineGradients: [GRADIENT_GREEN, GRADIENT_GOLD_ORANGE],
    headlineSize: 66,
    barWidth: 460,
    mockTitle: '4 MB de VRAM: O Truque Secreto da Neblina de GTA San Andreas',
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

async function toDataUri(buf) {
  return `data:image/png;base64,${buf.toString('base64')}`;
}

async function prepareThumbImages() {
  // Thumb A left: 3 floating cities + PS2 console key-art framed for left half of 16:9
  const islMeta = await sharp(ASSETS.islandsKeyArt).metadata();
  const islBuf = await sharp(ASSETS.islandsKeyArt)
    .extract({
      left: Math.round(islMeta.width * 0.02),
      top: Math.round(islMeta.height * 0.25),
      width: Math.round(islMeta.width * 0.96),
      height: Math.round(islMeta.height * 0.50),
    })
    .resize(700, 720, { fit: 'contain', background: '#060A10' })
    .modulate({ saturation: 1.12, brightness: 1.05 })
    .sharpen({ sigma: 0.6 })
    .png()
    .toBuffer();

  // Thumb A right-bottom: PS2 motherboard dark studio macro
  const boardMeta = await sharp(ASSETS.ps2Board).metadata();
  const bw = boardMeta.width;
  const bh = boardMeta.height;
  const boardBuf = await sharp(ASSETS.ps2Board)
    .extract({
      left: Math.round(bw * 0.14),
      top: Math.round(bh * 0.14),
      width: Math.round(bw * 0.72),
      height: Math.round(bh * 0.72),
    })
    .resize(820, 480, { fit: 'cover', position: 'centre' })
    .modulate({ brightness: 0.72, saturation: 1.22 })
    .linear(1.24, -18)
    .sharpen({ sigma: 0.7 })
    .png()
    .toBuffer();

  // Thumb B: 16:9 cars + 8-slot RAM key-art
  const carsRamBuf = await sharp(ASSETS.carsRam16x9)
    .resize(1280, 720, { fit: 'cover', position: 'centre' })
    .modulate({ saturation: 1.06 })
    .sharpen({ sigma: 0.5 })
    .png()
    .toBuffer();

  // Thumb C left: full Los Santos orange sunset palm avenue (no harsh zoom)
  const fogMeta = await sharp(ASSETS.fogSplit).metadata();
  const fogW = fogMeta.width;
  const fogH = fogMeta.height;
  const fogLeftBuf = await sharp(ASSETS.fogSplit)
    .extract({
      left: Math.round(fogW * 0.09),
      top: Math.round(fogH * 0.37),
      width: Math.round(fogW * 0.41),
      height: Math.round(fogH * 0.39),
    })
    .resize(680, 720, { fit: 'cover', position: 'left' })
    .modulate({ saturation: 1.16, brightness: 1.02 })
    .sharpen({ sigma: 0.6 })
    .png()
    .toBuffer();

  // Thumb C right-bottom: wireframe skyscrapers + graphics chip
  const lodMeta = await sharp(ASSETS.lodSplit).metadata();
  const lw = lodMeta.width;
  const lh = lodMeta.height;
  const wireframeRightBuf = await sharp(ASSETS.lodSplit)
    .extract({
      left: Math.round(lw * 0.32),
      top: Math.round(lh * 0.33),
      width: Math.round(lw * 0.64),
      height: Math.round(lh * 0.44),
    })
    .resize(780, 500, { fit: 'contain', background: '#060A10' })
    .modulate({ saturation: 1.15, brightness: 1.06 })
    .sharpen({ sigma: 0.6 })
    .png()
    .toBuffer();

  return {
    islUri: await toDataUri(islBuf),
    boardUri: await toDataUri(boardBuf),
    carsRamUri: await toDataUri(carsRamBuf),
    fogLeftUri: await toDataUri(fogLeftBuf),
    wireframeRightUri: await toDataUri(wireframeRightBuf),
  };
}

function buildDiagonalBeamSvg(xTop, xBot, colorTop, colorBot) {
  return `
    <svg viewBox="0 0 1280 720" width="1280" height="720" style="position:absolute;inset:0;pointer-events:none;">
      <defs>
        <linearGradient id="beamGrad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stop-color="${colorTop}" />
          <stop offset="50%" stop-color="#FDE047" />
          <stop offset="100%" stop-color="${colorBot}" />
        </linearGradient>
        <filter id="beamGlow" x="-20%" y="-5%" width="140%" height="110%">
          <feGaussianBlur stdDeviation="8" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <line x1="${xTop}" y1="-10" x2="${xBot}" y2="730" stroke="url(#beamGrad)" stroke-width="6" filter="url(#beamGlow)" />
      <line x1="${xTop}" y1="-10" x2="${xBot}" y2="730" stroke="#FFFBEB" stroke-width="2" opacity="0.85" />
    </svg>
  `;
}

function buildBackgroundHtml(spec, uris) {
  if (spec.id === 'A') {
    // Exact complementary split: (648, 0) -> (488, 720)
    return `
      <div style="position:absolute;inset:0;clip-path:polygon(0 0, 648px 0, 488px 720px, 0 720px);background:#060A10;overflow:hidden;">
        <img src="${uris.islUri}" style="position:absolute;left:-20px;top:0;width:668px;height:720px;object-fit:cover;object-position:center;" />
        <div style="position:absolute;inset:0;background:radial-gradient(circle at 46% 48%, rgba(245,158,11,0.14) 0%, transparent 65%);"></div>
      </div>
      <div style="position:absolute;inset:0;clip-path:polygon(648px 0, 1280px 0, 1280px 720px, 488px 720px);background:#060A10;overflow:hidden;">
        <img src="${uris.boardUri}" style="position:absolute;left:470px;bottom:0;width:820px;height:480px;object-fit:cover;" />
        <div style="position:absolute;inset:0;background:
          radial-gradient(circle at 64% 72%, rgba(245,158,11,0.28) 0%, transparent 38%),
          radial-gradient(circle at 86% 80%, rgba(74,222,128,0.22) 0%, transparent 40%),
          linear-gradient(180deg, #060A10 0%, #060A10 34%, rgba(6,10,16,0.75) 48%, transparent 68%);"></div>
      </div>
      ${buildDiagonalBeamSvg(648, 488, '#F59E0B', '#4ADE80')}
    `;
  }
  if (spec.id === 'B') {
    // Diagonal in carsRam16x9 slopes top-left (548, 0) -> bottom-right (772, 720)
    return `
      <img class="bg-img" src="${uris.carsRamUri}" />
      <div style="position:absolute;inset:0;clip-path:polygon(554px 0, 1280px 0, 1280px 720px, 778px 720px);background:linear-gradient(180deg, #060A10 0%, #060A10 38%, rgba(6,10,16,0.92) 48%, rgba(6,10,16,0.0) 64%);pointer-events:none;"></div>
    `;
  }
  // Thumb C: exact complementary split (636, 0) -> (496, 720)
  return `
    <div style="position:absolute;inset:0;clip-path:polygon(0 0, 636px 0, 496px 720px, 0 720px);background:#060A10;overflow:hidden;">
      <img src="${uris.fogLeftUri}" style="position:absolute;left:0;top:0;width:650px;height:720px;object-fit:cover;object-position:center;" />
      <div style="position:absolute;inset:0;background:linear-gradient(90deg, transparent 62%, rgba(6,10,16,0.35) 100%);"></div>
    </div>
    <div style="position:absolute;inset:0;clip-path:polygon(636px 0, 1280px 0, 1280px 720px, 496px 720px);background:#060A10;overflow:hidden;">
      <img src="${uris.wireframeRightUri}" style="position:absolute;right:0;bottom:0;width:780px;height:500px;object-fit:contain;object-position:right bottom;" />
      <div style="position:absolute;inset:0;background:linear-gradient(180deg, #060A10 0%, #060A10 35%, rgba(6,10,16,0.85) 45%, transparent 62%);"></div>
    </div>
    ${buildDiagonalBeamSvg(636, 496, '#4ADE80', '#F59E0B')}
  `;
}

function buildLongHtml(spec, uris) {
  return `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
${buildFontCss()}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1280px;
  height: 720px;
  overflow: hidden;
  position: relative;
  background: #060A10;
  font-family: 'Silkscreen', monospace;
}
.bg-img {
  position: absolute;
  inset: 0;
  width: 1280px;
  height: 720px;
  object-fit: cover;
  display: block;
}
.pin {
  position: absolute;
  width: 26px;
  height: 26px;
  border-color: rgba(245, 158, 11, 0.62);
  border-style: solid;
  pointer-events: none;
}
.pin-tl { top: 26px; left: 26px; border-width: 3px 0 0 3px; }
.pin-tr { top: 26px; right: 26px; border-width: 3px 3px 0 0; border-color: rgba(74, 222, 128, 0.65); }
.copy-block {
  position: absolute;
  right: 44px;
  top: 52px;
  max-width: 560px;
  text-align: right;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
.kicker {
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 30px;
  line-height: 1.05;
  letter-spacing: 2px;
  color: #FFFFFF;
  white-space: nowrap;
  text-shadow:
    3px 3px 0 #000000,
    -1px -1px 0 #000000,
    1px -1px 0 #000000,
    -1px 1px 0 #000000,
    0 4px 16px rgba(0, 0, 0, 0.95);
}
.glow-bar {
  width: ${spec.barWidth}px;
  height: 6px;
  margin: 12px 0 18px auto;
  background: linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 35%, #FDE047 68%, #F59E0B 100%);
  box-shadow: 0 0 18px rgba(245, 158, 11, 0.72);
}
.headline-wrap {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
}
.hl-line {
  position: relative;
  display: inline-block;
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: ${spec.headlineSize}px;
  line-height: 0.96;
  letter-spacing: -1px;
  white-space: nowrap;
}
.hl-back {
  position: relative;
  display: inline-block;
  color: #000000;
  -webkit-text-stroke: 4px #000000;
  text-shadow:
    5px 5px 0 #000000,
    0 8px 22px rgba(0, 0, 0, 0.95);
  user-select: none;
}
.hl-front {
  position: absolute;
  inset: 0;
  display: inline-block;
}
</style>
</head>
<body>
  ${buildBackgroundHtml(spec, uris)}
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
    out = await sharp(rawPngBuffer).removeAlpha().png({ palette: true, quality: 92, compressionLevel: 9 }).toBuffer();
  }
  return out;
}

async function renderThumb(browser, spec, uris) {
  const html = buildLongHtml(spec, uris);
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'domcontentloaded' });
  const fontLoaded = await page.evaluate(async () => {
    await document.fonts.ready;
    const ok =
      document.fonts.check('700 48px "Silkscreen"') &&
      [...document.fonts].some((f) => f.family.replace(/["']/g, '') === 'Silkscreen' && f.status === 'loaded');
    if (!ok) return false;
    const maxW = 555;
    document.querySelectorAll('.hl-line').forEach((el) => {
      let fs = parseFloat(getComputedStyle(el).fontSize);
      while (el.getBoundingClientRect().width > maxW && fs > 42) {
        fs -= 2;
        el.style.fontSize = `${fs}px`;
      }
    });
    return true;
  });
  if (!fontLoaded) throw new Error('Fonte Silkscreen não carregou!');

  const metrics = await page.evaluate(() => {
    const cb = document.querySelector('.copy-block').getBoundingClientRect();
    return {
      top: Math.round(cb.top),
      bottom: Math.round(cb.bottom),
      left: Math.round(cb.left),
      right: Math.round(cb.right),
    };
  });
  const shot = await page.screenshot({ type: 'png' });
  await page.close();

  const finalBuf = await encodeWithinLimit(shot);
  const outPath = path.join(OUT_DIR, spec.outName);
  fs.writeFileSync(outPath, finalBuf);
  console.log(
    `✅ ${spec.outName} (1280x720) | ${(finalBuf.length / 1024).toFixed(1)} KB | box y:${metrics.top}..${metrics.bottom}, x:${metrics.left}..${metrics.right}`
  );
  return { outPath, spec };
}

async function buildQaSheet(browser, rendered) {
  const cardsHtml = rendered
    .map(({ outPath, spec }) => {
      const uri = `data:image/png;base64,${fs.readFileSync(outPath).toString('base64')}`;
      const mkCard = (w, label) => {
        const h = Math.round((w * 9) / 16);
        return `
          <div class="item">
            <div class="card" style="width:${w}px;height:${h}px">
              <img src="${uri}" />
              <div class="dur">10:24</div>
            </div>
            <div class="meta" style="width:${w}px">${escapeHtml(spec.mockTitle)}<br/><span>Bear Pixel BR · ${label}</span></div>
          </div>`;
      };
      return `
        <div class="row-group">
          <div class="g-title">Thumb ${spec.id}: ${spec.outName}</div>
          <div class="cards">
            <div class="bg-box dark">${mkCard(320, 'Dark 320px')}${mkCard(180, 'Dark 180px')}${mkCard(120, 'Dark 120px')}</div>
            <div class="bg-box light">${mkCard(320, 'Light 320px')}${mkCard(180, 'Light 180px')}${mkCard(120, 'Light 120px')}</div>
          </div>
        </div>`;
    })
    .join('');

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    *{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}
    body{width:1420px;background:#181818;color:#eee;padding:18px}
    .g-title{font-size:14px;font-weight:700;margin:12px 0 8px;color:#fbbf24}
    .cards{display:flex;gap:14px}
    .bg-box{display:flex;gap:12px;padding:12px;border-radius:8px;align-items:flex-start}
    .dark{background:#0F0F0F;color:#ddd}
    .light{background:#FFFFFF;color:#222;border:1px solid #ddd}
    .item{display:flex;flex-direction:column;gap:5px}
    .card{position:relative;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.4)}
    .card img{width:100%;height:100%;object-fit:cover;display:block}
    .dur{position:absolute;right:5px;bottom:5px;background:rgba(0,0,0,0.82);color:#fff;font-size:10px;font-weight:700;padding:2px 4px;border-radius:3px}
    .meta{font-size:10px;font-weight:700;line-height:1.25}
    .meta span{font-weight:400;opacity:0.72;font-size:9px}
  </style></head><body>${cardsHtml}</body></html>`;

  const page = await browser.newPage();
  await page.setViewport({ width: 1420, height: 800, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'domcontentloaded' });
  const h = await page.evaluate(() => document.body.scrollHeight);
  await page.setViewport({ width: 1420, height: h, deviceScaleFactor: 1 });
  await page.screenshot({ path: QA_169_PATH });
  await page.close();
  console.log(`📋 QA 16:9 salvo em: ${QA_169_PATH}`);
}

async function main() {
  const uris = await prepareThumbImages();
  const browser = await puppeteer.launch({
    executablePath: CHROME_BIN,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files'],
  });
  try {
    const rendered = [];
    for (const spec of LONG_SPECS) {
      rendered.push(await renderThumb(browser, spec, uris));
    }
    await buildQaSheet(browser, rendered);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('❌ Erro ao gerar thumbnails 16:9:', err);
  process.exit(1);
});
