"""Seal fixed KITTI 0009 right-camera targets, without exposing evaluation pixels to models."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_prefix import _copy, _manifest, _sha
from .capture_sequence import _index_hash
from .common import pose, read_json, require, source_file, transform, write_json
from .kitti_clip import CALIBRATION, CAMERA, DRIVE, SCANS, _calibration, _clock, _fetch, _sha as bytes_sha
from .kitti_training import MAPPING_INDICES, SOURCE_INDEX


RIGHT = "image_03"
TEMPORAL_INDEX = "f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea"
CROPS = (
    ("parked-car-outline", 40, (710, 156, 1135, 374)),
    ("roadside-pole-and-curb", 20, (1150, 100, 1242, 370)),
    ("store-sign-and-post", 20, (100, 80, 242, 244)),
)


def _source(observed):
    capture, index, digest = _manifest(observed, "capture.json")
    require(digest == SOURCE_INDEX, "Expected the fixed KITTI R6 mapping partition")
    require(_sha(observed / "source.json") == index["source.json"], "Changed KITTI source provenance")
    source = read_json(observed / "source.json")
    original = source["original_metadata_sha256"]
    calibration = {}
    for name in CALIBRATION:
        raw = source_file(observed, f"metadata/{name}").read_bytes()
        require(bytes_sha(raw) == original[name], f"Changed raw calibration: {name}")
        calibration[name] = raw
    left, right = (_calibration(calibration, camera) for camera in ("02", "03"))
    time_files = {camera: _fetch(f"{DRIVE}/{camera}/timestamps.txt", 100_000)
                  for camera in (CAMERA, RIGHT)}
    for camera, raw in time_files.items():
        require(bytes_sha(raw) == original[camera], f"Changed KITTI exposure clock: {camera}")
    times = {camera: _clock(raw) for camera, raw in time_files.items()}
    return capture, index, source, left, right, times, time_files


def _camera(cal, camera):
    k, (width, height), t_cam_lidar, t_cam_ego, _ = cal
    return {"camera_id": camera, "K": k.tolist(), "image_width": width, "image_height": height,
            "T_camera_lidar": t_cam_lidar.tolist(), "T_ego_camera": np.linalg.inv(t_cam_ego).tolist()}


def _header(capture, source, left, right):
    relative = pose(right[3] @ np.linalg.inv(left[3]), "T_cam03_cam02")
    return {"schema_version": "1.0", "scene_id": capture["scene_id"], "snapshot_id": capture["snapshot_id"],
            "clock_domain": capture["clock_domain"], "world_frame": capture["map_frame"],
            "units": "m", "pixel_center": "integer", "camera_axes": "optical RDF",
            "pose_source": "same-index KITTI OXTS GPS/IMU on both cameras, no exposure interpolation",
            "association": "same indexed rectified exposure pair; exact clock for each camera",
            "source_mapping_index_sha256": SOURCE_INDEX,
            "indexed_shared_window_ns": source["interval_shared_by_indexed_assets_ns"],
            "source": source, "cam02": _camera(left, "CAM02"), "cam03": _camera(right, "CAM03"),
            "T_cam03_cam02": relative.tolist(), "baseline_m": float(np.linalg.norm(relative[:3, 3]))}


def _frame(row, header, times, right):
    i = row["source_index"]
    left_time, right_time = (int(times[camera][i]) for camera in (CAMERA, RIGHT))
    require(int(row["timestamp_ns"]) == left_time, "CAM02 source timestamp mismatch")
    body = pose(row["T_world_ego"], "OXTS T_world_ego")
    target = body @ np.linalg.inv(right[3])
    relative = pose(np.linalg.solve(target, row["T_source_world_camera"]), "T_cam03_cam02")
    require(np.allclose(relative, header["T_cam03_cam02"], atol=1e-10, rtol=0), "Relative pose mismatch")
    require(abs(right_time - left_time) < 2_000_000, "Stereo exposure skew too large")
    lo, hi = map(int, header["indexed_shared_window_ns"])
    return {
        "frame_id": f"kitti-0009-cam03-{i:04d}", "source_index": i, "camera_id": "CAM03",
        "timestamp_ns": str(right_time), "left_timestamp_ns": str(left_time),
        "right_minus_left_ns": right_time - left_time, "left_frame_id": row["frame_id"],
        "pose_timestamp_ns": row["pose_timestamp_ns"], "T_source_world_camera": target.tolist(),
        "K": header["cam03"]["K"], "image_width": right[1][0], "image_height": right[1][1],
        "both_exposures_inside_shared_window": lo <= min(left_time, right_time) <= max(left_time, right_time) <= hi,
        "source_split": "left_mapping" if i in MAPPING_INDICES else "left_temporal_holdout",
    }


def _project(xyz, camera):
    k, size, t_cam_lidar, _, _ = camera
    optical = transform(xyz, t_cam_lidar)
    z = optical[:, 2]
    front = z > 0
    uv = np.zeros((len(xyz), 2), dtype=np.intp)
    uv[front] = np.floor((optical[front] @ k.T)[:, :2] / z[front, None] + .5).astype(np.intp)
    inside = front & (uv >= 0).all(axis=1) & (uv < size).all(axis=1)
    width, height = size
    point_ids = np.flatnonzero(inside)
    pixel = uv[inside, 1] * width + uv[inside, 0]
    # Retain one measured front return and its exact source point for each pixel.
    order = np.lexsort((z[inside], pixel))
    _, first = np.unique(pixel[order], return_index=True)
    winner = point_ids[order[first]]
    depth = np.zeros((height, width), dtype="<f4")
    depth[uv[winner, 1], uv[winner, 0]] = z[winner]
    return uv, z, inside, winner, depth


def _visibility(xyz, left, right):
    left_uv, left_z, left_inside, _, left_depth = _project(xyz, left)
    right_uv, _, _, winner, right_depth = _project(xyz, right)
    valid = left_inside[winner]
    x, y = left_uv[winner[valid]].T
    z = left_z[winner[valid]]
    delta = z - left_depth[y, x]
    delta_threshold = np.maximum(.5, .02 * z)
    # Codes at right-pixel winners: 1 jointly seen, 2 outside left FOV, 3
    # occluded by a nearer return in the same left pixel. Weak collisions stay unknown.
    classes = np.full(len(winner), 2, dtype=np.uint8)
    classes[valid] = np.where(delta <= .0001, 1, np.where(delta >= delta_threshold, 3, 0))
    labels = np.zeros(right_depth.shape, dtype=np.uint8)
    labels[right_uv[winner, 1], right_uv[winner, 0]] = classes
    return left_depth, right_depth, labels


def _png(path, array):
    Image.fromarray(array).save(path, compress_level=1)


def _right_png(i):
    return _fetch(f"{DRIVE}/{RIGHT}/data/{i:010d}.png", 2_500_000)


def _eval_frame(stage, target, row, root, checks, raw_right, left, right):
    name = target["frame_id"]
    with Image.open(BytesIO(raw_right)) as image:
        require(image.format == "PNG" and image.mode == "RGB" and image.size == right[1],
                f"CAM03 image size/calibration mismatch: {name}")
        image.load()
    rgb_path = f"right_rgb/{name}.png"
    (stage / rgb_path).write_bytes(raw_right)
    path = source_file(root, row["lidar_path"])
    require(_sha(path) == checks[row["lidar_path"]], f"Unsealed LiDAR scan: {name}")
    xyz = np.load(path, allow_pickle=False)[:, :3]
    left_depth, right_depth, labels = _visibility(xyz, left, right)
    expected_path = source_file(root, row["depth_path"])
    require(_sha(expected_path) == checks[row["depth_path"]], f"Unsealed CAM02 depth: {name}")
    expected = np.load(expected_path, allow_pickle=False)
    require(np.array_equal(left_depth, expected), f"CAM02 projection drift: {name}")
    depth_path, left_mask, right_mask, visibility = (
        f"{folder}/{name}.{suffix}" for folder, suffix in
        (("right_depth", "npy"), ("left_observed", "png"), ("right_new", "png"), ("right_visibility", "png")))
    np.save(stage / depth_path, right_depth, allow_pickle=False)
    _png(stage / left_mask, (left_depth > 0).astype(np.uint8) * 255)
    _png(stage / right_mask, (labels >= 2).astype(np.uint8) * 255)
    _png(stage / visibility, labels)
    counts = np.bincount(labels.ravel(), minlength=4)
    positive = right_depth[right_depth > 0]
    return {**target, "depth_timestamp_ns": row["lidar_timestamp_ns"], "rgb_path": rgb_path,
            "source_rgb_sha256": bytes_sha(raw_right), "source_cam02_rgb_sha256": row["source_rgb_sha256"],
            "source_scan_sha256": row["source_raw_scan_sha256"], "source_oxts_sha256": row["source_oxts_sha256"],
            "depth_path": depth_path, "depth_unit": "m", "depth_invalid_value": 0,
            "right_positive_depth_range_m": [float(positive.min()), float(positive.max())],
            "left_observed_path": left_mask, "right_new_path": right_mask, "right_visibility_path": visibility,
            "left_valid_depth_pixels": int(np.count_nonzero(left_depth)), "right_valid_depth_pixels": len(positive),
            "right_common_pixels": int(counts[1]), "right_outside_left_fov_pixels": int(counts[2]),
            "right_behind_left_surface_pixels": int(counts[3]), "right_unknown_pixels": int(counts[0])}


def _crops(stage, frames):
    result = []
    for name, i, bounds in CROPS:
        row = frames[i]
        x0, y0, x1, y1 = bounds
        with Image.open(stage / row["rgb_path"]) as image:
            path = f"crops/{name}.png"
            image.crop(bounds).save(stage / path, compress_level=1)
        with Image.open(stage / row["right_visibility_path"]) as mask:
            values = np.asarray(mask)[y0:y1, x0:x1]
        counts = np.bincount(values.ravel(), minlength=4)
        result.append({"id": name, "frame_id": row["frame_id"], "source_index": i,
                       "timestamp_ns": row["timestamp_ns"], "bounds_xyxy_exclusive": list(bounds),
                       "rgb_path": path, "rgb_sha256": _sha(stage / path),
                       "right_visibility_pixels_by_code": counts.tolist()})
    return result


def _partitions(observed, temporal, capture, checks):
    holdout, holdout_checks, digest = _manifest(temporal, "reference.json")
    require(digest == TEMPORAL_INDEX and holdout["purpose"] == "evaluation_only",
            "Expected the fixed KITTI R6 temporal holdout")
    require(all(capture[key] == holdout[key] for key in ("scene_id", "snapshot_id", "clock_domain", "map_frame")),
            "Temporal holdout and mapping describe different captures")
    partitions = [(root, rows, sums) for root, rows, sums in
                  ((observed, capture["frames"], checks), (temporal, holdout["frames"], holdout_checks))]
    combined = sorted((row["source_index"], row, root, sums)
                      for root, rows, sums in partitions for row in rows)
    require([i for i, *_ in combined] == list(range(SCANS)), "KITTI split is incomplete")
    return holdout_checks, combined


def prepare(observed, output, temporal=None):
    observed, output = Path(observed).resolve(), Path(output).resolve()
    temporal = Path(temporal).resolve() if temporal is not None else None
    inputs = (observed, temporal) if temporal is not None else (observed,)
    require(not output.exists() and all(not output.is_relative_to(root) for root in inputs),
            "Choose a new output outside the input directories")
    capture, checks, source, left, right, times, time_files = _source(observed)
    header = _header(capture, source, left, right)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".kitti-stereo-", dir=output.parent) as temp:
        stage = Path(temp) / "stereo"
        stage.mkdir()
        if temporal is None:
            rows = capture["frames"]
            require(tuple(row["source_index"] for row in rows) == MAPPING_INDICES, "Unexpected mapping split")
            frames = [_frame(row, header, times, right) for row in rows]
            write_json(stage / "targets.json", {**header, "purpose": "condition_poses_only", "frames": frames})
        else:
            holdout_checks, combined = _partitions(observed, temporal, capture, checks)
            for folder in ("right_rgb", "right_depth", "left_observed", "right_new", "right_visibility",
                           "left_temporal", "metadata", "crops"):
                (stage / folder).mkdir()
            for camera, data in time_files.items():
                (stage / "metadata" / f"{camera}_timestamps.txt").write_bytes(data)
            for name in CALIBRATION:
                _copy(observed, stage, checks, f"metadata/{name}")
            for path in holdout_checks:
                _copy(temporal, stage / "left_temporal", holdout_checks, path)
            _copy(temporal, stage / "left_temporal", {"SHA256SUMS": TEMPORAL_INDEX}, "SHA256SUMS")
            with ThreadPoolExecutor(max_workers=8) as pool:
                frames = [_eval_frame(stage, _frame(row, header, times, right), row, root, sums, raw, left, right)
                          for (_, row, root, sums), raw in zip(combined, pool.map(_right_png, range(SCANS)), strict=True)]
            crops = _crops(stage, frames)
            write_json(stage / "reference.json", {
                **header, "purpose": "evaluation_only", "left_temporal_index_sha256": TEMPORAL_INDEX,
                "left_temporal_manifest": "left_temporal/reference.json", "depth_source": "same-index Velodyne "
                "optical Z with independent nearest-return projection into each camera; no interpolation or deskew",
                "visibility_codes": {"0": "no verified support in the right view", "1": "shared measured return",
                                     "2": "right return outside left FOV", "3": "right return behind a left return"},
                "left_observed_polarity": "white LiDAR support", "right_new_polarity": "white measured codes 2 or 3",
                "crops": crops, "frames": frames})
        digest = _index_hash(stage)
        stage.rename(output)
    return {"mode": "evaluation_only" if temporal is not None else "condition_poses_only",
            "frames": len(frames), "index_sha256": digest, "baseline_m": header["baseline_m"],
            "right_minus_left_ns_range": [min(f["right_minus_left_ns"] for f in frames),
                                          max(f["right_minus_left_ns"] for f in frames)],
            "both_exposures_inside_shared_window": sum(f["both_exposures_inside_shared_window"] for f in frames)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--temporal", type=Path, help="R6 left holdout, to build the C/A-only evaluation package")
    print(json.dumps(prepare(**vars(parser.parse_args()))))
