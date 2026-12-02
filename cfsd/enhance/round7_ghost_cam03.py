"""Compare the two rebuilt D budgets with CAM03 measured depth on matched camera grids."""

import argparse
from pathlib import Path

import numpy as np
from cfsd.geometry.cloud import project

from .clip_quality import camera
from .d_export import digest
from .frames import read_json, write_json
from .round7_b_eval import EVALUATION
from .round7_ghost import compare, pixel_slice, xyz_blocks


def evaluate(evaluation, old, new, output):
    if digest(evaluation / "SHA256SUMS") != EVALUATION:
        raise ValueError("wrong independent camera partition")
    ref = read_json(evaluation / "reference.json")
    result = {}
    for tier, before in (("fixed", old / "cutoff-r6/live"), ("high", old / "high")):
        key = "s00040"
        base = before / "web" / key
        after = new / tier / "web" / key
        paths = [
            base / "static.spz",
            after / "static.spz",
            after / "objects/f00000.spz",
        ]
        a, b, d = (xyz_blocks(p.read_bytes())[2] for p in paths)
        c = np.concatenate((b, d))
        tf = read_json(base / "source.json")["T_source_world_local"]
        np.testing.assert_array_equal(
            tf, read_json(after / "source.json")["T_source_world_local"]
        )
        frames = []
        for r in ref["frames"]:
            i = r["source_index"]
            if i not in {4, 9, 14, 19, 24, 29, 34, 39, 44, 20, 40, 50}:
                continue
            cam = camera(r)
            cam["T_world_camera"] = np.linalg.solve(tf, cam["T_world_camera"])
            truth = np.load(evaluation / r["depth_path"])

            def view(xyz):
                _, v, u, z = project(xyz, cam)
                grid = np.zeros_like(truth)
                grid[v, u] = z
                return grid

            pre, post = view(a), view(c)
            rois = {
                crop["id"]: crop["bounds_xyxy_exclusive"]
                for crop in ref["crops"]
                if crop["source_index"] == i
            }
            areas = {"all": [0, 0, cam["image_width"], cam["image_height"]], **rois}
            frames.append(
                {
                    "index": i,
                    "time_ns": r["timestamp_ns"],
                    "rgb_sha": r["source_rgb_sha256"],
                    "depth_sha": digest(evaluation / r["depth_path"]),
                    "in_window": r["both_exposures_inside_shared_window"],
                    "source_split": r["source_split"],
                    "areas": {
                        name: compare(pre, post, truth, pixel_slice(box))
                        for name, box in areas.items()
                    },
                }
            )
        result[tier] = {"layer_sha": [digest(p) for p in paths], "frames": frames}
    write_json(
        output,
        {
            "input_manifest": EVALUATION,
            "mode": "retrospective final map; CAM03 kept out; 9 temporal targets, 2 annotated times, 1 outside-window endpoint",
            "tiers": result,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("evaluation", "old", "new", "output"):
        p.add_argument(arg, type=Path)
    evaluate(**vars(p.parse_args()))
