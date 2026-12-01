"""Publish causal synchronization groups and independent capture diagnostics."""

from bisect import bisect_left
from collections import Counter
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np

from .common import (
    backproject_pixel, int_ns, read_json, require, source_file, transform, write_json,
)
from .rig import _diy_d_sidecar, export_capture
from .validate import validate_capture


DEFAULT_TOL_NS = 20_000_000
ACQUISITION = {"procedural", "simulation", "hardware", "public_dataset", "unknown"}
CONTAINER = {"directory_sequence", "redwood_rgbd_zip", "rosbag", "rosbag2_sqlite3", "rosbag2_mcap", "unknown"}
NATURE = {"synthetic", "real", "unknown"}
ORIENTATION = {"front", "left", "right", "rear", "unknown"}


def provenance_for(document):
    # Legacy labels encode different axes. They cannot recover the unrecorded values.
    defaults = {
        "synthetic": ("unknown", "unknown", "synthetic"),
        "isaac": ("simulation", "unknown", "synthetic"),
        "rosbag": ("unknown", "rosbag", "unknown"),
        "waymo": ("public_dataset", "unknown", "real"),
        "public_dataset": ("public_dataset", "unknown", "unknown"),
    }
    source = document["source"]
    acquisition, container, nature = defaults[source]
    record = document.get("capture_provenance")
    if record is None:
        return {"acquisition": acquisition, "container": container, "nature": nature, "basis": "legacy_mapping"}
    require(set(record) == {"acquisition", "container", "nature"}, "Capture provenance needs three independent fields")
    require(record["acquisition"] in ACQUISITION and record["container"] in CONTAINER
            and record["nature"] in NATURE, "Unknown capture provenance value")
    require(nature == "unknown" or record["nature"] == nature, "Capture nature conflicts with the legacy source")
    implied = {"procedural": "synthetic", "simulation": "synthetic", "hardware": "real"}.get(record["acquisition"])
    require(implied is None or record["nature"] == implied, "Acquisition category conflicts with capture nature")
    return {**record, "basis": "explicit"}


def verified_input_sha(manifest, calibration):
    root = Path(manifest).resolve().parent
    checksum_file = root / "SHA256SUMS"
    if not checksum_file.is_file():
        return None
    payload = checksum_file.read_bytes()
    listed = set()
    for line in payload.decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "Malformed SHA256SUMS line")
        digest, name = match.groups()
        path = source_file(root, name)
        require(path not in listed, "Duplicate checksum path")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"SHA256 mismatch: {name}")
        listed.add(path)
    require({Path(manifest).resolve(), Path(calibration).resolve()} <= listed,
            "Capture and calibration must be hashed together")
    actual = {path.resolve() for path in root.rglob("*") if path.is_file() and path != checksum_file}
    require(actual == listed, "Capture index does not account for every input file")
    return hashlib.sha256(payload).hexdigest()


