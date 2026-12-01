"""Tiny calibrated synthetic scenes and explicit calibration for pinned legacy fixtures."""

from pathlib import Path

import numpy as np
from PIL import Image

from .common import write_json
from .rig import FLU_FROM_RDF


EPOCH_NS = 1_799_999_999_000_000_123
WIDTH, HEIGHT = 8, 6
K_HALF = [[4, 0, 4], [0, 4, 3], [0, 0, 1]]


def _extrinsic(x=0.67, y=-0.14, z=0.81):
    result = FLU_FROM_RDF.astype(float)
    result[:3, 3] = [x, y, z]
    return result


def legacy_calibration(profile, path):
    if profile == "legacy-b":
        extrinsic = _extrinsic().tolist()
        document = {
            "input_profile": profile, "world_frame": "synthetic_optical_world", "world_axes": "rdf",
            "camera_order": ["synthetic-front"],
            "cameras": {"synthetic-front": {"T_ego_cam": extrinsic, "calibration_id": "b-synthetic-mount"}},
            "lidars": {"synthetic_lidar": {
                "T_ego_sensor": extrinsic, "calibration_id": "b-synthetic-colocated", "axes": "rdf",
            }},
        }
    elif profile == "legacy-d":
        document = {
            "input_profile": profile, "world_frame": "world_flu", "world_axes": "flu",
            "camera_order": ["front"],
            "cameras": {"front": {"T_ego_cam": _extrinsic().tolist(), "calibration_id": "d-synthetic-mount"}},
        }
    else:
        raise ValueError(f"Unknown fixture calibration profile: {profile}")
    write_json(path, {"schema_version": "1.0", "provenance": "synthetic_fixture", **document})


def make_fixture(root, mode):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    if mode not in {"single", "multi"}:
        raise ValueError(f"Unknown fixture mode: {mode}")
    mounts = {"front-wide": _extrinsic()}
    if mode == "multi":
        skew = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], dtype=float)
        side = _extrinsic(0.15, 0.44, 0.92)
        side[:3, :3] = skew @ side[:3, :3]
        mounts["offset-left"] = side
    calibration = {
        "schema_version": "1.0", "input_profile": "diy", "provenance": "synthetic_fixture",
        "world_frame": "synthetic_map_flu", "world_axes": "flu", "camera_order": list(mounts),
        "cameras": {camera: {"calibration_id": f"synthetic-{camera}", "T_ego_cam": T.tolist()}
                    for camera, T in mounts.items()},
    }
    model = {"K": K_HALF, "image_width": WIDTH, "image_height": HEIGHT}
    frames = []
    for camera_index, (camera, mount) in enumerate(mounts.items()):
        for index in range(2):
            label = f"{camera}-{index}"
            time = EPOCH_NS + index * 100_000_001 - camera_index * 7_000_000
            ego = np.eye(4)
            ego[:3, 3] = [1012.5 + index * 0.125 + camera_index * 0.003, -75.0, 2.0]
            pixels = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
            pixels[:, :] = [25 + index * 30, 70 + camera_index * 40, 180]
            pixels[2, 3] = [225, 110, 45]
            Image.fromarray(pixels).save(root / f"{label}.png")
            raw_valid = np.full((HEIGHT, WIDTH), 255, np.uint8)
            raw_valid[0, 0] = 0
            Image.fromarray(raw_valid).save(root / "valid.png")
            frame = {
                **model, "frame_id": label, "camera_id": camera, "timestamp_ns": str(time),
                "rgb_path": f"{label}.png", "depth_path": None, "lidar_path": None,
                "T_world_ego": ego.tolist(), "T_world_camera": (ego @ mount).tolist(),
                "rgb_valid_mask_path": "valid.png", "rgb_valid_mask_polarity": "white_is_valid",
            }
            if mode == "multi":
                depth = np.zeros((HEIGHT, WIDTH), np.uint16)
                depth[2, 3] = 2500
                depth[0, 0] = 5000  # valid depth excluded by the independent RGB validity mask
                Image.fromarray(depth).save(root / "depth-mm.png")
                frame.update(depth_path="depth-mm.png", depth_unit="mm", depth_invalid_value=0,
                             depth_timestamp_ns=str(time - 1_000_000), depth_registration="rgb_aligned_optical_z")
            frames.append(frame)
    front = next(frame for frame in frames if frame["camera_id"] == "front-wide")
    request = {
        **model, "request_id": "side", "view_type": "side", "snapshot_id": "fixture-1",
        "T_world_camera": front["T_world_camera"],
    }
    document = {
        "schema_version": "1.0", "scene_id": f"diy-{mode}", "snapshot_id": "fixture-1", "source": "synthetic",
        "map_frame": "synthetic_map_flu", "units": "m", "pixel_center": "half_integer",
        "clock_domain": "synthetic_rig_ns", "observation_cutoff_ns": str(EPOCH_NS + 200_000_000),
        "frames": frames, "view_requests": [request],
    }
    write_json(root / "capture.json", document)
    write_json(root / "calibration.json", calibration)
    write_json(root / "known_point.json", {
        "frame_id": front["frame_id"], "pixel_col_row": [3, 2], "depth_m": 2.5,
        "expected_local_point_flu_m": [3.17, 0.1725, 1.1225],
    })
