// Runs inside the pinned Three/Spark module. Only static cutoff exports use this path.
let frontMap, backMap, pendingFetch;
let decodeQueue = Promise.resolve();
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
      const deadline = performance.now() + 25000;
      while (!displayed(backMap)) {
        if (!isCurrent() || controller.signal.aborted) { releaseMesh(backMap); return; }
        if (performance.now() >= deadline) throw new Error('常驻点云排序超时');
        await backMap.spark.update({ scene: staging, camera });
        if (!displayed(backMap)) await new Promise((resolve) => setTimeout(resolve, 16));
      }
      backMap.timeline = timeline;
    } catch (error) {
      releaseMesh(backMap);
      throw error;
    }
  };
  const job = decodeQueue.then(work);
  decodeQueue = job.catch(() => {});
  return job;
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

addEventListener('pagehide', () => {
  pendingFetch?.abort();
  for (const map of [frontMap, backMap]) {
    releaseMesh(map);
    map?.spark.dispose();
  }
}, { once: true });
