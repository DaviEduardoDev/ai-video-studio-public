#!/usr/bin/env node
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..');
const require = createRequire(path.join(REPO_ROOT, 'hyperframes-studio', 'package.json'));
const puppeteer = require('puppeteer-core');

function findChromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const remotionChrome = path.join(REPO_ROOT, 'remotion-studio/node_modules/.remotion/chrome-headless-shell/linux64/chrome-headless-shell-linux64/chrome-headless-shell');
  if (fs.existsSync(remotionChrome)) return remotionChrome;
  const hfRoot = path.join(os.homedir(), '.cache/hyperframes/chrome/chrome-headless-shell');
  if (fs.existsSync(hfRoot)) {
    for (const d of fs.readdirSync(hfRoot)) {
      const p = path.join(hfRoot, d, 'chrome-headless-shell-linux64/chrome-headless-shell');
      if (fs.existsSync(p)) return p;
    }
  }
  return 'google-chrome';
}

const CHROME_BIN = findChromeBin();
const FONTS_DIR = path.join(REPO_ROOT, 'hyperframes-studio/shared/fonts');
const OUT_FILE = path.join(REPO_ROOT, 'remotion-studio/public/broll/gta5_ps3/rockstar_hd_warning_2013.png');

const silkRegUrl = pathToFileURL(path.join(FONTS_DIR, 'Silkscreen-Regular.ttf')).href;
const silkBoldUrl = pathToFileURL(path.join(FONTS_DIR, 'Silkscreen-Bold.ttf')).href;

const html = `<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
  @font-face {
    font-family: 'Silkscreen';
    src: url('${silkRegUrl}') format('truetype');
    font-weight: 400;
  }
  @font-face {
    font-family: 'Silkscreen';
    src: url('${silkBoldUrl}') format('truetype');
    font-weight: 700;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1600px;
    height: 960px;
    background: #0d1117;
    font-family: 'Liberation Sans', 'Noto Sans', Arial, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }
  .archival-sheet {
    position: relative;
    width: 1460px;
    height: 840px;
    background: #f7f3e8;
    border: 6px solid #1e293b;
    box-shadow: 18px 18px 0px #000000;
    padding: 40px 48px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .paper-grain {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background-image: radial-gradient(rgba(15, 23, 42, 0.04) 1px, transparent 0);
    background-size: 16px 16px;
  }
  .top-strip {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 4px solid #0f172a;
    padding-bottom: 18px;
  }
  .stamp-left {
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 20px;
    letter-spacing: 1px;
    color: #0f172a;
  }
  .alert-badge {
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 20px;
    background: #dc2626;
    color: #ffffff;
    padding: 10px 20px;
    box-shadow: 5px 5px 0px #000000;
    border: 3px solid #000000;
  }
  .tweet-card {
    position: relative;
    background: #ffffff;
    border: 4px solid #cbd5e1;
    border-radius: 6px;
    padding: 36px 42px;
    box-shadow: 0 10px 28px rgba(15, 23, 42, 0.12);
    display: flex;
    flex-direction: column;
    gap: 24px;
  }
  .tweet-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .author-row {
    display: flex;
    align-items: center;
    gap: 20px;
  }
  .r-logo {
    width: 84px;
    height: 84px;
    background: #f59e0b;
    border: 4px solid #000000;
    box-shadow: 4px 4px 0px #000000;
    display: flex;
    align-items: center;
    justify-content: center;
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 42px;
    color: #000000;
    letter-spacing: -2px;
  }
  .author-meta {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .author-name {
    font-size: 30px;
    font-weight: 800;
    color: #0f172a;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .verified {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #0284c7;
    color: #ffffff;
    font-size: 16px;
    font-weight: 900;
  }
  .author-handle {
    font-size: 22px;
    color: #64748b;
    font-weight: 600;
  }
  .twitter-pill {
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 16px;
    color: #0284c7;
    border: 2px solid #38bdf8;
    background: #f0f9ff;
    padding: 8px 16px;
  }
  .tweet-body {
    font-size: 38px;
    line-height: 1.38;
    color: #0f172a;
    font-weight: 600;
  }
  .highlight-warning {
    background: #fef08a;
    border-bottom: 5px solid #dc2626;
    padding: 2px 8px;
    font-weight: 800;
    color: #991b1b;
  }
  .tweet-date {
    font-size: 21px;
    color: #475569;
    font-weight: 600;
    border-top: 2px solid #e2e8f0;
    padding-top: 16px;
    display: flex;
    justify-content: space-between;
  }
  .pt-callout {
    position: relative;
    background: #0d1117;
    border: 4px solid #38bdf8;
    box-shadow: 8px 8px 0px #000000;
    padding: 24px 32px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
  }
  .pt-main {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .pt-kicker {
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 16px;
    color: #22c55e;
    letter-spacing: 1px;
  }
  .pt-quote {
    font-size: 27px;
    font-weight: 800;
    color: #f8fafc;
  }
  .pt-quote span {
    color: #ef4444;
    text-decoration: underline;
    text-decoration-thickness: 4px;
  }
  .pt-side {
    font-family: 'Silkscreen', monospace;
    font-weight: 700;
    font-size: 18px;
    line-height: 1.4;
    text-align: right;
    color: #38bdf8;
    border-left: 3px solid #334155;
    padding-left: 24px;
    flex-shrink: 0;
  }
</style>
</head>
<body>
  <div class="archival-sheet">
    <div class="paper-grain"></div>
    <div class="top-strip">
      <div class="stamp-left">ARQUIVO OFICIAL • 16 DE SETEMBRO DE 2013 • XBOX 360</div>
      <div class="alert-badge">AVISO URGENTE DE LANÇAMENTO</div>
    </div>

    <div class="tweet-card">
      <div class="tweet-header">
        <div class="author-row">
          <div class="r-logo">R★</div>
          <div class="author-meta">
            <div class="author-name">Rockstar Support <span class="verified">✓</span></div>
            <div class="author-handle">@RockstarSupport</div>
          </div>
        </div>
        <div class="twitter-pill">POST OFICIAL • SET/2013</div>
      </div>

      <div class="tweet-body">
        “An 8GB install is required. <span class="highlight-warning">For optimal performance, we recommend not installing that disc.</span> We will have more info on our Support Site at launch.”
      </div>

      <div class="tweet-date">
        <span>16 de Setembro de 2013 • Resposta oficial sobre o Disco 2 ("Play Disc")</span>
        <span>Rockstar Games Support</span>
      </div>
    </div>

    <div class="pt-callout">
      <div class="pt-main">
        <div class="pt-kicker">TRADUÇÃO DO ALERTA DA ROCKSTAR:</div>
        <div class="pt-quote">“Para desempenho ideal, recomendamos <span>NÃO instalar o Disco 2</span> no HD.”</div>
      </div>
      <div class="pt-side">DISCO 1 → HD (7,7 GB)<br/>DISCO 2 → LEITOR DVD</div>
    </div>
  </div>
</body>
</html>`;

const browser = await puppeteer.launch({
  executablePath: CHROME_BIN,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox'],
});
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1600, height: 960, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'networkidle0' });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: OUT_FILE, type: 'png' });
  console.log('Rendered:', OUT_FILE);
} finally {
  await browser.close();
}
