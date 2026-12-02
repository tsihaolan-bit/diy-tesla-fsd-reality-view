import { generatedReview } from "/generated.mjs";

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const afterPaint = () => new Promise((resolve) => {
  const fallback = setTimeout(resolve, 150);
  requestAnimationFrame(() => requestAnimationFrame(() => {
    clearTimeout(fallback);
    resolve();
  }));
});
const geometryById = new Map();
const slots = new Map();
const events = [];
const drawn = new Map();
const loadedOriginals = new Set();
const presets = { follow: "tesla", side: "side", bev: "top" };
const labels = { follow: "跟随", side: "侧视", bev: "俯视" };
const settings = new URLSearchParams(location.search);
const live = settings.get("live") === "1";
const quiet = settings.get("quiet") === "1";
let motionTest = false;
let resident = live && settings.get("renderer") === "resident";
const specifiedAnchor = settings.get("anchor");
const received = new Map();
const httpStages = new Map();
const MAX_EVENTS = 2048;
const reviewNames = { geometry: "基础几何", reference: "独立评测相机", support: "观测支持",
  unknown: "未知", revealed: "再次显露", ghost: "动态残影候选", ai: "CPU mock",
  repair: "修复掩码", completion: "补全掩码" };
let replay, current, active, timer, view = "follow", index = 0, revision = 0;
let connected = true, playing = false, verifying = false, ready = false, firstPaint = false;
let switchedGeometryId = null;
let playbackGeneration = 0;
let liveState, realtime = true, loadingHead = false, transportLost = false;
let finalReady = false;
let reviewsEnabled = false, reviewPanel = null, reviewMode = "off";
let cameraAnchor = false;
const generatedTimeout = Number(settings.get("generated_timeout_ms") ?? 2000);
const generated = generatedReview({ emit, timeoutMs: Number.isFinite(generatedTimeout) ?
  Math.max(100, Math.min(15000, generatedTimeout)) : 2000 });

function emit(type, detail = {}) {
  const event = { type, elapsed_ms: performance.now(), ...detail };
  events.push(event);
  if (events.length > MAX_EVENTS) events.shift();
  window.dispatchEvent(new CustomEvent(`diy:${type}`, { detail: event }));
}

async function loadOriginal(photo) {
  if (photo.media.status !== "available" || photo.media.type !== "image") {
    throw new Error(`原片不可读 · ${photo.frame_id}`);
  }
  const shown = $("original").querySelector("img");
  if (quiet && shown?.dataset.sourceUrl === photo.media.url && shown.naturalWidth > 0) return shown;
  const image = new Image();
  image.alt = `${photo.camera_id} 原片 ${photo.frame_id}`;
  image.dataset.sourceUrl = photo.media.url;
  image.src = photo.media.url;
  await image.decode();
  loadedOriginals.add(photo.frame_id);
  return image;
}

async function prepareGeometry(geometry, isCurrent) {
  if (!geometry) return null;
  const key = resident ? "resident" : geometry.bundle;
  let slot = slots.get(key);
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
    if (settings.get("hz") === "60") args.set("hz", "60");
    if (resident) args.set("resident", "1");
    if (cameraAnchor) args.set("anchor", "camera");
    if (quiet) args.set("quiet", "1");
    frame.src = `/render/viewer3d.html?${args}`;
    $("geometry").append(frame);
    slot = { frame, bridge: null, geometry: null, view: null, renderer_started_ms: performance.now() };
    slots.set(key, slot);
  }
  const deadline = performance.now() + 25000;
  while (!slot.bridge && isCurrent() && performance.now() < deadline) {
    const bridge = slot.frame.contentWindow?.diyObserverBridge;
    if (bridge?.error()) throw new Error(bridge.error());
    if (bridge?.ready()) {
      slot.bridge = bridge;
      slot.renderer_ready_ms = performance.now();
    }
    else await wait(35);
  }
  if (!isCurrent()) return null;
  if (!slot.bridge) throw new Error("三维几何加载超时");
  if (resident && slot.bridge.info().snapshot !== geometry.snapshot_id) {
    try {
      await slot.bridge.stageCutoff(geometry.bundle, geometry.snapshot_id, geometry.frame_index, isCurrent);
    } catch (error) {
      if (!isCurrent()) return null;
      if (error.message !== "bundle-renderer-required") throw error;
      resident = false;
      emit("renderer_fallback", { geometry_id: geometry.snapshot_id, reason: error.message });
      return prepareGeometry(geometry, isCurrent);
    }
    return isCurrent() ? slot : null;
  }
  if (live && slot.bridge.info().snapshot !== geometry.snapshot_id) throw new Error("渲染器快照身份不符");
  await slot.bridge.prepareFrame(geometry.frame_index);
  return slot;
}

