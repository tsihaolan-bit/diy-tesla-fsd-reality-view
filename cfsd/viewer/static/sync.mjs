const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const afterPaint = () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
const geometryById = new Map();
const slots = new Map();
const events = [];
const drawn = new Map();
const loadedOriginals = new Set();
const presets = { follow: "tesla", side: "side" };
let replay, current, active, timer, view = "follow", index = 0, revision = 0;
let connected = true, playing = false, verifying = false, ready = false, firstPaint = false;
let switchedGeometryId = null;
let playbackGeneration = 0;

function emit(type, detail = {}) {
  const event = { type, elapsed_ms: performance.now(), ...detail };
  events.push(event);
  window.dispatchEvent(new CustomEvent(`diy:${type}`, { detail: event }));
}

async function loadOriginal(photo) {
  if (photo.media.status !== "available" || photo.media.type !== "image") {
    throw new Error(`原片不可读 · ${photo.frame_id}`);
  }
  const image = new Image();
  image.alt = `${photo.camera_id} 原片 ${photo.frame_id}`;
  image.src = photo.media.url;
  await image.decode();
  loadedOriginals.add(photo.frame_id);
  return image;
}

async function prepareGeometry(geometry, isCurrent) {
  if (!geometry) return null;
  let slot = slots.get(geometry.bundle);
  if (!slot) {
    for (const [bundle, cached] of slots) {
      if (slots.size < 2) break;
      if (cached === active) continue;
      cached.frame.remove();
      slots.delete(bundle);
    }
    const frame = document.createElement("iframe");
    frame.title = "生成三维几何";
    frame.tabIndex = -1;
    const requestedDpr = Number(new URLSearchParams(location.search).get("dpr") ?? 1);
    const dpr = Number.isFinite(requestedDpr) ? Math.max(.2, Math.min(requestedDpr, 2)) : 1;
    const args = new URLSearchParams({
      d: `/bundles/${geometry.bundle}`, car: "0", traffic: "0", play: "0",
      ground: "0", scope: "cutoff", view: presets[view], dpr: String(dpr),
    });
    frame.src = `/render/viewer3d.html?${args}`;
    $("geometry").append(frame);
    slot = { frame, bridge: null, geometry: null, view: null };
    slots.set(geometry.bundle, slot);
  }
  const deadline = performance.now() + 25000;
  while (!slot.bridge && isCurrent() && performance.now() < deadline) {
    const bridge = slot.frame.contentWindow?.diyObserverBridge;
    if (bridge?.error()) throw new Error(bridge.error());
    if (bridge?.ready()) slot.bridge = bridge;
    else await wait(35);
  }
  if (!isCurrent()) return null;
  if (!slot.bridge) throw new Error("三维几何加载超时");
  await slot.bridge.prepareFrame(geometry.frame_index);
  return slot;
}

function showGeometry(slot, geometry, orientation) {
  const newlyActive = active !== slot;
  if (active && active !== slot) {
    active.frame.classList.remove("active");
    active.bridge.setRendering(false);
  }
  active = slot;
  $("geometry-message").hidden = Boolean(slot);
  if (!slot) return false;
  slot.frame.classList.add("active");
  const changed = slot.geometry !== geometry || slot.view !== orientation;
  if (slot.geometry !== geometry) slot.bridge.activateFrame(geometry.frame_index);
  if (slot.view !== orientation) slot.bridge.selectCamera(presets[orientation]);
  slot.geometry = geometry;
  slot.view = orientation;
  if (newlyActive) slot.bridge.setRendering(true);
  return newlyActive || changed;
}

function updateReadiness() {
  if (ready || !switchedGeometryId || loadedOriginals.size !== Object.keys(replay.originals).length) return;
  const all = [...geometryById.keys()].every((id) => drawn.has(id));
  if (!all) return;
  ready = true;
  emit("sequence_interaction_ready", {
    originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size,
    switched_geometry_id: switchedGeometryId, input_sha256: replay.input_sha256,
  });
}

async function recordGeometry(slot, selection, previous, isCurrent) {
  const deadline = performance.now() + 12000;
  await afterPaint();
  while (isCurrent() && slot === active && performance.now() < deadline) {
    const pixels = slot.bridge.probeGeometry();
    if (pixels) {
      const detail = { ...selection, ...pixels, method: "spark_framebuffer_difference" };
      if (!firstPaint) {
        firstPaint = true;
        emit("geometry_first_paint", detail);
      }
      emit("view_drawn", detail);
      const views = drawn.get(selection.geometry_id) ?? {};
      const other = views[selection.view === "follow" ? "side" : "follow"];
      if (other && previous?.geometry_id === selection.geometry_id && previous.view !== selection.view &&
          Math.hypot(...other.eye.map((coordinate, i) => coordinate - pixels.eye[i])) > .01) {
        switchedGeometryId = selection.geometry_id;
        emit("view_switch_drawn", detail);
      }
      views[selection.view] = detail;
      drawn.set(selection.geometry_id, views);
      updateReadiness();
      return;
    }
    // Let the software renderer's asynchronous sort finish between readbacks.
    await wait(180);
  }
  if (isCurrent() && slot === active) {
    emit("geometry_unproven", selection);
    $("status").textContent = "该视角未检测到可见几何像素";
  }
}

