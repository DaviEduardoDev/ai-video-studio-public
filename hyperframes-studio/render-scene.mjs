#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const [, , compArg, outArg, ...restArgs] = process.argv;

if (!compArg || !outArg) {
  console.error(
    'Uso: node render-scene.mjs <compositions/nome> <caminho-saida.(mp4|webm|mov)> [opções extras do hyperframes render]'
  );
  process.exit(1);
}

const compDir = path.resolve(__dirname, compArg);
const outFile = path.resolve(__dirname, outArg);
mkdirSync(path.dirname(outFile), { recursive: true });

const ext = path.extname(outFile).toLowerCase().replace('.', '');
const format = ['webm', 'mov', 'gif'].includes(ext) ? ext : 'mp4';

const hyperframesBin = path.resolve(__dirname, 'node_modules', '.bin', 'hyperframes');
const args = [
  'render',
  compDir,
  '--format',
  format,
  '--fps',
  '30',
  '--quality',
  'delivery',
  '-o',
  outFile,
  ...restArgs,
];

console.log(`[hyperframes-studio] Renderizando ${path.relative(__dirname, compDir)} -> ${outFile}`);
const res = spawnSync(hyperframesBin, args, { stdio: 'inherit' });
process.exit(res.status ?? 1);