function showGeometry(slot, geometry, orientation) {
  const newlyActive = active !== slot;
  const pose = live && (newlyActive || (resident && active?.geometry !== geometry)) && active?.view === orientation ? active.bridge.localCameraPose() : null;
  if (active && active !== slot) {
    active.frame.classList.remove("active");
    active.bridge.setRendering(false);
    if (!resident && active === slots.get("resident")) {
      active.frame.remove();
      slots.delete("resident");
    }
  }
  active = slot;
  $("geometry-message").hidden = Boolean(slot);
  if (!slot) return false;
  slot.frame.classList.add("active");
  const changed = slot.geometry !== geometry || slot.view !== orientation;
  if (slot.geometry !== geometry) {
    if (resident) slot.bridge.activateCutoff(geometry.snapshot_id);
    slot.bridge.activateFrame(geometry.frame_index);
  }
  if (pose) slot.bridge.retainCameraPose(presets[orientation], pose);
  else if (slot.view !== orientation) slot.bridge.selectCamera(presets[orientation]);
  slot.geometry = geometry;
  slot.view = orientation;
  if (newlyActive) {
    slot.bridge.measureMotion(motionTest);
    slot.bridge.setRendering(true);
  }
  return newlyActive || changed;
}

function updateReadiness() {
  if (ready || (live && !finalReady) || !switchedGeometryId ||
      loadedOriginals.size !== Object.keys(replay.originals).length) return;
  const all = [...geometryById.keys()].every((id) => drawn.has(id));
  if (!all) return;
  ready = true;
  emit("sequence_interaction_ready", {
    originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size,
    switched_geometry_id: switchedGeometryId, input_sha256: replay.input_sha256,
  });
}

function showReview() {
  const content = $("review-media");
  content.replaceChildren();
  const asset = reviewPanel?.layers[reviewMode];
  content.hidden = !asset;
  if (!asset) return;
  const image = new Image();
  image.alt = reviewNames[reviewMode];
  image.onload = () => {
    if (image.isConnected) emit("review_layer_drawn", { geometry_id: current.geometry_id,
      layer: reviewMode, cutoff_ns: reviewPanel.cutoff_ns, url: asset.url });
  };
  image.onerror = () => {
    if (!image.isConnected) return;
    emit("review_layer_error", { geometry_id: current.geometry_id, layer: reviewMode });
    $("review-source").textContent = "评测资源不可读取 · 保留可操作基础几何";
    content.hidden = true;
  };
  image.src = asset.url;
  content.append(image);
}

function updateReview() {
  if (!reviewsEnabled) return;
  const geometry = geometryById.get(current.geometry_id);
  const panel = geometry?.reviews?.find((item) => item.projection === current.view &&
    BigInt(item.cutoff_ns) <= BigInt(current.cutoff_ns));
  if (panel === reviewPanel) return;
  if (reviewMode !== "off") {
    emit("review_layer_fallback", { geometry_id: current.geometry_id, layer: reviewMode });
    reviewMode = "off";
  }
  reviewPanel = panel;
  const selector = $("review-layer");
  selector.replaceChildren(new Option("关闭", "off"));
  for (const [name, asset] of Object.entries(panel?.layers ?? {})) {
    if (asset.status === "available") selector.append(new Option(reviewNames[name], name));
  }
  selector.value = reviewMode;
  selector.disabled = !panel;
  $("review-source").textContent = panel ?
    `${panel.name} · ${panel.source} · 评测截止 ${panel.cutoff_ns} ns` : "当前几何或视角没有同批评测图层";
  showReview();
}

