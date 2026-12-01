"""Adapt B's pinned single-frame KITTI diagnostic to a D camera-local packet."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil

import numpy as np

from cfsd.sensors.road_probe import HASHES, _projection


def digest(path):
    with path.open("rb") as data:
        return file_digest(data, "sha256").hexdigest()


def make_packet(assets, diagnostic, output):
    probe = json.loads((diagnostic / "probe.json").read_text())
    rgb = assets / "000008.png"
    calibration = assets / "000008.pkl"
    depth = diagnostic / "depth_sparse_m.npy"
    if any(digest(assets / name) != expected for name, expected in HASHES.items()):
        raise ValueError("Expected the pinned KITTI sample bytes")
    if digest(depth) != probe["output_sha256"] or probe["world_pose_source"] is not None:
        raise ValueError("Expected B's camera-local optical-Z diagnostic")
    projection, lidar_to_camera = _projection(calibration)
    k = projection[:3, :3] @ lidar_to_camera[:3, :3].T
    if not np.allclose(k[2], (0, 0, 1), atol=1e-6) or abs(k[1, 0]) >= 1e-5:
        raise ValueError("Projection is not normalized into optical-Z")
    # The published rotation is rounded. Remove only the sub-micro pixel
    # terms below the diagonal before applying D's strict pinhole contract.
    k[1, 0] = 0
    k[2] = (0, 0, 1)
    optical_from_flu = [[0, -1, 0, 0], [0, 0, -1, 0], [1, 0, 0, 0], [0, 0, 0, 1]]
    flu_from_optical = np.asarray(optical_from_flu).T.tolist()
    width, height = probe["size"]
    identity = np.eye(4).tolist()
    scene = "kitti-cam2-000008"
    header = {
        "scene_id": scene, "snapshot_id": scene, "origin_ns": "0", "clock_domain": "kitti_single_frame_index",
        "world_origin_m": [0, 0, 0], "rig_translation_subtracted_m": [0, 0, 0],
        "T_source_world_local": identity, "source_world_frame": "cam2_camera_local_flu",
        "source": "public_dataset",
        "source_descriptor": {"acquisition": "public_dataset", "container": "kitti_detection_demo", "nature": "real"},
        "front_camera_id": "cam2", "camera_directions": {"cam2": "front"}, "pixel_center": "integer",
        "views": [],
    }
    frame = {
        "frame_id": "cam2-000008", "camera_id": "cam2", "K": k.tolist(),
        "image_width": width, "image_height": height, "T_we": identity,
        "T_ego_camera": flu_from_optical, "timestamp_ns": "0", "depth_timestamp_ns": "0",
        "depth_unit": "m", "depth_registration": "rgb_aligned_optical_z", "depth_invalid_value": 0,
        "rgb_path": "cam2.png", "rgb_sha256": digest(rgb), "depth_path": "depth.npy", "depth_sha256": digest(depth),
    }
    output.mkdir()
    shutil.copyfile(rgb, output / frame["rgb_path"])
    shutil.copyfile(depth, output / frame["depth_path"])
    recording = {"format": "diy-d-batch/1", "sequence": 0, "header": header, "frames": [frame], "keyframe": True}
    (output / "packet.json").write_text(json.dumps(recording, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("assets", "diagnostic", "output"):
        parser.add_argument(name, type=Path)
    make_packet(**vars(parser.parse_args()))
