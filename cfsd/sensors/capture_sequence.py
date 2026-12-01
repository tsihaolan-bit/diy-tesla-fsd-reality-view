"""Generate the shared, deterministic DIY-P0 v2 directory recording."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .common import require, write_json
from .rig import FLU_FROM_RDF


SEED = 42002
NAME = "diy-b-turn-occlusion"
VERSION = "2.0"
EPOCH_NS = 1_799_999_999_000_000_123
PERIOD_NS = 100_000_000
CLOCK = "diy_b_synthetic_sensor_ns"
WORLD = "survey_demo_flu"
ORIGIN = np.array([1012.5, -75.0, 21.0])
SIZE = (64, 40)
K = np.array([[49.0, 0, 31.5], [0, 49.0, 19.5], [0, 0, 1]])
CAMERAS = ("front", "left")
FRONT_GAP = range(125, 132)
SHORT = range(115, 145)


def _yaw(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.round([[c, -s, 0], [s, c, 0], [0, 0, 1]], 12)


def _mounts():
    front = FLU_FROM_RDF.astype(float)
    front[:3, 3] = [0.55, 0.00, 1.24]
    left = FLU_FROM_RDF.astype(float)
    left[:3, :3] = _yaw(math.radians(66)) @ left[:3, :3]
    left[:3, 3] = [0.06, 0.38, 1.19]
    return {"front": front, "left": left}


def _ego_at(seconds):
    turn = min(1.0, max(0.0, (seconds - 9.0) / 10))
    yaw = math.radians(55) * turn
    # A planar curved segment followed by a steady yaw.
    passed = max(0.0, seconds - 19)
    x = .36 * min(seconds, 9) + 3.6 * turn - .67 * turn**2 + .22 * passed
    y = 1.46 * turn**2 + .31 * passed
    ego = np.eye(4)
    ego[:3, :3] = _yaw(yaw)
    ego[:3, 3] = ORIGIN + np.round([x, y, .0], 9)
    return ego


def _objects(seed):
    rng = np.random.default_rng(seed)
    specifications = [
        ((14.9, -6, 0), (15.1, 12, 4), (95, 119, 144), "rear_wall"),
        ((-3, -4.5, 0), (15, -4.27, 3), (107, 110, 128), "right_wall"),
        ((-3, 8.8, 0), (15, 9.0, 3.6), (79, 109, 121), "left_wall"),
        ((8.2, 2.2, 0), (9.7, 3.7, 2.1), (224, 180, 60), "yellow_crate"),
        ((6.9, 4.1, 0), (7.37, 5.4, 1.65), (60, 185, 183), "left_reveal"),
        ((11.6, -.1, 0), (12.7, 1.1, 2.25), (147, 86, 153), "right_crate"),
        ((12.1, 5.8, 0), (13.48, 6.9, 1.68), (55, 149, 107), "far_crate"),
    ]
    return [(np.array(lo), np.array(hi), np.array(color) + rng.integers(-8, 9, 3), name)
            for lo, hi, color, name in specifications]


def _moving(seconds):
    y = -2.7 + min(1.0, max(0.0, (seconds - 4.0) / 18.0)) * 7.0
    x = 6.15 + .018 * seconds
    return np.array([x, y, 0]), np.array([x + .58, y + .92, 1.95]), [199, 65, 50], "moving_occluder"


def _raster(camera, objects, *, size=SIZE, k=K):
    width, height = size
    row, col = np.indices((height, width))
    optical = np.stack(((col - k[0, 2]) / k[0, 0], (row - k[1, 2]) / k[1, 1],
                        np.ones_like(row)), axis=-1)
    eye = camera[:3, 3] - ORIGIN
    rays = optical @ camera[:3, :3].T
    nearest = np.full((height, width), np.inf)
    rgb = np.full((height, width, 3), [24, 32, 45], dtype=np.uint8)
    labels = np.zeros((height, width), dtype=np.uint8)
    z = np.divide(-eye[2], rays[..., 2], out=np.full_like(nearest, np.inf), where=rays[..., 2] < -1e-10)
    floor = np.isfinite(z) & (z > 0) & (z <= 16)
    ground = eye + z[floor, None] * rays[floor]
    tile = (np.floor(ground[:, 0]) + np.floor(ground[:, 1])) % 2
    shade = np.array([85, 94, 106]) + tile[:, None] * 17
    rgb[floor] = shade
    nearest[floor] = z[floor]
    labels[floor] = 1

    for label, (lo, hi, color, _) in enumerate(objects, 2):
        parallel = np.abs(rays) < 1e-10
        outside = (parallel & ((eye < lo) | (eye > hi))).any(axis=-1)
        safe = np.where(parallel, 1.0, rays)
        a, b = (lo - eye) / safe, (hi - eye) / safe
        enter = np.where(parallel, -np.inf, np.minimum(a, b)).max(axis=-1)
        leave = np.where(parallel, np.inf, np.maximum(a, b)).min(axis=-1)
        hit = ~outside & (enter > 0) & (enter <= leave) & (enter < nearest) & (enter <= 16)
        xyz = eye + enter[hit, None] * rays[hit]
        texture = np.where((np.floor(xyz[:, 2] * 6) + np.floor(xyz[:, 1] * 2)) % 2, 12, 0)
        rgb[hit] = np.clip(np.asarray(color)[None] - texture[:, None], 0, 255)
        labels[hit] = label
        nearest[hit] = enter[hit]
    millimetres = np.zeros((height, width), "<u2")
    valid = np.isfinite(nearest)
    millimetres[valid] = np.rint(nearest[valid] * 1000).astype("<u2")
    return rgb, millimetres, labels


def _view(camera_id, position, aim, snapshot):
    xyz = np.asarray(position, dtype=float)
    forward = np.asarray(aim, dtype=float) - xyz
    forward /= np.linalg.norm(forward)
    up = [0., 0., 1.] if abs(forward[2]) < .999 else [1., 0., 0.]
    right = np.cross(forward, up)
    right /= np.linalg.norm(right)
    pose = np.eye(4)
    pose[:3, :3] = np.column_stack((right, np.cross(forward, right), forward))
    pose[:3, 3] = ORIGIN + xyz
    return {"request_id": camera_id, "view_type": camera_id, "snapshot_id": snapshot, "K": K.tolist(),
            "image_width": SIZE[0], "image_height": SIZE[1], "T_world_camera": np.round(pose, 12).tolist()}


def _lidar_subset(depth):
    row, col = np.nonzero(depth[::5, ::5])
    row, col = row * 5, col * 5
    zs = depth[row, col].astype(float) / 1000
    return np.round(np.column_stack(((col - K[0, 2]) / K[0, 0] * zs,
                                     (row - K[1, 2]) / K[1, 1] * zs, zs)), 9).astype("<f4")


def _write_truth(truth, witnesses, rasters, seed):
    truth.mkdir(parents=True, exist_ok=False)
    (truth / "rasters").mkdir()
    for frame_id, moving, unoccluded in rasters:
        np.save(truth / "rasters" / f"{frame_id}-moving.npy", moving, allow_pickle=False)
        np.save(truth / "rasters" / f"{frame_id}-uncensored-mm.npy", unoccluded, allow_pickle=False)
    write_json(truth / "evaluation_only.json", {"recording": NAME, "seed": seed,
               "sampled_exposures": witnesses, "object_names": [item[3] for item in _objects(seed)],
               "generator": "analytic_synthetic_first_hit", "reconstruction_input": False})


def _index_hash(root):
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda p: p.relative_to(root).as_posix())
    index = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root).as_posix()}\n"
                    for path in files)
    (root / "SHA256SUMS").write_bytes(index.encode("utf-8"))
    return hashlib.sha256(index.encode()).hexdigest()


def generate(output, variant, seed=SEED, truth=None):
    require(variant in {"full", "short", "skew33"}, "Unknown capture variant")
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new output directory")
    if truth is not None:
        truth = Path(truth).resolve()
        require(not truth.exists() and not truth.is_relative_to(output.resolve())
                and not output.resolve().is_relative_to(truth), "Truth requires a separate unused directory")

    slots = range(300) if variant == "full" else SHORT
    skew_ns = 33_000_000 if variant == "skew33" else 7_000_000
    snapshot = f"{NAME}-{variant}"
    mounts = _mounts()
    objects = _objects(seed)
    frames, witnesses, truth_rasters = [], [], []
    known_point = None
    gap = [index for index in slots if index in FRONT_GAP]
    provenance = {"acquisition": "procedural", "container": "directory_sequence", "nature": "synthetic"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".capture-", dir=output.parent) as tmp:
        root = Path(tmp) / "input"
        for name in ("rgb", "depth", "lidar"):
            (root / name).mkdir(parents=True)
        for index in slots:
            for cid in CAMERAS:
                if cid == "front" and index in FRONT_GAP:
                    continue
                offset = index * PERIOD_NS + (skew_ns if cid == "left" else 0)
                stamp = EPOCH_NS + offset
                time = offset / 1e9
                ego = _ego_at(time)
                camera = ego @ mounts[cid]
                moving = _moving(time)
                rgb, depth, labels = _raster(camera, [*objects, moving])
                frame_id = f"{cid}-{index:04d}"
                rgb_path, depth_path = f"rgb/{frame_id}.ppm", f"depth/{frame_id}.npy"
                (root / rgb_path).write_bytes(f"P6\n{SIZE[0]} {SIZE[1]}\n255\n".encode() + rgb.tobytes())
                np.save(root / depth_path, depth, allow_pickle=False)
                frame = {
                    "frame_id": frame_id, "camera_id": cid, "timestamp_ns": str(stamp), "rgb_path": rgb_path,
                    "depth_path": depth_path, "depth_timestamp_ns": str(stamp), "depth_unit": "mm",
                    "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z",
                    "lidar_path": None, "K": K.tolist(), "image_width": SIZE[0], "image_height": SIZE[1],
                    "T_world_ego": ego.tolist(),
                }
                if cid == "front" and 116 <= index <= 120:
                    path = f"lidar/{frame_id}.npy"
                    np.save(root / path, _lidar_subset(depth), allow_pickle=False)
                    frame.update(lidar_path=path, lidar_frame="synthetic_lidar_front",
                                 lidar_fields=["x", "y", "z"], lidar_timestamp_ns=str(stamp))
                frames.append(frame)
                if frame_id == "left-0118":
                    row, col = 30, 32
                    z = float(depth[row, col]) / 1000
                    require(z > 0, "The shared round-trip point must have an observed depth")
                    point_cam = np.array([(col - K[0, 2]) * z / K[0, 0], (row - K[1, 2]) * z / K[1, 1], z])
                    known_point = {
                        "frame_id": frame_id, "camera_id": cid, "timestamp_ns": str(stamp),
                        "pixel_col_row": [col, row], "optical_depth_m": z,
                        "source_world_point_m": np.round(camera[:3, :3] @ point_cam + camera[:3, 3], 12).tolist(),
                        "provenance": "from the recorded registered depth; usable by consumers",
                    }
                if truth is not None and (index % 4 == 0 or index in [slots.start, slots.stop - 1]):
                    _, unoccluded, _ = _raster(camera, objects)
                    moving_pixels = labels == len(objects) + 2
                    truth_rasters.append((frame_id, moving_pixels, unoccluded))
                    witnesses.append({
                        "frame_id": frame_id, "timestamp_ns": str(stamp),
                        "moving_visible_pixels": int(np.count_nonzero(moving_pixels)),
                        "hidden_background_pixels": int(np.count_nonzero((depth > 0) & (unoccluded > depth))),
                        "left_reveal_visible_pixels": int(np.count_nonzero(labels == 6)),
                        "moving_mask": f"rasters/{frame_id}-moving.npy",
                        "depth_without_occluder_mm": f"rasters/{frame_id}-uncensored-mm.npy",
                        "occluder_source_world_bounds_m": [(pos + ORIGIN).tolist() for pos in moving[:2]],
                    })
        cutoff = EPOCH_NS + (slots.stop - 1) * PERIOD_NS + skew_ns
        calibration = {
            "schema_version": "1.0", "input_profile": "diy", "provenance": "synthetic_fixture",
            "world_frame": WORLD, "world_axes": "flu", "camera_order": list(CAMERAS),
            "cameras": {cid: {"calibration_id": f"{cid}-synthetic-r2", "T_ego_cam": mounts[cid].tolist(),
                              "orientation": cid} for cid in CAMERAS},
            "lidars": {"synthetic_lidar_front": {"calibration_id": "synthetic-lidar-rdf-r2",
                       "axes": "rdf", "T_ego_sensor": mounts["front"].tolist()}},
        }
        capture = {
            "schema_version": "1.0", "scene_id": NAME, "snapshot_id": snapshot, "source": "synthetic",
            "capture_provenance": provenance, "map_frame": WORLD, "units": "m", "pixel_center": "integer",
            "clock_domain": CLOCK, "observation_cutoff_ns": str(cutoff), "frames": frames,
            "view_requests": [
                _view("follow", (-2.0, -.5, 3.3), (9, 2.0, .7), snapshot),
                _view("side", (7.5, 7.8, 2.7), (7, 1, .6), snapshot),
                _view("bev", (7.5, 2.5, 12), (7.5, 2.5, 0), snapshot),
            ],
        }
        write_json(root / "calibration.json", calibration)
        write_json(root / "capture.json", capture)
        write_json(root / "known_point.json", known_point)
        write_json(root / "recording.json", {
            "format_version": VERSION, "recording": NAME, "variant": variant, "seed": seed,
            "capture": "capture.json", "calibration": "calibration.json", "integrity": "SHA256SUMS",
            "capture_provenance": provenance, "image_size": list(SIZE), "nominal_hz_per_camera": 10,
            "slot_interval": [slots.start, slots.stop], "nominal_duration_ns": str(len(slots) * PERIOD_NS),
            "camera_order": list(CAMERAS), "primary_camera_id": "front", "source_clock_domain": CLOCK,
            "source_clock_origin_ns": str(EPOCH_NS), "left_offset_ns": str(skew_ns),
            "observation_cutoff_ns": str(cutoff),
            "retained": {cid: sum(f["camera_id"] == cid for f in frames) for cid in CAMERAS},
            "dropped_front_slots": gap, "lidar_capture_ids": [f["frame_id"] for f in frames if f["lidar_path"]],
            "asset_sampling": "all retained first-hit RGB/depth frames; five source-local sparse LiDAR captures",
            "truth_location": "separate evaluation directory generated only with --truth",
            "generator": f"python -m cfsd.sensors.capture_sequence --variant {variant} --seed {seed} --output NEW_DIR",
        })
        digest = _index_hash(root)
        if truth is not None:
            _write_truth(truth, witnesses, truth_rasters, seed)
        root.rename(output)
    return {"variant": variant, "seed": seed, "frames": len(frames), "sha256_manifest": digest,
            "nominal_duration_s": len(slots) / 10, "primary_camera_id": "front", "left_offset_ns": str(skew_ns)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("full", "short", "skew33"), default="full")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--truth", type=Path)
    args = parser.parse_args()
    try:
        summary = generate(args.output, args.variant, args.seed, args.truth)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
