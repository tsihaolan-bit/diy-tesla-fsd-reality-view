"""Isolate the observed KITTI 04 van trail in a fresh diagnostic SPZ."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from cfsd.sensors.common import require, write_json
from map_support import _region_points
from road_witness import ODOM_VAN, _odom, vehicle_points
from tools.export_web3d import encode_spz


def prepare(raw, lock, npz, spz, output):
    _, k, rows = _odom(raw, lock)
    observed = {row[0]["source_index"]: row for row in rows}
    bearings = {i: vehicle_points(k, box, observed[i])[1] for i, box in ODOM_VAN.items()}
    current = observed[50]
    protection = {
        "current_vehicle": bearings[50],
        "road": _region_points(k, current, (445, 269, 745, 352)),
        "wall": _region_points(k, current, (65, 154, 328, 200)),
    }
    history = np.concatenate([points for i, points in bearings.items() if i < 50])
    radius = .20
    with np.load(npz, allow_pickle=False) as source:
        xyz, color, sigma = source["xyz"], source["rgb"], float(source["sigma"])
    original = spz.read_bytes()
    require(encode_spz(xyz, color, sigma) == original, "Fixed D NPZ does not reproduce the released SPZ")
    historical_candidates = cKDTree(history).query(xyz)[0] <= radius
    protected = cKDTree(np.concatenate(list(protection.values()))).query(xyz)[0] <= radius
    removed = historical_candidates & ~protected
    require(0 < removed.sum() < len(xyz), "Diagnostic mask did not isolate a subset")
    after = encode_spz(xyz[~removed], color[~removed], sigma)
    output.mkdir(parents=True, exist_ok=False)
    (output / "static.spz").write_bytes(after)
    before_tree, after_tree = cKDTree(xyz), cKDTree(xyz[~removed])
    support = {key: {"measured": len(points),
                    "before": int((before_tree.query(points)[0] <= radius).sum()),
                    "after": int((after_tree.query(points)[0] <= radius).sum())}
               for key, points in {"historical_vehicle": history, **protection}.items()}
    require(all(support[key]["before"] == support[key]["after"] for key in protection),
            "Diagnostic mask touched the current vehicle or protected background")
    write_json(output / "receipt.json", {
        "scope": "manual observed-source diagnostic, only the final KITTI 04 snapshot",
        "snap_cutoff_ns": "5207869000", "source_frame_id": "kitti04-000050", "radius_m": radius,
        "before_sha256": hashlib.sha256(original).hexdigest(), "after_sha256": hashlib.sha256(after).hexdigest(),
        "before_points": len(xyz), "after_points": int((~removed).sum()), "removed_points": int(removed.sum()),
        "measured_support": support,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("raw", "lock", "npz", "spz", "output"):
        parser.add_argument(field, type=Path)
    prepare(**vars(parser.parse_args()))
