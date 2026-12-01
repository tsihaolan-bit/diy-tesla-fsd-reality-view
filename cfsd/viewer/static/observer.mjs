import { ageMs, observationDraft, PROFILES, SnapshotState } from "./state.mjs";

const $ = (id) => document.getElementById(id);
const root = $("renderers");
const query = new URLSearchParams(location.search);
const pixelRatio = Math.max(.25, Math.min(2, Number(query.get("dpr")) || 1));
const nowStarted = performance.now();
const slots = new Map();
const cachedMedia = new Map();
const cameraButtons = [...document.querySelectorAll("[data-camera]")];
const layerButtons = [...document.querySelectorAll("[data-mode]")];
const statusLabels = {
  idle: "等待快照", pending: "等待确认 · 保留当前画面", ready: "快照已确认",
  failed: "读取失败 · 保留当前画面", offline: "模拟断连", timeout: "请求超时", loss: "丢包超时",
};
const kindLabels = { geometry: "几何重建", original: "原始前视", ai_repair: "AI 修复", ai_completion: "AI 补全" };
const projections = { tesla: ["follow", "跟随"], side: ["side", "侧视"], top: ["bev", "鸟瞰"] };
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

function buildRenderer(bundle) {
  if (slots.has(bundle)) return slots.get(bundle);
  for (const [key, slot] of slots) {
    if (slots.size < 2) break;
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
  if (cachedMedia.size > 40) cachedMedia.delete(cachedMedia.keys().next().value);
  return job;
}

async function prepareSnapshot(snapshot, isCurrent) {
  const slot = buildRenderer(snapshot.bundle);
  if (!slot.bridge) await waitForRenderer(slot, isCurrent);
  await slot.bridge.prepareFrame(snapshot.frame_index);
  if (snapshot.front && isCurrent()) {
    // Geometry confirmation stays available even when its optional original photograph is missing.
    await mediaElement({ type: "image", url: snapshot.front }).catch(() => {});
  }
  const valid = () => slot.frame.isConnected && slot.bridge.preparedFrame(snapshot.frame_index);
  return {
    valid,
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

const state = new SnapshotState({ prepare: prepareSnapshot, changed: render });

function showStamp(id, stamp) {
  $(id).textContent = stamp ? `${stamp.ns} ns · ${stamp.clock_domain}` : "未知";
}

function visibleObservation(snapshot) {
  if (!snapshot) return null;
  if (mode === "original") return snapshot.front_captured;
  const layer = snapshot.layers[mode];
  if (mode !== "geometry" && layer?.media?.status !== "available") return null;
  return layer?.observed ?? snapshot.observed;
}

function dataAge() {
  const observed = visibleObservation(state.current?.snapshot);
  const age = ageMs(observed, scene, performance.now() - nowStarted, BigInt(Date.now()) * 1000000n);
  $("age").textContent = age == null ? "未知" : `${(age / 1000).toFixed(2)} s`;
}

function showMedia(container, asset, description, fallback, key, selected) {
  container.replaceChildren();
  if (asset?.status !== "available" || (!state.link.online && !cachedMedia.has(asset.url))) {
    container.textContent = fallback;
    return;
  }
  container.textContent = "读取媒体…";
  mediaElement(asset).then((element) => {
    if (selected() !== key) return;
    if (element.tagName === "IMG") element.alt = description;
    else element.setAttribute("aria-label", description);
    container.replaceChildren(element);
  }).catch((error) => {
    if (selected() === key) {
      container.textContent = fallback;
      if (container.id === "mask-sample") $("mask-status").textContent = `未知 · ${error.message}`;
    }
  });
}

function renderLayer(snapshot) {
  const layer = snapshot?.layers[mode];
  const synthetic = scene?.source === "synthetic";
  const available = Boolean(snapshot && (mode === "geometry"
    || (mode === "original" ? snapshot.front : layer?.media?.status === "available")));
  const provenance = mode === "original" && !synthetic && scene?.source !== "unspecified"
    ? "实拍原片" : kindLabels[mode];
  $("provenance").textContent = !snapshot ? "等待画面"
    : synthetic ? `合成演示 · ${provenance}` : provenance;
  if (snapshot && !available) $("provenance").textContent += " · 未知";
  if (snapshot && scene?.source === "unspecified") $("provenance").textContent += " · 来源未声明";
  if (layer?.freshness === "historical") $("provenance").textContent += " · 历史产物";
  showStamp("completed", snapshot && (layer?.completed ?? (mode === "geometry" ? snapshot.completed : null)));
  const online = state.link.online;
  const key = JSON.stringify([scene?.scene_id, snapshot?.snapshot_id, mode, online]);

  if (key !== shownMediaKey) {
    shownMediaKey = key;
    const box = $("media-view");
    for (const clip of box.querySelectorAll("video")) clip.pause();
    box.hidden = !snapshot || mode === "geometry";
    if (box.hidden) box.replaceChildren();
    else {
      const asset = mode === "original"
        ? (snapshot.front && { url: snapshot.front, type: "image", status: "available" })
        : layer?.media;
      showMedia(box, asset, provenance, "未知 · 图层缺失或不可用", key, () => shownMediaKey);
    }
  }

  const maskKey = JSON.stringify([key, camera]);
  if (maskKey !== projectedMaskKey) {
    projectedMaskKey = maskKey;
    const box = $("mask-sample");
    for (const clip of box.querySelectorAll("video")) clip.pause();
    const projection = projections[camera];
    const fixed = projection && layer?.masks?.[projection[0]];
    const mask = fixed || layer?.mask;
    box.hidden = mask?.status !== "available";
    if (box.hidden) {
      box.replaceChildren();
      $("mask-status").textContent = mask?.status === "unsupported" ? "未知 · 掩码格式或极性不支持"
        : mode === "original" ? "原始画面 · 未声明几何掩码" : "未知 · 未提供可用掩码";
    } else if (!online && !cachedMedia.has(mask.url)) {
      $("mask-status").textContent = "未知 · 掩码未缓存";
      box.hidden = true;
    } else {
      const polarity = mask.polarity === "white_unknown" ? "白色为未知" : "白色为已观测";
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
  if (visualContext !== snapshot) {
    visualContext = snapshot;
    draft = null;
  }
  $("link-badge").textContent = link.online ? "模拟在线" : "模拟断连";
  $("link-badge").classList.toggle("offline", !link.online);
  $("online").textContent = link.online ? "模拟断连" : "恢复链路";
  $("confirmed").textContent = snapshotLabel(confirmed?.snapshot);
  $("confirmed").title = confirmed?.snapshot.snapshot_id ?? "";
  $("roundtrip").textContent = state.roundtrip == null ? "—" : `${state.roundtrip.toFixed(1)} ms`;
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
$("ai").addEventListener("change", () => {
  for (const button of layerButtons) if (button.dataset.mode.startsWith("ai")) button.disabled = !$("ai").checked;
  if (!$("ai").checked && mode.startsWith("ai")) setMode("geometry");
});
function setMode(newMode) {
  mode = newMode;
  for (const button of layerButtons) button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  render();
}
for (const button of layerButtons) button.addEventListener("click", () => setMode(button.dataset.mode));
for (const button of cameraButtons) button.addEventListener("click", () => {
  camera = button.dataset.camera;
  for (const other of cameraButtons) other.setAttribute("aria-pressed", String(other === button));
  active?.bridge.selectCamera(camera);
  if (mode !== "geometry") setMode("geometry");
  else render();
});
$("draft").addEventListener("click", () => {
  draft = observationDraft(scene, state.current?.snapshot, camera);
  render();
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
  inspect: () => ({
    current: state.current?.snapshot.snapshot_id, confirmed: state.confirmed?.snapshot.snapshot_id,
    status: state.status, discarded: state.discarded, online: state.link.online,
    renderer: active?.bridge.info(), scope: scene?.scope, desired: state.desired?.snapshot.snapshot_id,
    activeBundle: active?.bundle, slots: slots.size,
  }),
};
boot().catch((error) => {
  $("empty-detail").textContent = error.message;
  $("network-status").textContent = "场景目录不可用";
});
setInterval(dataAge, 300);
