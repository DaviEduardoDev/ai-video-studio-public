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
const RAW_DIR = process.env.RE2_RAW_DIR || '/tmp/re2_thumbs_raw';
const OUT_DIR =
  process.env.RE2_THUMB_OUT_DIR ||
  path.join(REPO_ROOT, 'remotion-studio/out/thumbnails');
const QA_169_PATH = '/tmp/re2_thumbs_qa_120px.png';
const QA_916_PATH = '/tmp/re2_shorts_thumbs_qa.png';
const MAX_PNG_BYTES = 1900 * 1024;

fs.mkdirSync(OUT_DIR, { recursive: true });

const LONG_SPECS = [
  {
    id: 'A',
    rawStem: 'thumb_A_raw',
    outName: 're2_n64_thumb_A_2cds_64mb.png',
    kicker: '2 CDS • 1,2 GB',
    headlineLines: ['64 MB?!'],
    headlineSize: 94,
    barWidth: 445,
  },
  {
    id: 'B',
    rawStem: 'thumb_B_raw',
    outName: 're2_n64_thumb_B_4gb_fmv.png',
    kicker: '4 GB DE VÍDEO',
    headlineLines: ['NO N64?!'],
    headlineSize: 90,
    barWidth: 465,
  },
  {
    id: 'C',
    rawStem: 'thumb_C_raw',
    outName: 're2_n64_thumb_C_pcb_como.png',
    kicker: 'CARTUCHO 64 MB',
    headlineLines: ['COMO?!'],
    headlineSize: 98,
    barWidth: 455,
  },
];

const SHORT_SPECS = [
  {
    id: 'S01',
    rawStem: 'short_01_raw',
    outName: 're2_short_01_thumb_2cds_erro.png',
    kicker: '2 CDS NO PS1',
    headlineLines: ['ERAM UM', 'ERRO?!'],
    headlineSize: 104,
    titleMock: 'Por Que RE2 Tinha 2 CDs no PS1?!',
  },
  {
    id: 'S02',
    rawStem: 'short_02_raw',
    outName: 're2_short_02_thumb_4gb_64mb.png',
    kicker: '4 GB DE VÍDEO',
    headlineLines: ['EM SÓ', '64 MB?!'],
    headlineSize: 104,
    titleMock: '4 GB de Vídeo em Cartucho de 64 MB!',
  },
  {
    id: 'S03',
    rawStem: 'short_03_raw',
    outName: 're2_short_03_thumb_zumbis_480i.png',
    kicker: 'MATAR ZUMBIS',
    headlineLines: ['DOBRAVA', 'O GRÁFICO?!'],
    headlineSize: 94,
    titleMock: 'Matar Zumbis Dobrava a Resolução?!',
  },
];

function findRawFile(stem) {
  for (const ext of ['.png', '.jpg', '.jpeg', '.webp']) {
    const p = path.join(RAW_DIR, `${stem}${ext}`);
    if (fs.existsSync(p)) return p;
  }
  return null;
}

