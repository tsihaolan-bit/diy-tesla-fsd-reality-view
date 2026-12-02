// This code is appended inside the pinned upstream module, which owns rendering and camera motion.
const preparingObjects = new Map();
const bridgeCacheLimit = 12;
let drawBudget = 0;
let lastDraw = -Infinity;
let measureMotion = false;
const renderInterval = qs.get("hz") === "60" ? 1000 / 60 - 1 : 65;
const startupStages = {};
const parentTime = () => performance.timeOrigin - parent.performance.timeOrigin + performance.now();

function measureStaticStart() {
  startupStages.static_init_started_ms = parentTime();
}

function measureStaticReady() {
  startupStages.static_decoded_ms = parentTime();
}

function requestDraw() {
  drawBudget = 5;
}

function markSensor() {
  const corners = [[.25, -.12, -.09], [.25, .12, -.09], [.25, .12, .09], [.25, -.12, .09]];
  const edges = corners.flatMap((point, i) => [[0, 0, 0], point, point, corners[(i + 1) % 4]]);
  const outline = new THREE.BufferGeometry().setAttribute("position",
    new THREE.Float32BufferAttribute(edges.flat(), 3));
  car.add(new THREE.LineSegments(outline, new THREE.LineBasicMaterial({ color: 0x62e5ff })));
}

controls.addEventListener("change", requestDraw);
addEventListener("resize", requestDraw);

function observerFrame(now) {
  if (now - lastDraw < renderInterval || (!measureMotion && dbg.ready && spark.activeSplats > 0 && !tween && drawBudget === 0)) return;
  if (measureMotion) {
    const previous = Number.isFinite(lastDraw) ? lastDraw : now;
    const delta = .12 * (Math.sin(now / 1400) - Math.sin(previous / 1400));
    camera.position.sub(controls.target).applyAxisAngle(UP, delta).add(controls.target);
  }
  lastDraw = now;
  if (drawBudget > 0) drawBudget--;
  frame(now);
  if (measureMotion && frameElement?.classList.contains("active")) {
    parent.dispatchEvent(new CustomEvent("diy:motion_frame", { detail: {
      time_ms: parentTime(), snapshot: tl.title, eye: camera.position.toArray(),
    } }));
  }
}

async function prepareFrame(index) {
  if (!dbg.ready || !Number.isInteger(index) || index < 0 || index >= N) {
    throw new Error("Renderer or DIY frame is unavailable");
  }
  const file = tl.frames[index].objects;
  if (!file || (qs.get("quiet") === "1" && objCap === 0)) return;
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
  return !file || (qs.get("quiet") === "1" && objCap === 0) || objCache.get(file)?.state === "ready";
}

function activateFrame(index) {
  if (!preparedFrame(index)) throw new Error("The requested frame is not prepared");
  t = ts[index] - T0;
  setTime(t);
  stepCamera(performance.now());
  controls.update();
  if (!frontMap) renderer.render(scene, camera);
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

function localCameraPose() {
  return {
    eye: toLocal(camera.position, new THREE.Vector3()).toArray(),
    target: toLocal(controls.target, new THREE.Vector3()).toArray(),
  };
}

function retainCameraPose(name, pose) {
  tween = null;
  follow = true;
  toWorld(new THREE.Vector3(...pose.eye), camera.position);
  toWorld(new THREE.Vector3(...pose.target), controls.target);
  controls.update();
  prevP.copy(P3);
  prevYaw = yaw;
  dbg.observerCamera = name;
  requestDraw();
}

if (qs.get("scope") === "cutoff") pathOn = false;
const gl = renderer.getContext();
const rendererDebug = gl.getExtension("WEBGL_debug_renderer_info");

function capturePixels(width, height, size) {
  gl.bufferData(gl.PIXEL_PACK_BUFFER, size * 2, gl.STREAM_READ);
  try {
    spark.visible = false;
    renderer.render(scene, camera);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, 0);
  } finally {
    spark.visible = true;
    renderer.render(scene, camera);
  }
  gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, size);
}

// Read both views after the graphics queue completes so proof cannot block
// index polling or a user selecting a different timestamp.
async function probeGeometry(isCurrent, deadline) {
  if (frontMap && !displayed(frontMap)) { requestDraw(); return null; }
  if (!dbg.ready || tween || !spark.visible || !spark.activeSplats || gl.isContextLost()) return null;
  const width = gl.drawingBufferWidth, height = gl.drawingBufferHeight;
  if (!width || !height) return null;
  const size = width * height * 4;
  const eye = camera.position.toArray();
  const poseAtReadback = localCameraPose();
  const readbackStarted = parentTime();
  const buffer = gl.createBuffer();
  if (!buffer) return null;
  let fence;
  const pixels = new Uint8Array(size * 2);
  try {
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
    capturePixels(width, height, size);
    fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    if (!fence) return null;
    gl.flush();
    while (isCurrent() && parentTime() < deadline && !gl.isContextLost()) {
      const status = gl.clientWaitSync(fence, 0, 0);
      if (status === gl.WAIT_FAILED) return null;
      if (status === gl.TIMEOUT_EXPIRED) {
        await new Promise((resolve) => setTimeout(resolve, 35));
        continue;
      }
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
      gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, pixels);
      break;
    }
  } finally {
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    if (fence) gl.deleteSync(fence);
    gl.deleteBuffer(buffer);
  }
  if (!isCurrent()) return null;
  let changed = 0;
  for (let offset = 0; offset < size; offset += 4) {
    if (Math.abs(pixels[offset] - pixels[size + offset]) > 1 ||
        Math.abs(pixels[offset + 1] - pixels[size + offset + 1]) > 1 ||
        Math.abs(pixels[offset + 2] - pixels[size + offset + 2]) > 1) changed++;
  }
  if (!changed) return null;
  return { changed_pixels: changed, width, height, static_splats: dbg.nStatic,
    eye, local_pose: poseAtReadback, camera: dbg.observerCamera, readback_ms: parentTime() - readbackStarted,
    renderer: rendererDebug ? gl.getParameter(rendererDebug.UNMASKED_RENDERER_WEBGL) : null };
}

window.diyObserverBridge = {
  ready: () => dbg.ready,
  error: () => $("msg").classList.contains("err") ? $("msgText").textContent : null,
  stageCutoff, activateCutoff,
  measureMotion(enabled) { measureMotion = enabled; requestDraw(); },
  prepareFrame, preparedFrame, activateFrame, selectCamera, probeGeometry, localCameraPose, retainCameraPose,
  setRendering(enabled) {
    if (enabled) requestDraw();
    renderer.setAnimationLoop(enabled ? observerFrame : null);
  },
  info: () => ({
    renderer: rendererDebug ? gl.getParameter(rendererDebug.UNMASKED_RENDERER_WEBGL) : null,
    resident_meshes: Number(Boolean(frontMap?.mesh)) + Number(Boolean(backMap?.mesh)),
    disposed_meshes: disposedMeshes, skipped_stages: skippedStages, waiting_stages: Number(Boolean(waitingStage)),
    webgl: gl.getParameter(gl.VERSION),
    staticSplats: dbg.nStatic, activeSplats: spark.activeSplats, frames: dbg.frames,
    object: objShown, camera: dbg.observerCamera, eye: camera.position.toArray(), t,
    snapshot: tl?.title ?? null, frame_index: fi, ego_pose: tl?.frames[fi]?.T_we, anchor: qs.get("anchor") ?? "vehicle",
    startup_stages: { ...startupStages },
    errors: [...dbg.errors], carGlb: Boolean(dbg.carGlb),
  }),
};
