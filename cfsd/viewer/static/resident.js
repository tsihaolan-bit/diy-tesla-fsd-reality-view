// Runs inside the pinned Three/Spark module. Only static cutoff exports use this path.
let frontMap, backMap, pendingFetch;
let stagingBusy = false, waitingStage = null, skippedStages = 0;

// A new request replaces the single waiter. A decoder that already owns the
// standby resources finishes or aborts before its successor touches them.
async function drainStages() {
  stagingBusy = true;
  while (waitingStage) {
    const job = waitingStage;
    waitingStage = null;
    try {
      await job.work();
      job.resolve();
    } catch (error) {
      job.reject(error);
    }
  }
  stagingBusy = false;
}
let disposedMeshes = 0;

function displayed(map) {
  return map?.spark.display.mapping.some((entry) => entry.node === map.mesh && entry.count === map.mesh.numSplats);
}

function releaseMesh(map) {
  if (!map?.mesh) return;
  map.mesh.removeFromParent();
  map.mesh.dispose();
  map.mesh = null;
  disposedMeshes++;
}

function cutoffCamera(frame) {
  const local = localCameraPose();
  const m = frame.T_we;
  const z = qs.get("anchor") === "camera" ? m[11] : frame.ground ?? 0;
  const origin = new THREE.Vector3(m[3], z, -m[7]);
  const yaw = Math.atan2(m[4], m[0]);
  const toScene = (xyz) => new THREE.Vector3(...xyz).applyAxisAngle(UP, yaw).add(origin);
  const target = camera.clone();
  target.position.copy(toScene(local.eye));
  target.lookAt(toScene(local.target));
  target.updateMatrixWorld();
  return target;
}

function stageCutoff(bundle, id, index, isCurrent) {
  pendingFetch?.abort();
  const controller = new AbortController();
  pendingFetch = controller;
  const work = async () => {
    if (!isCurrent() || controller.signal.aborted) return;
    if (frontMap.timeline.title === id || (backMap?.timeline?.title === id && displayed(backMap))) return;
    const base = '/bundles/' + bundle + '/';
    async function resource(name) {
      const response = await fetch(base + name, { signal: controller.signal });
      if (!response.ok) throw new Error(name + ': HTTP ' + response.status);
      return response;
    }
    const timeline = await (await resource('timeline.json')).json();
    if (timeline.title !== id || !timeline.frames[index]) throw new Error('常驻地图与请求的快照或帧不符');
    if (tl.obj_cap !== 0 || timeline.obj_cap !== 0 || timeline.tracks ||
        JSON.stringify(timeline.car) !== JSON.stringify(tl.car)) {
      throw new Error('bundle-renderer-required');
    }
    if (!timeline.frames.every((f) => Number.isFinite(f.t) && Array.isArray(f.T_we) &&
        f.T_we.length === 16 && f.T_we.every(Number.isFinite))) throw new Error('无效的车体位姿');
    const filename = timeline.static || 'static.spz';
    if (!/^[\w.-]+\.spz$/.test(filename)) throw new Error('无效的点云资源名');
    const bytes = await (await resource(filename)).arrayBuffer();
    if (!isCurrent() || controller.signal.aborted) return;
    if (!backMap) backMap = { spark: new SparkRenderer({ renderer }) };
    releaseMesh(backMap);
    backMap.timeline = null;
    const mesh = new SplatMesh({ fileBytes: bytes, fileName: filename, extSplats: true, raycastable: false });
    mesh.userData.snapshotId = id;
    backMap.mesh = mesh;
    try {
      await mesh.initialized;
      if (!isCurrent() || controller.signal.aborted) { releaseMesh(backMap); return; }
      if (mesh.numSplats !== timeline.n_static || !mesh.numSplats) throw new Error('SPZ 点数与时间线不符');
      addCutaway(mesh);
      const staging = new THREE.Scene();
      const basis = new THREE.Group();
      basis.rotation.copy(world.rotation);
      staging.add(basis);
      basis.add(mesh);
      staging.updateMatrixWorld(true);
      // Wait for an in-flight sort of the formerly active map to release the accumulator.
      const nextCamera = cutoffCamera(timeline.frames[index]);
      const deadline = performance.now() + 25000;
      while (!displayed(backMap)) {
        if (!isCurrent() || controller.signal.aborted) { releaseMesh(backMap); return; }
        if (performance.now() >= deadline) throw new Error('常驻点云排序超时');
        await backMap.spark.update({ scene: staging, camera: nextCamera });
        if (!displayed(backMap)) await new Promise((resolve) => setTimeout(resolve, 16));
      }
      backMap.timeline = timeline;
    } catch (error) {
      releaseMesh(backMap);
      throw error;
    }
  };
  return new Promise((resolve, reject) => {
    if (waitingStage) {
      skippedStages++;
      waitingStage.resolve();
    }
    waitingStage = { work, resolve, reject };
    if (!stagingBusy) void drainStages();
  });
}

function activateCutoff(id) {
  if (frontMap.timeline.title === id) return;
  if (backMap?.timeline?.title !== id || !displayed(backMap)) throw new Error('常驻点云尚未就绪');
  frontMap.mesh.removeFromParent();
  frontMap.spark.removeFromParent();
  [frontMap, backMap] = [backMap, frontMap];
  tl = frontMap.timeline;
  spark = frontMap.spark;
  dbg.spark = spark;
  world.add(frontMap.mesh);
  scene.add(spark);
  prepTimeline();
  fi = -1;
  dbg.nStatic = frontMap.mesh.numSplats;
  requestDraw();
}

addEventListener('pagehide', (event) => {
  if (event.persisted) return;
  pendingFetch?.abort();
  for (const map of [frontMap, backMap]) {
    releaseMesh(map);
    map?.spark.dispose();
  }
});
