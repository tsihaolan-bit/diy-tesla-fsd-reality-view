"""Pool per-pixel errors across a comparison; record the CPU mock as a separate timing series."""
import argparse
from pathlib import Path

import numpy as np

from .frames import asset, mask_image, read_json, write_json
from .heldout import quantiles, raster


def summarize(package, reference, comparison, mock, output):
    views = read_json(comparison/"index.json")["views"]
    summary = {}
    for policy in ("all_support", "interior"):
        totals = {}
        errors, boundary_errors = [], []
        for row in views:
            if row["status"] != "scored":
                continue
            layer = row["layers"]
            ref = row["reference"]
            truth = np.load(asset(reference, ref["depth"]), allow_pickle=False)
            pred = np.load(asset(package, layer["depth"]["path"]), allow_pickle=False)
            support = mask_image(asset(package, layer["support"]["path"])) != 0
            keep = support if policy == "all_support" else mask_image(asset(comparison, row["evaluation_layers"]["interior"])) != 0
            hit = keep & (raster(asset(reference, ref["state"])) == 1)
            edge = mask_image(asset(comparison, row["evaluation_layers"]["boundary"])) != 0
            delta = np.abs(pred-truth)
            errors.append(delta[hit])
            boundary_errors.append(delta[hit & edge])
            for k, v in row["metrics"][policy].items():
                if type(v) is int:
                    totals[k] = totals.get(k, 0) + v
        summary[policy] = dict(**totals, **quantiles(np.concatenate(errors) if errors else np.array([])),
                               boundary=quantiles(np.concatenate(boundary_errors) if errors else np.array([])))
    log = read_json(mock/"index.json")
    if log["mode"] != "mock":
        raise ValueError("mock timings require an explicit independent mock run")
    timing = [dict(snapshot=r["snapshot_id"], view=r["view_type"], compute_ms=r["job"]["compute_ms"],
                   wait_ms=r["job"]["queue_wait_ms"]) for r in log["views"]]
    write_json(output, dict(pooled=summary, scored_views=sum(r["status"]=="scored" for r in views),
                            mock_compute_median_ms=float(np.median([r["compute_ms"] for r in timing])),
                            mock_timings=timing))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("package", "reference", "comparison", "mock", "output"):
        p.add_argument(name, type=Path)
    summarize(**vars(p.parse_args()))
