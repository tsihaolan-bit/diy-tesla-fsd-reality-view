// Exercise the pinned E viewer, using actual published SPZ responses and software WebGL.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { PNG } = require("pngjs");
const { chromium } = require("playwright");
const [url, out, lockFile] = process.argv.slice(2);
const pose = {eye: [1, 12, 54], target: [1, 0, 0]};
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

async function run() {
  await fs.mkdir(out, {recursive: false});
  const lock = lockFile ? JSON.parse(await fs.readFile(lockFile,"utf8")) : null;
  const state = await (await fetch(new URL("/live.json", url))).json();
  const scene = state.scene, snaps = scene.snapshots;
  const targets = [snaps[0], snaps[Math.floor(snaps.length/2)], snaps.at(-1)];
  const browser = await chromium.launch({executablePath:"/usr/bin/chromium", headless:true,
    args:["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
  const records = [];
  try {
    for (const scenario of ["single","switch"]) {
      const context = await browser.newContext({viewport:{width:1000,height:680},deviceScaleFactor:1});
      const page = await context.newPage();
      page.setDefaultTimeout(90000);
      if (lock) await page.addInitScript(([w,h])=>{
        if (window===top) document.addEventListener("DOMContentLoaded",()=>{
          Object.assign(document.querySelector("#geometry").style,{width:w+"px",height:h+"px",maxHeight:"none"});
        });
      },lock.canvas);
      const fetched = new Map(), pending = [];
      page.on("response", res => {
        if (/\/bundles\/\d+\/static.spz$/.test(res.url()) && res.ok()) {
          pending.push(res.body().then(bytes => fetched.set(new URL(res.url()).pathname, sha(bytes))));
        }
      });
      let published = scenario === "single" ? targets[2] : targets[0], revision = 1;
      await page.route("**/live.json", route => {
        const ticks = scene.sensor_replay.ticks.filter(t => BigInt(t.cutoff_ns) <= BigInt(published.cutoff.ns) && (scenario !== "single" || t.geometry_id === published.snapshot_id));
        return route.fulfill({json:{...state,revision,sequence:revision,cutoff_ns:published.cutoff.ns,
          final_snapshot_id:published === targets[2] ? published.snapshot_id : null,
          scene:{...scene,snapshots:scenario === "single" ? [published] : snaps.slice(0,snaps.indexOf(published)+1),sensor_replay:{...scene.sensor_replay,ticks}}}});
      });
      async function capture(snap, name) {
        await page.waitForFunction(id => document.querySelector("#geometry iframe.active")?.contentWindow
          ?.diyObserverBridge?.info().snapshot === id && window.diySyncReplay?.inspect().current?.geometry_id === id,
          snap.snapshot_id);
        const frame = page.locator("#geometry iframe.active").contentFrame();
        const canvas = frame.locator("#gl");
        let result,image;
        if (lock) {
          // Read through E's official renderer hook, including mounted meshes and camera matrices.
          const audit = await canvas.evaluate(async (_canvas,req) =>
            window.diyObserverBridge.auditSideView({basis:"world_flu",eye:req.eye_world_flu,target:req.target_world_flu}), lock);
          const {image:rgb,background,...evidence}=audit;
          image = Buffer.from(rgb,"base64");
          const off=PNG.sync.read(Buffer.from(background,"base64")).data, on=PNG.sync.read(image).data;
          let pixels=0;
          for(let j=0;j<on.length;j+=4) if([0,1,2].some(c=>Math.abs(on[j+c]-off[j+c])>1)) pixels++;
          assert.ok(pixels>0);
          assert.deepEqual([audit.width,audit.height],lock.canvas);
          assert.equal(audit.renderers.length,1);
          assert.equal(audit.mounted.filter(m=>m.layer==="static").length,1);
          assert.equal(audit.snapshot,snap.snapshot_id);
          result={...evidence,side_contrast_pixels:pixels};
        } else {
        result = await canvas.evaluate(async (can,pose) => {
          const b = window.diyObserverBridge;
          b.setRendering(true);
          b.retainCameraPose("side",pose);
          const deadline = performance.now()+30000;
          do {
            await new Promise(r => setTimeout(r,350));
            if (b.info().activeSplats > 0) break;
            b.retainCameraPose("side",pose);
          } while (performance.now() < deadline);
          await new Promise(r => setTimeout(r,350));
          return {info:b.info(), pose:b.localCameraPose(), wh:[can.width,can.height]};
        },pose);
        assert.equal(result.info.snapshot,snap.snapshot_id);
        assert.ok(result.info.activeSplats > 0);
        // Count canvas pixels distinguishable from sky at the same screen row.
        // Take the compositor screenshot independently of E's asynchronous PBO probe.
        let support=0;
        for(let attempt=0; attempt<12; attempt++) {
          image = await canvas.screenshot();
          const {width,height,data} = PNG.sync.read(image);
          support=0;
          for(let y=0; y<height; y++) {
            const left=4*(y*width);
            for(let x=0; x<width; x++) {
              const k=left+4*x;
              if(Math.max(...[0,1,2].map(c=>Math.abs(data[k+c]-data[left+c])))>16) support++;
            }
          }
          if(support>150) break;
          await page.waitForTimeout(200);
        }
        assert.ok(support>150, "no visible side geometry in canvas");
        result.side_contrast_pixels = support;
        }
        await fs.writeFile(path.join(out,name+".png"), image);
        await Promise.all(pending);
        const current = await page.evaluate(() => window.diySyncReplay.inspect().current);
        const expectedPath = "/bundles/"+snap.bundle+"/static.spz";
        assert.ok(fetched.has(expectedPath));
        if (lock && !snap.snapshot_id.includes("-current-vehicle@")) {
          const key = "s"+String(snaps.indexOf(snap)*5).padStart(5,"0");
          assert.equal(fetched.get(expectedPath),lock.snapshots[key]);
        }
        records.push({name,snapshot:snap.snapshot_id,frame:current.frame_id,source_clock:current.cutoff_ns,
          spz_sha256:fetched.get(expectedPath),fetched_static:Object.fromEntries(fetched),
          active_iframes:await page.locator("#geometry iframe.active").count(),
          screenshot_sha256:sha(image),...result});
        await fs.writeFile(path.join(out,"browser.json"),JSON.stringify(records,null,2)+"\n");
      }
      await page.goto(new URL("/sync?live=1&quiet=1&anchor=vehicle&renderer=bundle&dpr="+(lock?"1":".55"),url).href);
      if (scenario === "single") {
        await capture(targets[2],"single-last");
        assert.equal(fetched.size,1);
      } else {
        await capture(targets[0],"switch-first");
        published=targets[1]; revision++;
        await capture(targets[1],"switch-middle");
        published=targets[2]; revision++;
        await capture(targets[2],"switch-last");
        const index = scene.sensor_replay.ticks.findIndex(t=>t.geometry_id===targets[1].snapshot_id);
        await page.locator("#timeline").evaluate((el,i)=>{el.value=String(i);el.dispatchEvent(new Event("input"));},index);
        await capture(targets[1],"history-middle");
        await page.locator("#live-mode").click();
        await capture(targets[2],"resumed-last");
      }
      await context.close();
    }
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
