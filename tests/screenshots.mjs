// Usage: node tests/screenshots.mjs <outdir> [baseUrl]
// Drives headless Chrome over CDP; writes <page>-<width>-<theme>.png and prints horizontal-scroll results.
import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const out = process.argv[2];
const base = process.argv[3] || "http://127.0.0.1:8080";
if (!out) {
  console.error("usage: node tests/screenshots.mjs <outdir> [baseUrl]");
  process.exit(2);
}
mkdirSync(out, { recursive: true });
const PORT = 9333;
const pages = { home: "/", publications: "/publications/", software: "/software/", cv: "/cv/" };
const widths = [1300, 390];
const themes = ["light", "dark"];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const chrome = spawn(
  "google-chrome-stable",
  [
    "--headless=new",
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${mkdtempSync(join(tmpdir(), "shots-"))}`,
    "--no-sandbox",
    "--hide-scrollbars=false",
  ],
  { stdio: "ignore" }
);

let ws,
  id = 0;
const pending = new Map();
function send(method, params = {}, sessionId) {
  return new Promise((res, rej) => {
    const i = ++id;
    pending.set(i, { res, rej });
    ws.send(JSON.stringify({ id: i, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
}
async function connect() {
  for (let n = 0; n < 50; n++) {
    try {
      const j = await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json();
      return j.webSocketDebuggerUrl;
    } catch {
      await sleep(200);
    }
  }
  throw new Error("chrome did not start");
}
const ev = async (s, expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }, s)).result.value;

try {
  ws = new WebSocket(await connect());
  await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    const p = pending.get(d.id);
    if (p) {
      pending.delete(d.id);
      d.error ? p.rej(new Error(d.error.message)) : p.res(d.result);
    }
  };
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId: s } = await send("Target.attachToTarget", { targetId, flatten: true });
  await send("Page.enable", {}, s);

  async function load(url) {
    await send("Page.navigate", { url }, s);
    await sleep(1500);
    for (let n = 0; n < 40 && (await ev(s, "document.readyState")) !== "complete"; n++) await sleep(250);
    await sleep(800);
  }
  const shot = async (file, clip) => {
    const r = await send(
      "Page.captureScreenshot",
      { format: "png", captureBeyondViewport: !clip, ...(clip ? { clip: { ...clip, scale: 1 } } : {}) },
      s
    );
    writeFileSync(file, Buffer.from(r.data, "base64"));
    return r.data;
  };

  const results = [];
  for (const width of widths) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 }, s);
    for (const theme of themes) {
      await load(base + "/");
      await ev(s, theme === "dark" ? "localStorage.setItem('theme','dark')" : "localStorage.removeItem('theme')");
      for (const [name, path] of Object.entries(pages)) {
        await load(base + path);
        const dt = await ev(s, "document.documentElement.getAttribute('data-theme')");
        const m = await ev(s, "JSON.stringify({sw: document.documentElement.scrollWidth, iw: window.innerWidth})");
        const { sw, iw } = JSON.parse(m);
        results.push({ name, width, theme, dataTheme: dt, sw, iw, ok: sw <= iw });
        await shot(join(out, `${name}-${width}-${theme}.png`));
      }
    }
  }

  // Animation check on home at 1300, light.
  await send("Emulation.setDeviceMetricsOverride", { width: 1300, height: 900, deviceScaleFactor: 1, mobile: false }, s);
  await ev(s, "localStorage.removeItem('theme')");
  await load(base + "/");
  const rects = JSON.parse(
    await ev(
      s,
      "JSON.stringify([...document.querySelectorAll('.strip-tile')].map(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y+scrollY,width:r.width,height:r.height}}))"
    )
  );
  const A = [],
    B = [];
  for (let i = 0; i < rects.length; i++) A.push(await shot(join(out, `anim-tile${i + 1}-a.png`), rects[i]));
  await sleep(3000);
  for (let i = 0; i < rects.length; i++) B.push(await shot(join(out, `anim-tile${i + 1}-b.png`), rects[i]));
  const anim = A.map((a, i) => ({ tile: i + 1, changed: a !== B[i] }));

  console.log(JSON.stringify({ scroll: results, anim }, null, 1));
  console.log(results.every((r) => r.ok) ? "NO HORIZONTAL SCROLL" : "HORIZONTAL SCROLL DETECTED");
} finally {
  chrome.kill();
}
process.exit(0);
