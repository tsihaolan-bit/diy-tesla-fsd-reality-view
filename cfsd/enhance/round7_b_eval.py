"""Bind C's independent CAM03 reproduction and optional scoring to B's sealed test package."""

import argparse
from pathlib import Path

import numpy as np

from .d_export import digest
from .frames import read_json, write_json

EVALUATION = "985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d"


def verify_partition(package):
    if digest(package / "SHA256SUMS") != EVALUATION:
        raise ValueError("unrecognized B right-camera partition")
    for line in (package / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split("  ", 1)
        if digest(package / name) != expected:
            raise ValueError(f"B evaluation file changed: {name}")
    return read_json(package / "reference.json")


def bind(package, out, independent=None):
    ref = verify_partition(package)
    rows = []
    out.mkdir(parents=True, exist_ok=False)
    for b in ref["frames"]:
        if not b["both_exposures_inside_shared_window"]:
            continue
        i = b["source_index"]
        name = f"cam03-{i:04d}"
        t = dict(b, frame_id=name)
        for ext, key in (
            (".png", "rgb_path"),
            (".npy", "depth_path"),
            ("-visibility.png", "right_visibility_path"),
        ):
            file = package / b[key]
            (out / (name + ext)).symlink_to(file.resolve())
        if independent:
            if digest(independent / (name + ".png")) != b["source_rgb_sha256"]:
                raise ValueError("C/B right RGB differ")
            np.testing.assert_array_equal(
                np.load(independent / (name + ".npy")),
                np.load(package / b["depth_path"]),
            )
        rows.append(
            {
                "target": t,
                "rgb_sha": b["source_rgb_sha256"],
                "depth_sha": digest(package / b["depth_path"]),
                "time_holdout": i % 5 == 4,
                "visibility_sha": digest(package / b["right_visibility_path"]),
            }
        )
    write_json(
        out / "truth.json",
        {
            "scene": ref["scene_id"],
            "camera": "CAM03",
            "b_index": EVALUATION,
            "rows": rows,
        },
    )
    write_json(
        out / "roi.json", {c["id"]: c["bounds_xyxy_exclusive"] for c in ref["crops"]}
    )
    write_json(out / "crops.json", ref["crops"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("package", "out"):
        p.add_argument(k, type=Path)
    p.add_argument("--independent", type=Path)
    bind(**vars(p.parse_args()))
