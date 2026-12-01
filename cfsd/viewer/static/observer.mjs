import { ageMs, maskFrameAt, observationDraft, PROFILES, SNAPSHOT_CACHE_LIMIT, SnapshotState } from "./state.mjs";

const $ = (id) => document.getElementById(id);
const root = $("renderers");
const query = new URLSearchParams(location.search);
const pixelRatio = Math.max(.25, Math.min(2, Number(query.get("dpr")) || 1));
const nowStarted = performance.now();
const slots = new Map();
const cachedMedia = new Map();
const RENDERER_LIMIT = 2;
const MEDIA_LIMIT = 40;
const cameraButtons = [...document.querySelectorAll("[data-camera]")];
const layerButtons = [...document.querySelectorAll("[data-mode]")];
const statusLabels = {
  idle: "等待快照", pending: "等待确认 · 保留当前画面", ready: "快照已确认",
  failed: "读取失败 · 保留当前画面", offline: "模拟断连", timeout: "请求超时", loss: "丢包超时",
};
const kindLabels = { geometry: "几何重建", original: "原始前视", projection: "几何投影记录", ai_repair: "AI 修复", ai_completion: "AI 补全" };
const projections = { tesla: ["follow", "跟随"], side: ["side", "侧视"], top: ["bev", "鸟瞰"] };
const directions = { front: "向前", forward: "向前", left: "向左", right: "向右", rear: "向后", down: "向下", up: "向上" };
const sourceLabels = { synthetic: "合成演示", simulated: "模拟采集", captured: "实拍记录", replayed: "历史数据回放", unknown: "来源性质未知" };
let scenes = [];
let scene = null;
let camera = "tesla";
let mode = "geometry";
let active = null;
let projectedMaskKey;
let shownMediaKey;
let playing = false;
let playerRevision = 0;
let draft = null;
let visualContext;
let lastEvent;
let preferredOriginal;
let shownCameras;
let sequenceCleanup;

function buildRenderer(bundle) {
  if (slots.has(bundle)) return slots.get(bundle);
  for (const [key, slot] of slots) {
    if (slots.size < RENDERER_LIMIT) break;
    if (slot === active) continue;
    slot.frame.remove();
    slots.delete(key);
  }
  const frame = document.createElement("iframe");
  frame.title = "上游 Spark 三维视图";
  frame.tabIndex = -1;
  const args = new URLSearchParams({
    d: `/bundles/${bundle}`, car: "0", traffic: "0", play: "0", dpr: String(pixelRatio),
    ...(scene.scope === "cutoff" ? { ground: "0", scope: "cutoff" } : {}),
  });
  frame.src = `/render/viewer3d.html?${args}`;
  root.append(frame);
  const slot = { frame, bundle, bridge: null };
  slots.set(bundle, slot);
  return slot;
}

async function waitForRenderer(slot, isCurrent) {
  while (slot.frame.isConnected && isCurrent()) {
    const bridge = slot.frame.contentWindow?.diyObserverBridge;
    if (bridge?.error()) throw new Error(bridge.error());
    if (bridge?.ready() && bridge.info().frames > 0 && bridge.info().activeSplats > 0) {
      slot.bridge = bridge;
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 45));
  }
  throw new Error("三维准备已作废");
}

function mediaElement(asset) {
  const request = cachedMedia.get(asset.url);
  if (request) return request;
  const job = new Promise((resolve, reject) => {
    const video = asset.type === "video";
    const element = document.createElement(video ? "video" : "img");
    const ready = video ? "loadeddata" : "load";
    element.addEventListener(ready, () => resolve(element), { once: true });
    element.addEventListener("error", () => reject(new Error("媒体未找到或浏览器无法解码")), { once: true });
    if (video) {
      element.preload = "auto";
      element.playsInline = true;
      element.muted = true;
      element.controls = true;
    }
    element.src = asset.url;
  });
  cachedMedia.set(asset.url, job);
  job.catch(() => cachedMedia.delete(asset.url));
  if (cachedMedia.size > MEDIA_LIMIT) cachedMedia.delete(cachedMedia.keys().next().value);
  return job;
}