async function select(next, { forceProbe = false } = {}) {
  if (!replay || !connected) return false;
  const generation = ++revision;
  index = Math.max(0, Math.min(next, replay.ticks.length - 1));
  const isCurrent = () => generation === revision;
  const tick = replay.ticks[index];
  const camera = $("camera").value;
  const orientation = view;
  const photo = replay.originals[tick.originals[camera]];
  const geometry = geometryById.get(tick.geometry_id);
  const geometryAge = geometry ? BigInt(tick.cutoff_ns) - BigInt(geometry.cutoff.ns) : null;
  const selection = {
    index, clock_domain: replay.clock_domain, cutoff_ns: tick.cutoff_ns,
    geometry_id: geometry?.snapshot_id ?? null, geometry_cutoff_ns: geometry?.cutoff.ns ?? null,
    geometry_age_ns: geometryAge?.toString() ?? null,
    sensor_id: camera, frame_id: photo?.frame_id ?? null,
    captured_at_ns: photo?.captured_at_ns ?? null, view: orientation,
    selected_elapsed_ms: performance.now(),
  };
  $("timeline").value = index;
  $("status").textContent = "正在准备所选时刻";
  let imageError, geometryError;
  const [image, slot] = await Promise.all([
    photo ? loadOriginal(photo).catch((error) => { imageError = error; }) : null,
    prepareGeometry(geometry, isCurrent).catch((error) => { geometryError = error; }),
  ]);
  if (!isCurrent()) return false;
  const previous = current;
  const changed = showGeometry(slot, geometry, orientation);
  $("original").querySelector("img")?.remove();
  if (image) $("original").append(image);
  $("original-message").hidden = Boolean(image);
  $("original-message").textContent = imageError ? "该传感器原片无法解码" : "所选时刻缺少该传感器原片";
  $("geometry-message").textContent = geometryError ? "几何不可用" : "所选时刻尚无几何";
  $("captured").textContent = selection.captured_at_ns ? `${selection.captured_at_ns} ns` : "—";
  $("frame-id").textContent = selection.frame_id ?? "—";
  $("selected").textContent = `${tick.cutoff_ns} ns`;
  $("geometry-cutoff").textContent = geometry ? `${geometry.cutoff.ns} ns` : "—";
  $("geometry-age").textContent = geometry ? `${geometryAge} ns（同一录包时钟）` : "未知";
  $("view").textContent = `${orientation === "follow" ? "跟随" : "侧视"} · 生成视角（几何）`;
  for (const button of document.querySelectorAll("[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === orientation));
  }
  current = { ...selection, original_decoded: Boolean(image), geometry_active: Boolean(slot) };
  const error = geometryError ?? imageError;
  $("status").textContent = error ? error.message : "已显示所选回放时刻";
  if (error) emit("asset_error", { ...current, error: error.message });
  else emit("selection_committed", current);
  if (slot && (changed || forceProbe || !drawn.get(selection.geometry_id)?.[orientation])) {
    await recordGeometry(slot, selection, previous, isCurrent);
  }
  updateReadiness();
  return isCurrent() && !error;
}

function pause() {
  playing = false;
  ++playbackGeneration;
  clearTimeout(timer);
  $("play").setAttribute("aria-pressed", "false");
  $("play").textContent = "播放";
}

function holdConfirmed() {
  pause();
  ++revision;
  if (!current) return;
  index = current.index;
  view = current.view;
  $("timeline").value = index;
  $("camera").value = current.sensor_id;
}

function advance(generation) {
  if (!playing || generation !== playbackGeneration) return;
  if (index + 1 >= replay.ticks.length) return pause();
  const now = BigInt(replay.ticks[index].cutoff_ns), next = BigInt(replay.ticks[index + 1].cutoff_ns);
  timer = setTimeout(async () => {
    const committed = await select(index + 1);
    if (generation !== playbackGeneration) return;
    if (committed) advance(generation);
    else pause();
  }, Math.max(0, Number(next - now) / 1e6));
}

function linkState() {
  const locked = !connected || verifying;
  for (const id of ["play", "previous", "next", "timeline", "camera"]) $(id).disabled = locked;
  for (const button of document.querySelectorAll("[data-view]")) button.disabled = locked;
  $("connection").disabled = verifying;
}

async function verifySequence() {
  if (!replay || !connected || verifying) throw new Error("验收需要已就绪的本地索引");
  pause();
  verifying = true;
  linkState();
  const saved = { index, view };
  try {
    const originals = Object.values(replay.originals).filter((item) => !loadedOriginals.has(item.frame_id));
    const failures = [];
    for (let i = 0; i < originals.length; i += 8) {
      const batch = originals.slice(i, i + 8);
      const results = await Promise.allSettled(batch.map(loadOriginal));
      results.forEach((result, offset) => {
        if (result.status === "rejected") failures.push(batch[offset].frame_id);
      });
    }
    for (const snapshot of geometryById.values()) {
      if (drawn.has(snapshot.snapshot_id)) continue;
      const i = replay.ticks.findIndex((tick) => tick.geometry_id === snapshot.snapshot_id);
      if (i < 0) continue;
      // Sparse forward-only observations can fall outside one camera preset.
      for (const orientation of ["follow", "side"]) {
        view = orientation;
        await select(i, { forceProbe: true });
        if (drawn.has(snapshot.snapshot_id)) break;
      }
    }
    const first = replay.ticks.findIndex((tick) => tick.geometry_id);
    if (first >= 0) {
      view = "follow";
      await select(first, { forceProbe: true });
      view = "side";
      await select(first, { forceProbe: true });
    }
    updateReadiness();
    return { ready, originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size, failures };
  } finally {
    view = saved.view;
    await select(saved.index);
    verifying = false;
    linkState();
  }
}

window.diySyncReplay = {
  inspect: () => ({ current, connected, playing, ready, recording_id: replay?.recording_id,
    originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size }),
  events: () => structuredClone(events),
  verifySequence,
};

async function boot() {
  const response = await fetch("/library.json");
  if (!response.ok) throw new Error(`索引 HTTP ${response.status}`);
  const catalog = await response.json();
  const scene = catalog.scenes.find((entry) => entry.sensor_replay);
  if (!scene) throw new Error("同步回放需要 B 原片索引和 D 截止几何");
  replay = scene.sensor_replay;
  for (const geometry of scene.snapshots) geometryById.set(geometry.snapshot_id, geometry);
  $("source").textContent = [replay.recording_id, replay.source.nature, replay.source.acquisition,
    replay.source.container, replay.input_sha256].filter(Boolean).join(" · ");
  $("domain").textContent = replay.clock_domain;
  for (const camera of replay.cameras) {
    $("camera").append(new Option(`${camera.camera_id} · ${camera.direction}`, camera.camera_id));
  }
  $("camera").value = replay.primary_camera_id;
  $("timeline").max = replay.ticks.length - 1;
  const requested = new URLSearchParams(location.search).get("index");
  if (requested !== null && /^\d+$/.test(requested)) index = Math.min(Number(requested), replay.ticks.length - 1);
  emit("catalog_loaded", { ticks: replay.ticks.length, originals: Object.keys(replay.originals).length,
    geometries: geometryById.size, input_sha256: replay.input_sha256 });
  $("timeline").oninput = () => { pause(); void select(Number($("timeline").value)); };
  $("previous").onclick = () => { pause(); void select(index - 1); };
  $("next").onclick = () => { pause(); void select(index + 1); };
  $("camera").onchange = () => { pause(); void select(index); };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.onclick = () => { pause(); view = button.dataset.view; void select(index); };
  }
  $("play").onclick = () => {
    if (playing) {
      holdConfirmed();
      $("status").textContent = "已暂停";
      return;
    }
    playing = true;
    const generation = ++playbackGeneration;
    $("play").textContent = "暂停";
    $("play").setAttribute("aria-pressed", "true");
    if (index + 1 === replay.ticks.length) void select(0).then(() => advance(generation));
    else advance(generation);
  };
  $("connection").onclick = () => {
    connected = !connected;
    if (!connected) {
      holdConfirmed();
      active?.bridge.setRendering(false);
    } else {
      active?.bridge.setRendering(true);
    }
    $("connection").textContent = connected ? "模拟断链" : "恢复连接";
    linkState();
    $("status").textContent = connected ? "已恢复连接" : "断链 · 保留最后确认的几何与原片";
    emit(connected ? "link_restored" : "link_disconnected", current ?? {});
  };
  linkState();
  await select(index);
}

boot().catch((error) => {
  $("status").textContent = error.message;
  emit("replay_error", { error: error.message });
});
