"""Build the original DIY rig and a geometry cache for all 51 KITTI 0009 groups.

Pass the output directory to run.py rig --rig and its cache/ to --cache.
The --model and --depth-w values must match on both commands. The cache is
registered at native image size. These values select its original DIY namespace.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_prefix import _manifest
from .capture_sequence import _index_hash
from .common import read_json, require, source_file, write_json
from .kitti_clip import CALIBRATION, DRIVE, LICENSE, MIRROR, REV, SCANS, SENSORS
from .kitti_clip import _calibration, _clock, _fetch, _oxts, _sha
from .kitti_stereo import TEMPORAL_INDEX
from .kitti_training import SOURCE_INDEX
from .outdoor_stereo import _stereo_depth
from .road_probe import _z_buffer


SCENE = "kitti-0009-multisensor"
GRAY = ("image_00", "image_01")
COLOR = ("image_02", "image_03")
CAMERAS = GRAY + COLOR
RIGHT_INDEX = "985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d"
NS = 1_000_000_000


def _sealed_rows(root, manifest, expected):
    record, index, digest = _manifest(root, manifest)
    require(digest == expected, f"Unexpected cached source index: {root}")
    return {r["source_index"]: (root, index, r) for r in record["frames"]}


def _reused(left, right):
    left_rows, right_rows = {}, {}
    if left is not None:
        left_rows = _sealed_rows(left / "observed", "capture.json", SOURCE_INDEX)
        left_rows.update(_sealed_rows(left / "evaluation", "reference.json", TEMPORAL_INDEX))
    if right is not None:
        right_rows = _sealed_rows(right, "reference.json", RIGHT_INDEX)
    for rows in (left_rows, right_rows):
        require(not rows or tuple(sorted(rows)) == tuple(range(SCANS)), "Cached source is missing an exposure")
    return left_rows, right_rows


def _cached(entry, key):
    root, checks, row = entry
    name = row[key]
    data = source_file(root, name).read_bytes()
    require(_sha(data) == checks[name], f"Changed cached observation: {name}")
    return data


def _exposure(i, left, right):
    stem = f"{i:010d}"

    def image(camera):
        return _fetch(f"{DRIVE}/{camera}/data/{stem}.png", 2_500_000)

    if left:
        entry = left[i]
        row = entry[2]
        scan = np.load(BytesIO(_cached(entry, "lidar_path")), allow_pickle=False)
        rgb = _cached(entry, "rgb_path")
        cloud = scan.astype("<f4", copy=False).tobytes()
        require(_sha(rgb) == row["source_rgb_sha256"] and _sha(cloud) == row["source_raw_scan_sha256"],
                f"Cached raw asset changed: {stem}")
        body, pose_sha = np.asarray(row["T_world_ego"]), row["source_oxts_sha256"]
    else:
        rgb = image(COLOR[0])
        cloud = _fetch(f"{DRIVE}/velodyne_points/data/{stem}.bin", 3_000_000)
        body = _fetch(f"{DRIVE}/oxts/data/{stem}.txt", 12_000)
        pose_sha = _sha(body)
    right_rgb = _cached(right[i], "rgb_path") if right else image(COLOR[1])
    return (image(GRAY[0]), image(GRAY[1]), rgb, right_rgb), cloud, body, pose_sha


def _poses(exposures):
    packets = [record[2] for record in exposures]
    if isinstance(packets[0], bytes):
        scale = math.cos(math.radians(float(packets[0].split()[0])))
        world = [_oxts(packet, scale)[0] for packet in packets]
        return np.stack([np.linalg.solve(world[0], matrix) for matrix in world])
    return np.stack(packets)


def _at(poses, stamps, target):
    index = int(np.searchsorted(stamps, target))
    if index == 0 or index == len(stamps):
        return poses[0 if index == 0 else -1]
    fraction = float((target - stamps[index - 1]) / (stamps[index] - stamps[index - 1]))
    matrix = (1 - fraction) * poses[index - 1] + fraction * poses[index]
    u, _, vh = np.linalg.svd(matrix[:3, :3])
    matrix[:3, :3] = u @ vh
    return matrix


def _decode(data, camera, calibration, output, stem):
    relative = f"{camera}/{stem}.png"
    with Image.open(BytesIO(data)) as image:
        require(image.format == "PNG" and image.size == calibration[1]
                and image.mode == ("L" if camera in GRAY else "RGB"), f"Invalid rectified KITTI image: {relative}")
        array = np.array(image)
    (output / relative).write_bytes(data)
    return relative, array


def _project(xyz, camera_from_source, calibration):
    k, size = calibration[:2]
    metric_z, _, _ = _z_buffer(xyz, k @ camera_from_source[:3], camera_from_source, size)
    return metric_z


def _cache(stage, model, depth_w, calibration):
    root = stage / "cache" / f"v3_{SCENE}_{model}_{depth_w}"
    root.mkdir(parents=True)
    depths, rgbs = {}, {}
    for camera in COLOR:
        k, (w, h) = calibration[camera][:2]
        depths[camera] = np.lib.format.open_memmap(root / f"{camera}.depth.npy", mode="w+",
                                                  dtype="<f4", shape=(SCANS, h, w))
        rgbs[camera] = np.lib.format.open_memmap(root / f"{camera}.rgb.npy", mode="w+",
                                               dtype=np.uint8, shape=(SCANS, h, w, 3))
        write_json(root / f"{camera}.json", {"n": SCANS, "infer_size": [w, h], "keep_every": 1,
                   "f_px_infer": float(k[0, 0]), "model": "KITTI Velodyne and rectified grayscale stereo", "device": "cpu",
                   "seconds": 0, "fps": None, "depth_unit": "m", "invalid": 0})
    return depths, rgbs


def prepare(output, reuse_left=None, reuse_right=None, model="S", depth_w=768):
    import cv2

    output = Path(output).resolve()
    left, right = (Path(path).resolve() if path is not None else None for path in (reuse_left, reuse_right))
    require(not output.exists() and all(path is None or not output.is_relative_to(path) for path in (left, right)),
            "Choose a fresh output outside the cached source directories")
    require(model in {"S", "B", "L", "H"} and depth_w > 0, "Invalid original DIY cache arguments")
    cv2.setNumThreads(1)
    left_rows, right_rows = _reused(left, right)
    calibration_src = {name: _fetch(name, 100_000) for name in CALIBRATION}
    clock_src = {sensor: _fetch(f"{DRIVE}/{sensor}/timestamps.txt", 100_000) for sensor in SENSORS}
    if left:
        known = read_json(left / "observed/source.json")["original_metadata_sha256"]
        require(all(_sha(data) == known[name] for name, data in {**calibration_src, **clock_src}.items()),
                "Source clocks or calibration differ from the frozen capture")
    calibration = {cam: _calibration(calibration_src, cam[-2:]) for cam in CAMERAS}
    stamps = {sensor: _clock(raw)[:SCANS] for sensor, raw in clock_src.items()}
    t0 = min(value[0] for value in stamps.values())
    common = (max(value[0] for value in stamps.values()), min(value[-1] for value in stamps.values()))
    require(common[1] - common[0] >= 5 * NS and
            max(np.max(abs(ts - stamps[COLOR[0]])) for ts in stamps.values()) < 20_000_000,
            "Sensor exposures do not match the fixed common window")
    t_lidar_ego = calibration[GRAY[0]][4]
    t_ego_lidar = np.linalg.inv(t_lidar_ego)
    t_ego_camera = {cam: np.linalg.inv(cal[3]) for cam, cal in calibration.items()}
    k_gray = calibration[GRAY[0]][0]
    gray_right_from_left = calibration[GRAY[1]][2] @ np.linalg.inv(calibration[GRAY[0]][2])
    baseline = float(-gray_right_from_left[0, 3])
    require(np.array_equal(k_gray, calibration[GRAY[1]][0])
            and .5 < baseline < .6 and np.allclose(gray_right_from_left[1:3, 3], 0, atol=1e-8),
            "Grayscale cameras are not the expected rectified stereo pair")
    settings = dict(numDisparities=128, blockSize=5, P1=200, P2=800, uniquenessRatio=9,
                    speckleWindowSize=45, speckleRange=2, disp12MaxDiff=1)
    matchers = [cv2.StereoSGBM_create(minDisparity=minimum, **settings) for minimum in (0, -128)]
    output.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        exposures = list(pool.map(lambda i: _exposure(i, left_rows, right_rows), range(SCANS)))
    poses = _poses(exposures)
    with TemporaryDirectory(prefix=".kitti-multi-", dir=output.parent) as temp:
        stage = Path(temp) / "package"
        for name in (*CAMERAS, "metadata", "velodyne"):
            (stage / name).mkdir(parents=True)
        for name, data in {**calibration_src, **{f"{s}_timestamps.txt": raw for s, raw in clock_src.items()}}.items():
            (stage / "metadata" / name).write_bytes(data)
        depths, rgbs = _cache(stage, model, depth_w, calibration)
        frames = {cam: [] for cam in COLOR}
        ledger = []
        for i, (image_bytes, cloud, _, source_pose_sha) in enumerate(exposures):
            stem = f"{i:010d}"
            assets = {cam: _decode(data, cam, calibration[cam], stage, stem)
                      for cam, data in zip(CAMERAS, image_bytes)}
            require(len(cloud) % 16 == 0, f"Invalid Velodyne scan length: {stem}")
            xyz = np.frombuffer(cloud, dtype="<f4").reshape(-1, 4)[:, :3]
            require(len(xyz) and np.isfinite(xyz).all(), f"Invalid Velodyne scan: {stem}")
            scan_rel = f"velodyne/{stem}.bin"
            (stage / scan_rel).write_bytes(cloud)
            lidar_time = int(stamps["velodyne_points"][i])
            pose_time = int(stamps["oxts"][i])
            t_world_lidar = _at(poses, stamps["oxts"], lidar_time) @ t_ego_lidar
            body = {cam: _at(poses, stamps["oxts"], stamps[cam][i]) for cam in CAMERAS}
            world_camera = {cam: body[cam] @ t_ego_camera[cam] for cam in CAMERAS}
            _, stereo = _stereo_depth(cv2, *(assets[cam][1] for cam in GRAY), k_gray, baseline, matchers,
                                     min_support=0)
            y, x = np.nonzero(stereo)
            rays = np.column_stack((x, y, np.ones(len(x)))) @ np.linalg.inv(k_gray).T
            stereo_xyz = rays * stereo[y, x, None]
            per_camera = {}
            for cam, original in zip(CAMERAS, image_bytes):
                timestamp = int(stamps[cam][i])
                relative, pixels = assets[cam]
                row = {"timestamp_ns": str(timestamp), "image": relative, "sha256": _sha(original),
                       "T_world_ego": body[cam].tolist(), "T_world_camera": world_camera[cam].tolist()}
                if cam in COLOR:
                    camera_from_world = np.linalg.inv(world_camera[cam])
                    lidar_z = _project(xyz, camera_from_world @ t_world_lidar, calibration[cam])
                    stereo_z = _project(stereo_xyz, camera_from_world @ world_camera[GRAY[0]], calibration[cam])
                    depths[cam][i] = np.where(lidar_z > 0, lidar_z, stereo_z)
                    rgbs[cam][i] = pixels
                    frames[cam].append([(timestamp - int(t0)) / NS, relative, row["T_world_ego"]])
                    row["lidar_pixels"] = int(np.count_nonzero(lidar_z))
                    row["stereo_only_pixels"] = int(np.count_nonzero((stereo_z > 0) & (lidar_z == 0)))
                per_camera[cam] = row
            ledger.append({"index": i, "cameras": per_camera, "velodyne_path": scan_rel, "velodyne_sha256": _sha(cloud),
                           "velodyne_timestamp_ns": str(lidar_time), "oxts_timestamp_ns": str(pose_time),
                           "oxts_source_sha256": source_pose_sha, "T_world_ego_at_oxts": poses[i].tolist()})
        require(all(sum(row["cameras"][cam]["stereo_only_pixels"] for row in ledger) > 0 for cam in COLOR),
                "Grayscale stereo made no contribution to the color-view depth caches")
        for arrays in (depths, rgbs):
            for array in arrays.values():
                array.flush()
            arrays.clear()
        del array
        cameras = {cam: {"K": cal[0].tolist(), "size": cal[1], "T_ego_cam": t_ego_camera[cam].tolist()}
                   for cam, cal in calibration.items()}
        write_json(stage / "rig.json", {"name": SCENE, "description": "KITTI Raw 0009 color stereo in local OXTS FLU",
                   "cams": {cam: cameras[cam] for cam in COLOR}, "frames": frames})
        write_json(stage / "capture.json", {"dataset": DRIVE, "mirror": MIRROR, "revision": REV, "license": LICENSE,
                   "units": "m", "world_axes": "FLU", "camera_axes": "OpenCV RDF", "pixel_center": "integer",
                   "clock": "KITTI recorded calendar ns", "timestamp_origin_ns": str(t0),
                   "shared_window_ns": [str(t) for t in common],
                   "poses": "OXTS local FLU, interpolation in rotation and translation, clamp at sensor endpoints",
                   "depth": "Velodyne optical Z takes precedence; checked grayscale stereo fills remaining pixels",
                   "depth_cache_cli": {"cache": "cache", "model": model, "depth_w": depth_w},
                   "color_cameras": COLOR, "geometry_only_cameras": GRAY, "calibration": cameras,
                   "T_ego_velodyne": t_ego_lidar.tolist(), "frames": ledger})
        index = _index_hash(stage)
        stage.rename(output)
    return {"rig": str(output / "rig.json"), "cache": str(output / "cache"), "model": model, "depth_w": depth_w,
            "groups": SCANS, "sha256sums_sha256": index}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--reuse-left", type=Path, help="Optional old KITTI package with observed and evaluation directories")
    parser.add_argument("--reuse-right", type=Path, help="Optional sealed v7 CAM03 evaluation directory")
    parser.add_argument("--model", choices=("S", "B", "L", "H"), default="S")
    parser.add_argument("--depth-w", type=int, default=768)
    print(json.dumps(prepare(**vars(parser.parse_args()))))
