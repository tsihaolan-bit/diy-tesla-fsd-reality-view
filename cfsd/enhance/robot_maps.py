"""Score native D maps and controlled sampling budgets against B's isolated robot observations."""

import argparse
from itertools import islice
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from .clip_quality import camera, pixels, revealed, summary
from .d_export import digest
from .frames import read_json, write_json
from .heldout import quantiles


def raster(snapshot, row, reference):
    from cfsd.geometry.cloud import project

    src = read_json(snapshot / "source.json")
    ids = {r["frame_id"] for r in src["source_frames"]}
    if (
        src["input_snapshot_id"] != reference["snapshot_id"]
        or src["clock_domain"] != reference["clock_domain"]
        or ids & {r["frame_id"] for r in reference["frames"]}
        or int(src["observation_cutoff_ns"])
        > min(int(row["timestamp_ns"]), int(row["depth_timestamp_ns"]))
    ):
        raise ValueError("incompatible clock, cutoff or held-out exposure in map")
    c = camera(row)
    c["T_world_camera"] = (
        np.linalg.inv(src["T_source_world_local"]) @ c["T_world_camera"]
    )
    with np.load(snapshot / "bundle/static.npz", allow_pickle=False) as points:
        idx, y, x, d = project(points["xyz"], c)
        z = np.zeros((c["image_height"], c["image_width"]), np.float32)
        rgb = np.zeros((*z.shape, 3), np.uint8)
        z[y, x], rgb[y, x] = d, points["rgb"][idx]
    return z, rgb


def score(robot, mapped, out):
    from cfsd.geometry.packets import packets
    from cfsd.geometry.session import apply

    out.mkdir(parents=True, exist_ok=False)
    srcroot = robot / "observed"
    eroot = robot / "evaluation"
    targets = read_json(eroot / "reference.json")
    captures = {r["frame_id"]: r for r in read_json(srcroot / "capture.json")["frames"]}
    snapshots = []
    for path in sorted((mapped / "scene/build").glob("s*/source.json")):
        doc = read_json(path)
        snapshots.append((int(doc["observation_cutoff_ns"]), path.parent, doc))
    rows = []
    for t in targets["frames"]:
        cutoff, snap, doc = max(
            (
                s
                for s in snapshots
                if s[0] <= min(int(t["timestamp_ns"]), int(t["depth_timestamp_ns"]))
            ),
            key=lambda s: s[0],
        )
        latest = captures[doc["source_frames"][-1]["frame_id"]]
        rgb, z = pixels(eroot, t)
        dis = revealed(t, z, latest, pixels(srcroot, latest)[1])
        pred, col = raster(snap, t, targets)
        rows.append(
            dict(
                id=t["frame_id"],
                timestamp_ns=t["timestamp_ns"],
                snapshot=snap.name,
                cutoff_ns=str(cutoff),
                depth_sha256=digest(eroot / t["depth_path"]),
                **summary(pred, col, rgb, z, dis),
            )
        )
    # Same four packets preceding B's first time holdout, only samples per batch changes.
    t = targets["frames"][0]
    prefix = sum(
        int(r["timestamp_ns"]) < int(t["timestamp_ns"]) for r in captures.values()
    )
    budgets = {}
    predictions = {}
    rgb, z = pixels(eroot, t)
    latest = max(
        (
            r
            for r in captures.values()
            if int(r["timestamp_ns"]) < int(t["timestamp_ns"])
        ),
        key=lambda r: int(r["timestamp_ns"]),
    )
    dis = revealed(t, z, latest, pixels(srcroot, latest)[1])
    for name, samples in (("dense", 400000), ("bounded", 16000)):
        path = out / name
        events = []
        inputs = []
        start = perf_counter()
        for packet in islice(packets(robot / "rig", path / "packets"), prefix):
            content = read_json(packet)
            content["keyframe"] = content["sequence"] == prefix - 1
            write_json(packet, content)
            inputs.append(digest(packet))
            events.append(
                apply(
                    path / "run",
                    packet,
                    voxel=0.055,
                    samples=samples,
                    points=65000,
                    packed=True,
                )
            )
        elapsed = perf_counter() - start
        snap = path / "run/build" / events[-1]["snapshot"]["path"]
        pred, col = raster(snap, t, targets)
        predictions[name] = (pred, col)
        budgets[name] = dict(
            input_packet_sha256=inputs,
            observations=prefix,
            wall_seconds=elapsed,
            backproject_ms=sum(e["decode_backproject_ms"] for e in events),
            fusion_ms=sum(e["fusion_ms"] for e in events),
            discarded=sum(e["discarded_samples"] for e in events),
            pts=events[-1]["static_points"],
            **summary(pred, col, rgb, z, dis),
        )
    assert (
        budgets["dense"]["input_packet_sha256"]
        == budgets["bounded"]["input_packet_sha256"]
    )
    d, b = predictions["dense"][0], predictions["bounded"][0]
    common = (d > 0) & (b > 0) & (z > 0)
    lost = (d > 0) & (b == 0)
    Image.fromarray(lost.astype("uint8") * 255).save(out / "bounded-loss.png")
    both = {
        k: {
            "depth": quantiles(abs(v[0][common] - z[common])),
            "rgb_mae": float(abs(v[1][common].astype(float) - rgb[common]).mean()),
        }
        for k, v in predictions.items()
    }
    write_json(
        out / "map-scores.json",
        {
            "frames": rows,
            "budget_target": t["frame_id"],
            "budgets": budgets,
            "common": int(common.sum()),
            "common_errors": both,
            "dense_only": int(lost.sum()),
            "bounded_only": int(((b > 0) & (d == 0)).sum()),
            "loss_mask_sha256": digest(out / "bounded-loss.png"),
            "D_snapshots": digest(mapped / "demo/frames.json"),
            "B_observations": digest(robot / "rig/observations.json"),
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("robot", "mapped", "out"):
        p.add_argument(k, type=Path)
    score(**vars(p.parse_args()))