async function prepareSnapshot(snapshot, isCurrent) {
  const slot = buildRenderer(snapshot.bundle);
  const rendererStart = performance.now(), rendererCached = Boolean(slot.bridge);
  if (!slot.bridge) await waitForRenderer(slot, isCurrent);
  const rendererReady = rendererCached ? 0 : performance.now() - rendererStart;
  await slot.bridge.prepareFrame(snapshot.frame_index);
  if (isCurrent()) {
    // Keep camera choices on an already confirmed snapshot available offline.
    const photos = snapshot.cameras?.map((photo) => photo.media) ??
      (snapshot.front ? [{ type: "image", url: snapshot.front }] : []);
    await Promise.all(photos.map((asset) => mediaElement(asset).catch(() => {})));
  }
  const valid = () => slot.frame.isConnected && slot.bridge.preparedFrame(snapshot.frame_index);
  return {
    valid,
    timing: { renderer_cached: rendererCached, renderer_ready_ms: rendererReady },
    activate() {
      if (!valid()) throw new Error("该三维快照已从本地缓存移除");
      if (slot.bridge.info().camera !== camera) slot.bridge.selectCamera(camera);
      slot.bridge.activateFrame(snapshot.frame_index);
      if (active !== slot) {
        if (active) {
          active.frame.classList.remove("active");
          active.bridge.setRendering(false);
        }
        slot.frame.classList.add("active");
        slot.bridge.setRendering(true);
        active = slot;
      }
    },
  };
}

const state = new SnapshotState({ prepare: prepareSnapshot, changed: render,
  snapshotAge: (snapshot) => observationAge(snapshot.observed) });

function showStamp(id, stamp) {
  $(id).textContent = stamp ? `${stamp.ns} ns · ${stamp.clock_domain}` : "未知";
}

function originalPhoto(snapshot) {
  if (!snapshot) return null;
  if (snapshot.cameras) {
    return snapshot.cameras.find((item) => item.camera_id === preferredOriginal)
      ?? snapshot.cameras.find((item) => item.camera_id === scene?.primary_camera_id)
      ?? snapshot.cameras[0] ?? null;
  }
  return snapshot.front ? { media: { url: snapshot.front, type: "image", status: "available" },
    captured: snapshot.front_captured, role: "legacy" } : null;
}

function renderCameraPicker(snapshot, photo) {
  const list = snapshot?.cameras;
  $("original-picker").hidden = mode !== "original" || !list;
  if (!list) return;
  const select = $("original-camera");
  if (list !== shownCameras) {
    shownCameras = list;
    select.replaceChildren(...list.map((item) => new Option(
      `${item.camera_id} · ${directions[item.direction] ?? item.direction}`, item.camera_id)));
  }
  select.disabled = list.length === 0;
  select.value = photo?.camera_id ?? "";
  const primary = scene?.primary_camera_id;
  const absent = primary ? !list.some((item) => item.camera_id === primary) : !list.some((item) => item.role === "front");
  $("camera-notice").textContent = [absent ? "无已确认前相机原片" : null,
    photo ? `${photo.frame_id} · ${photo.captured.ns} ns` : null].filter(Boolean).join(" · ");
}

function visibleObservation(snapshot) {
  if (!snapshot) return null;
  if (mode === "original") return originalPhoto(snapshot)?.captured ?? null;
  const layer = activeLayer(snapshot);
  if (mode !== "geometry" && layer?.media?.status !== "available") return null;
  return layer?.observed ?? snapshot.observed;
}

function activeLayer(snapshot) {
  const layer = snapshot?.layers[mode === "projection" ? "geometry" : mode];
  return layer?.projections ? layer.projections[projections[camera]?.[0]] : layer;
}

function observationAge(observed) {
  return ageMs(observed, scene, performance.now() - nowStarted, BigInt(Date.now()) * 1000000n);
}

function dataAge() {
  const age = observationAge(visibleObservation(state.current?.snapshot));
  $("age").textContent = age == null ? "未知" : `${(age / 1000).toFixed(2)} s`;
  return age;
}

function showMedia(container, asset, description, fallback, key, selected) {
  container.replaceChildren();
  if (asset?.status !== "available" || (!state.link.online && !cachedMedia.has(asset.url))) {
    container.textContent = fallback;
    return Promise.resolve(null);
  }
  container.textContent = "读取媒体…";
  return mediaElement(asset).then((element) => {
    if (selected() !== key) return null;
    if (element.tagName === "IMG") element.alt = description;
    else element.setAttribute("aria-label", description);
    container.replaceChildren(element);
    return element;
  }).catch((error) => {
    if (selected() === key) {
      container.textContent = fallback;
      if (container.id === "mask-sample") $("mask-status").textContent = `未知 · ${error.message}`;
    }
    return null;
  });
}

