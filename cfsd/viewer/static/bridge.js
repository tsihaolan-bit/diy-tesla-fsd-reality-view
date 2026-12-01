// This code is appended inside the pinned upstream module, which owns rendering and camera motion.
const preparingObjects = new Map();
const bridgeCacheLimit = 12;
let drawBudget = 0;
let lastDraw = -Infinity;

function requestDraw() {
  drawBudget = 5;
}

controls.addEventListener("change", requestDraw);
addEventListener("resize", requestDraw);

function observerFrame(now) {
  if (now - lastDraw < 65 || (dbg.ready && spark.activeSplats > 0 && !tween && drawBudget === 0)) return;
  lastDraw = now;
  if (drawBudget > 0) drawBudget--;
  frame(now);
}

async function prepareFrame(index) {
  if (!dbg.ready || !Number.isInteger(index) || index < 0 || index >= N) {
    throw new Error("Renderer or DIY frame is unavailable");
  }
  const file = tl.frames[index].objects;
  if (!file) return;
  const cached = objCache.get(file);
  if (cached?.state === "ready") {
    objCache.delete(file);
    objCache.set(file, cached);
    return;
  }
  if (!preparingObjects.has(file)) {
    const job = (async () => {
      const response = await fetch(dir + "/" + file);
      if (!response.ok) throw new Error(`Dynamic SPZ HTTP ${response.status}`);
      const es = new ExtSplats({ fileBytes: new Uint8Array(await response.arrayBuffer()), fileName: file });
      await es.initialized;
      objCache.set(file, { es, state: "ready" });
      for (const [name, cached] of objCache) {
        if (objCache.size <= bridgeCacheLimit) break;
        if (name === objShown) continue;
        cached.es.dispose();
        objCache.delete(name);
      }
    })().finally(() => preparingObjects.delete(file));
    preparingObjects.set(file, job);
  }
  await preparingObjects.get(file);
}

function preparedFrame(index) {
  if (!dbg.ready || !tl.frames[index]) return false;
  const file = tl.frames[index].objects;
  return !file || objCache.get(file)?.state === "ready";
}

function activateFrame(index) {
  if (!preparedFrame(index)) throw new Error("The requested frame is not prepared");
  t = ts[index] - T0;
  setTime(t);
  stepCamera(performance.now());
  controls.update();
  renderer.render(scene, camera);
  requestDraw();
}

function selectCamera(name) {
  if (name === "free") {
    tween = null;
    follow = false;
    toggle($("bFollow"), false);
  } else {
    preset(name, 0.32);
  }
  dbg.observerCamera = name;
  requestDraw();
}

if (qs.get("scope") === "cutoff") pathOn = false;
const gl = renderer.getContext();
const rendererDebug = gl.getExtension("WEBGL_debug_renderer_info");
window.diyObserverBridge = {
  ready: () => dbg.ready,
  error: () => $("msg").classList.contains("err") ? $("msgText").textContent : null,
  prepareFrame, preparedFrame, activateFrame, selectCamera,
  setRendering(enabled) {
    if (enabled) requestDraw();
    renderer.setAnimationLoop(enabled ? observerFrame : null);
  },
  info: () => ({
    renderer: rendererDebug ? gl.getParameter(rendererDebug.UNMASKED_RENDERER_WEBGL) : null,
    webgl: gl.getParameter(gl.VERSION),
    staticSplats: dbg.nStatic, activeSplats: spark.activeSplats, frames: dbg.frames,
    object: objShown, camera: dbg.observerCamera, eye: camera.position.toArray(), t,
    errors: [...dbg.errors], carGlb: Boolean(dbg.carGlb),
  }),
};
