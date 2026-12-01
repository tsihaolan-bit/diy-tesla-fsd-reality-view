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
