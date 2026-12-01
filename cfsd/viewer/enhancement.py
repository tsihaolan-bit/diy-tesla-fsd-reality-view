"""Verify C's indexed optional layers against the D build used by this replay."""

from hashlib import file_digest


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_index(root, d_build, read_json, relative):
    index = read_json(relative(root, "index.json"))
    if index.get("schema_version") != "diy-c-index/2":
        raise ValueError("Expected C enhancement index diy-c-index/2")
    hashes = index.get("input_files_sha256")
    if not isinstance(hashes, dict) or not hashes:
        raise ValueError("C index requires D input digests")
    for name, expected in hashes.items():
        path = relative(d_build, name)
        if digest(path) != expected:
            raise ValueError(f"C input digest differs from supplied D build: {name}")
    out = {}
    for row in index["views"]:
        file = relative(root, row["view"])
        view = read_json(file)
        sid, orientation = row["snapshot_id"], row["view_type"]
        if (orientation not in {"follow", "side", "bev"} or row["scene_id"] != index["scene_id"]
                or view["snapshot_id"] != sid or view["scene_id"] != row["scene_id"]):
            raise ValueError("C enhancement index identity mismatch")
        geometry_file = relative(file.parent, view["geometry"])
        geometry = read_json(geometry_file)
        required = ("scene_id", "snapshot_id", "frame_id", "observed_until_ns", "clock_domain")
        if (any(view[name] != geometry[name] for name in required)
                or geometry.get("view_type", orientation) != orientation):
            raise ValueError("C geometry and enhanced image identity mismatch")
        original = relative(geometry_file.parent, geometry["rgb_path"])
        expected_rgb = hashes.get(f"{row['source_path']}/views/{orientation}/rgb.png")
        if not expected_rgb or digest(original) != expected_rgb:
            raise ValueError("C geometry image is not the verified D geometry image")
        pixel_masks = view.get("pixel_masks") or {}
        enhanced = view.get("enhanced_rgb")
        key = sid, orientation
        if key in out:
            raise ValueError("Duplicate C snapshot/projection")
        out[key] = {
            "original": original,
            "enhanced": relative(file.parent, enhanced) if enhanced else None,
            "masks": {name: relative(file.parent, path) for name, path in pixel_masks.items()
                      if name in {"ai_repair", "ai_completion"} and path},
            "source_ids": view["source_frame_ids"],
            "backend": view.get("backend", index.get("mode", "unknown")),
            "reason": view.get("reason"),
            "completed_at_ns": view.get("completed_at_ns"),
            "completion_clock_domain": view.get("completion_clock_domain"),
            "observed_until_ns": view["observed_until_ns"],
            "clock_domain": view["clock_domain"],
        }
    return index["scene_id"], out


REVIEW_LAYERS = {
    "基础几何": "geometry", "独立评测相机": "reference", "观测支持": "support", "未知": "unknown",
    "再次显露": "revealed", "动态残影候选": "ghost", "CPU mock（可选）": "ai",
    "修复掩码": "repair", "补全掩码": "completion",
}


def review_layers(root, d_root, index, read_json, relative, timestamp, media):
    """Bind C's fixed side comparison to the exact rendered D projection."""
    panels = read_json(relative(root, "layers.json"))["panels"]
    if len(panels) > 64:
        raise ValueError("C review exceeds the panel limit")
    snapshots = {item["snapshot_id"]: item for item in index["snapshots"]}
    matches = {}
    for panel in panels:
        item = snapshots.get(panel["snapshot"])
        if not item:
            continue
        cutoff = timestamp(panel["cutoff_ns"])
        if int(cutoff) < int(timestamp(item["observation_cutoff_ns"])):
            raise ValueError("C evaluation cutoff precedes its geometry")
        baseline = relative(d_root, f"build/{item['path']}/views/side/rgb.png")
        reviewed = relative(root, panel["layers"]["基础几何"])
        if not baseline.is_file() or digest(baseline) != digest(reviewed):
            continue
        layers = {REVIEW_LAYERS[name]: media(root, {"path": path})
                  for name, path in panel["layers"].items() if name in REVIEW_LAYERS}
        matches.setdefault(panel["snapshot"], []).append({
            "name": panel["name"], "source": panel["source"], "cutoff_ns": cutoff,
            "projection": "side", "layers": layers, "geometry_sha256": digest(baseline),
        })
    return matches
