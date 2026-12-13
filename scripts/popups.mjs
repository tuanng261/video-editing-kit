// popups.mjs TIMED.json OUT_FOLDER
// Draws every on-camera graphic as a row of see-through pictures, one per video frame, and writes fit.json
// (did each block fit beside the person at a readable size, and where it sits).
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
async function playwright() {
  try { return await import('playwright'); } catch {}
  for (const base of [process.env.THK_NODE_MODULES, path.join(here, '..', 'node_modules')].filter(Boolean)) {
    try { return createRequire(path.join(base, 'x.js'))('playwright'); } catch {}
  }
  console.error("Playwright is not installed. In the skill's folder run: npm install && npx playwright install chromium");
  process.exit(2);
}

const [timedPath, outDir] = process.argv.slice(2);
const T = JSON.parse(fs.readFileSync(timedPath, 'utf8'));
const { chromium } = await playwright();
const browser = await chromium.launch();
const fit = [];
for (const [i, cue] of T.cues.entries()) {
  const page = await browser.newPage({ viewport: { width: T.W, height: T.H }, deviceScaleFactor: 1 });
  await page.goto(pathToFileURL(path.join(here, 'popups.html')).href);
  const style = { ...T.style, font_url: T.style.font_file ? pathToFileURL(T.style.font_file).href : '' };
  const res = await page.evaluate(s => window.setup(s), { W: T.W, H: T.H, style, cue, minPx: T.minPx, margin: T.margin });
  const dir = path.join(outDir, `cue_${String(i).padStart(2, '0')}`);
  fs.mkdirSync(dir, { recursive: true });
  const n = Math.round((cue.end - cue.start) * T.fps);
  for (let f = 0; f < n; f++) {
    await page.evaluate(t => window.seek(t), f / T.fps);
    await page.screenshot({ path: path.join(dir, String(f).padStart(5, '0') + '.png'), omitBackground: true });
  }
  fit.push({ cue: i, frames: n, dir, ...res });
  await page.close();
}
await browser.close();
fs.writeFileSync(path.join(outDir, 'fit.json'), JSON.stringify(fit, null, 1));
console.log(JSON.stringify({ cues: fit.length, not_fitting: fit.filter(f => !f.ok).length }));
