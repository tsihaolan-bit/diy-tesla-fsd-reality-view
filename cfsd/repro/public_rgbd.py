"""Prepare a local, four-frame Open3D Redwood observation input for B."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np

from .__main__ import REPO, write_json
from .offline import digest

REDWOOD_URL = ("https://github.com/isl-org/open3d_downloads/releases/download/"
               "20220301-data/SampleRedwoodRGBDImages.zip")
REDWOOD_SHA256 = "4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b"
REDWOOD_MD5 = "43971c5f690c9cfc52dda8c96a0140ee"
PERIOD_NS = 100_000_000
RDF_TO_FLU = [[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1]]


def open3d_camera_pose(lines, index):
    """Convert the camera-to-world odometry into FLU source-world axes."""
    start = 5 * index
    if [int(s) for s in lines[start].split()][:2] != [index, index]:
        raise ValueError(f"Unexpected odometry row for {index}")
    matrix = np.array([[float(s) for s in line.split()] for line in lines[start + 1:start + 5]])
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all()
            or not np.array_equal(matrix[3], [0, 0, 0, 1])
            or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=2e-6)
            or np.linalg.det(matrix[:3, :3]) < 0):
        raise ValueError(f"Invalid rigid odometry at {index}")
    u, _, vh = np.linalg.svd(matrix[:3, :3])
    matrix[:3, :3] = u @ vh
    # In Open3D the integration extrinsic is the inverse of this pose.
    return (np.asarray(RDF_TO_FLU) @ matrix).tolist()


def prepare_redwood(archive_path, output):
    if digest(archive_path) != REDWOOD_SHA256:
        raise ValueError("Redwood ZIP SHA-256 differs from the official sample")
    with zipfile.ZipFile(archive_path) as archive:
        intrinsic = json.loads(archive.read("camera_primesense.json"))
        width, height = intrinsic["width"], intrinsic["height"]
        K = np.asarray(intrinsic["intrinsic_matrix"]).reshape((3, 3), order="F").tolist()
        odometry = archive.read("odometry.log").decode().splitlines()[:20]
        pairs = archive.read("rgbd.match").decode().splitlines()[:4]
        frames = []
        for index, pair in enumerate(pairs):
            depth, color = pair.split()
            if (depth, color) != (f"depth/{index:05}.png", f"color/{index:05}.jpg"):
                raise ValueError(f"Unexpected Redwood RGB-D pair at {index}")
            stamp = str(index * PERIOD_NS)
            frames.append({
                "frame_id": f"redwood-{index:05}", "camera_id": "front", "timestamp_ns": stamp,
                "rgb_path": color, "depth_path": depth, "depth_timestamp_ns": stamp, "depth_unit": "mm",
                "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z",
                "K": K, "image_width": width, "image_height": height,
                "T_world_camera": open3d_camera_pose(odometry, index),
            })
        if len(frames) != 4 or (width, height) != (640, 480):
            raise ValueError("Expected four Redwood observations at 640×480")
        output.mkdir(parents=True, exist_ok=False)
        names = []
        for frame in frames:
            for key in ("rgb_path", "depth_path"):
                name = frame[key]
                path = output / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(archive.read(name))
                names.append(name)

    provenance = {"acquisition": "public_dataset", "container": "directory_sequence", "nature": "synthetic"}
    world = "redwood_odometry_flu"
    write_json(output / "capture.json", {
        "schema_version": "1.0", "scene_id": "redwood-indoor", "snapshot_id": "redwood-indoor-four",
        # B v3's legacy neutral enum. The explicit provenance is the source of truth.
        "source": "rosbag", "capture_provenance": provenance, "map_frame": world, "units": "m",
        "pixel_center": "integer", "clock_domain": "redwood_demo_schedule_ns",
        "observation_cutoff_ns": frames[-1]["timestamp_ns"], "frames": frames,
    })
    write_json(output / "calibration.json", {
        "schema_version": "1.0", "input_profile": "diy", "provenance": "measured",
        "world_frame": world, "world_axes": "flu", "camera_order": ["front"],
        "cameras": {"front": {"calibration_id": "open3d-primesense", "orientation": "front",
                              "T_ego_cam": RDF_TO_FLU}},
    })
    write_json(output / "recording.json", {
        "format_version": "1.0", "recording": "Open3D SampleRedwoodRGBDImages", "capture_provenance": provenance,
        "data_class": "public indoor RGB-D", "source_url": REDWOOD_URL, "archive_sha256": REDWOOD_SHA256,
        "archive_md5": REDWOOD_MD5, "sensor": "PrimeSense camera model and synthetic registered optical-Z depth in mm",
        "pose_source": "packaged camera-to-world odometry.log; ego origin defined at the camera center",
        "T_flu_redwood_odometry_world": RDF_TO_FLU,
        "schedule_hz": 10, "source_timestamp_basis": "assigned demo schedule; original exposure times unavailable",
        "source_clock_origin_ns": "0", "nominal_duration_ns": str(len(frames) * PERIOD_NS),
        "capture_wall_duration_ns": None, "capture_wall_to_host_offset_ns": None,
        "rights": "Data redistribution rights unconfirmed; original and derived media remain local",
    })
    names += ["capture.json", "calibration.json", "recording.json"]
    sums = output / "SHA256SUMS"
    sums.write_text("".join(f"{digest(output / name)}  {name}\n" for name in sorted(names)), encoding="utf-8")
    return {"frames": len(frames), "shape": [width, height], "archive_sha256": REDWOOD_SHA256,
            "observations_sha256": hashlib.sha256(sums.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(REPO):
        parser.error("Use a fresh private output directory outside the checkout")
    try:
        print(json.dumps(prepare_redwood(args.archive, args.output), ensure_ascii=False))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Redwood preparation failed: {exc}\n")


if __name__ == "__main__":
    main()
