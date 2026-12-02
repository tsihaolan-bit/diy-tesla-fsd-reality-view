"""Pace B packets on their source clock and transport them to D on a fixed-delay queue."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from queue import SimpleQueue
import resource
from threading import Lock
import time

from cfsd.geometry.session import apply


def sleep_until(ns):
    delay = (ns - time.monotonic_ns()) / 1e9
    if delay > 0:
        time.sleep(delay)


def read_plan(root):
    packets = sorted(root.glob("[0-9][0-9][0-9][0-9][0-9]/packet.json"))
    if not 1 <= len(packets) <= 400:
        raise ValueError("Expected 1–400 bounded packets")
    plan = []
    for sequence, path in enumerate(packets):
        packet = json.loads(path.read_text())
        if packet["sequence"] != sequence:
            raise ValueError("Packets must start at sequence 0 and be contiguous")
        frames = [{"frame_id": x["frame_id"], "camera_id": x["camera_id"],
                   "captured_at_ns": x["timestamp_ns"]} for x in packet["frames"]]
        cutoff = max(max(int(x["timestamp_ns"]), int(x["depth_timestamp_ns"])) for x in packet["frames"])
        if plan and cutoff <= plan[-1][1]:
            raise ValueError("Expected increasing source time")
        plan.append((path, cutoff, frames))
    return plan


def run(packets, output, trace, delay_ms, voxel, samples, points):
    plan = read_plan(packets)
    if not 0 <= delay_ms <= 30000:
        raise ValueError("Fixed delay must be in [0, 30000] ms")
    if output.exists():
        raise ValueError("Use a new D output for each independent run")
    outgoing, received = SimpleQueue(), SimpleQueue()
    lock = Lock()
    with trace.open("x", encoding="utf-8", buffering=1) as report:
        def log(event, stamp=None, **fields):
            with lock:
                print(json.dumps({"type": event, "monotonic_ns": str(stamp or time.monotonic_ns()),
                                  **fields}, separators=(",", ":")), file=report)

        def send():
            start = time.monotonic_ns()
            origin = plan[0][1]
            try:
                for sequence, (path, cutoff, frames) in enumerate(plan):
                    scheduled = start + cutoff - origin
                    sleep_until(scheduled)
                    stamp = time.monotonic_ns()
                    log("sent", stamp, sequence=sequence, cutoff_ns=str(cutoff), frames=frames,
                        scheduled_ns=str(scheduled))
                    outgoing.put((sequence, path, cutoff, stamp))
            finally:
                outgoing.put(None)

        def transport():
            try:
                while (item := outgoing.get()) is not None:
                    sequence, path, cutoff, sent = item
                    sleep_until(sent + delay_ms * 1_000_000)
                    stamp = time.monotonic_ns()
                    log("received", stamp, sequence=sequence, cutoff_ns=str(cutoff))
                    received.put((sequence, path, cutoff))
            finally:
                received.put(None)

        log("link", delay_ms=delay_ms, rate=1, packet_count=len(plan))
        with ThreadPoolExecutor(max_workers=2) as pool:
            producer = pool.submit(send)
            adapter = pool.submit(transport)
            while (item := received.get()) is not None:
                sequence, path, cutoff = item
                log("D_apply", sequence=sequence, cutoff_ns=str(cutoff))
                result = apply(output, path, voxel=voxel, samples=samples, points=points)
                log("D_written", sequence=sequence, cutoff_ns=str(cutoff), snapshot=result["snapshot"],
                    static_points=result["static_points"], d_fusion_ms=result["fusion_ms"],
                    discarded_samples=result["discarded_samples"], evicted_voxels=result["evicted_voxels"])
            producer.result()
            adapter.result()
        log("done", peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("packets", "output", "trace"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--delay-ms", type=int, required=True)
    parser.add_argument("--voxel", type=float, default=.12)
    parser.add_argument("--samples", type=int, default=400000)
    parser.add_argument("--points", type=int, default=150000)
    run(**vars(parser.parse_args()))