async function recordGeometry(slot, selection, previous, isCurrent) {
  const deadline = performance.now() + 12000;
  const canProbe = () => isCurrent() && slot === active;
  await afterPaint();
  while (canProbe() && performance.now() < deadline) {
    const pixels = await slot.bridge.probeGeometry(canProbe, deadline);
    if (!canProbe()) return;
    if (pixels) {
      const rendered = slot.bridge.info();
      if (live && (rendered.snapshot !== selection.geometry_id ||
          rendered.frame_index !== geometryById.get(selection.geometry_id)?.frame_index)) return;
      const detail = { ...selection, ...pixels, render_path: resident ? "resident" : "bundle", method: "spark_framebuffer_difference",
        rendered_snapshot_id: rendered.snapshot, rendered_frame_index: rendered.frame_index,
        rendered_ego_pose: rendered.ego_pose, local_pose: pixels.local_pose ?? slot.bridge.localCameraPose(), anchor: rendered.anchor,
        received_elapsed_ms: received.get(selection.geometry_id) ?? null };
      if (!firstPaint) {
        firstPaint = true;
        emit("geometry_first_paint", detail);
      }
      emit("view_drawn", detail);
      const views = drawn.get(selection.geometry_id) ?? {};
      const other = views[previous?.view] ?? Object.values(views).find((known) => known.view !== selection.view);
      if (other && previous?.geometry_id === selection.geometry_id && previous.view !== selection.view &&
          Math.hypot(...other.eye.map((coordinate, i) => coordinate - pixels.eye[i])) > .01) {
        switchedGeometryId = selection.geometry_id;
        emit("view_switch_drawn", detail);
        if (!finalReady && liveState?.final_snapshot_id === selection.geometry_id) {
          finalReady = true;
          emit("final_snapshot_interaction_ready", detail);
        }
      }
      views[selection.view] = detail;
      drawn.set(selection.geometry_id, views);
      updateReadiness();
      return;
    }
    // Let the software renderer's asynchronous sort finish between readbacks.
    await wait(180);
  }
  if (canProbe()) {
    emit("geometry_unproven", selection);
    $("status").textContent = "该视角未检测到可见几何像素";
  }
}

