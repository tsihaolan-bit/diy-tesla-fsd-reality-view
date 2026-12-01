"""Render native-resolution synthetic Rig inputs and a separate evaluation camera."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_sequence import (
    CLOCK, EPOCH_NS, K, PERIOD_NS, SEED, SIZE, WORLD, _ego_at, _index_hash,
    _mounts, _moving, _objects, _raster, _view, _yaw,
)
from .common import require, write_json
from .rig import FLU_FROM_RDF


SIZES = {"64x40": (64, 40), "320x240": (320, 240), "640x480": (640, 480)}
PROVENANCE = {"acquisition": "procedural", "container": "directory_sequence", "nature": "synthetic"}


def _intrinsics(size):
    sx, sy = np.asarray(size) / SIZE
    transform = np.array([[sx, 0, (sx - 1) / 2], [0, sy, (sy - 1) / 2], [0, 0, 1]])
    return transform @ K


def _save_frame(root, camera_id, slot, offset_ns, mount, objects, size, k):
    offset_ns += slot * PERIOD_NS
    seconds = offset_ns / 1e9
    ego = _ego_at(seconds)
    camera = ego @ mount
    rgb, depth, _ = _raster(camera, [*objects, _moving(seconds)], size=size, k=k)
    frame_id = f"{camera_id}-{slot:04d}"
    rgb_path, depth_path = f"rgb/{frame_id}.png", f"depth/{frame_id}.png"
    Image.fromarray(rgb).save(root / rgb_path, compress_level=1)
    Image.fromarray(depth).save(root / depth_path, compress_level=1)
    stamp = str(EPOCH_NS + offset_ns)
    return {
        "frame_id": frame_id, "camera_id": camera_id, "timestamp_ns": stamp,
        "rgb_path": rgb_path, "depth_path": depth_path, "depth_timestamp_ns": stamp,
        "depth_unit": "mm", "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z",
        "K": k.tolist(), "image_width": size[0], "image_height": size[1], "T_world_ego": ego.tolist(),
        "T_source_world_camera": camera.tolist(),
    }


def _render(root, cameras, mounts, slots, size, name, *, evaluation):
    for layer in ("rgb", "depth"):
        (root / layer).mkdir(parents=True)
    k = _intrinsics(size)
    objects = _objects(SEED)
    offsets = {"front": 0, "left": 7_000_000, "evaluation": 12_000_000}
    frames = [_save_frame(root, cid, slot, offsets[cid], mounts[cid], objects, size, k)
              for slot in slots for cid in cameras]
    payload = {
        "schema_version": "1.0", "scene_id": "diy-b-turn-occlusion", "snapshot_id": name,
        "source": "synthetic", "capture_provenance": PROVENANCE, "map_frame": WORLD,
        "units": "m", "pixel_center": "integer", "clock_domain": CLOCK,
        "observation_cutoff_ns": frames[-1]["timestamp_ns"], "frames": frames,
    }
    if evaluation:
        write_json(root / "reference.json", {**payload, "reconstruction_input": False,
                                               "T_ego_cam": mounts[cameras[0]].tolist()})
    else:
        target = _view("follow", (-2., -.5, 3.3), (9, 2., .7), name)
        target.update(K=k.tolist(), image_width=size[0], image_height=size[1])
        payload["view_requests"] = [target]
        write_json(root / "capture.json", payload)
        write_json(root / "calibration.json", {
            "schema_version": "1.0", "input_profile": "diy", "provenance": "synthetic_fixture",
            "world_frame": WORLD, "world_axes": "flu", "camera_order": list(cameras), "lidars": {},
            "cameras": {cid: {"calibration_id": f"{cid}-synthetic-r4-{size[0]}x{size[1]}",
                              "T_ego_cam": mounts[cid].tolist(), "orientation": cid} for cid in cameras},
        })
        write_json(root / "recording.json", {
            "format_version": "4.0", "capture": "capture.json", "calibration": "calibration.json",
            "integrity": "SHA256SUMS", "capture_provenance": PROVENANCE,
            "image_size": list(size), "slot_interval": [slots.start, slots.stop],
            "nominal_hz_per_camera": 10, "nominal_duration_ns": str(len(slots) * PERIOD_NS),
            "source_clock_origin_ns": str(EPOCH_NS), "primary_camera_id": "front",
            "camera_order": list(cameras), "native_rays": True,
        })
    return _index_hash(root)


def generate(output, evaluation, resolution, layout, profile):
    output, evaluation = Path(output).resolve(), Path(evaluation).resolve()
    require(not output.exists() and not evaluation.exists()
            and not evaluation.is_relative_to(output) and not output.is_relative_to(evaluation),
            "Choose unused, disjoint mapping and evaluation directories")
    size = SIZES[resolution]
    slots = range(115, 145) if profile == "short" else range(300)
    cameras = ("front",) if layout == "front" else ("front", "left")
    mounts = _mounts()
    holdout = FLU_FROM_RDF.astype(float)
    holdout[:3, :3] = _yaw(np.deg2rad(-19)) @ holdout[:3, :3]
    holdout[:3, 3] = [.12, -.44, 1.51]
    mounts["evaluation"] = holdout
    name = f"synthetic-r4-{resolution}-{layout}-{profile}"
    output.parent.mkdir(parents=True, exist_ok=True)
    evaluation.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".mapping-", dir=output.parent) as observed, \
            TemporaryDirectory(prefix=".evaluation-", dir=evaluation.parent) as heldout:
        mapping_stage, evaluation_stage = Path(observed) / "assets", Path(heldout) / "assets"
        mapping_hash = _render(mapping_stage, cameras, mounts, slots, size, name, evaluation=False)
        eval_hash = _render(evaluation_stage, ("evaluation",), mounts, slots, size, name, evaluation=True)
        mapping_stage.rename(output)
        evaluation_stage.rename(evaluation)
    return {"resolution": list(size), "profile": profile, "layout": layout, "slots": len(slots),
            "mapping_frames": len(cameras) * len(slots), "evaluation_frames": len(slots),
            "mapping_index_sha256": mapping_hash, "evaluation_index_sha256": eval_hash}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--resolution", choices=SIZES, required=True)
    parser.add_argument("--layout", choices=("front", "front-side"), required=True)
    parser.add_argument("--profile", choices=("short", "full"), required=True)
    args = parser.parse_args()
    print(json.dumps(generate(args.output, args.evaluation, args.resolution, args.layout, args.profile)))


if __name__ == "__main__":
    main()