function escapeHtml(s) {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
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

function renderDualHeadlineHtml(lines) {
  return lines
    .map((line) => {
      const safe = escapeHtml(line);
      return `<div class="hl-line"><span class="hl-back" aria-hidden="true">${safe}</span><span class="hl-front">${safe}</span></div>`;
    })
    .join('\n');
}

function buildLongHtml(spec, bgUri) {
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
  background: radial-gradient(
    ellipse 68% 58% at 82% 24%,
    rgba(5, 8, 13, 0.78) 0%,
    rgba(5, 8, 13, 0.35) 55%,
    transparent 100%
  );
  pointer-events: none;
}
.pin {
  position: absolute;
  width: 26px;
  height: 26px;
  border-color: rgba(232, 111, 36, 0.55);
  border-style: solid;
  pointer-events: none;
}
.pin-tl { top: 28px; left: 28px; border-width: 2.5px 0 0 2.5px; }
.pin-tr { top: 28px; right: 28px; border-width: 2.5px 2.5px 0 0; }
.copy-block {
  position: absolute;
  right: 54px;
  top: 64px;
  max-width: 560px;
  text-align: right;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
.kicker {
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 31px;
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
  background: linear-gradient(90deg, rgba(232, 111, 36, 0) 0%, #E86F24 45%, #FDE047 100%);
  box-shadow: 0 0 18px rgba(251, 146, 60, 0.75);
}
.headline-wrap {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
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
  background: linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  -webkit-text-fill-color: transparent;
}
</style>
</head>
<body>
  <img class="bg-img" src="${bgUri}" />
  <div class="scrim"></div>
  <div class="pin pin-tl"></div>
  <div class="pin pin-tr"></div>
  <div class="copy-block">
    <div class="kicker">${escapeHtml(spec.kicker)}</div>
    <div class="glow-bar"></div>
    <div class="headline-wrap">
      ${renderDualHeadlineHtml(spec.headlineLines)}
    </div>
  </div>
</body>
</html>`;
}

function buildShortHtml(spec, bgUri) {
  return `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
${buildFontCss()}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  position: relative;
  background: #060A10;
  font-family: 'Silkscreen', monospace;
}
.bg-img {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  object-fit: cover;
  display: block;
}
.scrim {
  position: absolute;
  inset: 0;
  background: linear-gradient(
    180deg,
    rgba(5, 8, 13, 0.90) 0%,
    rgba(5, 8, 13, 0.78) 28%,
    rgba(5, 8, 13, 0.25) 42%,
    transparent 52%
  );
  pointer-events: none;
}
.pin {
  position: absolute;
  width: 32px;
  height: 32px;
  border-color: rgba(232, 111, 36, 0.55);
  border-style: solid;
  pointer-events: none;
}
.pin-tl { top: 42px; left: 42px; border-width: 3px 0 0 3px; }
.pin-tr { top: 42px; right: 42px; border-width: 3px 3px 0 0; }
.copy-block {
  position: absolute;
  left: 56px;
  right: 56px;
  top: 185px;
  max-height: 405px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.kicker {
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 42px;
  line-height: 1.06;
  letter-spacing: 2.5px;
  color: #FFFFFF;
  white-space: nowrap;
  text-shadow:
    4px 4px 0 #000000,
    -1px -1px 0 #000000,
    1px -1px 0 #000000,
    -1px 1px 0 #000000,
    0 5px 18px rgba(0, 0, 0, 0.95);
}
.glow-bar {
  width: 680px;
  height: 8px;
  margin: 16px auto 20px auto;
  background: linear-gradient(
    90deg,
    rgba(232, 111, 36, 0) 0%,
    #E86F24 25%,
    #FDE047 50%,
    #E86F24 75%,
    rgba(232, 111, 36, 0) 100%
  );
  box-shadow: 0 0 22px rgba(251, 146, 60, 0.78);
}
.headline-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  width: 100%;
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
  background: linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  -webkit-text-fill-color: transparent;
}
</style>
</head>
<body>
  <img class="bg-img" src="${bgUri}" />
  <div class="scrim"></div>
  <div class="pin pin-tl"></div>
  <div class="pin pin-tr"></div>
  <div class="copy-block">
    <div class="kicker">${escapeHtml(spec.kicker)}</div>
    <div class="glow-bar"></div>
    <div class="headline-wrap">
      ${renderDualHeadlineHtml(spec.headlineLines)}
    </div>
  </div>
</body>
</html>`;
}

async function preprocessImage(inputPath, width, height) {
  const buf = await sharp(inputPath)
    .resize(width, height, { fit: 'cover', position: 'centre' })
    .modulate({ saturation: 1.08 })
    .sharpen({ sigma: 0.6 })
    .png({ compressionLevel: 6 })
    .toBuffer();
  return `data:image/png;base64,${buf.toString('base64')}`;
}

async function encodeWithinLimit(rawPngBuffer) {
  let out = await sharp(rawPngBuffer)
    .removeAlpha()
    .png({ compressionLevel: 9 })
    .toBuffer();
  if (out.length > MAX_PNG_BYTES) {
    out = await sharp(rawPngBuffer)
      .removeAlpha()
      .png({ palette: true, quality: 92, compressionLevel: 9 })
      .toBuffer();
  }
  return out;
}

async function renderThumb(browser, spec, width, height, buildHtmlFn) {
  const rawPath = findRawFile(spec.rawStem);
  if (!rawPath) {
    throw new Error(`Arte bruta ausente para ${spec.rawStem} em ${RAW_DIR}`);
  }
  const bgUri = await preprocessImage(rawPath, width, height);
  const html = buildHtmlFn(spec, bgUri);
  const page = await browser.newPage();
  await page.setViewport({ width, height, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'domcontentloaded' });
  const fontLoaded = await page.evaluate(async () => {
    await document.fonts.ready;
    const loaded =
      document.fonts.check('700 48px "Silkscreen"') &&
      [...document.fonts].some(
        (f) => f.family.replace(/["']/g, '') === 'Silkscreen' && f.status === 'loaded'
      );
    if (!loaded) return false;

    const maxW = window.innerWidth === 1080 ? 940 : 560;
    document.querySelectorAll('.kicker').forEach((el) => {
      let fs = parseFloat(getComputedStyle(el).fontSize);
      while (el.getBoundingClientRect().width > maxW && fs > 20) {
        fs -= 1;
        el.style.fontSize = `${fs}px`;
      }
    });
    document.querySelectorAll('.hl-line').forEach((el) => {
      let fs = parseFloat(getComputedStyle(el).fontSize);
      while (el.getBoundingClientRect().width > maxW && fs > 44) {
        fs -= 2;
        el.style.fontSize = `${fs}px`;
      }
    });
    return true;
  });
  if (!fontLoaded) {
    throw new Error('Fonte Silkscreen não carregou no Chromium!');
  }
  const metrics = await page.evaluate(() => {
    const cb = document.querySelector('.copy-block').getBoundingClientRect();
    const lines = [...document.querySelectorAll('.hl-line')].map((el) => {
      const r = el.getBoundingClientRect();
      return {
        text: el.querySelector('.hl-front')?.textContent || '',
        fontSize: getComputedStyle(el).fontSize,
        width: Math.round(r.width),
        right: Math.round(r.right),
        bottom: Math.round(r.bottom),
      };
    });
    return {
      top: Math.round(cb.top),
      bottom: Math.round(cb.bottom),
      left: Math.round(cb.left),
      right: Math.round(cb.right),
      lines,
    };
  });
  const screenshotBuf = await page.screenshot({ type: 'png' });
  await page.close();

  const finalBuf = await encodeWithinLimit(screenshotBuf);
  const outPath = path.join(OUT_DIR, spec.outName);
  fs.writeFileSync(outPath, finalBuf);
  console.log(
    `✅ ${spec.outName} (${width}x${height}) | ${(finalBuf.length / 1024).toFixed(1)} KB | box y:${metrics.top}..${metrics.bottom}, x:${metrics.left}..${metrics.right}`
  );
  return { outPath, metrics, spec };
}

async function buildQaSheets(browser, renderedLong, renderedShorts) {
  if (renderedLong.length > 0) {
    const cardsHtml = renderedLong
      .map(({ outPath, spec }) => {
        const uri = `data:image/png;base64,${fs.readFileSync(outPath).toString('base64')}`;
        const mkCard = (w, label) => {
          const h = Math.round((w * 9) / 16);
          return `
            <div class="item">
              <div class="thumb" style="width:${w}px;height:${h}px">
                <img src="${uri}" />
                <div class="dur">10:30</div>
              </div>
              <div class="cap">${label}</div>
            </div>`;
        };
        return `
          <div class="row-group">
            <div class="g-title">${spec.id}: ${spec.outName}</div>
            <div class="cards">
              <div class="bg-box dark">${mkCard(168, 'Dark 168px')}${mkCard(120, 'Dark 120px')}</div>
              <div class="bg-box light">${mkCard(168, 'Light 168px')}${mkCard(120, 'Light 120px')}</div>
            </div>
          </div>`;
      })
      .join('');

    const html = `<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
      *{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}
      body{width:860px;background:#181818;color:#eee;padding:18px}
      .g-title{font-size:13px;font-weight:700;margin:10px 0 6px;color:#fbbf24}
      .cards{display:flex;gap:14px}
      .bg-box{display:flex;gap:14px;padding:12px;border-radius:8px;align-items:flex-end}
      .dark{background:#0F0F0F;color:#ddd}
      .light{background:#FFFFFF;color:#222;border:1px solid #ddd}
      .item{display:flex;flex-direction:column;gap:4px;align-items:center}
      .thumb{position:relative;border-radius:6px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.4)}
      .thumb img{width:100%;height:100%;object-fit:cover;display:block}
      .dur{position:absolute;right:4px;bottom:4px;background:rgba(0,0,0,0.85);color:#fff;font-size:9px;font-weight:700;padding:1px 4px;border-radius:3px}
      .cap{font-size:10px;opacity:0.8}
    </style></head><body>${cardsHtml}</body></html>`;

    const page = await browser.newPage();
    await page.setViewport({ width: 860, height: 640, deviceScaleFactor: 1 });
    await page.setContent(html, { waitUntil: 'domcontentloaded' });
    const h = await page.evaluate(() => document.body.scrollHeight);
    await page.setViewport({ width: 860, height: h, deviceScaleFactor: 1 });
    await page.screenshot({ path: QA_169_PATH });
    await page.close();
    console.log(`📋 QA 16:9 120px salvo em: ${QA_169_PATH}`);
  }

  if (renderedShorts.length > 0) {
    const cardsHtml = renderedShorts
      .map(({ outPath, spec }) => {
        const uri = `data:image/png;base64,${fs.readFileSync(outPath).toString('base64')}`;
        const mkShort = (w, label) => {
          const h = Math.round((w * 16) / 9);
          return `
            <div class="item">
              <div class="short-card" style="width:${w}px;height:${h}px">
                <img src="${uri}" />
                <div class="top-mask"></div>
                <div class="bot-overlay">${escapeHtml(spec.titleMock)}<br/><span>12 mil visualizações</span></div>
              </div>
              <div class="cap">${label}</div>
            </div>`;
        };
        return `
          <div class="row-group">
            <div class="g-title">${spec.id}: ${spec.outName}</div>
            <div class="cards">
              <div class="bg-box dark">${mkShort(180, 'Dark 180px')}${mkShort(120, 'Dark 120px')}</div>
              <div class="bg-box light">${mkShort(180, 'Light 180px')}${mkShort(120, 'Light 120px')}</div>
            </div>
          </div>`;
      })
      .join('');

    const html = `<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
      *{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}
      body{width:860px;background:#181818;color:#eee;padding:18px}
      .g-title{font-size:13px;font-weight:700;margin:10px 0 6px;color:#fbbf24}
      .cards{display:flex;gap:14px}
      .bg-box{display:flex;gap:14px;padding:12px;border-radius:8px;align-items:flex-end}
      .dark{background:#0F0F0F;color:#ddd}
      .light{background:#FFFFFF;color:#222;border:1px solid #ddd}
      .item{display:flex;flex-direction:column;gap:4px;align-items:center}
      .short-card{position:relative;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.45)}
      .short-card img{width:100%;height:100%;object-fit:cover;display:block}
      .top-mask{position:absolute;left:0;right:0;top:0;height:9.3%;border-bottom:1px dashed rgba(255,255,255,0.22);background:rgba(0,0,0,0.22)}
      .bot-overlay{position:absolute;left:0;right:0;bottom:0;height:20.8%;padding:6px;background:linear-gradient(180deg,transparent,rgba(0,0,0,0.88));color:#fff;font-size:9px;font-weight:700;display:flex;flex-direction:column;justify-content:flex-end;line-height:1.2}
      .bot-overlay span{font-weight:400;opacity:0.8;font-size:8px}
      .cap{font-size:10px;opacity:0.8}
    </style></head><body>${cardsHtml}</body></html>`;

    const page = await browser.newPage();
    await page.setViewport({ width: 860, height: 800, deviceScaleFactor: 1 });
    await page.setContent(html, { waitUntil: 'domcontentloaded' });
    const h = await page.evaluate(() => document.body.scrollHeight);
    await page.setViewport({ width: 860, height: h, deviceScaleFactor: 1 });
    await page.screenshot({ path: QA_916_PATH });
    await page.close();
    console.log(`📋 QA 9:16 salvo em: ${QA_916_PATH}`);
  }
}

async function main() {
  const args = new Set(process.argv.slice(2));
  const doLong = !args.has('--shorts-only');
  const doShorts = !args.has('--long-only');

  const browser = await puppeteer.launch({
    executablePath: CHROME_BIN,
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--allow-file-access-from-files',
    ],
  });

  try {
    const renderedLong = [];
    const renderedShorts = [];

    if (doLong) {
      for (const spec of LONG_SPECS) {
        renderedLong.push(await renderThumb(browser, spec, 1280, 720, buildLongHtml));
      }
    }
    if (doShorts) {
      for (const spec of SHORT_SPECS) {
        renderedShorts.push(await renderThumb(browser, spec, 1080, 1920, buildShortHtml));
      }
    }

    await buildQaSheets(browser, renderedLong, renderedShorts);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('❌ Erro ao gerar thumbnails:', err);
  process.exit(1);
});