async function select(next, { forceProbe = false, inputAt = null, supersedable = false } = {}) {
  if (!replay || !connected) return false;
  const generation = ++revision;
  index = Math.max(0, Math.min(next, replay.ticks.length - 1));
  const tick = replay.ticks[index];
  const superseded = () => supersedable && realtime && replay.ticks.at(-1).geometry_id !== tick.geometry_id;
  const isCurrent = () => generation === revision && !superseded();
  const camera = $("camera").value;
  const orientation = view;
  const photo = replay.originals[tick.originals[camera]];
  const geometry = geometryById.get(tick.geometry_id);
  const geometryAge = geometry ? BigInt(tick.cutoff_ns) - BigInt(geometry.cutoff.ns) : null;
  const cold = geometry && !slots.get(resident ? "resident" : geometry.bundle)?.bridge;
  const selection = {
    index, clock_domain: replay.clock_domain, cutoff_ns: tick.cutoff_ns,
    geometry_id: geometry?.snapshot_id ?? null, geometry_cutoff_ns: geometry?.cutoff.ns ?? null,
    geometry_age_ns: geometryAge?.toString() ?? null,
    sensor_id: camera, frame_id: photo?.frame_id ?? null,
    captured_at_ns: photo?.captured_at_ns ?? null, view: orientation,
    selected_elapsed_ms: performance.now(),
    view_input_elapsed_ms: inputAt,
  };
  $("timeline").value = index;
  $("status").textContent = "正在准备所选时刻";
  let imageError, geometryError;
  const stages = { ...httpStages.get(selection.geometry_id), cold_renderer: Boolean(cold) };
  const [image, slot] = await Promise.all([
    photo ? loadOriginal(photo).then((image) => {
      stages.original_decoded_ms = performance.now();
      return image;
    }).catch((error) => { imageError = error; }) : null,
    prepareGeometry(geometry, isCurrent).then((slot) => {
      if (!slot) return slot;
      stages.frame_prepared_ms = performance.now();
      if (cold) {
        Object.assign(stages, slot.bridge.info().startup_stages);
        stages.renderer_started_ms = slot.renderer_started_ms;
        stages.renderer_ready_ms = slot.renderer_ready_ms;
      }
      return slot;
    }).catch((error) => { geometryError = error; }),
  ]);
  if (!isCurrent()) {
    if (generation === revision && superseded()) emit("geometry_superseded", selection);
    return false;
  }
  const error = geometryError ?? imageError;
  if (error && live && current) {
    index = replay.ticks.findIndex((item) => item.cutoff_ns === current.cutoff_ns);
    if (index < 0) index = current.index;
    $("timeline").value = index;
    $("status").textContent = error.message;
    emit("asset_error", { ...selection, stages, error: error.message });
    return false;
  }
  const displayIndex = replay.ticks.findIndex((item) => item.cutoff_ns === selection.cutoff_ns);
  if (displayIndex >= 0) selection.index = index = displayIndex;
  $("timeline").value = index;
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
  $("view").textContent = `${labels[orientation]} · 生成视角（几何）`;
  for (const button of document.querySelectorAll("[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === orientation));
  }
  current = { ...selection, original_decoded: Boolean(image), geometry_active: Boolean(slot) };
  updateReview();
  generated.select(current);
  $("status").textContent = error ? error.message : "已显示所选回放时刻";
  if (error) emit("asset_error", { ...current, stages, error: error.message });
  else emit("selection_committed", { ...current, stages });
  if (slot && (changed || forceProbe || !drawn.get(selection.geometry_id)?.[orientation])) {
    await recordGeometry(slot, { ...selection, stages }, previous, isCurrent);
  }
  if (generation === revision && superseded()) emit("geometry_superseded", selection);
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
  $("live-mode").disabled = locked;
}

async function verifySequence() {
  if (!replay || !connected || verifying) throw new Error("验收需要已就绪的本地索引");
  holdConfirmed();
  verifying = true;
  linkState();
  const saved = { index, view, cutoff: current?.cutoff_ns };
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
      for (const orientation of Object.keys(presets)) {
        view = orientation;
        await select(i, { forceProbe: true });
        if (drawn.has(snapshot.snapshot_id)) break;
      }
    }
    const target = replay.ticks.findIndex((tick) =>
      live && liveState?.final_snapshot_id ? tick.geometry_id === liveState.final_snapshot_id : Boolean(tick.geometry_id));
    if (target >= 0) {
      view = "follow";
      await select(target, { forceProbe: true });
      view = "side";
      await select(target, { forceProbe: true });
    }
    updateReadiness();
    return { ready, originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size, failures };
  } finally {
    view = saved.view;
    const position = replay.ticks.findIndex((tick) => tick.cutoff_ns === saved.cutoff);
    await select(position >= 0 ? position : saved.index);
    verifying = false;
    linkState();
  }
}

window.diySyncReplay = {
  inspect: () => ({ current, connected, playing, ready, recording_id: replay?.recording_id,
    originals_decoded: loadedOriginals.size, geometries_drawn: drawn.size }),
  events: () => structuredClone(events),
  measureMotion(enabled) {
    motionTest = Boolean(enabled);
    active?.bridge.measureMotion(motionTest);
  },
  verifySequence,
  liveStatus: () => ({ live, realtime, transport_lost: transportLost, final_ready: finalReady,
    renderer_cache: slots.size, event_cache: events.length, discarded: liveState?.discarded ?? 0,
    sequence: liveState?.sequence ?? null, latest_cutoff_ns: liveState?.cutoff_ns ?? null }),
};

