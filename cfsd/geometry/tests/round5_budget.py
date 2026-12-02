"""Pace a prefix of immutable B deliveries on one CPU worker; evaluate only after publication."""

import argparse
import json
from pathlib import Path
import resource
import time
import numpy as np
from PIL import Image
from cfsd.geometry.cloud import project
from cfsd.geometry.inputs import K_edge, read, write
from cfsd.geometry.session import apply, digest


def bench(feed, output, count, packed, samples, points):
    output.mkdir(parents=True)
    origin = time.monotonic()
    with (output / "bench.jsonl").open("w") as log:
        for seq in range(count):
            # Measured from the nominal 10 Hz batch arrival. The producer is already on disk.
            arrival = origin + seq * 0.1
            before = time.monotonic()
            if before < arrival:
                time.sleep(arrival - before)
            ready = time.monotonic()
            packet = feed / f"chunk-{seq:06d}" / "packet.json"
            ack = apply(
                output,
                packet,
                voxel=0.025,
                samples=samples,
                points=points,
                packed=packed,
            )
            finish = time.monotonic()
            ack.update(
                queue_wait_ms=max(0.0, ready - arrival) * 1000,
                consumer_idle_ms=(ready - before) * 1000,
                deadline_ms=100,
                arrival_to_ack_ms=(finish - arrival) * 1000,
                child_peak_rss_kib=resource.getrusage(
                    resource.RUSAGE_CHILDREN
                ).ru_maxrss,
            )
            log.write(json.dumps(ack) + "\n")
            log.flush()


def evaluate(session, truth):
    events = [json.loads(x) for x in (session / "bench.jsonl").read_text().splitlines()]
    ref = read(truth / "reference.json")
    refs = {int(f["frame_id"].rsplit("-", 1)[-1]): f for f in ref["frames"]}
    rows = []
    for entry in read(session / "web/index.json")["snapshots"]:
        name = entry["path"]
        seq = int(name[1:])
        f = refs[seq]
        src = session / "build" / name
        m = read(src / "source.json")
        c2local = np.linalg.inv(m["T_source_world_local"]) @ f["T_source_world_camera"]
        cam = dict(
            K=K_edge(f["K"], ref["pixel_center"]),
            T_world_camera=c2local,
            image_width=f["image_width"],
            image_height=f["image_height"],
        )
        with np.load(src / "bundle/static.npz") as d:
            _, v, u, z = project(d["xyz"], cam)
        with Image.open(truth / f["depth_path"]) as im:
            reference = np.array(im) * 0.001
        actual = reference[v, u]
        error = abs(actual[actual > 0] - z[actual > 0])
        rows.append(
            dict(
                snapshot=name,
                cutoff_ns=entry["observation_cutoff_ns"],
                eval_stamp=f["timestamp_ns"],
                observed=len(z),
                unknown_fraction=1 - len(z) / reference.size,
                paired=len(error),
                mae_m=float(error.mean()) if len(error) else None,
                p95_m=float(np.percentile(error, 95)) if len(error) else None,
                depth_sha256=digest(truth / f["depth_path"]),
                spz_sha256=digest(session / "web" / name / "static.spz"),
            )
        )
    sums = {
        k: sum(e[k] for e in events)
        for k in (
            "fusion_ms",
            "decode_backproject_ms",
            "build_export_ms",
            "wall_ms",
            "discarded_samples",
            "evicted_voxels",
            "sampled",
            "consumer_idle_ms",
        )
    }
    return dict(
        batches=len(events),
        **sums,
        deadline_misses=sum(e["arrival_to_ack_ms"] > 100 for e in events),
        p95_service_ms=float(np.percentile([e["wall_ms"] for e in events], 95)),
        p95_queue_wait_ms=float(
            np.percentile([e["queue_wait_ms"] for e in events], 95)
        ),
        last_latency_ms=events[-1]["arrival_to_ack_ms"],
        peak_rss_kib=max(e["peak_rss_kib"] for e in events),
        child_peak_rss_kib=max(e["child_peak_rss_kib"] for e in events),
        static_points=events[-1]["static_points"],
        heldout=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feed", type=Path)
    p.add_argument("session", type=Path)
    p.add_argument("count", type=int)
    p.add_argument("--packed", action="store_true")
    p.add_argument("--samples", type=int, default=10000)
    p.add_argument("--points", type=int, default=30000)
    p.add_argument("--evaluation", type=Path)
    a = p.parse_args()
    bench(a.feed, a.session, a.count, a.packed, a.samples, a.points)
    if a.evaluation:
        write(a.session / "scores.json", evaluate(a.session, a.evaluation))
