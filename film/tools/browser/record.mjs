// record.mjs <url> <out.webm|mp4> [steps.json]: drive real Chrome through a demo and record it at 1920x1080.
//
// Steps are a JSON list run in order; each waits for the page to settle. Times are seconds.
//   {"wait": 1.5}                              hold
//   {"click": "text=Run"}                      click a selector (the pointer glides there first)
//   {"type": "#prompt", "text": "hello", "delay": 0.05}   type like a person
//   {"press": "Enter"}                         a key
//   {"scroll": 600}                            scroll by pixels, smoothly
//   {"goto": "https://..."}                    another page
// With no steps file the page is held for 6 s.
//
// Chrome runs sandboxed with a throwaway profile; nothing from your own browser is used.
import { chromium } from 'playwright';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const [url, out, stepsFile] = process.argv.slice(2);
if (!url || !out) { console.error('usage: record.mjs <url> <out> [steps.json]'); process.exit(2); }
const steps = stepsFile ? JSON.parse(fs.readFileSync(stepsFile, 'utf8')) : [{ wait: 6 }];
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'axel-rec-'));
const size = { width: 1920, height: 1080 };

const browser = await chromium.launch({
  channel: 'chrome',
  chromiumSandbox: !(process.env.CLAUDE_CODE_REMOTE === 'true' && process.getuid?.() === 0),
});
const context = await browser.newContext({ viewport: size, deviceScaleFactor: 1, recordVideo: { dir, size } });
const page = await context.newPage();
// A visible pointer: headless recordings have none, and a demo without one is hard to follow.
await context.addInitScript(() => {
  addEventListener('DOMContentLoaded', () => {
    const p = document.createElement('div');
    p.id = '__axel_pointer';
    Object.assign(p.style, { position: 'fixed', left: '0', top: '0', width: '22px', height: '22px', zIndex: 2147483647,
      pointerEvents: 'none', borderRadius: '50%', background: 'rgba(20,20,20,.85)', border: '3px solid #fff',
      boxShadow: '0 2px 8px rgba(0,0,0,.35)', transform: 'translate(-50%,-50%)', transition: 'scale .12s' });
    document.body.appendChild(p);
    addEventListener('mousemove', (e) => { p.style.left = e.clientX + 'px'; p.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', () => { p.style.scale = '.75'; }, true);
    addEventListener('mouseup', () => { p.style.scale = '1'; }, true);
  });
});
await page.goto(url, { waitUntil: 'networkidle' });
let at = { x: size.width / 2, y: size.height / 2 };
const glide = async (x, y) => {
  // Ease in and out over ~0.6 s, like a hand on a trackpad.
  const n = 36;
  for (let i = 1; i <= n; i++) {
    const k = i / n, e = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
    await page.mouse.move(at.x + (x - at.x) * e, at.y + (y - at.y) * e);
    await page.waitForTimeout(16);
  }
  at = { x, y };
};
for (const s of steps) {
  if (s.wait) await page.waitForTimeout(s.wait * 1000);
  if (s.goto) await page.goto(s.goto, { waitUntil: 'networkidle' });
  if (s.click || s.type) {
    const box = await page.locator(s.click || s.type).first().boundingBox();
    if (box) await glide(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down(); await page.waitForTimeout(80); await page.mouse.up();
  }
  if (s.type) await page.keyboard.type(s.text ?? '', { delay: (s.delay ?? 0.05) * 1000 });
  if (s.press) await page.keyboard.press(s.press);
  if (s.scroll) {
    for (let i = 0; i < 30; i++) { await page.mouse.wheel(0, s.scroll / 30); await page.waitForTimeout(16); }
  }
  await page.waitForTimeout(250);
}
await page.waitForTimeout(600);
const video = page.video();
await context.close();
await browser.close();
const src = await video.path();
execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', src, '-an', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', out]);
fs.rmSync(dir, { recursive: true, force: true });
console.error(`recorded ${url} -> ${out}`);
