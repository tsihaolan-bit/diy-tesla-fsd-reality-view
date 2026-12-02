"""Seal observed-only synchronization and motion witnesses for the two KITTI road clips."""

import argparse
from decimal import Decimal
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from cfsd.sensors.capture_prefix import _manifest, _sha
from cfsd.sensors.common import read_json, require, transform, write_json
from cfsd.sensors.kitti_training import MAPPING_INDICES, SOURCE_INDEX
from cfsd.sensors.road_probe import _z_buffer


ODOM_VAN = {0: (567, 153, 638, 224), 10: (566, 152, 640, 227), 20: (565, 152, 642, 224),
            25: (567, 154, 648, 234), 38: (565, 150, 644, 230), 50: (566, 148, 649, 223)}
RAW_PARKED = {20: (648, 160, 724, 218), 28: (672, 166, 778, 244), 32: (697, 170, 832, 264),
              36: (725, 166, 935, 292), 40: (786, 173, 1203, 374)}
OPT_TO_FLU = np.array([[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1.]])


def _odom(raw, lock):
    entries = read_json(lock)
    require(len(entries) == 105, "Expected the frozen R5 KITTI 04 source list")
    for path, expected in entries.items():
        require(_sha(raw / path) == expected, f"Changed KITTI 04 file: {path}")
    sequence = raw / "sequences/04"
    calibration = {key: np.fromstring(line, sep=" ").reshape(3, 4)
                   for key, line in (row.split(":", 1) for row in (sequence / "calib.txt").read_text().splitlines())}
    k = calibration["P2"][:, :3]
    offset = np.linalg.solve(k, calibration["P2"][:, 3])
    lidar = np.vstack((calibration["Tr"], [0, 0, 0, 1]))
    lidar[:3, 3] += offset
    mount = np.eye(4)
    mount[:3, 3] = -offset
    poses = np.loadtxt(raw / "poses/04.txt").reshape(-1, 3, 4)
    times = [str(int(Decimal(t) * 10**9)) for t in (sequence / "times.txt").read_text().split()]
    result = []
    for i in MAPPING_INDICES:
        image_path, scan_path = f"sequences/04/image_2/{i:06d}.png", f"sequences/04/velodyne/{i:06d}.bin"
        with Image.open(raw / image_path) as image:
            rgb = np.asarray(image.convert("RGB"))
        xyz = np.fromfile(raw / scan_path, dtype="<f4").reshape(-1, 4)[:, :3]
        depth, _, _ = _z_buffer(xyz, k @ lidar[:3], lidar, rgb.shape[:2][::-1])
        result.append(({"frame_id": f"kitti04-{i:06d}", "source_index": i, "rgb_sha256": entries[image_path],
                        "lidar_sha256": entries[scan_path], "timestamp_ns": times[i], "lidar_ns": times[i],
                        "pose_ns": times[i], "T_world_camera": (OPT_TO_FLU @ np.vstack((poses[i], [0, 0, 0, 1])) @ mount).tolist()},
                       rgb, depth))
    return {"index_sha256": _sha(lock), "clock": "kitti_odometry_sequence_relative_ns",
            "calibration_sha256": entries["sequences/04/calib.txt"], "pose_file_sha256": entries["poses/04.txt"],
            "time_file_sha256": entries["sequences/04/times.txt"], "T_camera_lidar": lidar.tolist()}, k, result


def _raw(observed):
    manifest, checks, index = _manifest(observed, "capture.json")
    require(index == SOURCE_INDEX, "Expected fixed Raw 0009 source")
    records = []
    for row in manifest["frames"]:
        image_path, depth_path = (observed / row[name] for name in ("rgb_path", "depth_path"))
        require(_sha(image_path) == checks[row["rgb_path"]] and _sha(depth_path) == checks[row["depth_path"]],
                "Changed observation payload")
        with Image.open(image_path) as image:
            rgb = np.asarray(image.convert("RGB"))
        fields = {key: row[key] for key in ("frame_id", "source_index", "timestamp_ns")}
        records.append(({**fields, "rgb_sha256": row["source_rgb_sha256"], "lidar_sha256": row["source_raw_scan_sha256"],
                         "lidar_ns": row["depth_timestamp_ns"], "pose_ns": row["pose_timestamp_ns"],
                         "T_world_camera": row["T_source_world_camera"]}, rgb, np.load(depth_path, allow_pickle=False)))
    metadata = read_json(observed / "source.json")
    return {"index_sha256": index, "clock": manifest["clock_domain"],
            "calibration_and_clocks": metadata["original_metadata_sha256"],
            "T_camera_lidar": metadata["rotation_translation_chain"]["T_camera_lidar"]}, np.array(row["K"]), records


def _world_points(k, uv, z, row):
    xyz = (np.column_stack((uv, np.ones(len(uv)))) @ np.linalg.inv(k).T) * z[:, None]
    return transform(xyz, np.array(row["T_world_camera"]))


def _project(k, points, row):
    camera = transform(points, np.linalg.inv(row["T_world_camera"]))
    return (camera @ k.T)[:, :2] / camera[:, 2, None]


