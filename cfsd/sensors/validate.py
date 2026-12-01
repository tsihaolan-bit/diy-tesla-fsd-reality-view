"""Validate a capture, including native loader and coordinate round trips."""

from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from .common import (
    binary_mask, clock_domain, int_ns, intrinsics, numeric_array, pose, read_json, require, source_file,
)
from .rig import AXES, _diy_d_sidecar


def _indexed(records, key="frame_id"):
    indexed = {record[key]: record for record in records}
    require(len(indexed) == len(records), f"Duplicate {key} in sidecar")
    return indexed


def validate_capture(root, *, run_loader=False, loader_tolerance=None):
    root = Path(root).resolve()
    snapshot, rig, bridge = [read_json(root / name) for name in ("snapshot.json", "rig.json", "scene_manifest.json")]
    key = snapshot["scene_id"], snapshot["snapshot_id"]
    require(snapshot["schema_version"] == "1.0" and bridge["schema_version"] == "0.1"
            and key == (bridge["scene_id"], bridge["snapshot_id"]) and rig["name"] == key[0],
            "Capture files do not identify the same snapshot")
    require(snapshot["pixel_center"] == "integer" and snapshot["local_world_axes"] == "flu", "Unknown rig axes")
    order = snapshot["camera_order"]
    require(order and order == list(rig["cams"]) == list(rig["frames"]), "Rig camera order differs from snapshot")
    sidecars = {}
    for name in ("depth", "lidar", "validity"):
        sidecar = read_json(root / f"{name}.json")
        require(sidecar["schema_version"] == "1.0" and key == (sidecar["scene_id"], sidecar["snapshot_id"]),
                f"{name} sidecar differs from snapshot")
        if name == "validity":
            require(sidecar["polarity"] == "white_is_valid", "Unknown sensor validity polarity")
        sidecars[name] = _indexed(sidecar["frames"])
    records = _indexed(snapshot["frames"])
    frames = _indexed(bridge["frames"])
    require(records and records.keys() == frames.keys() == sidecars["validity"].keys(), "Frame ledger differs from bridge")
    require(bridge["view_requests"] == snapshot["view_requests"], "View request sidecar differs from bridge")
    cutoff = int_ns(snapshot["observation_cutoff_ns"], "cutoff", exchange=True)
    time_origin = int_ns(snapshot["time_origin_ns"], "time_origin_ns", exchange=True)
    clock = clock_domain(snapshot["observation_clock_domain"])
    require(bridge["observation_cutoff_ns"] == cutoff and bridge["clock_domain"] == clock,
            "Clock or cutoff mismatch")
    world_basis = pose(snapshot["T_flu_source_world"], "T_flu_source_world")
    origin = np.asarray(snapshot["translation_origin_m"], dtype=float)
    require(origin.shape == (3,) and np.isfinite(origin).all(), "Invalid translation origin")
    seen_slots = defaultdict(set)
    times, rgb_times = [], []
    used = {"depth": set(), "lidar": set()}
    max_skew = int_ns(snapshot["max_skew_ns"], "max_skew_ns", exchange=True)
    for frame_id, record in records.items():
        frame = frames[frame_id]
        camera_id = record["camera_id"]
        require(camera_id == frame["camera_id"] and camera_id in order, "Frame camera mismatch")
        slot = record["rig_index"]
        require(type(slot) is int and 0 <= slot < len(rig["frames"][camera_id])
                and slot not in seen_slots[camera_id], "Invalid or duplicate per-camera rig index")
        seen_slots[camera_id].add(slot)
        t, path, ego_data = rig["frames"][camera_id][slot]
        model = rig["cams"][camera_id]
        K = intrinsics(model["K"], "integer")
        width, height = size = tuple(model["size"])
        require(type(width) is int and type(height) is int and width > 0 and height > 0, "Invalid camera size")
        require(path == frame["rgb_path"] and K.tolist() == frame["K"]
                and size == (frame["image_width"], frame["image_height"]), "RGB calibration linkage differs")
        with Image.open(source_file(root, path)) as im:
            require(im.size == size, "RGB file size differs from rig")
            im.load()

        stamp = int_ns(record["timestamp_ns"], "timestamp_ns", exchange=True)
        delta = int_ns(record["relative_time_ns"], "relative_time_ns", exchange=True)
        require(delta == stamp - time_origin and type(t) in (int, float) and t == delta / 1e9
                and stamp == frame["timestamp_ns"], "Relative timeline does not match precise exposure time")
        require(record["kind"] == "raw_observation" and record["freshness"] in {"historical", "current_confirmed"},
                "Unknown capture provenance or freshness")
        if record["freshness"] == "current_confirmed":
            confirmed = int_ns(record["confirmed_at_ns"], "confirmed_at_ns", exchange=True)
            require(snapshot["source"] != "synthetic" and stamp <= confirmed <= cutoff, "Unverified current observation")
        else:
            require(record["confirmed_at_ns"] is None, "Historical records cannot have a current confirmation")
        sensors = {name: int_ns(value, f"{name} timestamp", exchange=True)
                   for name, value in record["sensor_timestamps_ns"].items()}
        require(sensors.get("rgb") == stamp and set(sensors) <= {"rgb", "depth", "lidar"}, "Invalid sensor timeline")
        require(max(sensors.values()) <= cutoff, "Capture timestamp after cutoff")
        require(all(abs(value - stamp) <= max_skew for value in sensors.values()), "Capture exceeds synchronization limit")
        times.extend(sensors.values())
        rgb_times.append(stamp)

        local_ego = pose(ego_data, "local ego pose")
        source_ego = pose(record["T_source_world_ego"], "source ego pose")
        rebased = local_ego.copy()
        rebased[:3, 3] += origin
        require(np.allclose(np.linalg.inv(world_basis) @ rebased, source_ego, atol=1e-9, rtol=0),
                "Absolute ego pose does not round trip")
        require(np.allclose(local_ego @ pose(model["T_ego_cam"], "T_ego_cam"),
                            pose(frame["T_world_camera"], "local camera pose"), atol=1e-8, rtol=0),
                "Bridge camera pose disagrees with rig")
        validity = sidecars["validity"][frame_id]
        require(tuple(validity["image_size"]) == size and validity["camera_id"] == camera_id,
                "Invalid sensor validity alignment")
        rgb_valid = None
        if validity["rgb_valid_mask_path"] is not None:
            rgb_valid = binary_mask(source_file(root, validity["rgb_valid_mask_path"]), size)
        for kind in used:
            if kind not in sensors:
                require(frame[f"{kind}_path"] is None, f"Unexpected {kind} path")
                if kind == "depth":
                    require(validity["depth_valid_mask_path"] is None, "Depth validity without depth")
                continue
            used[kind].add(frame_id)
            record_for_sensor = sidecars[kind][frame_id]
            name = record_for_sensor["path"]
            require(name == frame[f"{kind}_path"]
                    and int_ns(record_for_sensor["timestamp_ns"], f"{kind} timestamp", exchange=True) == sensors[kind]
                    and frame[f"{kind}_timestamp_ns"] == sensors[kind]
                    and record_for_sensor["skew_from_rgb_ns"] == str(sensors[kind] - stamp),
                    f"{kind} sidecar differs from bridge")
            values = numeric_array(source_file(root, name))
            if kind == "depth":
                valid = binary_mask(source_file(root, validity["depth_valid_mask_path"]), size)
                require(values.shape == size[::-1] and np.isfinite(values).all() and (values >= 0).all()
                        and np.array_equal(values > 0, valid), "Depth samples differ from validity mask")
                require(rgb_valid is None or not np.any(valid & ~rgb_valid), "Depth retains invalid RGB pixels")
                require((record_for_sensor["unit"], record_for_sensor["invalid_value"]) == ("m", 0)
                        and (frame["depth_unit"], frame["depth_invalid_value"]) == ("m", 0),
                        "Unknown normalized depth convention")
            else:
                require(values.ndim == 2 and values.shape[1] == len(frame["lidar_fields"])
                        and frame["lidar_frame"] == "lidar" and record_for_sensor["axes"] == "flu"
                        and frame["lidar_fields"] == record_for_sensor["fields"]
                        and frame["T_world_lidar"] == record_for_sensor["T_local_world_lidar"],
                        "Invalid LiDAR frame mapping")
                input_axes = record_for_sensor["input_axes"]
                require(input_axes in AXES, "Unknown LiDAR source axes")
                lidar_converter = AXES[input_axes].T
                source_sensor = pose(record_for_sensor["T_source_world_input_sensor"], "source LiDAR pose")
                expected = world_basis @ source_sensor @ lidar_converter
                expected[:3, 3] -= origin
                require(np.allclose(pose(frame["T_world_lidar"], "local LiDAR pose"), expected, atol=1e-9, rtol=0)
                        and np.allclose(pose(record_for_sensor["T_ego_lidar"], "normalized LiDAR mount"),
                                        pose(record_for_sensor["T_ego_input_sensor"], "source LiDAR mount")
                                        @ lidar_converter, atol=1e-9, rtol=0),
                        "LiDAR source and normalized extrinsics disagree")
    require(all(used[k] == sidecars[k].keys() for k in used), "Orphaned sensor sidecar entries")
    require(time_origin == min(rgb_times) and int_ns(snapshot["observed_until_ns"], "observed_until_ns", exchange=True)
            == max(times), "Snapshot time origin or last observation is not a retained capture")
    for camera_id in order:
        stream = rig["frames"][camera_id]
        require(stream and seen_slots[camera_id] == set(range(len(stream)))
                and all(a[0] < b[0] for a, b in zip(stream, stream[1:])), "Invalid rig camera timeline")
    d_expected = _diy_d_sidecar(snapshot, frames.values(), sidecars["validity"].values(), sidecars["lidar"].values())
    require(read_json(root / "observations.json") == d_expected, "DIY-D observations bridge differs from capture")

    summary = {"scene_id": key[0], "snapshot_id": key[1], "frames": len(records), "camera_order": order,
               "observed_until_ns": snapshot["observed_until_ns"]}
    if run_loader:
        from rv.sources import load_rig

        scene = load_rig(root) if loader_tolerance is None else load_rig(root, tol=loader_tolerance)
        require(scene.cams == order, "Upstream loader returned different camera order")
        local_time_origin = min(rig["frames"][camera][0][0] for camera in order)
        local_xyz_origin = np.asarray(rig["frames"][order[0]][0][2])[:3, 3]
        for record in records.values():
            camera, index = record["camera_id"], record["rig_index"]
            loaded = scene.frames[camera][index]
            seconds, path, raw_pose = rig["frames"][camera][index]
            loaded_pose = loaded.T_world_ego.copy()
            loaded_pose[:3, 3] += local_xyz_origin
            require(loaded.t + local_time_origin == seconds and Path(loaded.path) == root / path
                    and np.allclose(loaded_pose, raw_pose, atol=1e-9, rtol=0), "Native loader round trip failed")
        summary["native_master_frames"] = len(scene.master)
        summary["native_scene_size"] = list(scene.size)
    return summary
