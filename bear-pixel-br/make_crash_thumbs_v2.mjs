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
const PLATES_DIR = process.env.CRASH_PLATES_DIR || path.join(__dirname, 'plates/crash_v2');
const OUT_DIR =
  process.env.CRASH_THUMB_OUT_DIR ||
  path.join(REPO_ROOT, 'remotion-studio/out/thumbnails');
const QA_169_PATH = '/tmp/crash_v2_thumbs_qa.png';
const MAX_PNG_BYTES = 1900 * 1024;

const PLATES = {
  A: path.join(PLATES_DIR, 'crash_v2_plate_a.jpg'),
  B: path.join(PLATES_DIR, 'crash_v2_plate_b.jpg'),
  C: path.join(PLATES_DIR, 'crash_v2_plate_c.jpg'),
};

fs.mkdirSync(OUT_DIR, { recursive: true });

const GRADIENT_WHITE_SILVER = 'linear-gradient(180deg, #FFFFFF 0%, #E2E8F0 100%)';
const GRADIENT_WUMPA_ORANGE = 'linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%)';
const GRADIENT_JUNGLE_GREEN = 'linear-gradient(180deg, #DCFCE7 0%, #4ADE80 48%, #16A34A 100%)';

const MOCK_TITLE = 'Crash Bandicoot no PS1: Como 32 MB Couberam em 2 MB?!';

