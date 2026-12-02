"""Mount an optional, fixed-camera result without modifying a D or B asset."""

import re

from .enhancement import digest


MODELS = {
    "streetnvs": "fd002eafa62589bd84d44f87e4fc8461fcec3354",
    "anyview-dvs": "11b7189e81087017265a72777a409896ea9f4098",
}
ASSETS = ("original", "diy", "generated", "valid_mask")


def verified_asset(root, item, relative):
    asset = relative(root, item["path"])
    if not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) or digest(asset) != item["sha256"]:
        raise ValueError("Generated review asset digest differs")
    return asset


def read_generated(root, d_root, index, scene, read_json, relative, timestamp, media):
    metadata = read_json(relative(root, "generated.json"))
    if metadata["schema_version"] != "diy-generated-view/1" or metadata["scene_id"] != scene["scene_id"]:
        raise ValueError("Generated review does not match the scene")
    recording = metadata["input_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", recording) or scene.get("input_sha256") not in (None, recording):
        raise ValueError("Generated review input digest differs")
    if len(metadata["views"]) > 32:
        raise ValueError("Generated review exceeds the panel limit")
    indexed = {row["snapshot_id"]: row for row in index["snapshots"]}
    results = []
    for row in metadata["views"]:
        item = indexed.get(row["snapshot_id"])
        if not item:
            continue
        snapshot = next(x for x in scene["snapshots"] if x["snapshot_id"] == row["snapshot_id"])
        cutoff, target = timestamp(row["geometry_cutoff_ns"]), timestamp(row["target_time_ns"])
        if (cutoff != snapshot["cutoff"]["ns"] or int(target) < int(cutoff)
                or row["clock_domain"] != snapshot["cutoff"]["clock_domain"]):
            raise ValueError("Generated review clocks or cutoffs differ")
        if row["projection"] not in {"follow", "side", "bev"} or not all(
            re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", row[name])
            for name in ("target_camera_id", "target_frame_id")
        ):
            raise ValueError("Generated review needs a fixed target camera and frame identity")
        sources = {(x["camera_id"], x["frame_id"], x["captured"]["ns"]) for x in snapshot["source_frames"]}
        used = [(x["camera_id"], x["frame_id"], timestamp(x["captured_at_ns"])) for x in row["sources"]]
        if not used or len(used) != len(set(used)) or any(x not in sources for x in used):
            raise ValueError("Generated source exposure is absent from the causal snapshot")
        if any(camera == row["target_camera_id"] and frame == row["target_frame_id"] for camera, frame, _ in used):
            raise ValueError("Generated target original also appears in the model inputs")
        model = row["model"]
        if MODELS.get(model["name"]) != model["commit"] or model["mode"] not in {"protocol_mock", "inference"}:
            raise ValueError("Generated review model revision is not pinned")
        if model["mode"] == "inference" and (scene.get("input_sha256") != recording or not
                re.fullmatch(r"[0-9a-f]{64}", model.get("weights_sha256", ""))):
            raise ValueError("Model inference requires a matching B input digest and weight digest")
        prefix = f"build/{item['path']}/views/{row['projection']}"
        pose = relative(d_root, f"{prefix}/frame.json")
        if digest(pose) != row["target_projection_sha256"]:
            raise ValueError("Generated target calibration does not match the D projection")
        artifacts = {key: verified_asset(root, row["assets"][key], relative) for key in ASSETS}
        if digest(relative(d_root, f"{prefix}/rgb.png")) != row["assets"]["diy"]["sha256"]:
            raise ValueError("Generated comparison DIY image differs from the D projection")
        bound = {key: media(root, {"path": path}) for key, path in artifacts.items()}
        if any(item["status"] != "available" or item["type"] != "image" for item in bound.values()):
            raise ValueError("Generated review requires four verified image files")
        results.append({
            "scene_id": scene["scene_id"], "snapshot_id": row["snapshot_id"], "geometry_cutoff_ns": cutoff,
            "clock_domain": row["clock_domain"], "target_time_ns": target, "target_camera_id": row["target_camera_id"],
            "target_frame_id": row["target_frame_id"], "projection": row["projection"], "model": model,
            "target_projection_sha256": row["target_projection_sha256"], "sources": row["sources"],
            "assets": {key: item | {"sha256": row["assets"][key]["sha256"]} for key, item in bound.items()},
        })
    identities = [(x["snapshot_id"], x["target_time_ns"], x["projection"], x["model"]["name"]) for x in results]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate generated comparisons for one selection")
    return results