async function showComparison(box, layer, key) {
  box.textContent = "正在载入几何对照…";
  try {
    const assets = [layer.comparison, layer.media, layer.mask];
    if (assets.some((item) => item?.status !== "available" || !state.link.online && !cachedMedia.has(item.url))) {
      throw new Error("对照资源或缓存不完整");
    }
    const [original, enhanced, mask] = await Promise.all(assets.map(mediaElement));
    if (shownMediaKey !== key) return;
    const width = original.naturalWidth, height = original.naturalHeight;
    if (!width || !height || [enhanced, mask].some((image) => image.naturalWidth !== width || image.naturalHeight !== height)) {
      throw new Error("几何、增强图和掩码的尺寸不同");
    }
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(original, 0, 0);
    const output = ctx.getImageData(0, 0, width, height);
    ctx.drawImage(enhanced, 0, 0);
    const changes = ctx.getImageData(0, 0, width, height);
    ctx.drawImage(mask, 0, 0);
    const pixels = ctx.getImageData(0, 0, width, height).data;
    let count = 0;
    for (let i = 0; i < pixels.length; i += 4) {
      if (pixels[i] < 128) continue;
      output.data.set(changes.data.subarray(i, i + 4), i);
      count++;
    }
    ctx.putImageData(output, 0, 0);
    box.dataset.changedPixels = String(count);
    const view = document.createElement("div");
    view.className = "comparison";
    const baseline = original.cloneNode();
    baseline.alt = "D 原始几何投影";
    for (const [label, image] of [["D 原始几何投影", baseline],
      [count ? `${kindLabels[mode]} · ${count} 像素` : `${kindLabels[mode]} · 无改动`, canvas]]) {
      const figure = document.createElement("figure");
      const caption = document.createElement("figcaption");
      caption.textContent = label;
      figure.append(caption, image);
      view.append(figure);
    }
    box.replaceChildren(view);
  } catch (error) {
    if (shownMediaKey === key) box.textContent = `未知 · ${error.message}`;
  }
}

function showSequence(box, mask, video, key, prefix) {
  let handle;
  let current;
  const abort = new AbortController();
  function update(seconds) {
    const frame = maskFrameAt(mask.frames, seconds);
    const frameKey = frame?.frame_index ?? -1;
    if (current === frameKey || projectedMaskKey !== key) return;
    current = frameKey;
    const selected = () => (projectedMaskKey === key ? current : null);
    box.dataset.maskFrame = String(frameKey);
    $("mask-status").textContent = frame?.status === "available" ?
      `${prefix}图片序列 · 帧 ${frameKey} · ${frame.presentation_time_ns} ns` : "未知 · 该媒体时间没有掩码";
    showMedia(box, frame, "与视频时间对齐的掩码", "未知 · 掩码不可用", frameKey, selected).then((image) => {
      if (image && selected() === frameKey && (image.naturalWidth !== video.videoWidth || image.naturalHeight !== video.videoHeight)) {
        box.textContent = "未知 · 视频与掩码尺寸不符";
        $("mask-status").textContent = box.textContent;
      }
    });
  }
  function decoded(_now, { mediaTime }) {
    if (abort.signal.aborted) return;
    update(mediaTime);
    handle = video.requestVideoFrameCallback(decoded);
  }
  const readPosition = () => update(video.currentTime);
  video.addEventListener("seeked", readPosition, { signal: abort.signal });
  if (video.requestVideoFrameCallback) handle = video.requestVideoFrameCallback(decoded);
  else video.addEventListener("timeupdate", readPosition, { signal: abort.signal });
  readPosition();
  sequenceCleanup = () => {
    abort.abort();
    if (handle != null) video.cancelVideoFrameCallback(handle);
  };
}

