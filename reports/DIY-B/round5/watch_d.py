"""Pass only verified, readable B arrivals to the pinned D live session."""

import argparse
import hashlib
import json
from pathlib import Path
import resource
import time

from cfsd.geometry.session import apply


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(feed, output, event_path):
    offset = 0
    applied = 0
    end = time.monotonic() + 120
    with event_path.open("x", buffering=1, encoding="utf-8") as log:
        while time.monotonic() < end:
            receipt_log = feed / "receipts.jsonl"
            if receipt_log.exists():
                with receipt_log.open(encoding="utf-8") as receipt_stream:
                    receipt_stream.seek(offset)
                    while line := receipt_stream.readline():
                        received = json.loads(line)
                        now = time.monotonic_ns()
                        assert int(received["planned_arrival_monotonic_ns"]) <= int(received["received_monotonic_ns"]) <= now
                        manifest = feed / received["path"]
                        assert digest(manifest) == received["chunk_sha256"]
                        bundle = json.loads(manifest.read_bytes())
                        assert bundle["d_geometry_packet"] and received["delivery_sequence"] == applied
                        for name, sha in bundle["assets_sha256"].items():
                            assert digest(manifest.parent / name) == sha
                        packet = manifest.parent / bundle["d_geometry_packet"]
                        begin = time.monotonic_ns()
                        result = apply(output, packet, voxel=.075, samples=7000, points=48000)
                        finished = time.monotonic_ns()
                        assert result["sequence"] == applied
                        record = {
                            "source_frame_ids": bundle["source_frame_ids"], "capture_ready_ns": bundle["capture_ready_ns"],
                            "capture_sequence": bundle["capture_sequence"], "read_monotonic_ns": str(now),
                            "d_apply_start_monotonic_ns": str(begin), "d_applied_monotonic_ns": str(finished),
                            "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                            "d": result,
                        }
                        print(json.dumps(record), file=log, flush=True)
                        applied += 1
                    offset = receipt_stream.tell()
            if (feed / "complete.json").is_file() and applied == json.loads(
                    (feed / "complete.json").read_bytes())["delivery_count"]:
                return
            time.sleep(.005)
    raise TimeoutError("Timed feed did not complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("event_path", type=Path)
    run(**vars(parser.parse_args()))