def _distribution(values):
    samples = sorted(values)
    return {
        "count": len(samples), "min_ns": str(samples[0]) if samples else None,
        "p50_nearest_rank_ns": str(samples[(len(samples) - 1) // 2]) if samples else None,
        "p95_nearest_rank_ns": str(samples[(95 * len(samples) + 99) // 100 - 1]) if samples else None,
        "max_ns": str(samples[-1]) if samples else None,
        "histogram": {str(value): count for value, count in sorted(Counter(samples).items())},
    }


def _nearest(stamps, stamp):
    pos = bisect_left(stamps, stamp)
    return min(range(max(0, pos - 1), min(len(stamps), pos + 1)),
               key=lambda index: (abs(stamps[index] - stamp), index))


def analyze_sync(root, snapshot, requested_cameras, tolerance_ns):
    from rv.sources import load_rig

    available = snapshot["camera_order"]
    primary = requested_cameras[0]
    streams = {camera: [] for camera in available}
    for record in snapshot["frames"]:
        streams[record["camera_id"]].append(record)
    for rows in streams.values():
        rows.sort(key=lambda item: item["rig_index"])
    exact_ns = {camera: [int(row["timestamp_ns"]) for row in stream] for camera, stream in streams.items()}
    missing = [camera for camera in requested_cameras if camera not in available]
    native = load_rig(root, tol=tolerance_ns / 1_000_000_000)
    origin_ns = int(snapshot["time_origin_ns"])
    comparison = {}
    groups, unmatched = [], []
    if primary in streams:
        for camera in requested_cameras[1:]:
            comparison[camera] = {"candidate": [], "accepted": []}
        for stamp, reference in zip(exact_ns[primary], streams[primary]):
            accepted = {primary: reference}
            rejected = {}
            deltas = {primary: 0}
            for camera in requested_cameras[1:]:
                if camera not in streams:
                    rejected[camera] = "missing_camera"
                    continue
                match = _nearest(exact_ns[camera], stamp)
                skew = exact_ns[camera][match] - stamp
                comparison[camera]["candidate"].append(skew)
                if abs(skew) >= tolerance_ns:
                    rejected[camera] = "outside_strict_tolerance"
                    continue
                comparison[camera]["accepted"].append(skew)
                deltas[camera] = skew
                accepted[camera] = streams[camera][match]
            if rejected:
                unmatched.append({"frame_id": reference["frame_id"], "timestamp_ns": str(stamp),
                                  "reasons": rejected})
            elif len(requested_cameras) >= 2:
                groups.append({
                    "group_index": len(groups), "primary_frame_id": reference["frame_id"],
                    "relative_time_ns": str(stamp - origin_ns),
                    "available_at_ns": str(max(int(v) for row in accepted.values()
                                               for v in row["sensor_timestamps_ns"].values())),
                    "members": {camera: {"frame_id": row["frame_id"], "rig_index": row["rig_index"],
                                         "timestamp_ns": row["timestamp_ns"], "skew_ns": str(deltas[camera])}
                                for camera, row in accepted.items()},
                })
    float_groups = [mapping for _, mapping in native.master] if len(available) >= 2 else []
    native_set = {tuple(mapping.items()) for mapping in float_groups}
    exact_set = {tuple((cid, member["rig_index"]) for cid, member in group["members"].items()) for group in groups}
    return {
        "schema_version": "2.0", "scene_id": snapshot["scene_id"], "snapshot_id": snapshot["snapshot_id"],
        "observation_clock_domain": snapshot["observation_clock_domain"], "input_sha256": snapshot["input_sha256"],
        "tolerance_ns": str(tolerance_ns), "comparison": "abs(signed_skew_ns) < tolerance_ns",
        "primary_camera_id": primary, "rig_primary_camera_id": available[0], "required_camera_ids": requested_cameras,
        "available_camera_ids": available, "missing_camera_ids": missing,
        "groups": groups, "unmatched_primary_frames": unmatched,
        "comparison_by_camera": {
            cid: {name: _distribution(skews) for name, skews in data.items()} for cid, data in comparison.items()
        },
        "native_loader": {"master_groups": len(native.master), "comparable_multicamera_groups": len(float_groups),
                          "exact_only": len(exact_set - native_set), "native_only": len(native_set - exact_set)},
        "multi_camera_synchronized": bool(groups) and not missing,
    }


def _sensor_diagnostics(root, document, snapshot, calibration):
    retained = {row["frame_id"]: row for row in snapshot["frames"]}
    dropped = {(row["frame_id"], row["sensor"]): row for row in snapshot["dropped"]}
    cameras = {camera: Counter() for camera in calibration["camera_order"]}
    by_sensor = {sensor: Counter() for sensor in ("rgb", "depth", "lidar")}
    sensor_skew = {name: [] for name in ("depth", "lidar")}
    frame_records = []
    for frame in document["frames"]:
        frame_id, cid = frame["frame_id"], frame["camera_id"]
        rgb_ns = int_ns(frame["timestamp_ns"], "timestamp_ns")
        accepted = retained.get(frame_id)
        sensors = {}
        for name, counts in by_sensor.items():
            status = "not_supplied"
            stamp = None
            if name == "rgb" or frame.get(f"{name}_path") is not None:
                stamp = int_ns(frame.get(f"{name}_timestamp_ns", rgb_ns), f"{name}_timestamp_ns")
                if name != "rgb":
                    sensor_skew[name].append(stamp - rgb_ns)
                if accepted is not None and name in accepted["sensor_timestamps_ns"]:
                    status = "accepted"
                    if name == "rgb":
                        cameras[cid]["readable_rgb"] += 1
                elif (frame_id, name) in dropped:
                    status = dropped[frame_id, name]["reason"]
                else:
                    status = "rgb_after_cutoff"
            counts[status] += 1
            if cid in cameras:
                cameras[cid][f"{name}/{status}"] += 1
            sensors[name] = {"status": status, "timestamp_ns": None if stamp is None else str(stamp),
                             "skew_from_rgb_ns": None if stamp is None else str(stamp - rgb_ns)}
        frame_records.append({"frame_id": frame_id, "camera_id": cid, "sensors": sensors})

    counts = {}
    for name in ("depth", "lidar"):
        samples = read_json(root / f"{name}.json")["frames"]
        usable_count = 0
        n_points = 0
        for item in samples:
            data = np.load(source_file(root, item["path"]), allow_pickle=False)
            number = int(np.count_nonzero(data > 0)) if name == "depth" else len(data)
            usable_count += number > 0
            n_points += number
        counts[name] = {"frames_with_values": usable_count, "valid_samples": n_points}
    return {
        "schema_version": "2.0", "scene_id": snapshot["scene_id"], "snapshot_id": snapshot["snapshot_id"],
        "input_sha256": snapshot["input_sha256"], "observation_cutoff_ns": snapshot["observation_cutoff_ns"],
        "observation_clock_domain": snapshot["observation_clock_domain"],
        "max_sensor_skew_ns": snapshot["max_skew_ns"], "cameras": cameras,
        "per_sensor": {name: {"counts": results, **({"skew": _distribution(sensor_skew[name])}
                        if name in sensor_skew else {})} for name, results in by_sensor.items()},
        "geometry": {"available": any(counts[name]["valid_samples"] for name in counts), **counts},
        "frames": frame_records,
    }


def coordinate_report(root, known_point=None):
    from rv.sources import load_rig

    root = Path(root)
    snapshot = read_json(root / "snapshot.json")
    scene = load_rig(root)
    rotation = np.asarray(snapshot["T_flu_source_world"], dtype=float)
    origin = np.asarray(snapshot["translation_origin_m"])
    local_from_source = rotation.copy()
    local_from_source[:3, 3] -= origin
    source_from_local = np.linalg.inv(local_from_source)
    result = {
        "schema_version": "2.0", "scene_id": snapshot["scene_id"], "snapshot_id": snapshot["snapshot_id"],
        "source_world_frame": snapshot["source_world_frame"], "local_world_axes": "flu",
        "T_flu_source_world": rotation.tolist(), "translation_origin_m": origin.tolist(),
        "T_local_source_world": local_from_source.tolist(),
        "T_source_world_local": source_from_local.tolist(),
        "input_sha256": snapshot["input_sha256"], "camera_identity": snapshot["camera_identity"],
        "time_origin_ns": snapshot["time_origin_ns"], "primary_camera_id": snapshot["primary_camera_id"],
    }
    if known_point is None:
        return result
    row = next((item for item in snapshot["frames"] if item["frame_id"] == known_point["frame_id"]), None)
    require(row is not None and row["camera_id"] == known_point["camera_id"]
            and row["timestamp_ns"] == known_point["timestamp_ns"], "Known point does not identify a retained exposure")
    frame = scene.frames[row["camera_id"]][row["rig_index"]]
    col, line = known_point["pixel_col_row"]
    optical = backproject_pixel(frame.K, (col, line), known_point["optical_depth_m"])
    local = transform(optical, frame.T_world_ego @ frame.T_ego_cam)
    source = transform(local, source_from_local)
    expected = np.array(known_point["source_world_point_m"])
    error = float(np.max(np.abs(source - expected)))
    require(error < 1e-9, "Known point did not round trip to its original world coordinates")
    result["known_point"] = {**known_point, "local_point_m": local.tolist(), "recovered_source_point_m": source.tolist(),
                             "max_axis_error_m": error}
    return result


def build_recording(manifest, calibration_path, output, *, mode="multi-required", tolerance_ns=DEFAULT_TOL_NS,
                    max_sensor_skew_ns=50_000_000):
    require(mode in {"multi-required", "diagnostic"}, "Expected multi-required or diagnostic")
    tolerance_ns = int_ns(tolerance_ns, "sync tolerance")
    require(tolerance_ns > 0, "Sync tolerance must be positive")
    manifest, calibration_path, output = Path(manifest).resolve(), Path(calibration_path).resolve(), Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new recording output directory")
    require(not output.resolve().is_relative_to(manifest.parent), "Recording output must be outside the input directory")
    document, calibration = read_json(manifest), read_json(calibration_path)
    provenance = provenance_for(document)
    checksum = verified_input_sha(manifest, calibration_path)
    order = calibration["camera_order"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".recording-", dir=output.parent) as temp:
        stage = Path(temp) / "rig"
        export_capture(manifest, calibration_path, stage, max_sensor_skew_ns, allow_missing_cameras=True)
        snapshot = read_json(stage / "snapshot.json")
        identity = {}
        for camera_id in order:
            record = calibration["cameras"][camera_id]
            orientation = record.get("orientation", "unknown")
            require(orientation in ORIENTATION, "Unknown camera orientation label")
            forward = np.asarray(record["T_ego_cam"])[:3, 2].tolist()
            identity[camera_id] = {
                "orientation": orientation, "optical_forward_in_ego": forward,
                "role": "primary" if camera_id == order[0] else "secondary",
                "available": camera_id in snapshot["camera_order"],
            }
        snapshot.update(capture_provenance=provenance, camera_identity=identity, primary_camera_id=order[0],
                        input_sha256=checksum)
        # These aliases are read by the published E loader. Keep the canonical fields above.
        snapshot["source_descriptor"] = {key: provenance[key] for key in ("acquisition", "container", "nature")}
        snapshot["camera_metadata"] = {
            cid: {"direction": record["orientation"],
                  "role": "front" if cid == order[0] and record["orientation"] == "front" else "other"}
            for cid, record in identity.items()
        }
        write_json(stage / "snapshot.json", snapshot)
        frames = read_json(stage / "scene_manifest.json")["frames"]
        validity = read_json(stage / "validity.json")["frames"]
        lidars = read_json(stage / "lidar.json")["frames"]
        write_json(stage / "observations.json", _diy_d_sidecar(snapshot, frames, validity, lidars))
        sync = analyze_sync(stage, snapshot, order, tolerance_ns)
        diagnosis = _sensor_diagnostics(stage, document, snapshot, calibration)
        write_json(stage / "sync_groups.json", sync)
        write_json(stage / "sensor_diagnostics.json", diagnosis)
        point = manifest.parent / "known_point.json"
        known_point = read_json(point) if point.is_file() else None
        if known_point is not None and "source_world_point_m" not in known_point:
            require("expected_local_point_flu_m" in known_point, "Unknown known-point format")
            # Round 1 fixtures contain a local test answer without an exposure time or source-world point.
            known_point = None
        if known_point and not any(row["frame_id"] == known_point["frame_id"] for row in snapshot["frames"]):
            known_point = None
        coordinates = coordinate_report(stage, known_point)
        write_json(stage / "coordinate_mapping.json", coordinates)
        validate_capture(stage)
        admitted = sync["multi_camera_synchronized"]
        published = mode == "diagnostic" or admitted
        summary = {
            "schema_version": "2.0", "mode": mode, "published": published, "capture_provenance": provenance,
            "input_sha256": checksum, "readable_camera_ids": sync["available_camera_ids"],
            "missing_camera_ids": sync["missing_camera_ids"], "multi_camera_synchronized": admitted,
            "geometry_available": diagnosis["geometry"]["available"], "exact_groups": len(sync["groups"]),
            "tolerance_ns": str(tolerance_ns), "native_loader": sync["native_loader"],
            "skew_candidates": {cid: data["candidate"] for cid, data in sync["comparison_by_camera"].items()},
            "rejection_reasons": dict(Counter(reason for frame in sync["unmatched_primary_frames"]
                                              for reason in frame["reasons"].values())),
        }
        if published:
            write_json(stage / "admission.json", summary)
            stage.rename(output)
    return summary


def validate_recording(root):
    root = Path(root).resolve()
    snapshot = read_json(root / "snapshot.json")
    sync = read_json(root / "sync_groups.json")
    summary = read_json(root / "admission.json")
    tolerance = int_ns(sync["tolerance_ns"], "sync tolerance", exchange=True)
    validated = validate_capture(root, run_loader=True, loader_tolerance=tolerance / 1e9)
    expected = analyze_sync(root, snapshot, sync["required_camera_ids"], tolerance)
    require(sync["required_camera_ids"] == list(snapshot["camera_identity"])
            and sync["primary_camera_id"] == snapshot["primary_camera_id"],
            "Synchronization camera identity differs from capture")
    require(sync == expected, "Synchronization index does not match retained exposures and native loader")
    coordinates = read_json(root / "coordinate_mapping.json")
    require(coordinates == coordinate_report(root, coordinates.get("known_point")),
            "Coordinate mapping does not round trip")
    sensors = read_json(root / "sensor_diagnostics.json")
    require(all(manifest["input_sha256"] == snapshot["input_sha256"] for manifest in (sync, summary, sensors)),
            "Capture digest differs across sidecars")
    require(summary["published"] is True and summary["exact_groups"] == len(sync["groups"])
            and summary["multi_camera_synchronized"] == sync["multi_camera_synchronized"]
            and (summary["mode"] == "diagnostic" or sync["multi_camera_synchronized"]),
            "Stored admission disagrees with synchronization index")
    return {**validated, "exact_groups": len(sync["groups"]), "input_sha256": snapshot["input_sha256"],
            "contains_known_point": "known_point" in coordinates}
