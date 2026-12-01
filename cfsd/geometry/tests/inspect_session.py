"""Audit hashes, trajectory membership, causal cuts and synthetic swept-volume ghosts."""

import argparse
from pathlib import Path
import json
import numpy as np
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest
from tools.export_web3d import decode_spz


def inspect(root, synthetic=False):
    events = [
        json.loads(line) for line in (root / "metrics.jsonl").read_text().splitlines()
    ]
    idx = read(root / "web/index.json")
    assert idx == read(root / "build/index.json")
    traj = read(root / "web/trajectory.json")["groups"]
    assert len(traj) == len(events)
    photos = 0
    for group, event in zip(traj, events):
        assert group["observed_until_ns"] == event["cutoff_ns"]
        for p in group["originals"]:
            if p["available"]:
                assert (
                    digest(root / "web" / p["path"])
                    == digest(root / "build" / p["path"])
                    == p["sha256"]
                )
                photos += 1
    result = []
    for row in idx["snapshots"]:
        folder = root / "build" / row["path"]
        meta = read(folder / "source.json")
        cut = int(row["observation_cutoff_ns"])
        assert max(int(v["last_ns"]) for v in meta["source_frames"]) == cut
        with np.load(folder / "bundle/static.npz") as state:
            xyz = state["xyz"]
        with (folder / "static.ply").open("rb") as ply:
            header = ply.read(240)
        assert f"element vertex {len(xyz)}".encode() in header
        file = root / "web" / row["path"] / "static.spz"
        decoded, *_ = decode_spz(file.read_bytes())
        assert len(xyz) == len(decoded)
        record = dict(
            path=row["path"],
            cutoff=str(cut),
            points=len(xyz),
            spz=digest(file),
            ply=digest(folder / "static.ply"),
            n_source_frames=len(meta["source_frames"]),
            coverage={k: v["coverage"] for k, v in meta["views"].items()},
        )
        if synthetic:
            from cfsd.sensors import capture_sequence as b

            transform = np.asarray(meta["T_source_world_local"])
            world = xyz @ transform[:3, :3].T + transform[:3, 3] - b.ORIGIN
            t = (cut - b.EPOCH_NS) / 1e9
            lo, hi, *_ = b._moving(t)
            start_lo, start_hi, *_ = b._moving(0)

            def inside(lo, hi):
                return ((world >= lo) & (world <= hi)).all(1)

            # Count only elevated interior points away from known current geometry by one voxel.
            past = inside(
                np.minimum(lo, start_lo) - [0.12, 0.12, -0.12],
                np.maximum(hi, start_hi) + [0.12, 0.12, 0],
            )
            past &= ~inside(lo - 0.12, hi + 0.12)
            for lower, upper, *_ in b._objects(42002):
                past &= ~inside(lower - 0.12, upper + 0.12)
            record["swept_volume_ghost_candidates"] = int(past.sum())
        result.append(record)
    return dict(
        batches=len(events),
        originals=photos,
        snapshots=result,
        first_ready_ms=events[0]["wall_ms"],
        sum_apply_ms=sum(e["wall_ms"] for e in events),
        p95_batch_ms=float(np.percentile([e["wall_ms"] for e in events], 95)),
        peak_process_rss_kib=max(e["peak_rss_kib"] for e in events),
        discarded=sum(e["discarded_samples"] for e in events),
        evicted=sum(e["evicted_voxels"] for e in events),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("session", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--synthetic", action="store_true")
    a = p.parse_args()
    write(a.output, inspect(a.session, a.synthetic))
