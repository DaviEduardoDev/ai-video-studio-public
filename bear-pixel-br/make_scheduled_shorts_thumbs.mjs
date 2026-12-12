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
const RAW_DIR = process.env.SCHEDULED_SHORTS_RAW_DIR || '/tmp/scheduled_shorts_raw';
const OUT_DIR =
  process.env.SCHEDULED_SHORTS_OUT_DIR ||
  path.join(REPO_ROOT, 'remotion-studio/out/thumbnails');
const QA_916_PATH = '/tmp/scheduled_shorts_thumbs_qa.png';
const MAX_PNG_BYTES = 1900 * 1024;

fs.mkdirSync(OUT_DIR, { recursive: true });

const GRADIENT_GOLD_ORANGE = 'linear-gradient(180deg, #FFE66D 0%, #FFAE19 52%, #FF6200 100%)';
const GRADIENT_CYAN = 'linear-gradient(180deg, #E0F7FF 0%, #7DD3FC 42%, #0EA5E9 100%)';
const GRADIENT_WHITE_GOLD = 'linear-gradient(180deg, #FFFFFF 0%, #E2E8F0 70%, #94A3B8 100%)';
const GRADIENT_GREEN = 'linear-gradient(180deg, #DCFCE7 0%, #4ADE80 48%, #16A34A 100%)';

