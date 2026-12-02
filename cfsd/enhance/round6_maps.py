"""Compare two D sampling budgets and one exposure at exactly the same capture cutoff."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from .clip_quality import pixels, render, revealed
from .d_export import digest
from .frames import read_json, write_json
from .robot_maps import raster
from .round6_split import ready

BUDGETS = {"r5": (0.055, 16000, 65000), "b6": (0.075, 7000, 48000)}


def ledger(root):
    capture = read_json(root / "observed/capture.json")
    ref = read_json(root / "evaluation/reference.json")
    if any(capture[k] != ref[k] for k in ("clock_domain", "scene_id", "snapshot_id")):
        raise ValueError("target and mapping identities differ")
    sources = {r["frame_id"]: r for r in capture["frames"]}
    if set(sources) & {r["frame_id"] for r in ref["frames"]}:
        raise ValueError("overlapping exposures")
    return sources, ref


def build(root, feed, output, profile):
    from cfsd.geometry.session import apply

    sources, reference = ledger(root)
    targets = reference["frames"]
    anchors = {
        max(
            (
                s
                for s in sources.values()
                if ready(s) <= min(int(t["timestamp_ns"]), int(t["depth_timestamp_ns"]))
            ),
            key=lambda s: int(s["timestamp_ns"]),
        )["frame_id"]
        for t in targets
    }
    output.mkdir(parents=True, exist_ok=False)
    receipts = [
        json.loads(line) for line in (feed / "receipts.jsonl").read_text().splitlines()
    ]
    if len(receipts) != read_json(feed / "complete.json")["delivery_count"]:
        raise ValueError("feed is incomplete")
    voxel, samples, points = BUDGETS[profile]
    events = []
    seen = set()
    for i, receipt in enumerate(receipts):
        chunk = feed / receipt["path"]
        assert digest(chunk) == receipt["chunk_sha256"]
        desc = read_json(chunk)
        original = chunk.parent / desc["d_geometry_packet"]
        packet = read_json(original)
        assert digest(original) == desc["assets_sha256"][original.name]
        ids = [r["frame_id"] for r in packet["frames"]]
        if (
            packet["sequence"] != i
            or set(ids) != set(receipt["source_frame_ids"])
            or seen.intersection(ids)
        ):
            raise ValueError("unexpected mapping sequence")
        seen.update(ids)
        # Kept next to the released packet to preserve its relative asset paths.
        packet["keyframe"] |= bool(anchors.intersection(ids))
        path = chunk.parent / ("quality-" + profile + ".json")
        write_json(path, packet)
        start = perf_counter()
        e = apply(
            output / "session",
            path,
            voxel=voxel,
            samples=samples,
            points=points,
            packed=True,
        )
        events.append(
            {
                "sequence": i,
                "ids": ids,
                "source_sha": digest(original),
                "packet_sha": digest(path),
                "cutoff_ns": e["cutoff_ns"],
                "wall_s": perf_counter() - start,
                "snapshot": e["snapshot"],
                "points": e["static_points"],
                "decode_ms": e["decode_backproject_ms"],
                "fusion_ms": e["fusion_ms"],
                "export_ms": e["build_export_ms"],
            }
        )
    if set(sources) != seen:
        raise ValueError("feed differs from capture")
    write_json(output / "events.json", events)


def measures(pred, truth, region):
    valid = region & (truth > 0)
    both = valid & (pred > 0)
    err = (pred - truth)[both].astype(float)
    return {
        "measured": int(valid.sum()),
        "common": int(both.sum()),
        "abs_m_sum": float(np.abs(err).sum()),
        "foreground_5cm": int((err < -0.05).sum()),
        "behind_5cm": int((err > 0.05).sum()),
    }


def score(root, baseline, candidate, output, label="b6"):
    sources, ref = ledger(root)
    paths = [baseline, candidate]
    a, b = [read_json(p / "events.json") for p in paths]
    fields = ("packet_sha", "source_sha", "ids", "sequence", "cutoff_ns", "snapshot")
    if len(a) != len(b) or any(x[k] != y[k] for x, y in zip(a, b) for k in fields):
        raise ValueError("geometry trials use different packets, cutoffs or snapshots")
    rows = []
    # D's publication cutoff can omit pose time. Use all actual dependencies of the prefix.
    horizon = 0
    snaps = []
    for event in a:
        horizon = max(
            horizon, int(event["cutoff_ns"]), *(ready(sources[i]) for i in event["ids"])
        )
        if event["snapshot"]:
            snaps.append((horizon, event))
    for t in ref["frames"]:
        limit = min(int(t[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
        end, ev = max((s for s in snaps if s[0] <= limit), key=lambda s: s[0])
        latest = sources[ev["ids"][-1]]
        if t["camera_id"] != latest["camera_id"]:
            raise ValueError("single-frame comparator has different camera")
        _, z = pixels(root / "evaluation", t)
        rgb, src_z = pixels(root / "observed", latest)
        single = render([(latest, rgb, src_z)], t, 1)[0]
        snapshot = ev["snapshot"]["path"]
        predictions = [single] + [
            raster(p / "session/build" / snapshot, t, ref)[0] for p in paths
        ]
        regions = {
            "all": z > 0,
            "near": (z > 0) & (z < 10),
            "far": z >= 10,
            "revealed": revealed(t, z, latest, src_z),
            "shared": (predictions[1] > 0) & (predictions[2] > 0),
        }
        rows.append(
            {
                "camera": t["camera_id"],
                "target": t["frame_id"],
                "target_rgb_sha": digest(root / "evaluation" / t["rgb_path"]),
                "target_depth_sha": digest(root / "evaluation" / t["depth_path"]),
                "source": latest["frame_id"],
                "snapshot": snapshot,
                "source_ready_ns": str(end),
                "target_start_ns": str(limit),
                "packet_sha": ev["packet_sha"],
                "metrics": {
                    arm: {k: measures(p, z, r) for k, r in regions.items()}
                    for arm, p in zip(("single", "r5", label), predictions)
                },
            }
        )
    write_json(
        output,
        {
            "split": {
                k: digest(root / k / "SHA256SUMS")
                for k in ("observed", "evaluation", "rig")
            },
            "budgets": {
                "r5": BUDGETS["r5"],
                label: BUDGETS.get(label) or b[0]["params"],
            },
            "rows": rows,
            "perf": {
                arm: {
                    "batches": len(events),
                    "snapshots": sum(bool(e["snapshot"]) for e in events),
                    "wall_s": sum(e["wall_s"] for e in events),
                    "fusion_s": sum(e["fusion_ms"] for e in events) / 1000,
                    "export_s": sum(e["export_ms"] for e in events) / 1000,
                }
                for arm, events in zip(("r5", label), (a, b))
            },
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, args in (
        ("build", ("root", "feed", "output")),
        ("score", ("root", "baseline", "candidate", "output")),
    ):
        p = commands.add_parser(name)
        for arg in args:
            p.add_argument(arg, type=Path)
        if name == "build":
            p.add_argument("profile", choices=BUDGETS)
        else:
            p.add_argument("--label", default="b6")
    options = vars(parser.parse_args())
    {"build": build, "score": score}[options.pop("command")](**options)
