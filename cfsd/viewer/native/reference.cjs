// Capture the original author's renderer without patching its source.
const fs = require('node:fs/promises');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const { chromium } = require('playwright');

const [upstream, scene, pack, output, vendor] = process.argv.slice(2);
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const viewerHash = 'b104cb468ba03c43f84198bccd08ed73796d68791352d127a86b392bb73dbe50';
const types = { '.html':'text/html', '.js':'text/javascript', '.json':'application/json', '.wasm':'application/wasm',
                '.jpg':'image/jpeg', '.png':'image/png' };
async function read(root, name) {
  const file = path.resolve(root, name);
  if (!file.startsWith(path.resolve(root) + path.sep)) throw new Error('path outside fixture');
  return fs.readFile(file);
}
async function run() {
  if (!output) throw new Error('usage: node reference.cjs UPSTREAM SCENE PACK NEW_OUTPUT [THREE_SPARK_VENDOR]');
  const html = await read(upstream, 'viewer/viewer3d.html');
  if (hash(html) !== viewerHash) throw new Error('author viewer hash differs');
  const replay = JSON.parse(await read(pack, 'replay.json'));
  for (const item of [{source:'timeline.json', sha256:replay.timelineSHA256}, ...replay.assets]) {
    if (hash(await read(scene, item.source)) !== item.sha256) throw new Error('pack / scene mismatch: ' + item.source);
  }
  const server = http.createServer(async (req, res) => {
    try {
      const url = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
      let bytes;
      if (url === '/viewer3d.html') bytes = html;
      else if (url.startsWith('/scene/')) bytes = await read(scene, url.slice(7));
      else if (url.startsWith('/assets/')) bytes = await read(upstream, url.slice(1));
      else throw new Error('no route');
      res.writeHead(200, {'Content-Type':types[path.extname(url)] || 'application/octet-stream'}).end(bytes);
    } catch { res.writeHead(404).end(); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    await fs.mkdir(output);
    browser = await chromium.launch({executablePath:process.env.DIY_CHROMIUM || undefined,
      args:['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
    const report = [];
    for (const anchor of replay.anchors) {
      const page = await browser.newPage({viewport:{width:1280, height:720}, deviceScaleFactor:1});
      if (vendor) await page.route('https://cdn.jsdelivr.net/npm/**', async route => {
        const name = new URL(route.request().url()).pathname.slice('/npm/'.length)
          .replace(/^three@0\.180\.0\//, 'three/').replace(/^@sparkjsdev\/spark@2\.4\.0\//, '@sparkjsdev/spark/');
        try { await route.fulfill({body:await read(vendor, name), contentType:types[path.extname(name)] || 'application/octet-stream',
          headers:{'access-control-allow-origin':'*'}}); } catch { await route.abort(); }
      });
      const query = new URLSearchParams({d:'scene', t:String(anchor.time), view:anchor.view, play:'0', lite:'0', dpr:'1'});
      await page.goto('http://127.0.0.1:'+server.address().port+'/viewer3d.html?'+query);
      const hasObjects = replay.frames.find(f => f.view === anchor.view && f.exposure === anchor.exposure).objectPoints > 0;
      await page.waitForFunction(has => {
        const d = window.__fsd;
        const mapping = d?.spark?.display?.mapping || [];
        return d?.ready && d.carGlb && d.frames >= 10 && !d.spark.sorting && d.spark.activeSplats > 0 &&
          mapping.some(e => e.count === d.nStatic) && (!has || (d.objSwaps > 0 && mapping.filter(e => e.count > 0).length >= 2));
      }, hasObjects, {timeout:90000});
      const draw = await page.evaluate(async () => {
        const d = window.__fsd, spark = d.spark;
        const camera = await new Promise((resolve, reject) => {
          const previous = spark.onBeforeRender;
          const timer = setTimeout(() => { spark.onBeforeRender = previous; reject(new Error('draw camera timeout')); }, 15000);
          spark.onBeforeRender = function(...args) {
            const result = previous.apply(this, args);
            clearTimeout(timer);
            this.onBeforeRender = previous;
            const c = args[2];
            resolve({eye:c.position.toArray(), direction:c.getWorldDirection(c.position.clone()).toArray(),
                     fov:c.fov, clip:[c.near,c.far]});
            return result;
          };
        });
        return {camera, staticPoints:d.nStatic, activeSplats:spark.activeSplats, mappedCounts:spark.display.mapping.map(e=>e.count), objSwaps:d.objSwaps, errors:d.errors, egoGLB:d.carGlb};
      });
      if (draw.errors.length) throw new Error(JSON.stringify(draw.errors));
      const project = JSON.parse(await read(pack, anchor.project));
      const delta = project.camera.ctr.map((n,i) => n-project.camera.eye[i]);
      const unit = delta.map(n => n/Math.hypot(...delta));
      const max = (a,b) => Math.max(...a.map((n,i) => Math.abs(n-b[i])));
      const eyeError = max(draw.camera.eye, project.camera.eye), directionError = max(draw.camera.direction, unit);
      if (eyeError > 0.0001 || directionError > 1e-5 || draw.camera.fov !== project.camera.fov ||
          max(draw.camera.clip, project.camera.clip) > 1e-7) throw new Error('camera mismatch '+JSON.stringify({draw,eyeError,directionError}));
      const file = anchor.view+'.png';
      const bytes = await page.locator('#gl').screenshot({path:path.join(output,file), style:'body > :not(canvas) {visibility:hidden !important}'});
      report.push({view:anchor.view, viewer:viewerHash, scene:replay.timelineSHA256, static:replay.static.sha256,
                   project:anchor.projectSHA256, time:anchor.time, exposure:anchor.exposure, eyeError,directionError,
                   ...draw, file, sha256:hash(bytes)});
      await page.close();
    }
    await fs.writeFile(path.join(output,'capture.json'), JSON.stringify(report,null,2)+'\n');
  } finally {
    if (browser) await browser.close();
    server.close();
  }
}
run().catch(e => {console.error(e); process.exitCode=1;});
