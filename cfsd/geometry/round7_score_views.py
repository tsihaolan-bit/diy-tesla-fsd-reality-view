"""Score G's four paired renders with identical target cameras and common coverage."""

import argparse
import json
from pathlib import Path

import numpy as np
from .round7_rig import digest, put


def score(truth, renders, output):
    names = ["fixed-init", "high-init", "fixed-trained", "high-trained"]
    manifests = {
        n: json.loads((renders / n / "render.json").read_text()) for n in names
    }
    poses = digest(truth / "target-poses.json")
    rows = json.loads((truth / "target-poses.json").read_text())
    if any(
        m["poses_sha256"] != poses or set(m["frames"]) != {r["id"] for r in rows}
        for m in manifests.values()
    ):
        raise ValueError("G camera requests differ from truth")
    totals = {}
    for r in rows:
        key = r["id"]
        with np.load(truth / "private-truth" / (key + ".npz")) as d:
            z, rgb = d["z"], d["rgb"].astype(float)
        predictions = {}
        for n in names:
            path = renders / n / (key + ".npz")
            if digest(path) != manifests[n]["frames"][key]:
                raise ValueError(f"render mismatch: {path}")
            with np.load(path) as a:
                predictions[n] = a["rgb"], a["z"], a["alpha"] > 0.3
        common = (z > 0) & np.logical_and.reduce([p[2] for p in predictions.values()])
        for n, (color, depth, mask) in predictions.items():
            k = key.split("-")[0] + "/" + n
            diff = color[common] - rgb[common]
            v = [
                (z > 0).sum(),
                (mask & (z > 0)).sum(),
                common.sum(),
                (diff**2).sum(),
                np.abs(depth[common] - z[common]).sum(dtype=float),
            ]
            totals[k] = totals.get(k, np.zeros(5)) + v
    result = {}
    for n, (eligible, supported, common, sse, dz) in totals.items():
        result[n] = dict(
            coverage=supported / eligible,
            common=int(common),
            common_psnr_db=float(10 * np.log10(255**2 * 3 * common / sse))
            if common and sse
            else None,
            exact_rgb_match=bool(common and not sse),
            common_depth_mae_m=dz / common if common else None,
        )
    put(output, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("truth", "renders", "output"):
        p.add_argument(k, type=Path)
    score(**vars(p.parse_args()))
