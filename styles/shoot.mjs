// shoot.mjs <outDir> <projectDir...>: open each design's index.html?t=… in real Chrome (sandboxed) at 1920×1080
// and save one still per time, plus any console errors. Times are the scene's beats.
import { chromium } from '/home/hallelx2/dev/design-harness/tools/node_modules/playwright/index.mjs';
import fs from 'node:fs';
import path from 'node:path';

const [out, ...dirs] = process.argv.slice(2);
const TIMES = [0.5, 2.5, 5.0, 7.5, 9.6];
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome', chromiumSandbox: true });
const report = {};
for (const dir of dirs) {
  const name = path.basename(dir).replace(/^speaker-stage-/, '');
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  for (const t of TIMES) {
    await page.goto(`http://127.0.0.1:8765/${path.basename(dir)}/index.html?t=${t}`, { waitUntil: 'load' });
    await page.waitForFunction(() => {
      const v = document.querySelector('video');
      return !v || (v.readyState >= 2 && !v.seeking);
    }, null, { timeout: 15000 }).catch(() => errors.push(`t=${t}: video never settled`));
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${name}-${String(t).replace('.', '_')}.png` });
  }
  report[name] = [...new Set(errors)].slice(0, 6);
  await page.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