function renderLayer(snapshot) {
  const layer = activeLayer(snapshot);
  const photo = mode === "original" ? originalPhoto(snapshot) : null;
  renderCameraPicker(snapshot, photo);
  const sourceLabel = sourceLabels[scene?.source_profile?.nature];
  const available = Boolean(snapshot && (mode === "geometry"
    || (mode === "original" ? photo : layer?.media?.status === "available")));
  const provenance = mode === "original" && snapshot?.cameras
    ? `原始相机${photo ? ` · ${photo.camera_id}` : ""}` : kindLabels[mode];
  $("provenance").textContent = !snapshot ? "等待画面"
    : sourceLabel ? `${sourceLabel} · ${provenance}` : provenance;
  if (snapshot && !available) $("provenance").textContent += " · 未知";
  if (layer?.backend === "mock") $("provenance").textContent += " · 模拟增强（mock）";
  $("provenance").title = scene?.source_profile ? Object.values(scene.source_profile).join(" · ") : "";
  if (layer?.freshness === "historical") $("provenance").textContent += " · 历史产物";
  showStamp("completed", snapshot && (layer?.completed ?? (mode === "geometry" ? snapshot.completed : null)));
  const online = state.link.online;
  const key = JSON.stringify([scene?.scene_id, snapshot?.snapshot_id, mode, online, photo?.camera_id,
    layer?.comparison ? camera : null]);

  if (key !== shownMediaKey) {
    shownMediaKey = key;
    const box = $("media-view");
    delete box.dataset.changedPixels;
    for (const clip of box.querySelectorAll("video")) clip.pause();
    box.hidden = !snapshot || mode === "geometry";
    if (box.hidden) box.replaceChildren();
    else if (layer?.comparison) showComparison(box, layer, key);
    else {
      const asset = mode === "original" ? photo?.media : layer?.media;
      showMedia(box, asset, provenance, "未知 · 图层缺失或不可用", key, () => shownMediaKey).then((element) => {
        if (element?.tagName === "VIDEO" && shownMediaKey === key) {
          projectedMaskKey = null;
          renderLayer(snapshot);
        }
      });
    }
  }

  const maskKey = JSON.stringify([key, camera]);
  if (maskKey !== projectedMaskKey) {
    projectedMaskKey = maskKey;
    const box = $("mask-sample");
    sequenceCleanup?.();
    sequenceCleanup = null;
    delete box.dataset.maskFrame;
    for (const clip of box.querySelectorAll("video")) clip.pause();
    const projection = projections[camera];
    const fixed = projection && layer?.masks?.[projection[0]];
    const mask = fixed || layer?.mask || (mode === "projection" && Object.values(layer?.masks ?? {})[0]);
    box.hidden = mask?.status !== "available";
    if (box.hidden) {
      box.replaceChildren();
      $("mask-status").textContent = mask?.status === "unsupported" ? "未知 · 掩码格式或极性不支持"
        : mode === "original" ? "原始画面 · 未声明几何掩码" : "未知 · 未提供可用掩码";
    } else if (mask.type === "sequence") {
      box.replaceChildren();
      const video = $("media-view").querySelector("video");
      if (video && mode !== "geometry") {
        const polarity = mask.polarity === "white_unknown" ? "白色为未知" : "白色为已观测";
        showSequence(box, mask, video, maskKey, `${polarity} · `);
      } else $("mask-status").textContent = "未知 · 需要同一图层的视频播放时钟";
    } else if (!online && !cachedMedia.has(mask.url)) {
      $("mask-status").textContent = "未知 · 掩码未缓存";
      box.hidden = true;
    } else {
      const polarity = { white_unknown: "白色为未知", white_changed: "白色为该类改动" }[mask.polarity] ?? "白色为已观测";
      const projectionName = fixed ? `${projection[1]}投影 · ` : "";
      $("mask-status").textContent = `${projectionName}${mask.type === "video" ? "视频" : "图片"}掩码 · ${polarity}`;
      showMedia(box, mask, `固定投影掩码 · ${polarity}`, "未知 · 掩码不可用", maskKey, () => projectedMaskKey);
    }
  }
}

function snapshotLabel(snapshot) {
  if (!snapshot) return "—";
  return snapshot.parent_snapshot_id ? snapshot.snapshot_id.slice(snapshot.parent_snapshot_id.length + 1)
    : snapshot.snapshot_id;
}