function setReplay(scene, timing) {
  const initial = !replay;
  replay = scene.sensor_replay;
  cameraAnchor = specifiedAnchor === "camera" ||
    (specifiedAnchor !== "vehicle" && replay.source.legacy_source === "public_dataset");
  generated.catalog(scene);
  const at = performance.now();
  for (const geometry of scene.snapshots) {
    if (geometry.reviews) reviewsEnabled = true;
    if (geometryById.has(geometry.snapshot_id)) continue;
    geometryById.set(geometry.snapshot_id, geometry);
    received.set(geometry.snapshot_id, at);
    if (timing) httpStages.set(geometry.snapshot_id, timing);
    if (live) emit("snapshot_received", { geometry_id: geometry.snapshot_id,
      cutoff_ns: geometry.cutoff.ns, received_elapsed_ms: at, sequence: liveState.sequence, stages: timing });
  }
  $("review").hidden = !reviewsEnabled;
  $("timeline").max = replay.ticks.length - 1;
  if (!initial) return;
  $("source").textContent = [replay.recording_id, replay.source.nature, replay.source.acquisition,
    replay.source.container, replay.input_sha256].filter(Boolean).join(" · ");
  if (replay.source.legacy_source === "public_dataset") {
    $("source").textContent += cameraAnchor ? " · 相机坐标标记" : " · 车体视角";
    if (replay.source.container === "redwood_rgbd_zip") {
      $("source").textContent += " · 10 Hz 演示时钟";
      $("captured-label").textContent = "演示时刻（原采集时间未知）";
    } else if (replay.source.container === "kitti_detection_demo") {
      $("captured-label").textContent = "单帧索引（原采集时间未知）";
    }
  }
  $("domain").textContent = replay.clock_domain;
  for (const camera of replay.cameras) {
    $("camera").append(new Option(`${camera.camera_id} · ${camera.direction}`, camera.camera_id));
  }
  $("camera").value = replay.primary_camera_id;
  const requested = new URLSearchParams(location.search).get("index");
  if (requested !== null && /^\d+$/.test(requested)) index = Math.min(Number(requested), replay.ticks.length - 1);
  emit("catalog_loaded", { ticks: replay.ticks.length, originals: Object.keys(replay.originals).length,
    geometries: geometryById.size, input_sha256: replay.input_sha256 });
  linkState();
}

function setRealtime(enabled) {
  if (!live || enabled === realtime) return;
  realtime = enabled;
  $("live-mode").textContent = enabled ? "暂停实时" : "恢复实时";
  $("live-mode").setAttribute("aria-pressed", String(enabled));
  emit(enabled ? "live_resumed" : "live_paused", current ?? {});
  if (enabled) {
    pause();
    void followHead();
  } else {
    holdConfirmed();
  }
}

async function followHead() {
  if (!replay || loadingHead || !connected || !realtime || verifying || transportLost) return;
  loadingHead = true;
  try {
    while (realtime && connected && !transportLost && !verifying) {
      const first = !current && replay.ticks.findIndex((tick) => tick.geometry_id);
      const target = Number.isInteger(first) && first >= 0 ? first : replay.ticks.length - 1;
      const tick = replay.ticks[target];
      const camera = $("camera").value;
      if (current?.cutoff_ns === tick.cutoff_ns && current.geometry_id === tick.geometry_id &&
          current.sensor_id === camera &&
          (!tick.geometry_id || current.geometry_active) &&
          (!tick.originals[camera] || current.original_decoded)) break;
      if (!await select(target, { supersedable: quiet && firstPaint }) &&
          (!quiet || replay.ticks.at(-1).geometry_id === tick.geometry_id)) break;
    }
  } finally {
    loadingHead = false;
  }
}

function updateTransport() {
  const states = { waiting: "等待 D 发布首块", rejected: "已丢弃异常发布", stale: "发布暂不可用" };
  const label = !connected || transportLost ? "断线 · 保留上次确认" :
    states[liveState?.status] ?? (realtime ? "实时接收中" : "历史暂停 · 仍在接收");
  $("transport").textContent = [label, liveState?.cutoff_ns && `最新截止 ${liveState.cutoff_ns} ns`,
    liveState?.error].filter(Boolean).join(" · ");
  const at = received.get(current?.geometry_id);
  $("geometry-wall").textContent = at === undefined ? "—" : `${Math.max(0, Math.round(performance.now() - at))} ms`;
  const delay = liveState?.link_delay_ms;
  $("link-delay").hidden = delay === null || delay === undefined;
  if (!$("link-delay").hidden) $("link-delay").textContent = `模拟链路 · 配置单向附加 ${delay} ms`;
  const latest = liveState?.cutoff_ns;
  for (const [id, timestamp] of [["original-received-age", current?.captured_at_ns],
    ["geometry-received-age", current?.geometry_cutoff_ns]]) {
    $(id).textContent = latest && timestamp ? `${BigInt(latest) - BigInt(timestamp)} ns（源时钟）` : "—";
  }
}

