"""Publish only due sensor slots as atomic, self-contained directories on CPU."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import heapq
import json
import math
from pathlib import Path
import time
from tempfile import TemporaryDirectory

import numpy as np

from .capture_sequence import PERIOD_NS
from .common import int_ns, pose, read_json, require, source_file, write_json
from .rig import FLU_FROM_RDF


CASES = ("normal", "missing-front", "pause-resume", "network-faults")
MEDIA = ("rgb_path", "depth_path", "lidar_path", "support_path")


@dataclass(frozen=True)
class Slot:
    sequence: int
    ready_ns: int
    frames: list


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _input(source):
    capture = read_json(source / "capture.json")
    calibration = read_json(source / "calibration.json")
    mounts = {name: pose(camera["T_ego_cam"], "T_ego_cam")
              for name, camera in calibration["cameras"].items()}
    rows = sorted(capture["frames"], key=lambda row: int_ns(row["timestamp_ns"], "capture time"))
    require(rows, "Capture contains no frames")
    first = int(rows[0]["timestamp_ns"])
    stamps = {}
    assets = {}
    with (source / "SHA256SUMS").open(encoding="utf-8") as index:
        for line in index:
            digest, relative = line.rstrip("\n").split("  ", 1)
            require(relative not in assets, "Duplicate source checksums")
            assets[relative] = digest
    for metadata in ("capture.json", "calibration.json"):
        require(_sha((source / metadata).read_bytes()) == assets.get(metadata),
                f"Source checksum mismatch: {metadata}")
    groups = defaultdict(list)
    grouping = capture.get("replay_grouping", "fixed_10hz")
    require(grouping in {"fixed_10hz", "individual"}, "Unknown replay grouping")
    for index, row in enumerate(rows):
        stamp = int(row["timestamp_ns"])
        require(row["frame_id"] not in stamps, "Duplicate source frame ID")
        stamps[row["frame_id"]] = stamp
        sensor_times = [int_ns(row[key], key) for key in ("depth_timestamp_ns", "lidar_timestamp_ns", "pose_timestamp_ns")
                        if row.get(key) is not None]
        ready = max(stamp, *sensor_times) if sensor_times else stamp
        group = index if grouping == "individual" else (stamp - first) // PERIOD_NS
        require(not any(peer["camera_id"] == row["camera_id"] for _, peer in groups[group]),
                f"More than one exposure per camera in 10 Hz slot {group}")
        c2w = pose(row["T_world_ego"], "T_world_ego") @ mounts[row["camera_id"]]
        if "T_source_world_camera" in row:
            require(np.allclose(row["T_source_world_camera"], c2w, atol=1e-9, rtol=0),
                    "Source camera pose does not match Rig chain")
        groups[group].append((ready, {**row, "T_source_world_camera": c2w.tolist(),
                                     "camera_origin_source_world_m": c2w[:3, 3].tolist()}))
    slots = [Slot(seq, max(stamp for stamp, _ in items), [frame for _, frame in items])
             for seq, items in sorted(groups.items())]
    return capture, calibration, first, slots, assets


def _schedule(slots, first, primary, case):
    for slot in slots:
        number, frames = slot.sequence, slot.frames
        if case == "missing-front" and 8 <= number <= 14:
            frames = [frame for frame in frames if frame["camera_id"] != primary]
        delay = 0
        if case == "pause-resume" and number >= 10:
            delay = 400_000_000
        if case == "network-faults" and number in {5, 10}:
            delay = 70_000_000 if number == 5 else 230_000_000
        due = slot.ready_ns - first + delay
        yield due, slot, frames, False
        if case == "network-faults" and number == 7:
            yield due + 160_000_000, slot, frames, True


def _d_header(capture, calibration, first, primary, first_frame):
    axes = {"flu": np.eye(4), "rdf": FLU_FROM_RDF}[calibration["world_axes"]]
    local_from_source = axes.astype(float).copy()
    first_origin = (axes @ pose(first_frame["T_world_ego"], "first ego pose"))[:3, 3]
    local_from_source[:3, 3] -= first_origin
    views = [{**view, "T_world_camera":
              (local_from_source @ pose(view["T_world_camera"], "view pose")).tolist()}
             for view in capture.get("view_requests", [])]
    header = {
        "scene_id": capture["scene_id"], "snapshot_id": capture["snapshot_id"],
        "origin_ns": str(first), "clock_domain": capture["clock_domain"],
        "world_origin_m": [0, 0, 0], "rig_translation_subtracted_m": [0, 0, 0],
        "T_source_world_local": np.linalg.inv(local_from_source).tolist(),
        "source_world_frame": capture["map_frame"], "source": capture["source"],
        "source_descriptor": capture["capture_provenance"], "front_camera_id": primary,
        "camera_directions": {name: camera["orientation"] for name, camera in calibration["cameras"].items()},
        "pixel_center": capture["pixel_center"], "views": views,
    }
    return header, local_from_source


def _d_packet(header, local_from_source, cameras, frames, hashes, sequence, keyframe):
    bound = []
    for frame in frames:
        camera = cameras[frame["camera_id"]]
        row = {key: frame[key] for key in ("frame_id", "camera_id", "K", "image_width", "image_height",
               "timestamp_ns", "depth_timestamp_ns", "depth_unit", "depth_registration", "depth_invalid_value")}
        row.update(T_we=(local_from_source @ pose(frame["T_world_ego"], "ego pose")).tolist(),
                   T_ego_camera=camera["T_ego_cam"])
        for key in ("rgb", "depth"):
            path = frame[f"{key}_path"]
            row.update({f"{key}_path": path, f"{key}_sha256": hashes[path]})
        if (support := frame.get("support_path")) is not None:
            row.update(valid_path=support, valid_sha256=hashes[support])
        bound.append(row)
    return {"format": "diy-d-batch/1", "sequence": sequence, "header": header,
            "keyframe": keyframe, "frames": bound}


def _wait_until(deadline):
    while (remaining := deadline - time.monotonic_ns()) > 0:
        time.sleep(remaining / 1e9)


def _copy_media(source, staged, frames, asset_index):
    hashes = {}
    for frame in frames:
        for key in MEDIA:
            relative = frame.get(key)
            if relative is not None and relative not in hashes:
                data = source_file(source, relative).read_bytes()
                digest = _sha(data)
                require(digest == asset_index.get(relative), f"Source checksum mismatch: {relative}")
                path = staged / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                hashes[relative] = digest
    return hashes


def _stage(source, staged, asset_index, slot, frames, capture, calibration, header, local_from_source,
           geometry_sequences, keyframes):
    staged.mkdir()
    hashes = _copy_media(source, staged, frames, asset_index)
    segment = {**capture, "snapshot_id": f"{capture['snapshot_id']}-slot-{slot.sequence}",
               "observation_cutoff_ns": str(slot.ready_ns), "frames": frames, "view_requests": []}
    write_json(staged / "capture.json", segment)
    write_json(staged / "calibration.json", calibration)
    hashes.update({item: _sha((staged / item).read_bytes()) for item in ("capture.json", "calibration.json")})
    geometry = [frame for frame in frames if frame.get("depth_path")]
    packet = None
    if geometry:
        packet = "packet.json"
        write_json(staged / packet, _d_packet(header, local_from_source, calibration["cameras"], geometry,
                                            hashes, geometry_sequences[slot.sequence], slot.sequence in keyframes))
        hashes[packet] = _sha((staged / packet).read_bytes())
    return {
        "chunk_id": f"slot-{slot.sequence:06d}", "capture_sequence": slot.sequence,
        "capture_ready_ns": str(slot.ready_ns), "capture_clock_domain": capture["clock_domain"],
        "source_frame_ids": [row["frame_id"] for row in frames],
        "primary_missing": not any(row["camera_id"] == header["front_camera_id"] for row in frames),
        "assets_sha256": hashes, "d_geometry_packet": packet,
    }


def _record(stream, row):
    stream.write(json.dumps(row) + "\n")


def _transport(schedule, root, output, sends, receipts, start, rate, delay_ns, make_chunk):
    events = iter(enumerate(schedule))
    sending = next(events, None)
    queue = []
    received_count = 0
    peak_in_flight = 0
    while sending is not None or queue:
        send_due = start + math.ceil(sending[1][0] / rate) if sending is not None else None
        if queue and (send_due is None or queue[0][0] <= max(send_due, time.monotonic_ns())):
            arrival, _, path, chunk, event = heapq.heappop(queue)
            _wait_until(arrival)
            name = f"chunk-{received_count:06d}"
            write_json(path / "chunk.json", {**chunk, "delivery_sequence": received_count})
            digest = _sha((path / "chunk.json").read_bytes())
            path.rename(output / name)
            received, wall = time.monotonic_ns(), time.time_ns()
            _record(receipts, {**event, "path": f"{name}/chunk.json", "chunk_sha256": digest,
                               "delivery_sequence": received_count, "scheduled_monotonic_ns": str(arrival),
                               "received_monotonic_ns": str(received), "received_wall_ns": str(wall),
                               "send_to_receive_ns": str(received - int(event["sent_monotonic_ns"]))})
            received_count += 1
            continue
        sequence, (_, slot, frames, duplicate) = sending
        _wait_until(send_due)
        path = root / f"send-{sequence:06d}"
        chunk = make_chunk(path, slot, frames)
        chunk["duplicate"] = duplicate
        sent = time.monotonic_ns()
        arrival = sent + delay_ns
        event = {key: chunk[key] for key in ("chunk_id", "capture_sequence", "capture_ready_ns", "source_frame_ids")}
        event.update(send_sequence=sequence, scheduled_send_monotonic_ns=str(send_due), sent_monotonic_ns=str(sent),
                     planned_arrival_monotonic_ns=str(arrival))
        _record(sends, event)
        heapq.heappush(queue, (arrival, sequence, path, chunk, event))
        peak_in_flight = max(peak_in_flight, len(queue))
        sending = next(events, None)
    return received_count, peak_in_flight


def replay(source, output, case, rate=1.0, one_way_delay_ms=0):
    source, output = Path(source).resolve(), Path(output).resolve()
    require(not output.exists() and not output.is_relative_to(source)
            and not source.is_relative_to(output), "Choose a new feed outside the private source")
    require(case in CASES and math.isfinite(rate) and rate > 0, "Invalid replay case or rate")
    require(type(one_way_delay_ms) is int and 0 <= one_way_delay_ms <= 3_600_000,
            "One-way delay must be a nonnegative integer of at most 3600000 ms")
    delay_ns = one_way_delay_ms * 1_000_000
    capture, calibration, first, slots, asset_index = _input(source)
    primary = calibration["camera_order"][0]
    schedule = sorted(_schedule(slots, first, primary, case), key=lambda item: item[0])
    available = sorted({slot.sequence for _, slot, frames, _ in schedule
                        if any(row.get("depth_path") for row in frames)})
    geometry_sequences = {slot: sequence for sequence, slot in enumerate(available)}
    keyframes = {49, 124, 136, 179, 182}
    if available:
        keyframes.update((available[0], available[-1]))
    # D's measurement origin includes a registered depth captured just before
    # the first RGB (for example a synchronizing LiDAR sweep). B still paces
    # the feed relative to the first RGB and waits for all attached sensors.
    d_origin = min(int(f[key]) for slot in slots for f in slot.frames
                   for key in ("timestamp_ns", "depth_timestamp_ns") if f.get(key) is not None)
    header, local_from_source = _d_header(capture, calibration, d_origin, primary, slots[0].frames[0])

    def make_chunk(path, slot, frames):
        return _stage(source, path, asset_index, slot, frames, capture, calibration, header, local_from_source,
                      geometry_sequences, keyframes)

    output.mkdir(parents=True)
    send_path, receipt_path = (output / name for name in ("sends.jsonl", "receipts.jsonl"))
    with TemporaryDirectory(prefix=".replay-staging-", dir=output.parent) as tmp, \
            send_path.open("x", encoding="utf-8", buffering=1) as sends, \
            receipt_path.open("x", encoding="utf-8", buffering=1) as receipts:
        start = time.monotonic_ns()
        write_json(output / "feed.json", {
            "schema_version": "1.0", "case": case, "rate": rate, "primary_camera_id": primary,
            "one_way_delay_ns": str(delay_ns), "capture_clock_domain": capture["clock_domain"],
            "first_capture_ns": str(first), "replay_start_monotonic_ns": str(start),
            "publish_clock_domain": "same_host_monotonic_ns", "publish_wall_clock_domain": "unix_epoch_ns",
            "send_log": "sends.jsonl", "receipt_log": "receipts.jsonl",
        })
        count, peak = _transport(schedule, Path(tmp), output, sends, receipts, start, rate, delay_ns, make_chunk)
        duration = int_ns(capture.get("replay_duration_ns", (slots[-1].sequence + 1) * PERIOD_NS), "replay duration")
        if case == "pause-resume":
            duration += 400_000_000
        _wait_until(start + math.ceil(max(duration, schedule[-1][0]) / rate) + delay_ns)
    summary = {"case": case, "delivery_count": count, "source_slots": len(slots), "rate": rate,
               "one_way_delay_ms": one_way_delay_ms, "peak_in_flight": peak,
               "source_index_sha256": _sha((source / "SHA256SUMS").read_bytes()),
               "sends_sha256": _sha(send_path.read_bytes()), "receipts_sha256": _sha(receipt_path.read_bytes()),
               "elapsed_monotonic_ns": str(time.monotonic_ns() - start)}
    write_json(output / "complete.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", choices=CASES, default="normal")
    parser.add_argument("--rate", type=float, default=1.)
    parser.add_argument("--one-way-delay-ms", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(replay(args.input, args.output, args.case, args.rate, args.one_way_delay_ms)))


if __name__ == "__main__":
    main()
