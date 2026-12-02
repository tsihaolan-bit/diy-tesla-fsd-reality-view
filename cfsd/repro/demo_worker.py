"""Feed one observable, bounded D session from an archived B observation rig."""

import argparse
from contextlib import nullcontext
import hashlib
from inspect import signature
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

# A launches this script with D's pinned checkout as the child working directory.
sys.path.insert(0, str(Path.cwd()))
from cfsd.geometry.packets import packets
from cfsd.geometry.session import apply

QUEUE_LIMIT = 12


def emit(event, **fields):
    print(json.dumps({"event": event, "host_ns": str(time.monotonic_ns()), **fields}), flush=True)


def native_chunks(args, producer):
    receipts = args.inbox / "receipts.jsonl"

    while not receipts.is_file():
        if producer.poll() is not None:
            raise ValueError("Receiver ended before publishing the receipt log")
        time.sleep(.02)
    with receipts.open() as stream:
        while True:
            position = stream.tell()
            line = stream.readline()
            if line.endswith("\n"):
                yield json.loads(line)
            elif producer.poll() is not None:
                if line or producer.returncode:
                    raise ValueError(f"Receiver ended with incomplete input or exit {producer.returncode}")
                break
            else:
                stream.seek(position)
                time.sleep(.02)


def run_native(args):
    cmd = [sys.executable, "-B", "-m", "cfsd.sensors.timed_replay", "--input", str(args.capture),
           "--output", str(args.inbox), "--case", args.fault,
           "--rate", "1" if args.pace == "source" else "1000000"]
    if args.delay_ms is not None:
        cmd += ["--one-way-delay-ms", str(args.delay_ms)]
    with args.inbox.with_name("b_feed.log").open("wb") as log, subprocess.Popen(
        cmd, cwd=args.b_checkout, stdout=log, stderr=subprocess.STDOUT,
    ) as producer:
        try:
            emit("producer_started", argv=cmd, log="b_feed.log")
            if args.warm_export:
                from cfsd.geometry.export_worker import worker
                exporter = worker()
            else:
                exporter = nullcontext()
            with exporter as export:
                consume_native(args, producer, export)
        finally:
            if producer.poll() is None:
                producer.terminate()


def consume_native(args, producer, exporter=None):
    out_of_order = {}
    expected = duplicates = delivered = 0
    supports_readiness = "available_at_ns" in signature(apply).parameters

    def apply_one(item):
        path, seq, received, ready = item
        options = {"available_at_ns": ready} if supports_readiness else {}
        if exporter is not None:
            options["exporter"] = exporter
        reply = apply(args.session, path, voxel=args.voxel, samples=args.samples, points=args.points, **options)
        if reply.get("sequence") != seq:
            raise ValueError(f"D returned a different sequence: {reply}")
        if seq < expected:
            if reply.get("status") != "duplicate":
                raise ValueError(f"D did not reject duplicate input: {reply}")
            emit("duplicate", sequence=seq)
        else:
            if "wall_ms" not in reply:
                raise ValueError(f"D did not publish the expected sequence: {reply}")
            emit("applied", **reply, packet_arrival_ns=received)

    for receipt in native_chunks(args, producer):
        source = (args.inbox / receipt["path"]).resolve()
        if not source.is_relative_to(args.inbox.resolve()):
            raise ValueError("B receipt points outside its feed")
        raw = source.read_bytes()
        if hashlib.sha256(raw).hexdigest() != receipt["chunk_sha256"]:
            raise ValueError("B chunk receipt hash mismatch")
        chunk = json.loads(raw)
        received = receipt["received_monotonic_ns"]
        emit("arrival", sequence=receipt["delivery_sequence"],
             observation_cutoff_ns=receipt["capture_ready_ns"], arrival_ns=received,
             scheduled_host_ns=receipt["scheduled_monotonic_ns"], queued=len(out_of_order) + 1,
             source_frame_ids=chunk["source_frame_ids"], primary_missing=chunk["primary_missing"],
             sent_ns=receipt.get("sent_monotonic_ns"), planned_receive_ns=receipt.get("planned_arrival_monotonic_ns"),
             duplicate=chunk["duplicate"])
        delivered += 1
        if not chunk["d_geometry_packet"]:
            continue
        path = (source.parent / chunk["d_geometry_packet"]).resolve()
        if not path.is_relative_to(source.parent):
            raise ValueError("B geometry packet points outside its chunk")
        packet = path.read_bytes()
        if hashlib.sha256(packet).hexdigest() != chunk["assets_sha256"][chunk["d_geometry_packet"]]:
            raise ValueError("B geometry packet hash mismatch")
        seq = json.loads(packet)["sequence"]
        item = path, seq, received, receipt["capture_ready_ns"]
        if seq > expected:
            if seq in out_of_order or len(out_of_order) >= QUEUE_LIMIT:
                raise ValueError("Exceeded the bounded out-of-order buffer")
            out_of_order[seq] = item
            emit("buffered_out_of_order", sequence=seq, waiting_for=expected)
            continue
        apply_one(item)
        if seq < expected:
            duplicates += 1
            continue
        expected += 1
        while expected in out_of_order:
            apply_one(out_of_order.pop(expected))
            expected += 1
    if out_of_order or not expected:
        raise ValueError("B ended with missing or empty D input")
    emit("complete", processed_batches=expected, delivered_batches=delivered,
         duplicate_deliveries=duplicates, queue_limit=QUEUE_LIMIT)


