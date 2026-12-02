"""Compare the original and split KITTI 04 maps at measured van and background points."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from cfsd.viewer.tests.side_controls import clear_rays, frame
from tools.export_web3d import decode_spz

from .__main__ import read_json, write_json
from .offline import digest


def points(path):
    return decode_spz(path.read_bytes())[0]


def support(tree, xyz):
    return int(np.count_nonzero(tree.query(xyz)[0] <= .22))


def run(reference, repaired, lock_path, out):
    lock = read_json(lock_path)
    groups = sorted(path.name for path in reference.glob("s[0-9]*") if path.is_dir())
    if not set(lock["snapshots"]).issubset(groups):
        raise ValueError("Reference must contain the three fixed checkpoints")
    frames = [frame(reference / name, lock) for name in groups]
    rows = []
    for i, (name, observation) in enumerate(zip(groups, frames, strict=True)):
        if name not in lock["snapshots"]:
            continue
        original = reference / name / "static.spz"
        static = repaired / name / "static.spz"
        current = repaired / name / "objects/f00000.spz"
        if digest(original) != lock["snapshots"][name]:
            raise ValueError(f"Wrong fixed map at {name}")
        before, after, moving = (cKDTree(points(path)) for path in (original, static, current))
        rear = observation["rear"]
        rear_tree = cKDTree(rear)
        history = []
        for j, past in enumerate(frames[:i]):
            old = past["rear"]
            separated = rear_tree.query(old)[0] > lock["protect_current_m"]
            cleared = np.logical_or.reduce([clear_rays(old, row, lock["surface_tolerance_m"])
                                            for row in frames[j + 1:i + 1]])
            tested = old[separated & cleared]
            history.append({"exposure": past["id"], "measured": len(tested), "before_static": support(before, tested),
                            "after_static": support(after, tested), "current_layer": support(moving, tested)})
        rows.append({"name": name, "exposure": observation["id"], "before_sha256": digest(original),
                     "after_static_sha256": digest(static), "after_current_sha256": digest(current),
                     "current_rear": {"measured": len(rear), "before_static": support(before, rear),
                                      "after_static": support(after, rear), "current_layer": support(moving, rear)},
                     "old_rear": history,
                     "background": {region: {"measured": len(samples), "before_static": support(before, samples),
                                            "after_static": support(after, samples)}
                                    for region, samples in observation["controls"].items()}})
    write_json(out, {"lock_sha256": digest(lock_path), "radius_m": .22,
                     "source_exposures": [row["id"] for row in frames], "snapshots": rows})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "repaired", "lock_path", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
