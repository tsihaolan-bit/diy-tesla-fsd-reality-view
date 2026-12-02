"""Replay the original A 40k-voxel budget on a fixed feed, pacing releases at recorded intervals."""

import argparse
from bisect import bisect_left
import json
from pathlib import Path
import resource
import time
from contextlib import nullcontext
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import apply


def run(feed, out, mode):
    receipts = [
        json.loads(l) for l in (feed / "receipts.jsonl").read_text().splitlines()
    ]
    clock0 = int(receipts[0]["received_monotonic_ns"])
    if mode == "warm":
        from cfsd.geometry.export_worker import worker

        context = worker()
    else:
        context = nullcontext()
    events = []
    arrivals = []
    finishes = []
    # Use the same measured B inter-arrival pattern for every consumer; no sender/browser on this path.
    with context as exporter:
        start = time.monotonic_ns()
        for r in receipts:
            arrival = start + int(r["received_monotonic_ns"]) - clock0
            delay = (arrival - time.monotonic_ns()) * 1e-9
            if delay > 0:
                time.sleep(delay)
            before = time.monotonic_ns()
            meta = feed / r["path"]
            packet = meta.parent / read(meta)["d_geometry_packet"]
            kw = dict(voxel=0.08, samples=12000, points=40000, packed=mode != "legacy")
            if exporter is not None:
                kw["exporter"] = exporter
            ack = apply(out, packet, **kw)
            after = time.monotonic_ns()
            arrivals.append(arrival)
            finishes.append(after)
            events.append(
                dict(
                    sequence=ack["sequence"],
                    cutoff_ns=ack["cutoff_ns"],
                    arrival_ns=str(arrival),
                    started_ns=str(before),
                    end_ns=str(after),
                    wall_ms=ack["wall_ms"],
                    fusion_ms=ack["fusion_ms"],
                    build_export_ms=ack["build_export_ms"],
                )
            )
    return dict(
        mode=mode,
        source_sha=read(feed / "complete.json")["source_index_sha256"],
        batches=len(events),
        parent_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        export_child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        final_ms=(finishes[-1] - start) / 1e6,
        drain_ms=(finishes[-1] - arrivals[-1]) / 1e6,
        peak_unacked=max(
            i + 1 - bisect_left(finishes, a) for i, a in enumerate(arrivals)
        ),
        events=events,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feed", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("mode", choices=["legacy", "packed", "warm"])
    p.add_argument("report", type=Path)
    a = p.parse_args()
    write(a.report, run(a.feed, a.out, a.mode))