function render() {
  const { current, desired, confirmed, status, error, link } = state;
  const snapshot = current?.snapshot;
  const expected = desired?.snapshot;
  document.querySelector('[data-mode="projection"]').hidden = !snapshot?.layers.geometry?.media;
  if (visualContext !== snapshot) {
    visualContext = snapshot;
    draft = null;
  }
  $("link-badge").textContent = link.online ? "模拟在线" : "模拟断连";
  $("link-badge").classList.toggle("offline", !link.online);
  $("online").textContent = link.online ? "模拟断连" : "恢复链路";
  $("confirmed").textContent = snapshotLabel(confirmed?.snapshot);
  $("confirmed").title = confirmed?.snapshot.snapshot_id ?? "";
  const millis = (value) => value == null ? "—" : `${value.toFixed(1)} ms`;
  $("roundtrip").textContent = millis(state.lastTiming?.total_ms);
  $("link-wait").textContent = millis(state.lastTiming?.link_wait_ms);
  $("render-ready").textContent = millis(state.lastTiming?.renderer_ready_ms);
  $("discarded").textContent = state.discarded;
  $("empty").hidden = Boolean(snapshot);
  $("empty-detail").textContent = status === "offline" && !current ? "断连时没有已确认缓存" : error ?? "";
  $("network-status").textContent = [
    statusLabels[status], status !== "ready" && expected ? snapshotLabel(expected) : null, error,
  ].filter(Boolean).join(" · ");
  $("current").textContent = snapshot
    ? `${snapshotLabel(snapshot)} · ${current.index < confirmed.index ? "历史回看" : "最后确认"}`
    : "尚无已确认快照";
  $("current").title = snapshot ? [snapshot.parent_snapshot_id,
    ...snapshot.source_frames.map((f) => `${f.frame_id} · ${f.captured.ns} ns · ${f.captured.clock_domain}`),
  ].filter(Boolean).join("\n") : "";
  $("scope").textContent = !scene ? "" : scene.scope === "cutoff"
    ? "独立截止快照" : "全序列离线回放 · 几何可含后时段资料";
  $("timeline").value = desired?.index ?? 0;
  $("t").textContent = snapshot ? `${snapshot.t.toFixed(4)} s` : "—";
  showStamp("observed", visibleObservation(snapshot));
  showStamp("received", snapshot?.received);
  $("world").textContent = scene?.coordinates?.source_world_frame ?? "未知";
  $("world").title = scene?.coordinates?.source_origin_m ? JSON.stringify(scene.coordinates.source_origin_m) : "";
  dataAge();
  renderLayer(snapshot);

  $("draft").disabled = !scene?.map_frame || !snapshot;
  $("draft-json").hidden = !draft;
  $("draft-json").textContent = draft ? JSON.stringify(draft, null, 2) : "";
  $("draft-help").textContent = !scene?.map_frame ? "需要已声明的地图坐标系。"
    : "将当前视角绑定到快照，仅在本页检查。";
  if (lastEvent !== state.events[0]) {
    lastEvent = state.events[0];
    $("events").replaceChildren(...state.events.map((event) => {
      const li = document.createElement("li");
      li.textContent = event;
      return li;
    }));
  }
}

function selectIndex(index) {
  if (!scene) return Promise.resolve();
  const safe = Math.max(0, Math.min(scene.snapshots.length - 1, index));
  return state.select(scene.snapshots[safe], safe);
}

async function selectScene(next) {
  pause();
  scene = next;
  state.sceneId = scene.scene_id;
  state.record("scene", { scene_id: scene.scene_id });
  preferredOriginal = undefined;
  draft = null;
  for (const slot of slots.values()) slot.frame.remove();
  slots.clear();
  active = null;
  state.clear();
  setMode("geometry");
  $("timeline").max = scene.snapshots.length - 1;
  await selectIndex(0);
}

function pause() {
  playing = false;
  playerRevision++;
  $("play").textContent = "播放";
  $("play").setAttribute("aria-pressed", "false");
}

async function play() {
  playing = true;
  const revision = ++playerRevision;
  $("play").textContent = "暂停";
  $("play").setAttribute("aria-pressed", "true");
  while (playing && revision === playerRevision && state.link.online) {
    const start = performance.now();
    const index = ((state.current?.index ?? -1) + 1) % scene.snapshots.length;
    const gap = index > 0 ? (scene.snapshots[index].t - scene.snapshots[index - 1].t) * 1000 : 120;
    await selectIndex(index);
    if (state.status !== "ready") break;
    await new Promise((resolve) => setTimeout(resolve, Math.max(0, gap - (performance.now() - start))));
  }
  if (revision === playerRevision) pause();
}

