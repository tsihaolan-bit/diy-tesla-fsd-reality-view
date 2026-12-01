"""Build independently verifiable mapping and evaluation bundles from an Isaac episode."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .admission import build_recording, validate_recording, verified_input_sha
from .capture_sequence import _index_hash
from .common import depth_metres, int_ns, intrinsics, read_json, require, size_of, source_file, write_json
from .isaac_bag import decode_episode, material_digests
from .isaac_tf import wall_and_clock


ASSET_KEYS = ("rgb_path", "depth_path", "lidar_path", "rgb_valid_mask_path")
DEPTH_FIELDS = ("depth_timestamp_ns", "depth_unit", "depth_invalid_value", "depth_registration", "depth_quantity")
LIDAR_FIELDS = ("lidar_timestamp_ns", "lidar_frame", "lidar_sensor_id", "lidar_fields", "T_world_lidar",
                "T_world_ego_at_lidar", "lidar_unit")
FRAME_FIELDS = {
    "frame_id", "camera_id", "timestamp_ns", "rgb_timestamp_ns", "K", "image_width", "image_height",
    "T_world_ego", "T_world_base", "T_world_camera", "pixel_center", "pose_source_sample_ns", "camera_info_ns",
    "source_optical_frame_id",
    "clock_domain", "depth_clock_domain", "lidar_clock_domain", "rgb_valid_mask_polarity",
    *ASSET_KEYS, *DEPTH_FIELDS, *LIDAR_FIELDS,
}


def _directory(input_path):
    capture, calibration = input_path / "capture.json", input_path / "calibration.json"
    document, calib = read_json(capture), read_json(calibration)
    names = ["capture.json", "calibration.json", *(frame[key] for frame in document["frames"]
                                                 for key in ASSET_KEYS if frame.get(key))]
    recording = {}
    sidecar = input_path / "recording.json"
    if sidecar.is_file():
        recording = read_json(sidecar)
        names.append(sidecar.name)
    if document["source"] == "isaac":
        require(recording.get("source") == "isaac" and isinstance(recording.get("isaac_sim_version"), str)
                and bool(recording["isaac_sim_version"].strip()), "Isaac directory needs versioned recording metadata")
        require(recording.get("wall_clock_domain") == "unix_epoch_ns"
                and int_ns(recording["started_wall_ns"], "capture wall start")
                <= int_ns(recording["finished_wall_ns"], "capture wall finish"),
                "Isaac directory needs ordered capture wall-clock bounds")
        require(recording.get("pose_source") in {"simulator_ground_truth", "simulated_odometry"},
                "Isaac directory needs its pose source")
    else:
        recording = {**recording, "started_wall_ns": None, "finished_wall_ns": None, "wall_clock_domain": None}
    diag = {
        "message_counts": dict(Counter(frame["camera_id"] for frame in document["frames"])),
        "message_counts_basis": "directory manifest exposures, transport message counts unavailable",
        "simulation_clock": {"policy": "source header timestamps; no /clock reset evidence"},
    }
    trace = input_path / "clock_trace.json"
    if trace.is_file():
        names.append(trace.name)
        diag["simulation_clock"] = wall_and_clock(
            [(int_ns(row["receipt_ns"], "clock receipt"), int_ns(row["simulation_ns"], "sim tick"))
             for row in read_json(trace)], 250_000_000,
        )
    checked = verified_input_sha(capture, calibration)
    if checked is None:
        material = material_digests(input_path, names)
    else:
        material = {"sha256": checked, "basis": "verified SHA256SUMS file", "files": None}
    return document, calib, {
        "input": material, "recording": recording, "capture_diagnostics": diag, "usage": {},
        "pose_input": recording.get("pose_source", "procedurally generated source ego pose"
                                   if document["source"] == "synthetic" else "unspecified"),
        "depth_input": {frame["camera_id"]: frame.get("depth_quantity", "optical_z")
                        for frame in document["frames"] if frame.get("depth_path")},
    }


def axial_depth(path, frame, centre):
    """Return normalized axial metres from a registered depth raster."""
    width, height = size_of(frame)
    depth = depth_metres(path, (width, height), frame["depth_unit"], frame["depth_invalid_value"])
    quantity = frame.get("depth_quantity", "optical_z")
    require(quantity in {"optical_z", "ray_range"}, "Unknown depth quantity")
    corresponding = "rgb_aligned_optical_z" if quantity == "optical_z" else "rgb_aligned_ray_range"
    require(frame.get("depth_registration") == corresponding, "Depth is not registered for its declared quantity")
    if quantity == "ray_range":
        K = intrinsics(frame["K"], frame.get("pixel_center", centre))
        row, col = np.indices(depth.shape)
        normalized = np.stack([col, row, np.ones_like(row)], axis=-1) @ np.linalg.inv(K).T
        depth = depth / np.linalg.norm(normalized, axis=-1)
    return depth


def _write_frame(input_path, root, index, frame, centre, start, cutoff, max_skew):
    filtered = {key: data for key, data in frame.items() if key in FRAME_FIELDS}
    frame_id = frame["frame_id"]
    rgb_stamp = int_ns(frame["timestamp_ns"], "RGB stamp")
    dropped = []
    for key in ASSET_KEYS:
        name = frame.get(key)
        if name is None:
            continue
        if key in {"depth_path", "lidar_path"}:
            sensor = key.split("_")[0]
            sample = int_ns(frame.get(f"{sensor}_timestamp_ns", rgb_stamp), f"{sensor} stamp")
            reason = None
            if not start <= sample <= cutoff:
                reason = "outside_segment_cutoff"
            elif abs(sample - rgb_stamp) > max_skew:
                reason = "skew_exceeds_limit"
            if reason:
                filtered[key] = None
                for optional in DEPTH_FIELDS if sensor == "depth" else LIDAR_FIELDS:
                    filtered.pop(optional, None)
                dropped.append({"frame_id": frame_id, "sensor": sensor, "timestamp_ns": str(sample),
                                "skew_from_rgb_ns": str(sample-rgb_stamp), "reason": reason})
                continue
        path = source_file(input_path, name)
        field = key.removesuffix("_path")
        dest = root / field / f"{index:06}{path.suffix.lower()}"
        dest.parent.mkdir(exist_ok=True)
        if key == "depth_path":
            dest = dest.with_suffix(".npy")
            converted = axial_depth(path, frame, centre)
            np.save(dest, converted, allow_pickle=False)
            filtered.update(depth_unit="m", depth_invalid_value=0, depth_registration="rgb_aligned_optical_z",
                            depth_quantity="optical_z", depth_timestamp_ns=str(sample))
        else:
            copyfile(path, dest)
        filtered[key] = dest.relative_to(root).as_posix()
    return filtered, dropped


def _subset_calibration(calib, cameras, frames):
    result = {**calib, "camera_order": cameras, "cameras": {cam: calib["cameras"][cam] for cam in cameras}}
    used = {frame.get("lidar_sensor_id", frame.get("lidar_frame")) for frame in frames if frame.get("lidar_path")}
    if calib.get("legacy_lidar_sensor_id") and "lidar" in used:
        used.add(calib["legacy_lidar_sensor_id"])
    if "lidars" in result:
        result["lidars"] = {lid: item for lid, item in calib["lidars"].items() if lid in used}
    return result


def _views(calib, first, snapshot):
    from rv.geom import look_at

    from .rig import _ego_and_camera, AXES

    dims = {"K": first["K"], "image_width": first["image_width"], "image_height": first["image_height"]}
    ego, _, _ = _ego_and_camera(first, np.asarray(calib["cameras"][first["camera_id"]]["T_ego_cam"]))
    basis = AXES[calib["world_axes"]]
    origin = (basis @ ego)[:3, 3]
    heading = (basis @ ego)[:3, 0].copy()
    heading[2] = 0
    require(np.linalg.norm(heading) > 0.001, "Vertical ego heading cannot place horizontal virtual views")
    heading /= np.linalg.norm(heading)
    left = np.array([-heading[1], heading[0], 0.0])

    def location(offset):
        return origin + heading * offset[0] + left * offset[1] + [0, 0, offset[2]]

    positions = {
        "follow": ((-3, 0, 2.5), (4, 0, .7)),
        "side": ((2, 4, 2.5), (5, 0, 1)),
        "bev": ((4, 0, 8), (4, 0, 0)),
    }
    return [{"request_id": name, "view_type": name, "snapshot_id": snapshot,
             "T_world_camera": (np.linalg.inv(basis) @ np.linalg.inv(
                 look_at(location(eye), location(aim), up=heading if name == "bev" else [0, 0, 1])
             )).tolist(), **dims} for name, (eye, aim) in positions.items()]


def _index_for_rig(rig, output):
    snapshot = read_json(rig / "snapshot.json")
    synchronization = read_json(rig / "sync_groups.json")
    batches = synchronization["groups"]
    if len(snapshot["camera_order"]) == 1:
        batches = [{
            "group_index": index, "primary_frame_id": frame["frame_id"],
            "relative_time_ns": frame["relative_time_ns"],
            "available_at_ns": str(max(map(int, frame["sensor_timestamps_ns"].values()))),
            "members": {frame["camera_id"]: {"frame_id": frame["frame_id"], "rig_index": frame["rig_index"],
                                            "timestamp_ns": frame["timestamp_ns"], "skew_ns": "0"}},
        } for index, frame in enumerate(snapshot["frames"])]
    require(batches, "No admissible mapping batches")
    write_json(output, {"schema_version": "3.0", "snapshot_id": snapshot["snapshot_id"],
                        "clock_domain": snapshot["observation_clock_domain"],
                        "primary_camera_id": snapshot["primary_camera_id"], "batches": batches})
    return len(batches)


def _cadence(frames, order, nominal_hz):
    report = {}
    for camera in order:
        stamps = sorted(int(frame["timestamp_ns"]) for frame in frames if frame["camera_id"] == camera)
        intervals = [b - a for a, b in zip(stamps, stamps[1:])]
        median = sorted(intervals)[(len(intervals) - 1) // 2] if intervals else None
        gaps = []
        if nominal_hz:
            period = 1_000_000_000 / nominal_hz
            gaps = [{"before_ns": str(before), "after_ns": str(after), "gap_ns": str(after-before),
                     "estimated_missing_slots": max(0, round((after-before)/period) - 1)}
                    for before, after in zip(stamps, stamps[1:]) if after-before > 1.5*period]
        report[camera] = {"retained_rgb": len(stamps), "median_interval_ns": None if median is None else str(median),
                          "median_hz": None if not median else 1e9 / median, "capture_gaps": gaps,
                          "estimated_missing_slots_within_retained_interval":
                          sum(gap["estimated_missing_slots"] for gap in gaps)}
    return report


def _seal_episode(directory):
    files = [path.name for path in directory.iterdir() if path.is_file() and path.name != "PACKAGE-SHA256.json"]
    material = material_digests(directory, files)
    write_json(directory / "PACKAGE-SHA256.json", {
        "root_file_digests": material["files"], "sha256": material["sha256"],
        "scope": "root manifests; each asset tree keeps its own SHA256SUMS",
    })
    return material["sha256"]


def convert(input_path, output, *, source_format="directory", seconds=30, holdout=(), max_sensor_skew_ns=50_000_000):
    input_path, output = Path(input_path).resolve(), Path(output).absolute()
    require(seconds in {5, 30}, "Choose a 5-second prefix or a 30-second segment")
    require(source_format in {"directory", "bag"}, "Choose directory or ROS 2 SQLite bag")
    require(not output.exists() and not output.is_symlink() and not output.resolve().is_relative_to(input_path),
            "Choose a new output directory outside the input")
    max_sensor_skew_ns = int_ns(max_sensor_skew_ns, "sensor skew")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".isaac-convert-", dir=output.parent) as tmp:
        stage = Path(tmp) / "package"
        if source_format == "bag":
            resources = Path(tmp) / "decoded"
            document, calib, acquired = decode_episode(input_path, resources)
        else:
            resources = input_path
            document, calib, acquired = _directory(input_path)
        order = calib["camera_order"]
        require(set(holdout) <= set(order), "Unknown holdout camera")
        evaluation = [cid for cid in order if cid in holdout or acquired["usage"].get(cid) == "evaluation"]
        mapping = [cid for cid in order if cid not in evaluation]
        require(order and order[0] in mapping, "Primary camera must remain a mapping camera")
        rows = sorted(document["frames"], key=lambda frame: (int_ns(frame["timestamp_ns"], "RGB timestamp"),
                                                            frame["frame_id"]))
        require(len(rows) == len({f["frame_id"] for f in rows}), "Duplicate source frame IDs")
        require(all(f["camera_id"] in order for f in rows), "Uncalibrated input camera")
        timing = acquired["capture_diagnostics"]["simulation_clock"]
        first_clock = int(timing.get("first_ns", 0))
        raw_cutoff = min(int_ns(document["observation_cutoff_ns"], "source cutoff"),
                         int(timing.get("last_ns", 2**63 - 1)))
        first = next((frame for frame in rows if frame["camera_id"] == order[0]
                      and first_clock <= int(frame["timestamp_ns"]) <= raw_cutoff), None)
        require(first is not None, "No primary camera exposure within source cutoff")
        start = int(first["timestamp_ns"])
        cutoff = min(raw_cutoff, start + seconds * 1_000_000_000 - 1)
        snapshot = f"{document['snapshot_id']}-{seconds}s"
        views = ([{**view, "snapshot_id": snapshot} for view in document.get("view_requests", [])]
                 or _views(calib, first, snapshot))
        counts, materials, drops = {}, {}, []
        centre = document["pixel_center"]
        for name, cameras in (("observed", mapping), ("evaluation", evaluation)):
            if not cameras:
                continue
            directory = stage / name
            directory.mkdir(parents=True)
            used = []
            requested = {"purpose": "mapping" if name == "observed" else "evaluation_only",
                         "scene_id": document["scene_id"], "snapshot_id": snapshot, "camera_ids": cameras,
                         "observation_cutoff_ns": str(cutoff)}
            for row in rows:
                if row["camera_id"] not in cameras:
                    continue
                if not start <= int(row["timestamp_ns"]) <= cutoff:
                    drops.append({"frame_id": row["frame_id"], "sensor": "rgb", "timestamp_ns": row["timestamp_ns"],
                                  "reason": "outside_segment_cutoff"})
                    continue
                filtered, row_drops = _write_frame(resources, directory, len(used), row, centre,
                                                   start, cutoff, max_sensor_skew_ns)
                used.append(filtered)
                drops.extend(row_drops)
            subset = _subset_calibration(calib, cameras, used)
            safe_doc = {key: document[key] for key in ("schema_version", "scene_id", "source", "map_frame",
                                                       "units", "pixel_center", "clock_domain", "capture_provenance")
                        if key in document}
            safe_doc.update(snapshot_id=snapshot, observation_cutoff_ns=str(cutoff), frames=used,
                            view_requests=views if name == "observed" else [])
            write_json(directory / "capture.json", safe_doc)
            write_json(directory / "calibration.json", subset)
            write_json(directory / "partition.json", requested)
            materials[name] = _index_hash(directory)
            counts[name] = _cadence(used, cameras, document.get("nominal_hz",
                                                               acquired["recording"].get("nominal_hz_per_camera")))
            if name == "observed":
                mapping_rows = used

        observed = stage / "observed"
        rig = stage / "rig"
        admission = build_recording(observed / "capture.json", observed / "calibration.json", rig,
                                    mode="diagnostic" if len(mapping) == 1 else "multi-required",
                                    max_sensor_skew_ns=max_sensor_skew_ns)
        require(admission["published"], f"Mapping admission rejected: {admission['rejection_reasons']}")
        checked = validate_recording(rig)
        batches = _index_for_rig(rig, stage / "mapping_batches.json")
        materials["rig"] = _index_hash(rig)

        evidence = stage / "evidence"
        evidence.mkdir()
        primary = [frame for frame in mapping_rows if frame["camera_id"] == order[0]]
        endpoints = {}
        for label, row in (("first", primary[0]), ("last", primary[-1])):
            original = source_file(observed, row["rgb_path"])
            with Image.open(original) as image:
                image.convert("RGB").save(evidence / f"{label}.png")
            endpoints[label] = {"frame_id": row["frame_id"], "camera_id": row["camera_id"],
                                "timestamp_ns": row["timestamp_ns"], "image_size": list(size_of(row))}
        write_json(evidence / "endpoints.json", endpoints)
        materials["evidence"] = _index_hash(evidence)
        record = {
            "schema_version": "3.0", "scene_id": document["scene_id"], "snapshot_id": snapshot,
            "source": document["source"], "clock_domain": document["clock_domain"],
            "source_format": source_format, "input": acquired["input"], "output_sha256sums": materials,
            "mapping_cameras": mapping, "evaluation_cameras": evaluation, "primary_camera_id": order[0],
            "window": {"requested_seconds": seconds, "start_ns": str(start), "cutoff_ns": str(cutoff),
                       "last_primary_ns": primary[-1]["timestamp_ns"],
                       "available_span_ns": str(int(primary[-1]["timestamp_ns"]) - start)},
            "nominal_hz": document.get("nominal_hz", acquired["recording"].get("nominal_hz_per_camera")),
            "nominal_size": document.get("nominal_size", acquired["recording"].get("image_size")),
            "mapping_batches": batches, "native_master_frames": checked["native_master_frames"],
            "mapping_geometry_available": admission["geometry_available"], "observed_rig": "rig/observations.json",
            "mapping_batch_index": "mapping_batches.json", "evaluation_directory": "evaluation" if evaluation else None,
            "recording": acquired["recording"], "pose_input": acquired["pose_input"],
            "depth_input": acquired["depth_input"], "capture_diagnostics": acquired["capture_diagnostics"],
            "cadence": counts, "drops": drops, "endpoint_exposures": endpoints,
        }
        write_json(stage / "episode.json", record)
        checksum = _seal_episode(stage)
        stage.rename(output)
    return {"scene_id": record["scene_id"], "snapshot_id": snapshot, "source": document["source"],
            "input_sha256": acquired["input"]["sha256"], "package_manifest_sha256": checksum,
            "dur_s": seconds, "mapping_batches": batches, "geometry_available": admission["geometry_available"],
            "mapping_cameras": mapping, "evaluation_cameras": evaluation, "observations": "rig/observations.json"}


def _verify_asset_index(root, expected):
    path = root / "SHA256SUMS"
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"SHA256SUMS changed: {root.name}")
    entries = {}
    for line in data.decode().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "Invalid asset checksum line")
        digest, name = match.groups()
        require(name not in entries, "Repeated checked asset")
        entries[name] = digest
    require(material_digests(root, entries)["files"] == entries, f"Asset content differs: {root.name}")
    expected_paths = {path.relative_to(root).as_posix() for path in root.rglob("*")
                      if path.is_file() and path != root / "SHA256SUMS"}
    require(set(entries) == expected_paths, f"Unlisted asset: {root.name}")


def verify_episode(directory):
    directory = Path(directory).resolve()
    record = read_json(directory / "episode.json")
    seal = read_json(directory / "PACKAGE-SHA256.json")
    root_files = [path.name for path in directory.iterdir() if path.is_file() and path.name != "PACKAGE-SHA256.json"]
    material = material_digests(directory, root_files)
    require(seal["root_file_digests"] == material["files"] and seal["sha256"] == material["sha256"],
            "Episode root manifest differs from published checksum")
    hashes = record["output_sha256sums"]
    expected = {"observed", "rig", "evidence", *({"evaluation"} if record["evaluation_cameras"] else set())}
    require(set(hashes) == expected == {path.name for path in directory.iterdir() if path.is_dir()},
            "Unexpected capture asset tree")
    for name in hashes:
        _verify_asset_index(directory / name, hashes[name])
    mapping = set(record["mapping_cameras"])
    held = set(record["evaluation_cameras"])
    require(mapping and not mapping & held, "Mapping and heldout cameras overlap")
    for name, cameras in (("observed", mapping), ("evaluation", held)):
        if cameras:
            partition = read_json(directory / name / "capture.json")
            require({frame["camera_id"] for frame in partition["frames"]} <= cameras,
                    f"Unexpected camera in {name}")
    summary = validate_recording(directory / "rig")
    require(set(summary["camera_order"]) == mapping, "Rig contains undeclared mapping cameras")
    synopsis = read_json(directory / "mapping_batches.json")
    require(len(synopsis["batches"]) == record["mapping_batches"] and synopsis["snapshot_id"] == record["snapshot_id"],
            "Mapping batch summary differs from episode")
    require(all(set(batch["members"]) == mapping for batch in synopsis["batches"]),
            "Mapping batch contains undeclared camera")
    return {
        "verified": True, "source": record["source"], "package_manifest_sha256": material["sha256"],
        "mapping_batches": len(synopsis["batches"]), "mapping_cameras": sorted(mapping),
        "evaluation_cameras": sorted(held), "observation_resource": record["observed_rig"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--input", type=Path)
    action.add_argument("--verify", type=Path)
    parser.add_argument("--format", choices=("directory", "bag"), default="directory")
    parser.add_argument("--seconds", type=int, choices=(5, 30), default=30)
    parser.add_argument("--holdout-camera", action="append", default=[])
    parser.add_argument("--max-sensor-skew-ns", type=int, default=50_000_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.verify is not None:
            result = verify_episode(args.verify)
        else:
            if args.output is None:
                parser.error("Conversion requires --output")
            result = convert(args.input, args.output, source_format=args.format, seconds=args.seconds,
                             holdout=args.holdout_camera, max_sensor_skew_ns=args.max_sensor_skew_ns)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"cfsd.sensors.isaac_convert: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