async function poll() {
  if (connected) {
    try {
      const requested = performance.now();
      const response = await fetch("/live.json", { cache: "no-store", signal: AbortSignal.timeout(3500) });
      if (!response.ok) throw new Error(`本地发布接口 HTTP ${response.status}`);
      const headers = performance.now();
      let state = await response.json();
      const parsed = performance.now();
      if (transportLost) emit("transport_reconnected");
      transportLost = false;
      if (state.discarded > (liveState?.discarded ?? 0)) {
        emit("update_discarded", { count: state.discarded, error: state.error });
      }
      if (resident && state.scene && state.scene.scene_id === liveState?.scene?.scene_id &&
          state.cutoff_ns != null && liveState.cutoff_ns != null &&
          BigInt(state.cutoff_ns) < BigInt(liveState.cutoff_ns)) {
        emit("stale_publication", { sequence: state.sequence, cutoff_ns: state.cutoff_ns });
        state = liveState;
      }
      const changed = state.revision !== liveState?.revision;
      // Accepted media and history remain stable across producer generations.
      liveState = state;
      if (changed && state.scene) {
        const chosen = replay?.ticks[index]?.cutoff_ns ?? current?.cutoff_ns;
        setReplay(state.scene, { request_started_ms: requested, http_headers_ms: headers, http_parsed_ms: parsed });
        if (!realtime && chosen) {
          const historical = replay.ticks.findIndex((tick) => tick.cutoff_ns === chosen);
          if (historical >= 0) $("timeline").value = index = historical;
        }
      }
      void followHead();
    } catch (error) {
      if (!transportLost) emit("transport_disconnected", { error: error.message });
      transportLost = true;
    }
  }
  updateTransport();
  setTimeout(poll, 500);
}

function bindControls() {
  $("review-layer").onchange = () => {
    reviewMode = $("review-layer").value;
    showReview();
  };
  $("timeline").oninput = () => {
    const target = Number($("timeline").value);
    setRealtime(false);
    pause();
    void select(target);
  };
  $("previous").onclick = () => { setRealtime(false); pause(); void select(index - 1); };
  $("next").onclick = () => { setRealtime(false); pause(); void select(index + 1); };
  $("camera").onchange = () => { pause(); void select(index); };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.onclick = (event) => { pause(); view = button.dataset.view; void select(index, { inputAt: event.timeStamp }); };
  }
  $("play").onclick = () => {
    if (playing) {
      holdConfirmed();
      $("status").textContent = "已暂停";
      return;
    }
    setRealtime(false);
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
    if (live) updateTransport();
  };
  $("live-mode").onclick = () => setRealtime(!realtime);
}

async function boot() {
  bindControls();
  if (live) {
    $("live-mode").hidden = false;
    $("transport").hidden = false;
    $("wall-age").hidden = false;
    $("photo-live-age").hidden = false;
    $("map-live-age").hidden = false;
    $("status").textContent = "等待可读的 D 快照";
    void poll();
    return;
  }
  const response = await fetch("/library.json");
  if (!response.ok) throw new Error(`索引 HTTP ${response.status}`);
  const catalog = await response.json();
  const scene = catalog.scenes.find((entry) => entry.sensor_replay);
  if (!scene) throw new Error("同步回放需要 B 原片索引和 D 截止几何");
  setReplay(scene);
  await select(index);
}

boot().catch((error) => {
  $("status").textContent = error.message;
  emit("replay_error", { error: error.message });
});