const SHORT_SPECS = [
  {
    id: 'GBA01',
    videoId: 'wYorOFKSprw',
    rawStem: 'gba_short_01_raw',
    outName: 'gba_short_01_thumb_tony_hawk_2.png',
    kicker: 'TONY HAWK 2 NO GBA',
    headlineLines: ['ERA 2D', 'OU 3D?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(56, 189, 248, 0) 0%, #38BDF8 30%, #FDE047 55%, #E86F24 80%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.65)',
    headlineSize: 112,
    titleMock: 'O truque genial de Tony Hawk 2 em 3D no Game Boy Advance!',
  },
  {
    id: 'GBA02',
    videoId: 'QKSZfYbtBH8',
    rawStem: 'gba_short_02_raw',
    outName: 'gba_short_02_thumb_vrally3_30fps.png',
    kicker: '30 FPS EM 3D NO GBA',
    headlineLines: ['ASSEMBLY', 'PURO?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(56, 189, 248, 0) 0%, #38BDF8 30%, #FDE047 55%, #E86F24 80%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.65)',
    headlineSize: 100,
    titleMock: '30 FPS em 3D real no GBA com Assembly puro?! O milagre de V-Rally 3!',
  },
  {
    id: 'GBA03',
    videoId: 'ngZXNQ4RcPw',
    rawStem: 'gba_short_03_raw',
    outName: 'gba_short_03_thumb_wing_commander.png',
    kicker: 'A NINTENDO DUVIDOU',
    headlineLines: ['ISSO RODAVA', 'NO GBA?!'],
    lineGradients: [GRADIENT_CYAN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(56, 189, 248, 0) 0%, #38BDF8 28%, #FDE047 55%, #E86F24 82%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.65)',
    headlineSize: 94,
    titleMock: 'Nem os engenheiros da Nintendo acreditaram que isso rodava no GBA!',
  },
  {
    id: 'CRASH01',
    videoId: '3WmTr9p7us0',
    rawStem: 'crash_short_01_raw',
    outName: 'crash_short_01_thumb_cd_ram.png',
    kicker: 'CD DO PS1 VIROU',
    headlineLines: ['MEMÓRIA', 'RAM?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(232, 111, 36, 0) 0%, #E86F24 25%, #FDE047 50%, #E86F24 75%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(232, 111, 36, 0.58)',
    headlineSize: 104,
    titleMock: 'Como Crash Bandicoot transformou o CD do PS1 em memória RAM!',
  },
  {
    id: 'CRASH02',
    videoId: 'MrjLy8tv0p8',
    rawStem: 'crash_short_02_raw',
    outName: 'crash_short_02_thumb_532_triangulos.png',
    kicker: 'ZERO TEXTURA NO PS1',
    headlineLines: ['SÓ 532', 'TRIÂNGULOS?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_CYAN],
    barGradient:
      'linear-gradient(90deg, rgba(56, 189, 248, 0) 0%, #38BDF8 28%, #FDE047 52%, #E86F24 78%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(56, 189, 248, 0.65)',
    headlineSize: 92,
    titleMock: 'Por que Crash tinha 532 triângulos e ZERO textura no PS1?!',
  },
  {
    id: 'CRASH03',
    videoId: '7YrVAIRRV0I',
    rawStem: 'crash_short_03_raw',
    outName: 'crash_short_03_thumb_codigo_secreto.png',
    kicker: 'O BOATO NO PS1',
    headlineLines: ['CÓDIGO', 'SECRETO?!'],
    lineGradients: [GRADIENT_WHITE_GOLD, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(232, 111, 36, 0) 0%, #E86F24 25%, #FDE047 50%, #E86F24 75%, rgba(232, 111, 36, 0) 100%)',
    pinColor: 'rgba(232, 111, 36, 0.58)',
    headlineSize: 98,
    titleMock: 'O boato do "código secreto" da Sony em Crash Bandicoot!',
  },
  {
    id: 'GTA01',
    videoId: 'gta_short_01',
    rawStem: 'gta_short_01_raw',
    outName: 'gta_short_01_thumb_carros_ram.png',
    kicker: 'GTA SAN ANDREAS PS2',
    headlineLines: ['CARROS IGUAIS', 'NÃO ERA BUG?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GREEN],
    barGradient:
      'linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 28%, #FDE047 52%, #F59E0B 78%, rgba(245, 158, 11, 0) 100%)',
    pinColor: 'rgba(245, 158, 11, 0.65)',
    headlineSize: 88,
    titleMock: 'Por Que os Carros Se Repetiam em GTA San Andreas no PS2?! #shorts',
  },
  {
    id: 'GTA02',
    videoId: 'gta_short_02',
    rawStem: 'gta_short_02_raw',
    outName: 'gta_short_02_thumb_3_mapas.png',
    kicker: 'PLANO SECRETO NO PS2',
    headlineLines: ['IA TER 3', 'MAPAS?!'],
    lineGradients: [GRADIENT_GREEN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 28%, #FDE047 52%, #F59E0B 78%, rgba(245, 158, 11, 0) 100%)',
    pinColor: 'rgba(245, 158, 11, 0.65)',
    headlineSize: 106,
    titleMock: 'O Plano Secreto dos 3 Mapas Separados em GTA San Andreas no PS2 #shorts',
  },
  {
    id: 'GTA03',
    videoId: 'gta_short_03',
    rawStem: 'gta_short_03_raw',
    outName: 'gta_short_03_thumb_neblina_ps2.png',
    kicker: 'NEBLINA LARANJA PS2',
    headlineLines: ['TRUQUE DE', 'MEMÓRIA?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GREEN],
    barGradient:
      'linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 28%, #FDE047 52%, #F59E0B 78%, rgba(245, 158, 11, 0) 100%)',
    pinColor: 'rgba(245, 158, 11, 0.65)',
    headlineSize: 96,
    titleMock: 'A Neblina Laranja de GTA San Andreas Era um Truque de Memória do PS2! #shorts',
  },
  {
    id: 'GTATT01',
    videoId: 'gta_tiktok_01',
    rawStem: 'gta_tiktok_01_raw',
    outName: 'gta_tiktok_01_thumb_dvd_ram.png',
    kicker: 'GTA SAN ANDREAS PS2',
    headlineLines: ['DVD VIROU', 'RAM?!'],
    lineGradients: [GRADIENT_GOLD_ORANGE, GRADIENT_GREEN],
    barGradient:
      'linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 28%, #FDE047 52%, #F59E0B 78%, rgba(245, 158, 11, 0) 100%)',
    pinColor: 'rgba(245, 158, 11, 0.65)',
    headlineSize: 106,
    titleMock: 'O DVD do PlayStation 2 Virou Memória RAM em GTA San Andreas?!',
  },
  {
    id: 'GTATT02',
    videoId: 'gta_tiktok_02',
    rawStem: 'gta_tiktok_02_raw',
    outName: 'gta_tiktok_02_thumb_predios_4mb.png',
    kicker: 'LOS SANTOS EM 4 MB',
    headlineLines: ['PRÉDIOS', 'FUNDIDOS?!'],
    lineGradients: [GRADIENT_GREEN, GRADIENT_GOLD_ORANGE],
    barGradient:
      'linear-gradient(90deg, rgba(74, 222, 128, 0) 0%, #4ADE80 28%, #FDE047 52%, #F59E0B 78%, rgba(245, 158, 11, 0) 100%)',
    pinColor: 'rgba(245, 158, 11, 0.65)',
    headlineSize: 96,
    titleMock: 'Como os Prédios de Los Santos Cabiam em Apenas 4 MB de VRAM?!',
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

function renderDualHeadlineHtml(lines, lineGradients) {
  return lines
    .map((line, idx) => {
      const safe = escapeHtml(line);
      const grad = (lineGradients && lineGradients[idx]) || GRADIENT_GOLD_ORANGE;
      return `<div class="hl-line"><span class="hl-back" aria-hidden="true">${safe}</span><span class="hl-front" style="background:${grad};-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;">${safe}</span></div>`;
    })
    .join('\n');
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
    rgba(5, 8, 13, 0.92) 0%,
    rgba(5, 8, 13, 0.80) 27%,
    rgba(5, 8, 13, 0.28) 41%,
    transparent 52%
  );
  pointer-events: none;
}
.pin {
  position: absolute;
  width: 32px;
  height: 32px;
  border-color: ${spec.pinColor};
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
  margin: 16px auto 30px auto;
  background: ${spec.barGradient};
  box-shadow: 0 0 22px rgba(251, 146, 60, 0.65);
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
      ${renderDualHeadlineHtml(spec.headlineLines, spec.lineGradients)}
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

async function renderThumb(browser, spec, width, height) {
  const rawPath = findRawFile(spec.rawStem);
  if (!rawPath) {
    throw new Error(`Arte bruta ausente para ${spec.rawStem} em ${RAW_DIR}`);
  }
  const bgUri = await preprocessImage(rawPath, width, height);
  const html = buildShortHtml(spec, bgUri);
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

    const maxW = 940;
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

async function buildQaSheet(browser, renderedShorts) {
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
          <div class="g-title">${spec.id} (${spec.videoId}): ${spec.outName}</div>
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

async function main() {
  const onlyArg = process.argv.find((a) => a.startsWith('--only='));
  const filterIds = onlyArg
    ? new Set(onlyArg.slice('--only='.length).split(',').map((s) => s.trim()))
    : null;
  const specs = filterIds
    ? SHORT_SPECS.filter((s) => filterIds.has(s.id) || filterIds.has(s.videoId))
    : SHORT_SPECS;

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
    const renderedShorts = [];
    for (const spec of specs) {
      renderedShorts.push(await renderThumb(browser, spec, 1080, 1920));
    }
    await buildQaSheet(browser, renderedShorts);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('❌ Erro ao gerar thumbnails dos Shorts:', err);
  process.exit(1);
});
