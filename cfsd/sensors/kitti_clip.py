"""Reproduce the pinned KITTI Raw 0009 road mirror as an observed Rig and holdout."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np
from PIL import Image

from .admission import build_recording, validate_recording
from .capture_sequence import _index_hash
from .common import intrinsics, pose, require, write_json
from .road_probe import _z_buffer


MIRROR = "https://raw.githubusercontent.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset"
REV = "00bc059cab648642c9862d2070f3069460d6c45e"
DAY = "KITTI_SAMPLE/RAW/2011_09_26"
DRIVE = "2011_09_26_drive_0009_sync"
CAMERA = "image_02"
SCANS = 51
SENSORS = ("image_00", "image_01", CAMERA, "image_03", "velodyne_points", "oxts")
CALIBRATION = ("calib_cam_to_cam.txt", "calib_velo_to_cam.txt", "calib_imu_to_velo.txt")
LICENSE = "KITTI CC BY-NC-SA 3.0; official dataset conditions, media kept local"
NS = 1_000_000_000


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _fetch(name, cap):
    with urlopen(f"{MIRROR}/{REV}/{DAY}/{name}", timeout=20) as handle:
        data = handle.read(cap + 1)
    require(0 < len(data) <= cap, f"Source file exceeds processing cap: {name}")
    return data


def _matrix(data):
    values = {}
    for line in data.decode("ascii").splitlines():
        key, value = line.split(":", maxsplit=1)
        if key != "calib_time":
            values[key] = np.array([float(element) for element in value.split()])
    return values


def _T(rotation, translation):
    result = np.eye(4)
    result[:3, :3] = np.asarray(rotation).reshape(3, 3)
    result[:3, 3] = translation
    return pose(result, "KITTI transform")


def _calibration(documents, camera="02"):
    cams, velo, imu = [_matrix(documents[name]) for name in CALIBRATION]
    projection = cams[f"P_rect_{camera}"].reshape(3, 4)
    k = intrinsics(projection[:, :3], "integer")
    offset = _T(np.eye(3), np.linalg.solve(k, projection[:, 3]))
    rect = _T(cams["R_rect_00"], np.zeros(3))
    camera_from_lidar = offset @ rect @ _T(velo["R"], velo["T"])
    lidar_from_body = _T(imu["R"], imu["T"])
    camera_from_body = camera_from_lidar @ lidar_from_body
    return k, tuple(map(int, cams[f"S_rect_{camera}"])), camera_from_lidar, camera_from_body, lidar_from_body


def _clock(data):
    lines = data.decode("ascii").splitlines()
    times = np.asarray(lines, dtype="datetime64[ns]").astype(np.int64)
    require(len(times) >= SCANS and (np.diff(times[:SCANS]) > 0).all(), "Invalid KITTI source calendar times")
    return times


def _oxts(packet, scale):
    fields = [float(field) for field in packet.decode("ascii").split()]
    require(len(fields) == 30 and np.isfinite(fields).all(), "Invalid raw OXTS fields")
    lat, lon, altitude, roll, pitch, yaw = fields[:6]
    a, b, c = (math.cos(angle) for angle in (roll, pitch, yaw))
    x, y, z = (math.sin(angle) for angle in (roll, pitch, yaw))
    rx, ry, rz = ([[1, 0, 0], [0, a, -x], [0, x, a]],
                  [[b, 0, y], [0, 1, 0], [-y, 0, b]],
                  [[c, -z, 0], [z, c, 0], [0, 0, 1]])
    radius = 6378137.0
    xyz = (scale * math.radians(lon) * radius,
           scale * radius * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)),
           altitude)
    return _T(np.asarray(rz) @ ry @ rx, xyz), fields


def _fetch_frame(index):
    stem = f"{index:010d}"
    return (_fetch(f"{DRIVE}/{CAMERA}/data/{stem}.png", 2_500_000),
            _fetch(f"{DRIVE}/velodyne_points/data/{stem}.bin", 3_000_000),
            _fetch(f"{DRIVE}/oxts/data/{stem}.txt", 12_000))


def _frame_output(root, index, data, cal, stamps, origin):
    rgb, raw_cloud, raw_pose = data
    k, size, camera_from_lidar, camera_from_body, _ = cal
    with Image.open(BytesIO(rgb)) as image:
        require(image.format == "PNG" and image.mode == "RGB" and image.size == size,
                "Rectified KITTI image and calibration disagree")
    require(len(raw_cloud) % 16 == 0, "Incomplete XYZI source scan")
    points = np.frombuffer(raw_cloud, dtype="<f4").reshape(-1, 4)
    require(len(points) > 0 and np.isfinite(points).all(), "Invalid raw Velodyne scan")
    projection = k @ camera_from_lidar[:3]
    dense_shape = (size[1], size[0])
    depth, inside, support = _z_buffer(points[:, :3], projection, camera_from_lidar, size)
    require(depth.shape == dense_shape and support > 0, "Empty KITTI depth projection")
    scale, world_from_origin = origin
    raw_world_body, pose_fields = _oxts(raw_pose, scale)
    world_from_body = np.linalg.solve(world_from_origin, raw_world_body)
    world_from_camera = world_from_body @ np.linalg.inv(camera_from_body)
    frame_id = f"kitti-0009-{index:04d}"
    rgb_path, depth_path, lidar_path, support_path = [f"{folder}/{frame_id}.{suffix}" for folder, suffix in
                            (("rgb", "png"), ("depth", "npy"), ("lidar", "npy"), ("support", "png"))]
    (root / rgb_path).write_bytes(rgb)
    np.save(root / depth_path, depth, allow_pickle=False)
    np.save(root / lidar_path, points, allow_pickle=False)
    Image.fromarray((depth > 0).astype(np.uint8) * 255).save(root / support_path, compress_level=1)
    return {
        "frame_id": frame_id, "camera_id": "front", "timestamp_ns": str(stamps[CAMERA][index]),
        "depth_timestamp_ns": str(stamps["velodyne_points"][index]),
        "lidar_timestamp_ns": str(stamps["velodyne_points"][index]), "pose_timestamp_ns": str(stamps["oxts"][index]),
        "rgb_path": rgb_path, "depth_path": depth_path, "lidar_path": lidar_path, "support_path": support_path,
        "support_polarity": "white_observed", "valid_depth_pixels": support,
        "lidar_frame": "velodyne", "lidar_fields": ["x", "y", "z", "intensity"],
        "T_world_ego_at_lidar": world_from_body.tolist(), "T_world_ego": world_from_body.tolist(),
        "T_source_world_camera": world_from_camera.tolist(), "depth_unit": "m", "depth_invalid_value": 0,
        "depth_registration": "rgb_aligned_optical_z", "K": k.tolist(), "image_width": size[0], "image_height": size[1],
        "source_index": index, "source_raw_scan_sha256": _sha(raw_cloud), "source_oxts_sha256": _sha(raw_pose),
        "source_rgb_sha256": _sha(rgb), "measurement_count": len(points), "in_frame_returns": inside,
        "returns_hidden_by_z_buffer": inside - support, "oxts_speed_mps": pose_fields[8],
        "source_byte_counts": {"camera_png": len(rgb), "velodyne_bin": len(raw_cloud), "oxts_txt": len(raw_pose)},
    }


def _make_view(first, snapshot):
    return {"request_id": "recorded_front", "view_type": "follow", "snapshot_id": snapshot,
            "K": first["K"], "image_width": first["image_width"], "image_height": first["image_height"],
            "T_world_camera": first["T_source_world_camera"]}


def prepare(output):
    output = Path(output).resolve()
    require(not output.exists(), "Choose a fresh KITTI output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata = {name: _fetch(name, 100_000) for name in CALIBRATION}
    times_raw = {s: _fetch(f"{DRIVE}/{s}/timestamps.txt", 100_000) for s in SENSORS}
    stamps = {s: _clock(resource) for s, resource in times_raw.items()}
    first_shared = max(int(v[0]) for v in stamps.values())
    last_shared = min(int(v[SCANS-1]) for v in stamps.values())
    skew = max(int(np.max(np.abs(v[:SCANS] - stamps[CAMERA][:SCANS]))) for v in stamps.values())
    require(last_shared - first_shared >= 5 * NS and skew < 20_000_000,
            "The indexed camera/LiDAR/OXTS clocks do not share the expected window")
    cal = _calibration(metadata)
    reference = _fetch_frame(0)
    scale = math.cos(math.radians(float(reference[2].split()[0])))
    origin, _ = _oxts(reference[2], scale)
    source = {
        "source_scene": "real_road", "dataset": f"KITTI Raw {DRIVE}", "mirror": MIRROR,
        "mirror_commit": REV, "dataset_license": LICENSE, "camera": "rectified CAM02 colour",
        "range_sensor": "Velodyne HDL-64E, unmodified XYZ and reflectance",
        "depth_source": "sparse projected optical Z in metres; nearest return per integer pixel",
        "pose_source": "same indexed KITTI OXTS GPS/IMU sample; local world is first OXTS FLU pose",
        "registration": "K from P_rect_02; rectification and translation offsets; rigid same-index association, no deskew",
        "calendar_clock": "original KITTI calendar nanoseconds, no inferred time zone",
        "rotation_translation_chain": {"T_camera_lidar": cal[2].tolist(),
                                      "T_camera_imu": cal[3].tolist(), "T_lidar_imu": cal[4].tolist()},
        "payload_frame_indices": [0, SCANS-1], "complete_time_index_count": {s: len(v) for s, v in stamps.items()},
        "interval_shared_by_indexed_assets_ns": [str(first_shared), str(last_shared)],
        "original_metadata_sha256": {name: _sha(bytes_) for name, bytes_ in {**metadata, **times_raw}.items()},
    }
    snapshot = "kitti-raw-0009-mirror-51"
    common = {"schema_version": "1.0", "source": "public_dataset",
              "capture_provenance": {"acquisition": "public_dataset", "container": "directory_sequence", "nature": "real"},
              "scene_id": "kitti-raw-0009", "snapshot_id": snapshot, "map_frame": "kitti_first_imu_flu",
              "clock_domain": "kitti_0009_recorded_calendar_ns", "pixel_center": "integer", "units": "m",
              "replay_grouping": "individual"}
    calibration = {"schema_version": "1.0", "input_profile": "diy", "provenance": "dataset_calibration",
                   "world_frame": common["map_frame"], "world_axes": "flu", "camera_order": ["front"],
                   "cameras": {"front": {"calibration_id": "kitti-0009-rect-cam02", "orientation": "front",
                                         "T_ego_cam": np.linalg.inv(cal[3]).tolist()}},
                   "lidars": {"velodyne": {"calibration_id": "kitti-0009-velodyne", "axes": "flu",
                                          "T_ego_sensor": np.linalg.inv(cal[4]).tolist()}}}
    with TemporaryDirectory(prefix=".kitti-clip-", dir=output.parent) as tmp:
        package = Path(tmp) / "package"
        partitions = {role: package / role for role in ("observed", "evaluation")}
        for directory in partitions.values():
            for name in ("rgb", "depth", "lidar", "support", "metadata"):
                (directory / name).mkdir(parents=True)
            for name, data in metadata.items():
                (directory / "metadata" / name).write_bytes(data)
        frames = {role: [] for role in partitions}
        with ThreadPoolExecutor(max_workers=8) as pool:
            for index, data in enumerate(pool.map(_fetch_frame, range(1, SCANS)), 1):
                role = "evaluation" if index % 5 == 4 else "observed"
                frames[role].append(_frame_output(partitions[role], index, data, cal, stamps, (scale, origin)))
        frames["observed"].insert(0, _frame_output(partitions["observed"], 0, reference, cal, stamps, (scale, origin)))
        hashes = {}
        merged = frames["observed"] + frames["evaluation"]
        for role, directory in partitions.items():
            target = "capture.json" if role == "observed" else "reference.json"
            rows = frames[role]
            cutoff = max(int(row[key]) for row in rows for key in ("timestamp_ns", "lidar_timestamp_ns", "pose_timestamp_ns"))
            document = {**common, "frames": rows, "observation_cutoff_ns": str(cutoff)}
            if role == "observed":
                document.update(replay_duration_ns=str(cutoff - int(rows[0]["timestamp_ns"])),
                                view_requests=[_make_view(rows[0], snapshot)])
            else:
                document["purpose"] = "evaluation_only"
            write_json(directory / target, document)
            write_json(directory / "calibration.json", calibration)
            write_json(directory / "source.json", {**source, "role": role})
            hashes[role] = _index_hash(directory)
        rig = package / "rig"
        build_recording(partitions["observed"] / "capture.json", partitions["observed"] / "calibration.json",
                        rig, mode="diagnostic", max_sensor_skew_ns=20_000_000)
        result = {
            "source": source, "observed_frames": len(frames["observed"]), "evaluation_frames": len(frames["evaluation"]),
            "camera_exposure_span_ns": str(int(stamps[CAMERA][SCANS-1] - stamps[CAMERA][0])),
            "common_sensor_span_ns": str(last_shared-first_shared), "max_frame_skew_across_sensors_ns": skew,
            "payload_bytes": sum(sum(f["source_byte_counts"].values()) for f in merged),
            "valid_depth_pixels": [min(f["valid_depth_pixels"] for f in merged), max(f["valid_depth_pixels"] for f in merged)],
            "first_world_position_m": frames["observed"][0]["T_world_ego"],
            "last_world_position_m": frames["observed"][-1]["T_world_ego"],
            "observed_index_sha256": hashes["observed"], "evaluation_index_sha256": hashes["evaluation"],
            "rig_index_sha256": _index_hash(rig), "rig": validate_recording(rig),
        }
        write_json(package / "kitti.json", result)
        package.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    try:
        print(json.dumps(prepare(parser.parse_args().output)))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"KITTI clip failed: {exc}\n")
