"""Measure same-host replay, immutable geometry and optional C/E readback."""

import argparse
from bisect import bisect_left
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from cfsd.geometry.cloud import array, project
from cfsd.geometry.inputs import K_edge, read, write
from cfsd.geometry.session import digest


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def summarize(run):
    live = run / "live"
    feed = run / "feed"
    ack = lines(live / "ack.jsonl")
    receipts = lines(feed / "receipts.jsonl")
    ready = [int(r["received_monotonic_ns"]) for r in receipts]
    end = [int(a["completed_monotonic_ns"]) for a in ack]
    origin = int(read(feed / "feed.json")["replay_start_monotonic_ns"])
    queue = []
    batches = []
    for i, (a, r) in enumerate(zip(ack, receipts, strict=True)):
        assert a["sequence"] == r["capture_sequence"] == i
        assert (
            a["source_frame_ids"] == r["source_frame_ids"]
            and a["cutoff_ns"] == r["capture_ready_ns"]
        )
        started = int(a["started_monotonic_ns"])
        assert int(r["sent_monotonic_ns"]) <= ready[i] <= started <= end[i]
        queue.append((started - ready[i]) / 1e6)
        batches.append(
            {
                **{
                    k: a[k]
                    for k in (
                        "sequence",
                        "cutoff_ns",
                        "source_frame_ids",
                        "received_monotonic_ns",
                        "started_monotonic_ns",
                        "completed_monotonic_ns",
                        "decode_backproject_ms",
                        "fusion_ms",
                        "snapshot_ms",
                        "spz_web_ms",
                        "index_ms",
                        "wall_ms",
                    )
                },
                "queue_ms": queue[-1],
            }
        )
    snaps = []
    for s in read(live / "web/index.json")["snapshots"]:
        name = s["path"]
        root = live / "build" / name
        src = read(root / "source.json")
        snaps.append(
            dict(
                snapshot=name,
                cutoff_ns=s["observation_cutoff_ns"],
                points=src["static_points"],
                originals=[o["sha256"] for o in src["originals"] if o["available"]],
                ply=digest(root / "static.ply"),
                spz=digest(live / "web" / name / "static.spz"),
            )
        )
    assert snaps[-1]["cutoff_ns"] == ack[-1]["cutoff_ns"]
    return dict(
        source=read(feed / "complete.json")["source_index_sha256"],
        batches=len(ack),
        snapshots=snaps,
        replay_to_final_ms=(end[-1] - origin) / 1e6,
        arrival_to_final_ms=(end[-1] - ready[-1]) / 1e6,
        peak_unacked=max(i + 1 - bisect_left(end, t) for i, t in enumerate(ready)),
        queue_p95_ms=float(np.percentile(queue, 95)),
        queue_max_ms=max(queue),
        peak_parent_kib=max(a["peak_rss_kib"] for a in ack),
        phase_ms={
            k: sum(a[k] for a in ack)
            for k in (
                "decode_backproject_ms",
                "fusion_ms",
                "snapshot_ms",
                "spz_web_ms",
                "index_ms",
                "wall_ms",
            )
        },
        events=batches,
    )


def peers(source, run):
    from cfsd.viewer.live import LiveLibrary
    from cfsd.enhance.observed_view import evaluate

    live = run / "live"
    snaps = read(live / "web/index.json")["snapshots"]
    state = json.loads(
        LiveLibrary(
            live, None, final_cutoff=snaps[-1]["observation_cutoff_ns"]
        ).response()
    )
    assert (
        state["status"] == "live"
        and state["final_snapshot_id"] == snaps[-1]["snapshot_id"]
    ), state.get("error")
    cap = read(source / "observed/capture.json")
    origins = {f["frame_id"]: f for f in cap["frames"]}
    assert len(state["scene"]["sensor_replay"]["originals"]) == len(origins)
    restore = read(live / "build" / snaps[0]["path"] / "source.json")[
        "T_source_world_local"
    ]
    max_pose_error = 0.0
    for row in read(live / "web/trajectory.json")["groups"]:
        for f in row["observations"]:
            orig = origins[f["frame_id"]]
            max_pose_error = max(
                max_pose_error,
                float(
                    np.abs(
                        np.array(restore) @ f["T_world_camera"]
                        - orig["T_source_world_camera"]
                    ).max()
                ),
            )
    assert max_pose_error < 1e-6
    truth = source / "evaluation"
    ref = read(truth / "reference.json")
    results = []
    with TemporaryDirectory() as tmp:
        for f in ref["frames"]:
            assert f["frame_id"] not in origins
            when = min(int(f[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
            row = next(
                r for r in reversed(snaps) if int(r["observation_cutoff_ns"]) < when
            )
            base = live / "build" / row["path"]
            c2w = np.linalg.inv(restore) @ f["T_source_world_camera"]
            with np.load(base / "bundle/static.npz") as cloud:
                _, v, u, z = project(
                    cloud["xyz"],
                    dict(
                        K=K_edge(f["K"], ref["pixel_center"]),
                        T_world_camera=c2w,
                        image_width=f["image_width"],
                        image_height=f["image_height"],
                    ),
                )
            gt = array(truth, f["depth_path"]).astype(float) * (
                0.001 if f["depth_unit"] == "mm" else 1.0
            )
            pred = np.zeros_like(gt)
            pred[v, u] = z
            metric = evaluate(pred, None, gt, None, Path(tmp))
            valid = (gt > 0) & (pred > 0)
            results.append(
                dict(
                    frame=f["frame_id"],
                    cutoff_ns=row["observation_cutoff_ns"],
                    sensor_ns=str(when),
                    reference_sha=digest(truth / f["depth_path"]),
                    counts=metric["counts"],
                    absolute_error_sum_m=float(abs(pred[valid] - gt[valid]).sum()),
                )
            )
    common = sum(r["counts"]["intersection"] for r in results)
    return dict(
        E_status=state["status"],
        E_seen=len(origins),
        E_final=state["final_snapshot_id"],
        C_frames=len(results),
        C_common=common,
        C_depth_mae=sum(r["absolute_error_sum_m"] for r in results) / common
        if common
        else None,
        max_camera_matrix_error=max_pose_error,
        targets=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--source", type=Path)
    a = p.parse_args()
    data = summarize(a.run)
    if a.source:
        data["peers"] = peers(a.source, a.run)
    write(a.out, data)
