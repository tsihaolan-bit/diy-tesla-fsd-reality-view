"""Consume B's live receipt log; scan only arrived chunks, with bounded reordering."""

import argparse
from contextlib import nullcontext
from .export_worker import worker
import json
from pathlib import Path
import time
from .inputs import check, ns, read, resource, write
from .session import apply, digest


def follow(
    feed,
    out,
    *,
    voxel=0.12,
    samples=400000,
    points=150000,
    window=32,
    packed=False,
    exporter=None,
    source_ready=False,
    checkpoint_every=0,
):
    check(window > 0, "invalid reorder window")
    pending = {}
    offset = count = duplicates = peak = deferred = 0
    first_ms = None
    out.mkdir(parents=True, exist_ok=True)
    latest = out / "latest/batch.json"
    expected = read(latest)["sequence"] + 1 if latest.exists() else 0
    journal = feed / "receipts.jsonl"

    def deliver(packet, receipt):
        nonlocal expected, duplicates, first_ms
        started = time.monotonic_ns()
        result = apply(
            out,
            packet,
            voxel=voxel,
            samples=samples,
            points=points,
            packed=packed,
            exporter=exporter,
            checkpoint_every=checkpoint_every,
            available_at_ns=receipt["capture_ready_ns"] if source_ready else None,
        )
        result.update(
            started_monotonic_ns=str(started),
            completed_monotonic_ns=str(time.monotonic_ns()),
            received_monotonic_ns=receipt.get("received_monotonic_ns"),
            source_frame_ids=receipt.get("source_frame_ids"),
        )
        seq = result["sequence"]
        if seq < expected:
            duplicates += 1
            return
        expected += 1
        if result.get("snapshot") and first_ms is None:
            first_ms = (
                time.monotonic_ns()
                - ns(read(feed / "feed.json")["replay_start_monotonic_ns"])
            ) / 1e6
        with (out / "ack.jsonl").open("a") as log:
            log.write(json.dumps(result) + "\n")

    while True:
        if journal.exists():
            with journal.open("rb") as log:
                log.seek(offset)
                for line in log:
                    if not line.endswith(b"\n"):
                        break
                    receipt = json.loads(line)
                    check(
                        receipt["delivery_sequence"] == count,
                        "receipt ordinal mismatch",
                    )
                    manifest = resource(feed, receipt["path"])
                    check(
                        digest(manifest) == receipt["chunk_sha256"],
                        "chunk checksum mismatch",
                    )
                    chunk = read(manifest)
                    name = chunk["d_geometry_packet"]
                    if name:
                        path = resource(manifest.parent, name)
                        check(
                            digest(path) == chunk["assets_sha256"][name],
                            "packet mismatch",
                        )
                        packet = read(path)
                        if source_ready:
                            check(
                                ns(receipt["capture_ready_ns"])
                                == ns(chunk["capture_ready_ns"])
                                and packet["header"]["clock_domain"]
                                == chunk["capture_clock_domain"],
                                "receipt availability differs from bound chunk or clock",
                            )
                        seq = packet["sequence"]
                        if seq > expected:
                            check(
                                len(pending) < window or seq in pending,
                                "reorder window full; retain feed for retry with larger window",
                            )
                            if seq in pending:
                                check(
                                    digest(path) == digest(pending[seq][0])
                                    and (
                                        not source_ready
                                        or receipt["capture_ready_ns"]
                                        == pending[seq][1]["capture_ready_ns"]
                                    ),
                                    "conflicting queued packet",
                                )
                            pending[seq] = (path, receipt)
                            deferred += 1
                            peak = max(peak, len(pending))
                        else:
                            deliver(path, receipt)
                            while expected in pending:
                                deliver(*pending.pop(expected))
                    count += 1
                    offset += len(line)
        if (feed / "complete.json").exists() and count == read(feed / "complete.json")[
            "delivery_count"
        ]:
            check(not pending, "feed ended before missing batch")
            break
        time.sleep(0.01)
    result = dict(
        deliveries=count,
        accepted_total=expected,
        duplicates=duplicates,
        deferred=deferred,
        peak_pending=peak,
        window=window,
        feed_start_to_first_ready_ms=first_ms,
        source=read(feed / "complete.json"),
    )
    write(out / "feed-result.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("feed", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--voxel", type=float, default=0.12)
    p.add_argument("--samples", type=int, default=400000)
    p.add_argument("--points", type=int, default=150000)
    p.add_argument("--packed", action="store_true")
    p.add_argument("--window", type=int, default=32)
    p.add_argument("--warm-export", action="store_true")
    p.add_argument(
        "--source-ready",
        action="store_true",
        help="bind geometry cutoff to B sensor availability including odometry",
    )
    p.add_argument("--checkpoint-every", type=int, default=0)
    args = vars(p.parse_args())
    with worker() if args.pop("warm_export") else nullcontext() as exporter:
        print(json.dumps(follow(**args, exporter=exporter)))
