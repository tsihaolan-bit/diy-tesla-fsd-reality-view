"""Seal the R6 KITTI CAM02 source frames for the original 3DGS rig loader."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_prefix import _copy, _manifest
from .capture_sequence import _index_hash
from .common import int_ns, intrinsics, pose, read_json, require, size_of, write_json


SOURCE_INDEX = "d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba"
MAPPING_INDICES = tuple(i for i in range(51) if i % 5 != 4)


def prepare(observed, output, pixel_center="half_integer"):
    observed, output = (Path(path).resolve() for path in (observed, output))
    require(not output.exists() and not output.is_relative_to(observed),
            "Choose a new output outside the observed bundle")
    capture, checks, index = _manifest(observed, "capture.json")
    require(index == SOURCE_INDEX, "Expected the fixed KITTI 0009 R6 mapping index")
    require(pixel_center in {"integer", "half_integer"}, "Invalid rig pixel centre")
    rows = capture["frames"]
    require(tuple(row["source_index"] for row in rows) == MAPPING_INDICES,
            "The CAM02 mapping split has changed")
    size = size_of(rows[0])
    k = intrinsics(rows[0]["K"], capture["pixel_center"])
    calibration_path = "calibration.json"
    require(capture["units"] == "m" and checks.get(calibration_path), "Missing metric KITTI calibration")
    t0 = int_ns(rows[0]["timestamp_ns"], "first exposure")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".kitti-training-", dir=output.parent) as temp:
        stage = Path(temp) / "training"
        stage.mkdir()
        _copy(observed, stage, checks, calibration_path)
        calibration = read_json(stage / calibration_path)
        mount = pose(calibration["cameras"]["front"]["T_ego_cam"], "T_ego_cam")
        frames, exposures = [], []
        last_t = -1
        for row in rows:
            stamp = int_ns(row["timestamp_ns"], "CAM02 exposure")
            body = pose(row["T_world_ego"], "OXTS T_world_ego")
            require(row["camera_id"] == "front" and stamp > last_t and size_of(row) == size
                    and np.array_equal(intrinsics(row["K"], capture["pixel_center"]), k)
                    and np.allclose(body @ mount, row["T_source_world_camera"], atol=1e-9, rtol=0),
                    f"Invalid CAM02 camera record: {row['frame_id']}")
            last_t = stamp
            relative = row["rgb_path"]
            require(checks.get(relative) == row["source_rgb_sha256"], "Mapping RGB diverges from the raw KITTI PNG")
            _copy(observed, stage, checks, relative)
            with Image.open(stage / relative) as image:
                require(image.format == "PNG" and image.mode == "RGB" and image.size == size,
                        f"Invalid CAM02 image: {relative}")
                image.load()
            frames.append([(stamp - t0) / 1_000_000_000, relative, body.tolist()])
            exposures.append({"frame_id": row["frame_id"], "source_index": row["source_index"],
                              "timestamp_ns": row["timestamp_ns"], "pose_timestamp_ns": row["pose_timestamp_ns"],
                              "rgb_path": relative, "rgb_sha256": checks[relative]})
        require(np.allclose(frames[0][2], np.eye(4), atol=1e-9, rtol=0),
                "The upstream loader would translate the metric world origin")
        raster_k = k.copy()
        # gsplat samples raster centres at (u + .5, v + .5). KITTI uses integer centres.
        if pixel_center == "half_integer":
            raster_k[:2, 2] += .5
        write_json(stage / "rig.json", {"name": "kitti-raw-0009-cam02-mapping",
                   "description": "CAM02 mapping frames of KITTI Raw 0009 in the first OXTS world",
                   "cams": {"front": {"K": raster_k.tolist(), "size": size, "T_ego_cam": mount.tolist()}},
                   "frames": {"front": frames}})
        result = {"source_index_sha256": index, "source_camera": "CAM02", "source_count": len(frames),
                  "source_scene": capture["scene_id"], "units": capture["units"], "world_frame": capture["map_frame"],
                  "camera_axes": "OpenCV optical RDF", "source_pixel_center": capture["pixel_center"],
                  "training_pixel_center": pixel_center, "source_K": k.tolist(),
                  "timestamp_origin_ns": str(t0), "clock_domain": capture["clock_domain"],
                  "pose_source": "same-index OXTS GPS/IMU, local FLU and metres; no exposure-time interpolation",
                  "source_split": "mapping CAM02 only", "frames": exposures}
        write_json(stage / "mapping.json", result)
        result["training_index_sha256"] = _index_hash(stage)
        stage.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pixel-center", choices=("integer", "half_integer"), default="half_integer",
                        help="integer for run.py rig, half_integer for train_gs.py / gsplat")
    args = parser.parse_args()
    result = prepare(**vars(args))
    print(json.dumps({key: value for key, value in result.items() if key != "frames"}))


if __name__ == "__main__":
    main()