def _reprojection(k, rows):
    # Use only LiDAR-supported image corners in the road and margin surfaces.
    # Reject unstable tracks using a separate reverse optical-flow pass.
    errors, controls = [], []
    gray = [cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) for _, rgb, _ in rows]
    used_pairs = 0
    for i, ((source, _, depth), (target, _, _)) in enumerate(zip(rows[:-4], rows[1:])):
        h, w = depth.shape
        mask = (depth > 0).astype(np.uint8)
        mask[:int(h*.43)] = 0
        mask[int(h*.94):] = 0
        mask[:int(h*.67), int(w*.42):int(w*.56)] = 0
        corners = cv2.goodFeaturesToTrack(gray[i], 220, .004, 6, mask=mask)
        if corners is None:
            continue
        uv, forward, _ = cv2.calcOpticalFlowPyrLK(gray[i], gray[i+1], corners, None)
        back, reverse, _ = cv2.calcOpticalFlowPyrLK(gray[i+1], gray[i], uv, None)
        good = (forward.ravel() > 0) & (reverse.ravel() > 0) & (np.linalg.norm(corners-back, axis=2).ravel() < .5)
        start = np.rint(corners[good, 0]).astype(int)
        if len(start) == 0:
            continue
        xyz = _world_points(k, start, depth[start[:, 1], start[:, 0]], source)
        track = uv[good, 0]
        errors.extend(np.linalg.norm(_project(k, xyz, target)-track, axis=1))
        controls.extend(np.linalg.norm(_project(k, xyz, rows[i+3][0])-track, axis=1))
        used_pairs += 1
    require(len(errors) > 100, "Insufficient tracked static references")
    return {"pairs": used_pairs, "tracks": len(errors),
            "median_px": float(np.median(errors)), "p75_px": float(np.percentile(errors, 75)),
            "shift_by_two_mapping_rows_median_px": float(np.median(controls))}


def vehicle_points(k, roi, record):
    row, _, depth = record
    x0, y0, x1, y1 = roi
    sub = depth[y0:y1, x0:x1]
    v, u = np.nonzero((sub > 3) & (sub < 75))
    require(len(u) > 10, f"Insufficient LiDAR returns in vehicle ROI: {row['frame_id']}")
    z = sub[v, u]
    counts, bounds = np.histogram(z, bins=np.arange(3., 76., .5))
    winner = counts.argmax()
    mode = (bounds[winner] + bounds[winner + 1]) / 2
    selected = abs(z - mode) <= 1.40
    world = _world_points(k, np.column_stack((u[selected] + x0, v[selected] + y0)), z[selected], row)
    median = np.median(world, axis=0)
    witness = {**row, "vehicle_box_xyxy": list(roi), "lidar_rear_surface_points": int(selected.sum()),
            "median_vehicle_optical_depth_m": float(np.median(z[selected])),
            "median_vehicle_world_flu_m": median.tolist()}
    return witness, world


def witness(metadata, k, rows, boxes, category):
    require(tuple(row["source_index"] for row, _, _ in rows) == MAPPING_INDICES, "Unexpected source split")
    ordered = [row for row, *_ in rows]
    duplicates = {key: len(rows) - len({row[key] for row in ordered}) for key in ("rgb_sha256", "lidar_sha256")}
    require(not any(duplicates.values()), "Repeated source bytes")
    times = [int(row["timestamp_ns"]) for row in ordered]
    gaps = np.diff(times)
    require((gaps > 0).all(), "Repeated or reversed source exposure")
    vehicle = [vehicle_points(k, boxes[record[0]["source_index"]], record)[0]
               for record in rows if record[0]["source_index"] in boxes]
    pos0, pos1 = (np.array(vehicle[i]["median_vehicle_world_flu_m"]) for i in (0, -1))
    return {**metadata, "camera": "rectified CAM02", "K_integer": k.tolist(), "size": list(rows[0][1].shape[:2][::-1]),
            "coordinate_units": "m, FLU world and optical RDF", "mapping_count": len(ordered),
            "native_exposure_gap_ns": [int(gaps.min()), int(gaps.max())], "repeated_byte_payloads": duplicates,
            "max_exposure_to_lidar_ns": max(abs(int(row["timestamp_ns"])-int(row["lidar_ns"])) for row in ordered),
            "max_exposure_to_pose_ns": max(abs(int(row["timestamp_ns"])-int(row["pose_ns"])) for row in ordered),
            "static_reference_reprojection": _reprojection(k, rows), "vehicle": category,
            "vehicle_first_to_last_displacement_m": float(np.linalg.norm(pos1-pos0)), "witnesses": vehicle}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("odom_raw", type=Path)
    parser.add_argument("odom_lock", type=Path)
    parser.add_argument("raw_observed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    write_json(args.output, {
        "kitti04": witness(*_odom(args.odom_raw, args.odom_lock), ODOM_VAN, "moving white van"),
        "raw0009": witness(*_raw(args.raw_observed), RAW_PARKED, "parked blue hatchback"),
    })
