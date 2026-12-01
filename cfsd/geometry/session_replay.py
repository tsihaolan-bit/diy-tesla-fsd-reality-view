"""Replay B's archived rig through isolated arrivals and record acknowledgement metrics."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from .packets import packets
from .session import apply


def replay(
    rig,
    out,
    cameras=None,
    seconds=None,
    voxel=0.12,
    samples=400000,
    points=150000,
    every=0,
):
    from .inputs import read, write

    out.mkdir(parents=True)
    start = time.perf_counter()
    with TemporaryDirectory() as temp, (out / "metrics.jsonl").open("w") as log:
        for path in packets(rig, Path(temp), cameras, seconds):
            packet = read(path)
            if every and packet["sequence"] % every == 0:
                packet["keyframe"] = True
                write(path, packet)
            packet["received_unix_ns"] = str(time.time_ns())
            write(path, packet)
            row = apply(out, path, voxel=voxel, samples=samples, points=points)
            row["frames"] = [f["frame_id"] for f in packet["frames"]]
            row["received_unix_ns"] = packet["received_unix_ns"]
            row["elapsed_ms"] = (time.perf_counter() - start) * 1000
            log.write(json.dumps(row) + "\n")
            log.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--cameras", nargs="+")
    p.add_argument("--seconds", type=float)
    p.add_argument("--voxel", type=float, default=0.12)
    p.add_argument("--samples", type=int, default=400000)
    p.add_argument("--points", type=int, default=150000)
    p.add_argument("--every", type=int, default=0)
    replay(**vars(p.parse_args()))