def feed(args, pending, aborted):
    try:
        source_anchor = None
        schedule_start = time.monotonic_ns()
        for path in packets(args.rig, args.inbox, args.camera):
            data = json.loads(path.read_text())
            stamp = max(int(frame[key]) for frame in data["frames"]
                        for key in ("timestamp_ns", "depth_timestamp_ns"))
            if source_anchor is None:
                source_anchor = stamp
            due = schedule_start + stamp - source_anchor if args.pace == "source" else schedule_start
            while not aborted.is_set() and due > time.monotonic_ns():
                aborted.wait(min(.05, max(0, (due - time.monotonic_ns()) / 1e9)))
            # Hold a bounded queue and admit each item only after its due wall time.
            while not aborted.is_set():
                try:
                    pending.put((path, int(data["sequence"]), stamp, due), timeout=.05)
                    break
                except queue.Full:
                    continue
            if aborted.is_set():
                return
        pending.put(None)
    except Exception as exc:
        pending.put(exc)


def run(args):
    args.inbox.mkdir()
    aborted = threading.Event()
    # Arrival is marked in the producer thread before the consumer can apply a packet.
    gate = threading.Lock()

    class ArrivalQueue(queue.Queue):
        def _put(self, item):
            if isinstance(item, tuple):
                path, seq, stamp, due = item
                arrived = time.monotonic_ns()
                with gate:
                    emit("arrival", sequence=seq, observation_cutoff_ns=str(stamp),
                         scheduled_host_ns=str(due), arrival_ns=str(arrived), queued=self._qsize() + 1)
                item = path, seq, arrived
            super()._put(item)

    pending = ArrivalQueue(QUEUE_LIMIT)
    producer = threading.Thread(target=feed, args=(args, pending, aborted), daemon=True)
    producer.start()
    processed = 0
    try:
        while (item := pending.get()) is not None:
            if isinstance(item, Exception):
                raise item
            path, seq, arrival = item
            data = apply(args.session, path, voxel=args.voxel, samples=args.samples, points=args.points)
            if data.get("sequence") != processed or data["sequence"] != seq or "wall_ms" not in data:
                raise ValueError(f"D did not accept the next packet: {data}")
            with gate:
                emit("applied", **data, packet_arrival_ns=str(arrival))
            processed += 1
        if not processed:
            raise ValueError("D session received no usable packets")
        emit("complete", processed_batches=processed, queue_limit=QUEUE_LIMIT)
    finally:
        aborted.set()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("rig", "inbox", "session"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--pace", choices=("source", "max"), required=True)
    parser.add_argument("--camera", nargs="+")
    parser.add_argument("--voxel", type=float, required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--points", type=int, required=True)
    parser.add_argument("--b-checkout", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--fault", default="normal")
    parser.add_argument("--delay-ms", type=int)
    parser.add_argument("--warm-export", action="store_true")
    args = parser.parse_args()
    (run_native if args.b_checkout else run)(args)
