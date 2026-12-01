"""Import whitelisted public sensor examples through the standard DIY Rig path."""

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np

from .admission import build_recording, validate_recording
from .capture_sequence import _index_hash
from .common import intrinsics, pose, require, write_json
from .rig import FLU_FROM_RDF


REDWOOD_URL = ("https://github.com/isl-org/open3d_downloads/releases/download/"
               "20220301-data/SampleRedwoodRGBDImages.zip")
REDWOOD_SHA256 = "4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b"
REDWOOD_MD5 = "43971c5f690c9cfc52dda8c96a0140ee"
PERIOD_NS = 100_000_000


def _digests(path):
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    with path.open("rb") as stream:
        md5 = hashlib.file_digest(stream, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
    return sha, md5


def _poses(lines):
    require(len(lines) == 25, "Expected exactly five Redwood odometry poses")
    blocks = []
    for index in range(5):
        header, *rows = lines[index * 5:index * 5 + 5]
        require([int(value) for value in header.split()] == [index, index, index + 1], "Unexpected Redwood pose index")
        raw = np.array([[float(item) for item in row.split()] for row in rows])
        require(raw.shape == (4, 4) and np.isfinite(raw).all(), "Invalid Redwood pose")
        u, _, vh = np.linalg.svd(raw[:3, :3])
        corrected = raw.copy()
        corrected[:3, :3] = u @ vh
        difference = float(np.max(np.abs(corrected - raw)))
        require(difference <= 2e-6, "Redwood rotation exceeds its text precision bound")
        pose(corrected, f"Redwood camera-to-world {index}")
        blocks.append((corrected, [header, *rows], difference))
    return blocks


def _publish_asset(zip_data, folder, identifier):
    paths = (f"color/{identifier:05d}.jpg", f"depth/{identifier:05d}.png")
    for name in paths:
        target = folder / name
        target.parent.mkdir(exist_ok=True)
        with zip_data.open(name) as source, target.open("wb") as output:
            copyfileobj(source, output)
    return paths


def _views(K, reference_pose, snapshot):
    from rv.geom import look_at

    T = reference_pose @ FLU_FROM_RDF.T

    def place(offset):
        return T[:3, :3] @ np.array(offset) + T[:3, 3]

    views = (
        ("follow", (-.35, 0, .16), (1.5, 0, 0), (0, 0, 1)),
        ("side", (.12, .40, .12), (1.4, 0, 0), (0, 0, 1)),
        ("bev", (1.25, 0, 1.25), (1.25, 0, 0), (1, 0, 0)),
    )
    return [{"request_id": name, "view_type": name, "snapshot_id": snapshot,
             "T_world_camera": np.linalg.inv(look_at(place(eye), place(aim), up=T[:3, :3] @ up)).tolist(),
             "K": K, "image_width": 640, "image_height": 480}
            for name, eye, aim, up in views]


def import_redwood(archive, output):
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".redwood-", dir=output.parent) as temp:
        temp = Path(temp)
        if archive is None:
            archive = temp / "official.zip"
            with urlopen(REDWOOD_URL, timeout=60) as response, archive.open("wb") as outfile:
                # The official ZIP is about 3.8 MB. Bound I/O when following its release redirect.
                payload = response.read(8 * 1024 * 1024 + 1)
                require(len(payload) <= 8 * 1024 * 1024, "Redwood response exceeds the expected small example")
                outfile.write(payload)
        archive = Path(archive)
        sha, md5 = _digests(archive)
        require((sha, md5) == (REDWOOD_SHA256, REDWOOD_MD5), "Redwood SHA-256 or MD5 mismatch")
        package = temp / "package"
        observed, evaluation = package / "observed", package / "evaluation"
        observed.mkdir(parents=True)
        evaluation.mkdir()
        with ZipFile(archive) as upstream:
            # Whitelist reads. Never extract the archive or access the bundled reconstruction.
            calibration_bytes = upstream.read("camera_primesense.json")
            info = json.loads(calibration_bytes)
            K_native = np.asarray(info["intrinsic_matrix"], float).reshape(3, 3, order="F")
            K = intrinsics(K_native, "integer").tolist()
            require((info["width"], info["height"]) == (640, 480), "Unexpected Redwood dimensions")
            associations = upstream.read("rgbd.match").decode().splitlines()
            require([row.split() for row in associations] ==
                    [[f"depth/{n:05}.png", f"color/{n:05}.jpg"] for n in range(5)], "Unexpected registered pairs")
            poses = _poses(upstream.read("odometry.log").decode().splitlines())
            frames = []
            for index, (world_camera, _, _) in enumerate(poses):
                directory = observed if index < 4 else evaluation
                rgb, depth = _publish_asset(upstream, directory, index)
                frames.append({
                    "frame_id": f"redwood-{index:05}", "camera_id": "rgbd", "timestamp_ns": str(index * PERIOD_NS),
                    "camera_source_timestamp_ns": None, "K": K, "image_width": 640, "image_height": 480,
                    "T_world_camera": world_camera.tolist(), "rgb_path": rgb, "lidar_path": None,
                    "depth_path": depth, "depth_timestamp_ns": str(index * PERIOD_NS),
                    "depth_unit": "mm", "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z",
                })
        for folder, indexes in ((observed, range(4)), (evaluation, range(4, 5))):
            (folder / "camera_primesense.json").write_bytes(calibration_bytes)
            (folder / "rgbd.match").write_text("\n".join(associations[i] for i in indexes) + "\n", encoding="utf-8")
            (folder / "odometry.log").write_text(
                "\n".join(line for i in indexes for line in poses[i][1]) + "\n", encoding="utf-8",
            )
        snapshot = "redwood-rgbd-00000-00003"
        source = {
            "archive_url": REDWOOD_URL, "archive_sha256": sha, "official_md5": md5,
            "dataset": "Open3D SampleRedwoodRGBDImages", "scene_kind": "indoor_public_synthetic_rgbd",
            "sensor": "PrimeSense pinhole calibration for a rendered RGB-D sample from Augmented ICL-NUIM living-room1",
            "pose": "odometry.log camera-to-world in metres; no inversion on ingestion",
            "clock": {"kind": "arranged_demo_timeline", "period_ns": str(PERIOD_NS), "source_capture_time": None},
            "colour_depth_pairing": "rgbd.match",
            "data_license_status": "archive has no media license; share commands and checksums only",
            "reference_axes": "ego is the camera-centred FLU reference for the native Rig, no vehicle model/extrinsic",
        }
        calibration = {
            "schema_version": "1.0", "input_profile": "diy", "provenance": "dataset_calibration",
            "world_frame": "redwood_odometry_world", "world_axes": "rdf", "camera_order": ["rgbd"],
            "cameras": {"rgbd": {"calibration_id": "redwood-primesense-camera-reference",
                                  "orientation": "front", "T_ego_cam": FLU_FROM_RDF.tolist()}},
        }
        write_json(observed / "source.json", source)
        write_json(observed / "pose_normalization.json", {
            "method": "nearest proper rotation by SVD; preserve odometry.log and translation",
            "max_axis_correction": max(item[2] for item in poses[:4]),
        })
        write_json(observed / "calibration.json", calibration)
        write_json(observed / "capture.json", {
            "schema_version": "1.0", "scene_id": "open3d-sample-redwood-rgbd", "snapshot_id": snapshot,
            "source": "public_dataset", "capture_provenance": {"acquisition": "public_dataset",
                       "container": "redwood_rgbd_zip", "nature": "synthetic"},
            "map_frame": calibration["world_frame"], "units": "m", "pixel_center": "integer",
            "clock_domain": "redwood_demo_schedule_ns", "observation_cutoff_ns": str(3 * PERIOD_NS),
            "frames": frames[:4], "view_requests": _views(K, poses[0][0], snapshot),
        })
        write_json(evaluation / "reference.json", {
            "purpose": "evaluation_only", "mapping_snapshot_id": snapshot, "source": source,
            "camera_model": calibration["cameras"]["rgbd"], "frame": frames[4],
            "rotation_max_axis_correction": poses[4][2],
            "note": "Frame 4 was not used to build the Rig or generated target requests",
        })
        observed_sha = _index_hash(observed)
        eval_sha = _index_hash(evaluation)
        rig = package / "rig"
        build_recording(observed / "capture.json", observed / "calibration.json", rig, mode="diagnostic")
        checked = validate_recording(rig)
        rig_sha = _index_hash(rig)
        result = {
            "archive_sha256": sha, "archive_md5": md5, "source": source,
            "observed_frames": checked["frames"], "single_camera_batches": checked["native_master_frames"],
            "evaluation_frames": 1, "observed_sha256": observed_sha, "evaluation_sha256": eval_sha,
            "rig_sha256": rig_sha, "observations": "rig/observations.json",
        }
        write_json(package / "redwood.json", result)
        package.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=("redwood",))
    parser.add_argument("--archive", type=Path, help="Verified local copy (defaults to the official small download)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = import_redwood(args.archive, args.output)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"cfsd.sensors.public_capture: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
