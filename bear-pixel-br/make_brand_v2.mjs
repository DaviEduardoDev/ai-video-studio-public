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
const MASCOT_SRC = path.join(REPO_ROOT, 'remotion-studio/public/branding/bear_mascot.png');
const OUT_DIR = __dirname;
const QA_DIR = '/tmp/qa_brand_v2';
fs.mkdirSync(QA_DIR, { recursive: true });

// bear_mascot.png = 500x500 (50x50 grid * 10x). Bbox pixel-art real = x:90..440 (350w), y:140..480 (340h).
// Deslocando y para centrar visualmente a cabeça+boné dentro do círculo e x levemente à esquerda da aba do boné.
const bannerHtml = `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
@font-face {
  font-family: 'Silkscreen';
  src: url('file://${FONTS_DIR}/Silkscreen-Regular.ttf') format('truetype');
  font-weight: 400;
}
@font-face {
  font-family: 'Silkscreen';
  src: url('file://${FONTS_DIR}/Silkscreen-Bold.ttf') format('truetype');
  font-weight: 700;
}
@font-face {
  font-family: 'PressStart2P';
  src: url('file://${FONTS_DIR}/PressStart2P-Regular.ttf') format('truetype');
  font-weight: 400;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 2560px;
  height: 1440px;
  overflow: hidden;
  background: #090C11;
  position: relative;
  font-family: 'Silkscreen', monospace;
}
/* Base grid 32px igual ao BearPixelIntro */
.tv-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(28, 36, 52, 0.55) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(28, 36, 52, 0.55) 1px, transparent 1px);
  background-size: 32px 32px;
}
.tv-vignette {
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse at 50% 50%, transparent 40%, rgba(4, 6, 10, 0.78) 100%);
}
/* Faixa principal 2560x423 centralizada (y: 508..931) */
.desktop-band {
  position: absolute;
  left: 0;
  top: 508px;
  width: 2560px;
  height: 423px;
  background: linear-gradient(180deg, #161C28 0%, #141923 50%, #10151E 100%);
  border-top: 5px solid #E86F24;
  border-bottom: 5px solid #E86F24;
  box-shadow:
    0 0 64px rgba(232, 111, 36, 0.18),
    0 24px 80px rgba(0, 0, 0, 0.85),
    0 -24px 80px rgba(0, 0, 0, 0.85);
  overflow: hidden;
}
.band-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(255, 255, 255, 0.025) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.025) 1px, transparent 1px);
  background-size: 32px 32px;
}
.band-glow {
  position: absolute;
  left: 560px;
  top: -80px;
  width: 620px;
  height: 580px;
  background: radial-gradient(circle, rgba(232, 111, 36, 0.16) 0%, rgba(207, 203, 123, 0.05) 45%, transparent 72%);
  pointer-events: none;
}
/* Alas exclusivas Desktop/TV fora da safe-area 1546px */
.wing-left {
  position: absolute;
  left: 56px;
  top: 0;
  width: 410px;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 14px;
  opacity: 0.72;
}
.wing-right {
  position: absolute;
  right: 56px;
  top: 0;
  width: 410px;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  gap: 14px;
  opacity: 0.72;
}
.tele-label {
  font-family: 'Silkscreen', monospace;
  font-size: 15px;
  letter-spacing: 2px;
  color: #9CA7B8;
  text-transform: uppercase;
}
.checker-strip {
  width: 144px;
  height: 12px;
  background-image: repeating-conic-gradient(#DF7126 0% 25%, #BD8966 0% 50%);
  background-size: 12px 12px;
  image-rendering: pixelated;
  border: 1px solid #000000;
}

/* Safe area mobile centralizada (1546x423 -> left: 507, width: 1546) */
.safe-core {
  position: absolute;
  left: 507px;
  top: 0;
  width: 1546px;
  height: 413px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 54px;
  padding: 0 56px;
}
/* Cantoneiras #CFCB7B de hardware nos limites internos do safe core */
.pin {
  position: absolute;
  width: 16px;
  height: 16px;
  border-color: #CFCB7B;
  border-style: solid;
  opacity: 0.78;
}
.pin-tl { top: 20px; left: 26px; border-width: 3px 0 0 3px; }
.pin-tr { top: 20px; right: 26px; border-width: 3px 3px 0 0; }
.pin-bl { bottom: 20px; left: 26px; border-width: 0 0 3px 3px; }
.pin-br { bottom: 20px; right: 26px; border-width: 0 3px 3px 0; }

.mascot-slot {
  position: relative;
  width: 350px;
  height: 350px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.mascot-img {
  width: 350px;
  height: 350px;
  image-rendering: pixelated;
  transform: translateY(-20px);
  filter: drop-shadow(0 12px 18px rgba(0, 0, 0, 0.72));
}

.type-block {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
}
.kicker-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
}
.kicker-checker {
  width: 36px;
  height: 12px;
  background-image: repeating-conic-gradient(#DF7126 0% 25%, #BD8966 0% 50%);
  background-size: 12px 12px;
  image-rendering: pixelated;
}
.kicker-txt {
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 20px;
  letter-spacing: 3px;
  color: #9CA7B8;
  text-shadow: 2px 2px 0 #000000;
}
.title-row {
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 118px;
  line-height: 0.96;
  letter-spacing: 2px;
  white-space: nowrap;
  color: #F5F7FA;
  text-shadow: 7px 7px 0 #000000;
}
.title-br {
  color: #E86F24;
}
.subtitle-row {
  margin-top: 16px;
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 26px;
  line-height: 1.25;
  letter-spacing: 1.5px;
  color: #DFD782;
  white-space: nowrap;
  text-shadow: 3px 3px 0 #000000;
}
.console-bar {
  position: relative;
  margin-top: 20px;
  height: 54px;
  width: 100%;
  padding: 0 30px;
  background: #E86F24;
  border: 3px solid #E86F24;
  border-radius: 2px;
  box-shadow: 5px 5px 0 #000000;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.console-bar::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image: repeating-linear-gradient(
    90deg,
    transparent,
    transparent 34px,
    rgba(0, 0, 0, 0.14) 34px,
    rgba(0, 0, 0, 0.14) 37px
  );
  pointer-events: none;
}
.console-text {
  position: relative;
  z-index: 2;
  font-family: 'Silkscreen', monospace;
  font-weight: 700;
  font-size: 23px;
  letter-spacing: 1.4px;
  color: #FFFFFF;
  white-space: nowrap;
  text-shadow: 2px 2px 0 #000000;
}
</style>
</head>
<body>
  <div class="tv-grid"></div>
  <div class="tv-vignette"></div>

  <svg style="position:absolute;inset:0;pointer-events:none" width="2560" height="1440" viewBox="0 0 2560 1440">
    <!-- Linhas esquemáticas sutis visíveis só na TV (acima e abaixo da faixa desktop) -->
    <line x1="120" y1="220" x2="540" y2="220" stroke="#2C364A" stroke-width="2" />
    <rect x="114" y="214" width="12" height="12" fill="#E86F24" opacity="0.55" />
    <line x1="2020" y1="1220" x2="2440" y2="1220" stroke="#2C364A" stroke-width="2" />
    <rect x="2434" y="1214" width="12" height="12" fill="#CFCB7B" opacity="0.55" />
  </svg>

  <div class="desktop-band">
    <div class="band-grid"></div>
    <div class="band-glow"></div>

    <!-- Ala Esquerda (Desktop / TV) -->
    <div class="wing-left">
      <div class="tele-label">SYS // 8-16-32-64 BITS</div>
      <div class="checker-strip"></div>
      <svg width="260" height="58" viewBox="0 0 260 58" fill="none">
        <rect x="1" y="1" width="258" height="56" stroke="#2C364A" stroke-width="2" />
        <polyline points="16,38 56,38 72,18 92,46 116,14 138,38 186,38 202,26 244,26" stroke="#E86F24" stroke-width="2.5" opacity="0.7" />
        <circle cx="116" cy="14" r="4" fill="#CFCB7B" />
      </svg>
      <div class="tele-label" style="font-size:13px;color:#CFCB7B;">ARM7 • MIPS • SGI RCP</div>
    </div>

    <!-- Ala Direita (Desktop / TV) -->
    <div class="wing-right">
      <div class="tele-label">ARQUIVO TÉCNICO // PT-BR</div>
      <div class="checker-strip"></div>
      <svg width="260" height="58" viewBox="0 0 260 58" fill="none">
        <rect x="1" y="1" width="258" height="56" stroke="#2C364A" stroke-width="2" />
        <rect x="24" y="20" width="22" height="18" fill="#E86F24" opacity="0.8" />
        <rect x="54" y="20" width="22" height="18" fill="#E86F24" opacity="0.8" />
        <rect x="84" y="20" width="22" height="18" fill="#E86F24" opacity="0.8" />
        <rect x="114" y="20" width="22" height="18" fill="#CFCB7B" opacity="0.9" />
        <rect x="144" y="20" width="22" height="18" fill="#222B3B" stroke="#2C364A" />
        <rect x="174" y="20" width="22" height="18" fill="#222B3B" stroke="#2C364A" />
        <rect x="204" y="20" width="22" height="18" fill="#222B3B" stroke="#2C364A" />
      </svg>
      <div class="tele-label" style="font-size:13px;color:#CFCB7B;">MEM CARD // BLOCO 01</div>
    </div>

    <!-- Área Segura Mobile + Todos os Dispositivos (1546x423 centralizada) -->
    <div class="safe-core">
      <div class="pin pin-tl"></div>
      <div class="pin pin-tr"></div>
      <div class="pin pin-bl"></div>
      <div class="pin pin-br"></div>

      <div class="mascot-slot">
        <img class="mascot-img" src="file://${MASCOT_SRC}" />
      </div>

      <div class="type-block">
        <div class="kicker-row">
          <div class="kicker-checker"></div>
          <span class="kicker-txt">ARQUIVO DOCUMENTAL • HARDWARE RETRÔ</span>
        </div>
        <div class="title-row">BEAR <span class="title-br">PIXEL</span></div>
        <div class="subtitle-row">ENGENHARIA DOS CONSOLES • CLÁSSICOS 8 A 64 BITS</div>
        <div class="console-bar">
          <span class="console-text">PS1  •  PS2  •  N64  •  SNES  •  GBA  •  MEGA DRIVE</span>
        </div>
      </div>
    </div>
  </div>
</body>
</html>`;

