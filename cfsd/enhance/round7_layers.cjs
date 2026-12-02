// Inspect D's combined static and current-object maps using E's real sync UI and readPixels.
const {chromium}=require("playwright");
const fs=require("node:fs/promises");
const path=require("node:path");
const {createHash}=require("node:crypto");
const assert=require("node:assert/strict");
const [url,lockPath,out]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");

async function run(){
  const state=await (await fetch(url+"/live.json")).json();
  const scene=state.scene, replay=scene.sensor_replay;
  const lock=JSON.parse(await fs.readFile(lockPath));
  assert.equal(scene.scene_id,lock.scene);
  const selected=[scene.snapshots[0],scene.snapshots[Math.floor(scene.snapshots.length/2)],scene.snapshots.at(-1)];
  const inputs=Object.values(lock.layers);
  const ticks=selected.map(s=>replay.ticks.find(t=>t.cutoff_ns===s.cutoff.ns&&t.geometry_id===s.snapshot_id));
  const pose={basis:"world_flu",eye:lock.eye_world_flu,target:lock.target_world_flu};
  await fs.mkdir(out);
  const browser=await chromium.launch({executablePath:process.env.DIY_CHROMIUM||"/usr/bin/chromium",
    args:["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  const rows=[];
  try{
    for(const first of [0,1,2,null]){
      const context=await browser.newContext({viewport:{width:900,height:640}});
      const page=await context.newPage();
      const loads=new Map(),pending=[];
      let visible=[first??0];
      page.on("response",res=>{
        const p=new URL(res.url()).pathname;
        if(p.endsWith(".spz")&&res.ok())pending.push(res.body().then(b=>loads.set(p,sha(b))));
      });
      await page.route("**/live.json",route=>{
        const i=visible.at(-1);
        const originals=Object.fromEntries(visible.map(j=>{
          const key=ticks[j].originals[replay.primary_camera_id];return [key,replay.originals[key]];
        }));
        return route.fulfill({json:{...state,revision:i+1,sequence:i,cutoff_ns:selected[i].cutoff.ns,
          final_snapshot_id:i===2?selected[i].snapshot_id:null,scene:{...scene,snapshots:visible.map(j=>selected[j]),
          sensor_replay:{...replay,ticks:visible.map(j=>ticks[j]),originals}}}});
      });
      await page.addInitScript(([w,h])=>{if(window===top)document.addEventListener("DOMContentLoaded",()=>{
        Object.assign(document.querySelector("#geometry").style,{width:w+"px",height:h+"px",maxHeight:"none"});
      });},lock.canvas);
      await page.goto(url+"/sync?live=1&quiet=1&renderer=resident&anchor=vehicle&dpr=1");
      async function take(i,label){
        const s=selected[i], expected=inputs[i];
        await page.waitForFunction(id=>window.diySyncReplay?.inspect().current?.geometry_id===id &&
          document.querySelector("#geometry iframe.active")?.contentWindow?.diyObserverBridge?.info().snapshot===id,
          s.snapshot_id,{timeout:90000});
        const frame=page.frameLocator("#geometry iframe.active");
        const row=await frame.locator("canvas").first().evaluate(async (_,p)=>{
          const audit=await diyObserverBridge.auditSideView(p);
          const dynamic=audit.mounted.find(m=>m.layer==="dynamic");
          const entry=dynamic && window.__fsd.spark.display.mapping.find(m=>m.node.uuid===dynamic.uuid);
          const payload=entry?.node.extSplats;
          let activeObjects=0;
          if(payload)for(let n=0;n<payload.numSplats;n++)if(payload.getSplat(n).opacity>0)activeObjects++;
          return {...audit,activeObjects};
        },pose);
        const {image,background,...info}=row;
        await Promise.all(pending);
        assert.match(info.renderer,/swiftshader/i);
        assert.deepEqual([info.width,info.height],lock.canvas);
        const base="/bundles/"+s.bundle+"/";
        assert.equal(loads.get(base+"static.spz"),expected.static_sha);
        assert.equal(info.renderers.length,1);
        const active=await page.locator("#geometry iframe.active").count();
        assert.equal(active,1);
        const mapped={};
        for(const mesh of info.mounted){
          assert(!(mesh.layer in mapped),"duplicate mounted "+mesh.layer);
          mapped[mesh.layer]=info.mapping.find(m=>m.uuid===mesh.uuid)?.count??0;
        }
        assert.equal(mapped.static,expected.static_count);
        assert.equal(info.activeObjects,expected.object_count);
        if(expected.object_count)assert.equal(loads.get(base+"objects/f00000.spz"),expected.object_sha);
        const png=Buffer.from(image,"base64"), bg=Buffer.from(background,"base64");
        await fs.writeFile(path.join(out,label+".png"),png);
        const current=await page.evaluate(()=>diySyncReplay.inspect().current);
        assert.equal(current.frame_id,ticks[i].originals[replay.primary_camera_id]);
        rows.push({label,input:i,current,active,mapped,loads:Object.fromEntries(loads),...info,png_sha256:sha(png),spark_off_png_sha256:sha(bg)});
        await fs.writeFile(path.join(out,"audit.json"),JSON.stringify({pose,rows},null,2)+"\n");
      }
      if(first!==null)await take(first,"single-"+first);
      else{
        for(const i of [0,1,2]){if(i)visible.push(i);await take(i,"switch-"+i);}
        await page.locator("#timeline").evaluate(slider=>{slider.value="1";slider.dispatchEvent(new Event("input"));});
        await take(1,"history-1");
        await page.locator("#live-mode").click();
        await take(2,"resume-2");
        assert((await page.evaluate(()=>diySyncReplay.events().map(e=>e.type))).includes("live_resumed"));
      }
      await context.close();
    }
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
