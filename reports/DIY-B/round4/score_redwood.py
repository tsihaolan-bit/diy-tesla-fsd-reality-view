"""Score the frozen D map with C using only B's private evaluation directory."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from cfsd.enhance.observed_view import evaluate
from cfsd.geometry.cloud import project
from cfsd.sensors.common import depth_metres, read_json, source_file, write_json


def score(last_snapshot, evaluation, output):
    source = read_json(last_snapshot / "source.json")
    reference = read_json(evaluation / "reference.json")
    frame = reference["frame"]
    mapping = [row["frame_id"] for row in source["source_frames"]]
    assert mapping == [f"redwood-{index:05d}" for index in range(4)]
    assert int(source["observed_until_ns"]) < int(frame["timestamp_ns"])
    assert reference["mapping_snapshot_id"] == source["input_snapshot_id"]
    rgb_path = source_file(evaluation, frame["rgb_path"])
    depth_path = source_file(evaluation, frame["depth_path"])
    size = frame["image_width"], frame["image_height"]
    with Image.open(rgb_path) as image:
        pixels = np.asarray(image.convert("RGB"))
    observed = depth_metres(depth_path, size, frame["depth_unit"], frame["depth_invalid_value"])
    local = np.linalg.solve(source["T_source_world_local"], frame["T_world_camera"])
    k_edge = np.array([[1., 0., .5], [0., 1., .5], [0., 0., 1.]]) @ frame["K"]
    camera = {**frame, "K": k_edge, "T_world_camera": local}
    cloud_path = last_snapshot / "bundle/static.npz"
    with np.load(cloud_path, allow_pickle=False) as data:
        xyz, colors = data["xyz"], data["rgb"]
    ids, row, col, z = project(xyz, camera)
    pred, rgb = np.zeros(size[::-1], np.float32), np.zeros((*size[::-1], 3), np.uint8)
    pred[row, col], rgb[row, col] = z, colors[ids]
    output.mkdir(parents=True, exist_ok=False)
    stats = evaluate(pred, rgb, observed, pixels, output)
    files = [evaluation / "SHA256SUMS", evaluation / "reference.json", rgb_path, depth_path, cloud_path]
    result = {
        "map_frames": mapping, "map_cutoff_ns": source["observed_until_ns"], "voxel_points": len(xyz),
        "reference": frame["frame_id"], "reference_ns": frame["timestamp_ns"],
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        **stats,
    }
    write_json(output / "score.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("last_snapshot", type=Path)
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("output", type=Path)
    print(json.dumps(score(**vars(parser.parse_args()))))
