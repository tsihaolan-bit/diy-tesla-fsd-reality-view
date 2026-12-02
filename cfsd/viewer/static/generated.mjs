const assetLabels = {
  original: "独立目标原片",
  diy: "纯 DIY · 同机位",
  generated: "可选结果",
  valid_mask: "可选结果有效掩码 · 白色有效",
};
const modelNames = { streetnvs: "StreetNVS", "anyview-dvs": "AnyView-DVS" };

async function imageFor(asset, label, signal) {
  const response = await fetch(asset.url, { signal });
  if (!response.ok) throw new Error(`图层 HTTP ${response.status}`);
  const image = new Image();
  image.alt = label;
  const blob = URL.createObjectURL(await response.blob());
  signal.addEventListener("abort", () => { image.removeAttribute("src"); URL.revokeObjectURL(blob); }, { once: true });
  try {
    image.src = blob;
    await image.decode();
    return image;
  } finally {
    URL.revokeObjectURL(blob);
  }
}

export function generatedReview({ emit, timeoutMs }) {
  const panel = document.getElementById("generated-review");
  const selector = document.getElementById("generated-model");
  const status = document.getElementById("generated-status");
  const info = document.getElementById("generated-binding");
  const images = document.getElementById("generated-views");
  let rows = [], diagnostic, selection, key, task;

  function reset() {
    task?.abort();
    task = null;
    info.textContent = "";
    images.replaceChildren();
    images.hidden = true;
  }

  async function display() {
    const name = selector.value;
    const row = rows.find((candidate) => selection?.geometry_id === candidate.snapshot_id &&
      selection.view === candidate.projection && selection.cutoff_ns === candidate.target_time_ns &&
      candidate.model.name === name);
    const next = row ? [name, row.snapshot_id, row.target_time_ns, row.assets.generated.sha256].join(":") :
      [name, diagnostic || "", row ?? "unavailable"].join(":");
    if (next === key) return;
    key = next;
    reset();
    if (diagnostic) {
      status.textContent = `旁路校验失败 · ${diagnostic}`;
      return;
    }
    if (name === "off") {
      status.textContent = "纯 DIY · 可选结果关闭";
      return;
    }
    if (!row) {
      status.textContent = "当前截止或视角与可选结果不符 · 保留纯 DIY";
      emit("generated_fallback", { reason: "stale", geometry_id: selection?.geometry_id, model: name });
      return;
    }
    const controller = new AbortController();
    task = controller;
    const deadline = setTimeout(() => controller.abort("timeout"), timeoutMs);
    const binding = { geometry_id: row.snapshot_id, cutoff_ns: row.geometry_cutoff_ns,
      target_time_ns: row.target_time_ns, target_frame_id: row.target_frame_id,
      target_camera_id: row.target_camera_id, projection: row.projection,
      model: name, model_mode: row.model.mode, model_commit: row.model.commit,
      source_frames: row.sources, target_projection_sha256: row.target_projection_sha256,
      assets: Object.fromEntries(Object.entries(row.assets).map(([id, asset]) => [id, asset.sha256])) };
    status.textContent = "加载同机位旁路对照 · 保留纯 DIY";
    try {
      const figures = await Promise.all(Object.entries(assetLabels).map(async ([id, label]) => {
        const image = await imageFor(row.assets[id], label, controller.signal);
        const figure = document.createElement("figure");
        const caption = document.createElement("figcaption");
        caption.textContent = label;
        figure.append(image, caption);
        return figure;
      }));
      if (task !== controller || controller.signal.aborted) return;
      const [original, ...others] = figures.map((figure) => figure.firstElementChild);
      if (others.some((image) => image.naturalWidth !== original.naturalWidth ||
          image.naturalHeight !== original.naturalHeight)) {
        throw new Error("旁路图像和有效掩码须使用同一目标像素网格");
      }
      const label = row.model.mode === "protocol_mock" ? "协议模拟 · 未运行模型" : "旁路推理产物";
      status.textContent = `${modelNames[name]} · ${label}`;
      info.textContent = `${row.scene_id} · ${row.snapshot_id} · ${row.sources.map((x) => x.camera_id).join(", ")} → ${row.target_camera_id}/${row.target_frame_id} · ${row.target_time_ns} ns · ${row.model.commit}`;
      images.replaceChildren(...figures);
      images.hidden = false;
      emit("generated_comparison_drawn", binding);
    } catch (error) {
      if (task !== controller) return;
      status.textContent = controller.signal.reason === "timeout" ?
        "旁路加载超时 · 保留纯 DIY" : "旁路资源不可读 · 保留纯 DIY";
      emit("generated_fallback", { ...binding, reason: controller.signal.reason === "timeout" ? "timeout" : "asset_error",
        error: error.message });
      reset();
    } finally {
      clearTimeout(deadline);
    }
  }

  selector.onchange = () => void display();
  return {
    catalog(scene) {
      panel.hidden = !("generated_views" in scene);
      if (panel.hidden) return;
      rows = scene.generated_views ?? [];
      diagnostic = scene.generated_error;
      void display();
    },
    select(current) {
      selection = current;
      if (!panel.hidden) void display();
    },
  };
}
