"""Verify matched arrivals and the final geometry at both synthetic transport delays."""

import argparse
import json
from pathlib import Path

from .d_export import digest
from .frames import read_json, write_json


def verify(root, output):
    trials = {}
    expected = read_json(root / "sim-source.json")
    locks = []
    for delay in ("0", "2000"):
        run = root / ("sim-d6-" + delay)
        feed = run / "feed"
        rows = [
            json.loads(s) for s in (feed / "receipts.jsonl").read_text().splitlines()
        ]
        acks = [
            json.loads(s) for s in (run / "live/ack.jsonl").read_text().splitlines()
        ]
        locks.append(
            [
                (r["chunk_sha256"], r["source_frame_ids"], r["capture_ready_ns"])
                for r in rows
            ]
        )
        for i, (r, e) in enumerate(zip(rows, acks, strict=True)):
            if (
                i != e["sequence"]
                or r["delivery_sequence"] != i
                or r["capture_ready_ns"] != e["cutoff_ns"]
                or r["source_frame_ids"] != e["source_frame_ids"]
            ):
                raise ValueError("synthetic observation and geometry cutoff differ")
        meta = read_json(feed / "complete.json")
        if (
            meta["source_index_sha256"] != expected["mapping_index_sha256"]
            or len(acks) != expected["slots"]
        ):
            raise ValueError("wrong synthetic sequence")
        last = acks[-1]
        spz = run / "live/web" / last["snapshot"]["path"] / "static.spz"
        wall = (
            int(last["completed_monotonic_ns"])
            - int(read_json(feed / "feed.json")["replay_start_monotonic_ns"])
        ) / 1e9
        trials[delay] = {
            "batches": len(acks),
            "source_index": meta["source_index_sha256"],
            "snapshot": last["snapshot"],
            "final_geometry_wall_s": wall,
            "spz_sha": digest(spz),
            "receipts_sha": digest(feed / "receipts.jsonl"),
        }
    if locks[0] != locks[1] or trials["0"]["spz_sha"] != trials["2000"]["spz_sha"]:
        raise ValueError("transport delay changed capture or geometry")
    write_json(output, {"source": expected, "trials": trials})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "output"):
        parser.add_argument(k, type=Path)
    verify(**vars(parser.parse_args()))
