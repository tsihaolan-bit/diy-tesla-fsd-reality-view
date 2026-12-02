"""Audit a released B exposure split, including independent sensor and pose arrival times."""

import argparse
import itertools
from pathlib import Path

from .d_export import digest
from .frames import read_json, write_json

SENSOR_TIMES = (
    "timestamp_ns",
    "depth_timestamp_ns",
    "lidar_timestamp_ns",
    "pose_timestamp_ns",
    "odometry_header_ns",
    "valid_timestamp_ns",
)


def ready(row):
    times = [int(row[k]) for k in SENSOR_TIMES if row.get(k) is not None]
    times.extend(int(t) for t in row.get("head_tf_header_ns", []))
    return max(times)


def audit(root, output, published):
    observed = read_json(root / "observed/capture.json")
    reference = read_json(root / "evaluation/reference.json")
    if reference.get("purpose") != "evaluation_only" or any(
        observed[k] != reference[k] for k in ("scene_id", "snapshot_id", "clock_domain")
    ):
        raise ValueError("mismatched split identity")
    sources = observed["frames"]
    targets = reference["frames"]

    def identities(rows):
        ids = {r["frame_id"] for r in rows}
        if len(ids) != len(rows):
            raise ValueError("duplicate exposure")
        return ids

    if identities(sources) & identities(targets):
        raise ValueError("shared exposure")
    rig = read_json(root / "rig/observations.json")
    if identities(rig["observations"]) != identities(sources):
        raise ValueError("rig contains a different set of exposures")
    indexes = {
        p: digest(root / p / "SHA256SUMS") for p in ("observed", "evaluation", "rig")
    }
    expected = read_json(published)
    if any(
        expected.get("indexes", {}).get(p, expected.get(p + "_index_sha256")) != sha
        for p, sha in indexes.items()
    ):
        raise ValueError("released index differs from the pinned B result")
    pairs = []
    for target in targets:
        limit = min(int(target[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
        source = max(
            (s for s in sources if ready(s) <= limit),
            key=lambda s: int(s["timestamp_ns"]),
        )
        pairs.append(
            {
                "source": source["frame_id"],
                "target": target["frame_id"],
                "source_ready_ns": str(ready(source)),
                "target_start_ns": str(limit),
                "margin_ns": limit - ready(source),
            }
        )
    stamps = sorted(int(r["timestamp_ns"]) for r in sources + targets)
    write_json(
        output,
        {
            "scene": observed["scene_id"],
            "mapping": len(sources),
            "targets": len(targets),
            "indexes": indexes,
            "span_ns": stamps[-1] - stamps[0],
            "min_margin_ns": min(r["margin_ns"] for r in pairs),
            "max_gap_ns": max(b - a for a, b in itertools.pairwise(stamps)),
            "pairs": pairs,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "output", "published"):
        p.add_argument(name, type=Path)
    audit(**vars(p.parse_args()))
