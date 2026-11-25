// usage: node cdp.mjs URL STEPS_JSON [--w 1280 --h 720 --port 9333 --mobile]
// steps: [{"waitReady":120000},{"eval":"js"},{"waitFrames":5},{"sleep":1000},{"shot":"/path.png"}]
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const args = process.argv.slice(2);
const url = args[0];
const steps = JSON.parse(args[1]);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const W = +opt('w', 1280), H = +opt('h', 720), port = +opt('port', 9333), mobile = args.includes('--mobile');
const prof = fs.mkdtempSync(path.join(process.env.TMPDIR || os.tmpdir(), 'cdp-'));
const chrome = spawn('/usr/bin/google-chrome', ['--headless=new', '--no-sandbox', ...(process.env.GPU ? ['--use-gl=angle','--use-angle=gl-egl','--ignore-gpu-blocklist','--enable-gpu'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']),
  `--window-size=${W},${H}`, `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, id = 0; const pend = new Map(); const logs = [];
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pend.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300)); return r.result.value; };
try {
  let list;
  for (let k = 0; k < 50; k++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (list.length) break; } catch {} await sleep(200); }
  const page = list.find((t) => t.type === 'page');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pend.has(d.id)) { const p = pend.get(d.id); pend.delete(d.id); d.error ? p.rej(new Error(JSON.stringify(d.error))) : p.res(d.result); }
    else if (d.method === 'Runtime.consoleAPICalled') { const t = d.params.type; if (t === 'error' || t === 'warning' || t === 'assert') logs.push(`console.${t}: ` + d.params.args.map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 400)); }
    else if (d.method === 'Runtime.exceptionThrown') logs.push('Uncaught: ' + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text).slice(0, 500));
    else if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') logs.push('log.error: ' + d.params.entry.text.slice(0, 300) + ' ' + (d.params.entry.url || ''));
  };
  await send('Runtime.enable'); await send('Log.enable'); await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: mobile ? 2 : 1, mobile });
  if (mobile) await send('Emulation.setTouchEmulationEnabled', { enabled: true });
  const t0 = Date.now();
  await send('Page.navigate', { url });
  for (const s of steps) {
    if (s.waitReady) {
      const dead = Date.now() + s.waitReady; let ok = false;
      while (Date.now() < dead) { if (await ev('!!(window.__fsd && window.__fsd.ready)').catch(() => false)) { ok = true; break; } await sleep(400); }
      console.log(ok ? `ready after ${((Date.now() - t0) / 1000).toFixed(1)} s` : 'NOT ready (timeout)');
    } else if (s.eval) { console.log('eval:', JSON.stringify(await ev(s.eval))); }
    else if (s.waitFrames) { const f0 = await ev('window.__fsd.frames'); const dead = Date.now() + (s.timeout || 60000); while (Date.now() < dead && (await ev('window.__fsd.frames')) < f0 + s.waitFrames) await sleep(300); console.log('frames', f0, '->', await ev('window.__fsd.frames')); }
    else if (s.waitEval) { const dead = Date.now() + (s.timeout || 120000); let ok = false; while (Date.now() < dead) { if (await ev(s.waitEval).catch(() => false)) { ok = true; break; } await sleep(500); } console.log('waitEval', ok, ((Date.now() - t0) / 1000).toFixed(1) + ' s'); }
    else if (s.sleep) await sleep(s.sleep);
    else if (s.shot) { const r = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(s.shot, Buffer.from(r.data, 'base64')); console.log('shot', s.shot); }
  }
  console.log('errors:', logs.length ? '\n' + logs.join('\n') : 'none');
} catch (e) { console.log('script error', e.message); }
finally { try { ws && ws.close(); } catch {} chrome.kill('SIGKILL'); fs.rmSync(prof, { recursive: true, force: true }); process.exit(0); }
