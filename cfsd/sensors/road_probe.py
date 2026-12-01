"""Measure sparse LiDAR projection on the pinned KITTI single-frame demo."""

import argparse
import hashlib
import json
import pickletools
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np
from PIL import Image

from .common import require, write_json


DEMO = "https://raw.githubusercontent.com/open-mmlab/mmdetection3d/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti"
HASHES = {
    "000008.bin": "3b9de6cc966534900f6a1bdc93b21772e47a334eb2ef18082021956520d902d1",
    "000008.png": "5b988d2a04d51850610b38ce50a66fd4027f3f5e645e5f2198d0522f4cf9a640",
    "000008.pkl": "b187a5f9185789125e04618645ecfb7c5e9afb5d41ab11b06b9a0cf381f0c45a",
}


def _hash(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _projection(path):
    """Read CAM2 list constants from the pinned file without unpickling objects."""
    keys = {"lidar2img", "lidar2cam"}
    search = iter(pickletools.genops(path.read_bytes()))
    memo = {}
    key = None
    for op, arg, _ in search:
        if op.name == "BINUNICODE" and arg == "CAM2":
            break
        if op.name == "BINPUT" and key in keys:
            memo[arg] = key
        key = arg if op.name == "BINUNICODE" else None
    else:
        raise ValueError("Expected CAM2 in the pinned calibration")
    matrices = {}
    for op, arg, _ in search:
        if op.name == "BINUNICODE" and arg == "CAM3":
            break
        key = None
        if op.name == "BINUNICODE":
            key = arg
        elif op.name == "BINGET":
            key = memo.get(arg)
        if key in keys and key not in matrices:
            values = []
            for member, value, _ in search:
                if member.name == "BINFLOAT":
                    values.append(value)
                    if len(values) == 16:
                        break
                elif member.name not in {"BINPUT", "EMPTY_LIST", "MARK", "APPENDS"}:
                    raise ValueError(f"Unexpected pickle opcode in the numeric calibration: {member.name}")
            require(len(values) == 16, "Incomplete calibration matrix")
            matrices[key] = np.asarray(values).reshape(4, 4)
            if len(matrices) == 2:
                return matrices["lidar2img"], matrices["lidar2cam"]
    raise ValueError("Missing CAM2 calibration")


def _z_buffer(xyz, projection, camera, size):
    require(np.allclose(camera[:3, :3] @ camera[:3, :3].T, np.eye(3), atol=1e-6)
            and np.allclose(projection[2, :3], camera[2, :3], atol=1e-8) and np.linalg.det(camera[:3, :3]) > 0,
            "Projection denominator must be metric optical Z")
    projected = xyz @ projection[:3, :3].T + projection[:3, 3]
    forward = projected[projected[:, 2] > 0]
    xy = np.floor(forward[:, :2] / forward[:, 2:3] + .5)
    width, height = size
    inside = (xy >= 0).all(axis=1) & (xy < size).all(axis=1)
    pixel = xy[inside].astype(np.intp)
    depth = np.full((height, width), np.inf, dtype="<f4")
    np.minimum.at(depth, (pixel[:, 1], pixel[:, 0]), forward[inside, 2])
    visible = np.isfinite(depth)
    depth[~visible] = 0
    return depth, int(inside.sum()), int(visible.sum())


def probe(output, input_dir=None):
    output = Path(output).resolve()
    require(not output.exists(), "Choose a fresh road diagnostic output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".road-probe-", dir=output.parent) as work:
        tmp = Path(work)
        source = Path(input_dir).resolve() if input_dir else tmp
        for name, expected in HASHES.items():
            file = source / name
            if input_dir is None:
                with urlopen(f"{DEMO}/{name}", timeout=20) as response:
                    media = response.read(1_500_001)
                require(len(media) <= 1_500_000, "Demo exceeds the per-file download cap")
                file.write_bytes(media)
            require(_hash(file) == expected, f"Unexpected KITTI demo asset hash: {name}")
        projection, camera = _projection(source / "000008.pkl")
        points = np.fromfile(source / "000008.bin", dtype="<f4").reshape(-1, 4)
        require(np.isfinite(points).all(), "Nonfinite point in KITTI demo")
        with Image.open(source / "000008.png") as image:
            size = image.size
        depth, in_frame, valid = _z_buffer(points[:, :3], projection, camera, size)
        stage = tmp / "out"
        stage.mkdir()
        np.save(stage / "depth_sparse_m.npy", depth, allow_pickle=False)
        result = {
            "dataset": "KITTI Object Detection, frame 000008", "source": DEMO,
            "media_license": "CC BY-NC-SA 3.0 per KITTI", "real_road_frames": 1,
            "sensor": "rectified CAM2 colour and Velodyne HDL-64E",
            "calibration": "CAM2 lidar2img and lidar2cam shipped in the pinned MMDetection3D sample",
            "world_pose_source": None, "capture_time_source": None, "continuous_segment": False,
            "size": list(size), "lidar_xyz_intensity_rows": len(points), "projected_in_image": in_frame,
            "supported_pixels": valid, "unmeasured_pixels": depth.size - valid,
            "farther_same_pixel_returns_removed": in_frame - valid,
            "invalid_depth": 0, "depth_unit": "m", "depth_quantity": "camera optical z",
            "positive_depth_min_m": float(depth[depth > 0].min()),
            "positive_depth_max_m": float(depth.max()), "input_sha256": HASHES,
            "output_sha256": _hash(stage / "depth_sparse_m.npy"),
        }
        write_json(stage / "probe.json", result)
        stage.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--input-dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(probe(args.output, args.input_dir)))


if __name__ == "__main__":
    main()