// Avatar 1000x1000 otimizado para recorte circular (até 36px-160px no YouTube)
// Mascote sem a barra de sombra de chão (evita vazamento fora do círculo) em escala pixel-perfect 19x.
function polarToCartesian(cx, cy, r, deg) {
  const rad = ((deg - 90) * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}
function describeArc(cx, cy, r, startDeg, endDeg) {
  const start = polarToCartesian(cx, cy, r, endDeg);
  const end = polarToCartesian(cx, cy, r, startDeg);
  const largeArc = endDeg - startDeg <= 180 ? '0' : '1';
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 0 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
}

// Extrai os 50x42 pixels lógicos do urso (linhas 0..419 de 500x500, sem layer_sombra)
// e reescala via nearest-neighbor para 19px exatos por pixel lógico (950x798).
const cleanMascotAvatarPath = `${QA_DIR}/bear_mascot_clean_19x.png`;
await sharp(MASCOT_SRC)
  .extract({ left: 0, top: 0, width: 500, height: 420 })
  .resize(50, 42, { kernel: 'nearest' })
  .resize(950, 798, { kernel: 'nearest' })
  .png()
  .toFile(cleanMascotAvatarPath);

// Em 50x42, o urso ocupa x=[12..44), y=[14..42). Eixo do rosto/nariz = gx 24.5, centro vertical = gy 28.0.
// headAxisX=488 e centerY=500 equilibram distância radial da orelha esq (364px) e ponta do boné (361px) dentro de r=442!
const avatarMascotLeft = Math.round(488 - 24.5 * 19); // 23
const avatarMascotTop = Math.round(500 - 28.0 * 19);  // -32

const avatarHtml = `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1000px;
  height: 1000px;
  overflow: hidden;
  background: #090C11;
  position: relative;
}
.bg-depth {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(circle at 50% 50%, #232D40 0%, #141923 48%, #090C11 90%);
}
.grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(44, 54, 74, 0.36) 2px, transparent 2px),
    linear-gradient(to bottom, rgba(44, 54, 74, 0.36) 2px, transparent 2px);
  background-size: 50px 50px;
  mask-image: radial-gradient(circle at 50% 50%, rgba(0,0,0,0.88) 32%, rgba(0,0,0,0.12) 92%);
  -webkit-mask-image: radial-gradient(circle at 50% 50%, rgba(0,0,0,0.88) 32%, rgba(0,0,0,0.12) 92%);
}
.orange-halo {
  position: absolute;
  left: 500px;
  top: 500px;
  width: 700px;
  height: 700px;
  transform: translate(-50%, -50%);
  background: radial-gradient(
    circle,
    rgba(232, 111, 36, 0.34) 0%,
    rgba(207, 203, 123, 0.14) 36%,
    rgba(232, 111, 36, 0.0) 68%
  );
  pointer-events: none;
}
.hud-ring {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.mascot {
  position: absolute;
  width: 950px;
  height: 798px;
  left: ${avatarMascotLeft}px;
  top: ${avatarMascotTop}px;
  image-rendering: pixelated;
  filter: drop-shadow(0 8px 14px rgba(0, 0, 0, 0.55));
}
</style>
</head>
<body>
  <div class="bg-depth"></div>
  <div class="grid"></div>
  <div class="orange-halo"></div>

  <svg class="hud-ring" width="1000" height="1000" viewBox="0 0 1000 1000">
    <!-- Anéis concêntricos simétricos dentro da margem segura do recorte circular (r=462 << 500) -->
    <circle cx="500" cy="500" r="462" stroke="#E86F24" stroke-width="11" fill="none" opacity="0.95" />
    <circle cx="500" cy="500" r="442" stroke="#2C364A" stroke-width="3" fill="none" />
    <!-- Arcos fósforo creme rigorosamente simétricos em 12h e 6h -->
    <path d="${describeArc(500, 500, 442, -26, 26)}" stroke="#CFCB7B" stroke-width="5" stroke-linecap="butt" fill="none" opacity="0.9" />
    <path d="${describeArc(500, 500, 442, 154, 206)}" stroke="#CFCB7B" stroke-width="5" stroke-linecap="butt" fill="none" opacity="0.9" />
  </svg>

  <img class="mascot" src="file://${cleanMascotAvatarPath}" />
</body>
</html>`;

const bannerHtmlPath = `${QA_DIR}/banner.html`;
const avatarHtmlPath = `${QA_DIR}/avatar.html`;
fs.writeFileSync(bannerHtmlPath, bannerHtml);
fs.writeFileSync(avatarHtmlPath, avatarHtml);

const browser = await puppeteer.launch({
  executablePath: CHROME_BIN,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files'],
});

try {
  // 1. Render Banner 2560x1440
  const bp = await browser.newPage();
  await bp.setViewport({ width: 2560, height: 1440, deviceScaleFactor: 1 });
  await bp.goto(`file://${bannerHtmlPath}`, { waitUntil: 'networkidle0' });
  await bp.evaluate(() => document.fonts.ready);
  const rawBanner = await bp.screenshot({ type: 'png' });
  const bannerBuf = await sharp(rawBanner).removeAlpha().png({ palette: false, compressionLevel: 9 }).toBuffer();
  const outBanner = `${OUT_DIR}/banner_youtube_v2_2560x1440.png`;
  fs.writeFileSync(outBanner, bannerBuf);
  await bp.close();

  // Extract Desktop Strip (2560x423) & Mobile Center Safe Core (1546x423) for visual QA
  await sharp(bannerBuf).extract({ left: 0, top: 508, width: 2560, height: 423 }).png().toFile(`${QA_DIR}/banner_desktop_crop.png`);
  await sharp(bannerBuf).extract({ left: 507, top: 508, width: 1546, height: 423 }).png().toFile(`${QA_DIR}/banner_mobile_crop.png`);

  // 2. Render Avatar 1000x1000
  const ap = await browser.newPage();
  await ap.setViewport({ width: 1000, height: 1000, deviceScaleFactor: 1 });
  await ap.goto(`file://${avatarHtmlPath}`, { waitUntil: 'networkidle0' });
  const rawAvatar = await ap.screenshot({ type: 'png' });
  const avatarBuf = await sharp(rawAvatar).removeAlpha().png({ palette: false, compressionLevel: 9 }).toBuffer();
  const outAvatar = `${OUT_DIR}/avatar_youtube_v2_1000x1000.png`;
  fs.writeFileSync(outAvatar, avatarBuf);
  await ap.close();

  // 3. Render Circular Avatar QA sheet simulating YouTube sizes (240px, 160px, 88px, 44px on dark & light BG)
  const circleSvg = Buffer.from('<svg width="1000" height="1000"><circle cx="500" cy="500" r="500" fill="#fff"/></svg>');
  const circ1000 = await sharp(avatarBuf).ensureAlpha().composite([{ input: circleSvg, blend: 'dest-in' }]).png().toBuffer();
  const c240 = await sharp(circ1000).resize(240, 240).png().toBuffer();
  const c120 = await sharp(circ1000).resize(120, 120).png().toBuffer();
  const c64 = await sharp(circ1000).resize(64, 64).png().toBuffer();
  await sharp({ create: { width: 640, height: 300, channels: 3, background: { r: 15, g: 15, b: 15 } } })
    .composite([
      { input: c240, left: 30, top: 30 },
      { input: c120, left: 310, top: 90 },
      { input: c64, left: 470, top: 118 },
    ])
    .png()
    .toFile(`${QA_DIR}/avatar_circle_qa.png`);

  console.log('banner_youtube_v2_2560x1440.png', `${(bannerBuf.length / 1024).toFixed(1)} KB`);
  console.log('avatar_youtube_v2_1000x1000.png', `${(avatarBuf.length / 1024).toFixed(1)} KB`);
} finally {
  await browser.close();
}
