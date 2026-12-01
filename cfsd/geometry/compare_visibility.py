"""Evaluate a fixed target lattice before/after abstention. The renderer never receives the oracle."""

import argparse
import hashlib
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from .inputs import write
from .visibility import confidence


def digest(data):
    return hashlib.sha256(np.ascontiguousarray(data).tobytes()).hexdigest()


def stats(z, oracle, support):
    paired = support & (oracle > 0)
    err = np.abs(z[paired] - oracle[paired])
    return dict(
        supported=int(support.sum()),
        pixels=int(z.size),
        coverage=float(support.mean()),
        paired=int(paired.sum()),
        paired_mask_sha256=digest(paired),
        p50_m=float(np.median(err)) if err.size else None,
        p95_m=float(np.quantile(err, 0.95)) if err.size else None,
        over_10cm=int((err > 0.1).sum()),
        no_surface=int((support & (oracle == 0)).sum()),
    )


def compare(z, oracle, mask=None):
    if mask is not None:
        z = np.where(mask, z, 0)
    times = []
    for i in range(4):
        tick = perf_counter_ns()
        reason = confidence(z)
        times.append((perf_counter_ns() - tick) / 1e6)
    old = z > 0
    new = old & (reason == 0)
    return dict(
        oracle_sha256=digest(oracle),
        input_depth_sha256=digest(z),
        baseline=stats(z, oracle, old),
        guarded=stats(z, oracle, new),
        common_before=stats(z, oracle, old & new),
        common_after=stats(z, oracle, new & old),
        rejected=stats(z, oracle, old & ~new),
        holes_before=int((~old & (oracle > 0)).sum()),
        foreground_neighbors=stats(z, oracle, (reason & 1) != 0),
        isolated=stats(z, oracle, (reason & 2) != 0),
        guard_wall_ms_first=times[0],
        guard_wall_ms_warm=times[1:],
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path)
    ap.add_argument("truth", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    rows = []
    for i in range(2):
        z = np.load(args.baseline / f"s{i:05d}/views/side/depth.npy")
        with np.load(args.truth / f"{i}-side.npz") as d:
            oracle = d["depth"]
            # Fixed subsets based only on the oracle. Includes the moving occluder and its boundary.
            moving = d["dynamic"]
            around = np.pad(moving, 2)
            boundary = np.logical_or.reduce(
                [
                    around[y : y + z.shape[0], x : x + z.shape[1]]
                    for x in range(5)
                    for y in range(5)
                ]
            )
        record = compare(z, oracle)
        rejected = confidence(z) != 0
        record["regions"] = {}
        for name, area in [("at_moving_occluder", boundary), ("elsewhere", ~boundary)]:
            record["regions"][name] = dict(
                before=stats(z, oracle, area & (z > 0)),
                after=stats(z, oracle, area & (z > 0) & ~rejected),
            )
        rows.append(record)
    write(args.output, rows)


if __name__ == "__main__":
    main()