const THUMB_SPECS = [
  {
    id: 'A',
    outName: 'crash_ps1_v2_thumb_A_truque_proibido.png',
    align: 'left',
    posStyle: 'left: 44px; top: 190px;',
    maxW: 556,
    kicker: 'A SONY PEDIU SILÊNCIO',
    kickerSize: 26,
    barWidth: 480,
    barGradient: 'linear-gradient(90deg, #FF6B1A 0%, #FACC15 62%, rgba(250,204,21,0) 100%)',
    headlineLines: ['TRUQUE', 'PROIBIDO?!'],
    lineGradients: [GRADIENT_WHITE_SILVER, GRADIENT_WUMPA_ORANGE],
    headlineSize: 84,
    minHeadlineSize: 56,
    letterSpacing: -2,
    scrimCss:
      'linear-gradient(90deg, rgba(6,10,16,0.92) 0%, rgba(6,10,16,0.72) 38%, rgba(6,10,16,0.0) 60%)',
    pinColors: ['rgba(250, 204, 21, 0.72)', 'rgba(255, 107, 26, 0.72)'],
    diagonalBeam: null,
  },
  {
    id: 'B',
    outName: 'crash_ps1_v2_thumb_B_enganou_ps1.png',
    align: 'left',
    posStyle: 'left: 44px; top: 205px;',
    maxW: 520,
    kicker: '532 POLÍGONOS • PS1',
    kickerSize: 26,
    barWidth: 440,
    barGradient: 'linear-gradient(90deg, #38BDF8 0%, #FACC15 62%, rgba(250,204,21,0) 100%)',
    headlineLines: ['ENGANOU', 'O PS1?!'],
    lineGradients: [GRADIENT_WHITE_SILVER, GRADIENT_WUMPA_ORANGE],
    headlineSize: 84,
    minHeadlineSize: 56,
    letterSpacing: -2,
    scrimCss:
      'linear-gradient(90deg, rgba(6,10,16,0.90) 0%, rgba(6,10,16,0.68) 38%, rgba(6,10,16,0.0) 56%)',
    pinColors: ['rgba(56, 189, 248, 0.72)', 'rgba(74, 222, 128, 0.68)'],
    diagonalBeam: null,
  },
  {
    id: 'C',
    outName: 'crash_ps1_v2_thumb_C_cd_virou_memoria.png',
    align: 'right',
    posStyle: 'right: 40px; top: 56px;',
    maxW: 520,
    kicker: 'PLAYSTATION 1 • 1996',
    kickerSize: 25,
    barWidth: 455,
    barGradient: 'linear-gradient(90deg, rgba(74,222,128,0) 0%, #4ADE80 35%, #FACC15 70%, #FF6B1A 100%)',
    headlineLines: ['CD VIROU', 'MEMÓRIA?!'],
    lineGradients: [GRADIENT_WUMPA_ORANGE, GRADIENT_JUNGLE_GREEN],
    headlineSize: 78,
    minHeadlineSize: 50,
    letterSpacing: -2,
    scrimCss:
      'radial-gradient(ellipse at 82% 20%, rgba(6,10,16,0.55) 0%, rgba(6,10,16,0.0) 45%)',
    pinColors: ['rgba(250, 204, 21, 0.68)', 'rgba(74, 222, 128, 0.72)'],
    diagonalBeam: null,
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

async function preparePlateUris() {
  const uris = {};
  for (const [key, srcPath] of Object.entries(PLATES)) {
    if (!fs.existsSync(srcPath)) {
      throw new Error(`Plate ${key} não encontrada em: ${srcPath}`);
    }
    const buf = await sharp(srcPath)
      .resize(1280, 720, { fit: 'cover', position: 'centre' })
      .sharpen({ sigma: 0.45 })
      .png()
      .toBuffer();
    uris[key] = `data:image/png;base64,${buf.toString('base64')}`;
  }
  return uris;
}

function renderDualHeadlineHtml(lines, lineGradients) {
  return lines
    .map((line, idx) => {
      const safe = escapeHtml(line);
      const grad = (lineGradients && lineGradients[idx]) || GRADIENT_WUMPA_ORANGE;
      return `<div class="hl-line"><span class="hl-back" aria-hidden="true">${safe}</span><span class="hl-front" style="background:${grad};-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;">${safe}</span></div>`;
    })
    .join('\n');
}

function buildDiagonalBeamSvg(beam) {
  if (!beam) return '';
  return `
    <svg viewBox="0 0 1280 720" width="1280" height="720" style="position:absolute;inset:0;pointer-events:none;opacity:${beam.opacity};">
      <defs>
        <linearGradient id="crashBeamGrad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stop-color="${beam.colorTop}" />
          <stop offset="100%" stop-color="${beam.colorBot}" />
        </linearGradient>
        <filter id="crashBeamGlow" x="-20%" y="-5%" width="140%" height="110%">
          <feGaussianBlur stdDeviation="7" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <line x1="${beam.xTop}" y1="-10" x2="${beam.xBot}" y2="730" stroke="url(#crashBeamGrad)" stroke-width="5" filter="url(#crashBeamGlow)" />
      <line x1="${beam.xTop}" y1="-10" x2="${beam.xBot}" y2="730" stroke="#FFFBEB" stroke-width="1.5" opacity="0.8" />
    </svg>
  `;
}

function buildThumbHtml(spec, plateUri) {
  const isRight = spec.align === 'right';
  const textAlign = isRight ? 'right' : 'left';
  const flexAlign = isRight ? 'flex-end' : 'flex-start';
  const barMargin = isRight ? '12px 0 18px auto' : '12px auto 18px 0';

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
.scrim {
  position: absolute;
  inset: 0;
  background: ${spec.scrimCss};
  pointer-events: none;
}
.pin {
  position: absolute;
  width: 26px;
  height: 26px;
  border-style: solid;
  pointer-events: none;
}
.pin-tl { top: 24px; left: 24px; border-width: 3px 0 0 3px; border-color: ${spec.pinColors[0]}; }
.pin-tr { top: 24px; right: 24px; border-width: 3px 3px 0 0; border-color: ${spec.pinColors[1]}; }
.copy-block {
  position: absolute;
  ${spec.posStyle}
  width: ${spec.maxW}px;
  text-align: ${textAlign};
  display: flex;
  flex-direction: column;
  align-items: ${flexAlign};
}
.kicker {
  display: inline-block;
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: ${spec.kickerSize}px;
  line-height: 1.08;
  letter-spacing: 1.5px;
  color: #F5F7FA;
  white-space: nowrap;
  text-shadow:
    3px 3px 0 #000000,
    -1px -1px 0 #000000,
    1px -1px 0 #000000,
    -1px 1px 0 #000000,
    0 4px 16px rgba(0, 0, 0, 0.96);
}
.glow-bar {
  width: ${spec.barWidth}px;
  max-width: ${spec.maxW}px;
  height: 6px;
  margin: ${barMargin};
  background: ${spec.barGradient};
  box-shadow: 0 0 18px rgba(250, 204, 21, 0.55);
}
.headline-wrap {
  display: flex;
  flex-direction: column;
  align-items: ${flexAlign};
  gap: 8px;
}
.hl-line {
  position: relative;
  display: inline-block;
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: ${spec.headlineSize}px;
  line-height: 0.95;
  letter-spacing: ${spec.letterSpacing ?? -1}px;
  white-space: nowrap;
}
.hl-back {
  position: relative;
  display: inline-block;
  color: #000000;
  -webkit-text-stroke: 5px #000000;
  text-shadow:
    6px 6px 0 #000000,
    0 10px 24px rgba(0, 0, 0, 0.95);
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
  <img class="bg-img" src="${plateUri}" />
  <div class="scrim"></div>
  ${buildDiagonalBeamSvg(spec.diagonalBeam)}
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

async function renderThumb(browser, spec, plateUri) {
  const html = buildThumbHtml(spec, plateUri);
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'domcontentloaded' });

  const layout = await page.evaluate(
    async ({ maxW, minHl }) => {
      await document.fonts.ready;
      const fontOk =
        document.fonts.check('700 48px "Silkscreen"') &&
        [...document.fonts].some(
          (f) => f.family.replace(/["']/g, '') === 'Silkscreen' && f.status === 'loaded'
        );
      if (!fontOk) return { fontOk: false };

      const kickerEl = document.querySelector('.kicker');
      let kSize = parseFloat(getComputedStyle(kickerEl).fontSize);
      while (kickerEl.getBoundingClientRect().width > maxW && kSize > 18) {
        kSize -= 1;
        kickerEl.style.fontSize = `${kSize}px`;
      }

      const hlSizes = [];
      document.querySelectorAll('.hl-line').forEach((el) => {
        let fs = parseFloat(getComputedStyle(el).fontSize);
        while (el.getBoundingClientRect().width > maxW && fs > minHl) {
          fs -= 2;
          el.style.fontSize = `${fs}px`;
        }
        hlSizes.push(fs);
      });

      const rects = [kickerEl, ...document.querySelectorAll('.hl-line')].map((el) =>
        el.getBoundingClientRect()
      );
      const box = {
        top: Math.round(Math.min(...rects.map((r) => r.top))),
        bottom: Math.round(Math.max(...rects.map((r) => r.bottom))),
        left: Math.round(Math.min(...rects.map((r) => r.left))),
        right: Math.round(Math.max(...rects.map((r) => r.right))),
      };
      return { fontOk: true, kSize, hlSizes, box };
    },
    { maxW: spec.maxW, minHl: spec.minHeadlineSize }
  );

  if (!layout.fontOk) {
    throw new Error('Fonte Silkscreen não carregou!');
  }
  if (layout.box.right > 1020 && layout.box.bottom > 590) {
    throw new Error(
      `Texto da Thumb ${spec.id} invadiu zona morta da duração: ${JSON.stringify(layout.box)}`
    );
  }

  const shot = await page.screenshot({ type: 'png' });
  await page.close();

  const finalBuf = await encodeWithinLimit(shot);
  const outPath = path.join(OUT_DIR, spec.outName);
  fs.writeFileSync(outPath, finalBuf);
  console.log(
    `✅ ${spec.outName} (1280x720) | ${(finalBuf.length / 1024).toFixed(1)} KB | kicker=${layout.kSize}px hl=${layout.hlSizes.join('/')}px | box x:${layout.box.left}..${layout.box.right}, y:${layout.box.top}..${layout.box.bottom}`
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
              <div class="dur">10:14</div>
            </div>
            <div class="meta" style="width:${w}px">${escapeHtml(MOCK_TITLE)}<br/><span>Bear Pixel BR · ${label}</span></div>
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
  const plateUris = await preparePlateUris();
  const browser = await puppeteer.launch({
    executablePath: CHROME_BIN,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files'],
  });
  try {
    const rendered = [];
    for (const spec of THUMB_SPECS) {
      rendered.push(await renderThumb(browser, spec, plateUris[spec.id]));
    }
    await buildQaSheet(browser, rendered);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('❌ Erro ao gerar thumbnails Crash V2:', err);
  process.exit(1);
});