$("scene").addEventListener("change", () => selectScene(scenes.find((item) => item.scene_id === $("scene").value)));
$("timeline").addEventListener("input", (event) => {
  pause();
  selectIndex(event.target.valueAsNumber);
});
for (const [id, delta] of [["previous", -1], ["next", 1]]) {
  $(id).addEventListener("click", () => {
    pause();
    selectIndex((state.desired?.index ?? 0) + delta);
  });
}
$("play").addEventListener("click", () => {
  if (playing) {
    pause();
    state.pausePending();
  }
  else if (scene && state.link.online) play();
});
$("online").addEventListener("click", () => {
  pause();
  state.setOnline(!state.link.online);
  if (state.link.online && state.desired) selectIndex(state.desired.index);
});
$("profile").addEventListener("change", () => state.setProfile(PROFILES[$("profile").value]));
$("original-camera").addEventListener("change", (event) => {
  preferredOriginal = event.target.value;
  state.record("original_camera", { camera_id: preferredOriginal, snapshot_id: state.current?.snapshot.snapshot_id });
  render();
});
$("ai").addEventListener("change", () => {
  for (const button of layerButtons) if (button.dataset.mode.startsWith("ai")) button.disabled = !$("ai").checked;
  if (!$("ai").checked && mode.startsWith("ai")) setMode("geometry");
});
function setMode(newMode) {
  mode = newMode;
  state.record("layer", { layer: mode, snapshot_id: state.current?.snapshot.snapshot_id });
  for (const button of layerButtons) button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  render();
}
for (const button of layerButtons) button.addEventListener("click", () => setMode(button.dataset.mode));
for (const button of cameraButtons) button.addEventListener("click", () => {
  camera = button.dataset.camera;
  state.record("view", { view: camera, snapshot_id: state.current?.snapshot.snapshot_id });
  for (const other of cameraButtons) other.setAttribute("aria-pressed", String(other === button));
  active?.bridge.selectCamera(camera);
  if (mode === "original" || mode === "projection") setMode("geometry");
  else render();
});
$("draft").addEventListener("click", () => {
  const snapshot = state.current?.snapshot;
  const original = mode === "original" ? originalPhoto(snapshot) : null;
  draft = observationDraft(scene, snapshot, camera, Date.now(),
    { layer: mode, camera_id: original?.camera_id, camera_frame: original?.frame_id });
  if (draft) state.record("draft", { draft });
  render();
});

function sessionRecord() {
  const snapshot = state.current?.snapshot;
  return {
    schema_version: "2.0", scene_id: scene?.scene_id, source: scene?.source_profile,
    input_sha256: scene?.input_sha256 ?? null,
    coordinates: scene?.coordinates ?? null, snapshot_id: snapshot?.snapshot_id ?? null,
    cutoff: visibleObservation(snapshot), data_age_ms: dataAge(), view: camera, layer: mode,
    camera_id: mode === "original" ? originalPhoto(snapshot)?.camera_id ?? null : null,
    simulated_network: true, exported_at: new Date().toISOString(),
    renderer: active?.bridge.info() ?? null, pixel_ratio_cap: pixelRatio,
    caches: { renderers: slots.size, snapshots: state.cache.size, media: cachedMedia.size,
      limits: { renderers: RENDERER_LIMIT, snapshots: SNAPSHOT_CACHE_LIMIT, media: MEDIA_LIMIT } },
    counts: state.counts, events: state.journal, discarded: state.discarded, draft,
  };
}

$("export-session").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(sessionRecord(), null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "diy-observation-session.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

async function boot() {
  if (query.get("network") === "offline") state.setOnline(false);
  const response = await fetch("/library.json");
  if (!response.ok) throw new Error(`目录 HTTP ${response.status}`);
  ({ scenes } = await response.json());
  for (const item of scenes) $("scene").add(new Option(item.title, item.scene_id));
  $("scene").value = scenes.some((item) => item.scene_id === query.get("scene"))
    ? query.get("scene") : scenes[0].scene_id;
  await selectScene(scenes.find((item) => item.scene_id === $("scene").value));
}

window.diyObserver = {
  session: sessionRecord,
  inspect: () => ({
    current: state.current?.snapshot.snapshot_id, confirmed: state.confirmed?.snapshot.snapshot_id,
    status: state.status, discarded: state.discarded, online: state.link.online,
    renderer: active?.bridge.info(), scope: scene?.scope, desired: state.desired?.snapshot.snapshot_id,
    activeBundle: active?.bundle, slots: slots.size,
    original: originalPhoto(state.current?.snapshot)?.camera_id ?? null,
    cameras: state.current?.snapshot.cameras ?? null, coordinates: scene?.coordinates ?? null,
    sourceProfile: scene?.source_profile ?? null,
  }),
};
boot().catch((error) => {
  $("empty-detail").textContent = error.message;
  $("network-status").textContent = "场景目录不可用";
});
setInterval(dataAge, 300);
