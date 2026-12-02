"""Independently join B's published 1x sender/receiver logs and browser trial results."""

import argparse
import json
from pathlib import Path

import numpy as np

from .d_export import digest
from .frames import read_json, write_json


def audit(logs, output):
    result = {}
    published = read_json(logs / "transport-default.json")
    for scene in ("az3", "sim"):
        locks = []
        trials = {}
        for delay in ("0", "2000"):
            files = [
                logs / f"{scene}-{delay}-{kind}.jsonl" for kind in ("sends", "receipts")
            ]
            sends, receipts = (
                [json.loads(line) for line in f.read_text().splitlines()] for f in files
            )
            expected = published[scene][delay]
            if [digest(f) for f in files] != [
                expected["sends_sha256"],
                expected["receipt_sha256"],
            ]:
                raise ValueError("telemetry hashes do not match B")
            latencies = []
            ids = []
            for i, (s, r) in enumerate(zip(sends, receipts, strict=True)):
                if (
                    not all(s[k] == r[k] for k in s)
                    or r["delivery_sequence"] != i
                    or s["send_sequence"] != i
                ):
                    raise ValueError("reordered or mismatched sender/receiver entry")
                ids.append(
                    (r["source_frame_ids"], r["capture_ready_ns"], r["chunk_sha256"])
                )
                latencies.append(
                    (int(r["received_monotonic_ns"]) - int(s["sent_monotonic_ns"]))
                    / 1e6
                )
            locks.append(ids)
            trials[delay] = {
                "rows": len(ids),
                "p50_ms": float(np.median(latencies)),
                "p95_ms": float(np.percentile(latencies, 95)),
                "last": ids[-1],
                "receipt_sha": digest(files[1]),
                "sends_sha": digest(files[0]),
            }
        if locks[0] != locks[1]:
            raise ValueError("delay changed payload, cutoff or exposure order")
        result[scene] = trials
    result["browser"] = {}
    for name in ("default", "quiet"):
        rows = read_json(logs / f"transport-{name}.json")["browser"]
        trials = {}
        for trial, r in rows.items():
            if r["status"] != "passed":
                trials[trial] = {"error": r["error"]}
                continue
            final = r["last_automatic_paint"]
            if (
                final["cutoff_ns"] != result["az3"]["0"]["last"][1]
                or final["frame_ids"] != result["az3"]["0"]["last"][0]
            ):
                raise ValueError("browser cutoff differs from last observed exposure")
            trials[trial] = {
                "wall_ms": final["replay_start_to_paint_ms"],
                "pixels": final["pixel_changes"],
                "final_geometry_sha": r["final_spz_sha256"],
                "rgba_sha": r["final_rgba_sha256"],
            }
        result["browser"][name] = trials
    write_json(output, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("logs", "output"):
        p.add_argument(k, type=Path)
    audit(**vars(p.parse_args()))
