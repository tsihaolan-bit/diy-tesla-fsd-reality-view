"""Feed only released B packets to pinned D and record each same-host completion."""

import argparse
import json
from pathlib import Path
import time

from cfsd.geometry.session import apply, digest


def consume(feed, output, telemetry):
    count, offset = 0, 0
    end = time.monotonic() + 135
    with telemetry.open("x", buffering=1, encoding="utf-8") as events:
        while time.monotonic() < end:
            log = feed / "receipts.jsonl"
            if log.is_file():
                with log.open("rb") as rows:
                    rows.seek(offset)
                    for line in rows:
                        if not line.endswith(b"\n"):
                            break
                        received = json.loads(line)
                        assert received["delivery_sequence"] == count
                        path = feed / received["path"]
                        assert digest(path) == received["chunk_sha256"]
                        chunk = json.loads(path.read_bytes())
                        packet = path.parent / chunk["d_geometry_packet"]
                        assert digest(packet) == chunk["assets_sha256"][packet.name]
                        before = time.monotonic_ns()
                        result = apply(output, packet, voxel=.075, samples=7000, points=48000, packed=True)
                        assert result["sequence"] == count
                        print(json.dumps({"cutoff_ns": received["capture_ready_ns"],
                                          "frame_ids": received["source_frame_ids"],
                                          "started_ns": str(before), "completed_ns": str(time.monotonic_ns()),
                                          "d": result}), file=events)
                        count += 1
                        offset += len(line)
                if (feed / "complete.json").is_file() and count == json.loads(
                        (feed / "complete.json").read_bytes())["delivery_count"]:
                    return
            time.sleep(.006)
    raise TimeoutError("D did not drain the sensor feed within 135 s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feed", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("telemetry", type=Path)
    consume(**vars(p.parse_args()))
