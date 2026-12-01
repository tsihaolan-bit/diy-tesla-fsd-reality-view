"""Publish only due sensor slots as atomic, self-contained directories on CPU."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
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
MEDIA = ("rgb_path", "depth_path", "lidar_path")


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
    for row in rows:
        stamp = int(row["timestamp_ns"])
        require(row["frame_id"] not in stamps, "Duplicate source frame ID")
        stamps[row["frame_id"]] = stamp
        sensor_times = [int_ns(row[key], key) for key in ("depth_timestamp_ns", "lidar_timestamp_ns")
                        if row.get(key) is not None]
        ready = max(stamp, *sensor_times) if sensor_times else stamp
        group = (stamp - first) // PERIOD_NS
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
        bound.append(row)
    return {"format": "diy-d-batch/1", "sequence": sequence, "header": header,
            "keyframe": keyframe, "frames": bound}


def _wait_until(deadline):
    while (remaining := deadline - time.monotonic_ns()) > 0:
        time.sleep(remaining / 1e9)


def replay(source, output, case, rate=1.0):
    source, output = Path(source).resolve(), Path(output).resolve()
    require(not output.exists() and not output.is_relative_to(source)
            and not source.is_relative_to(output), "Choose a new feed outside the private source")
    require(case in CASES and math.isfinite(rate) and rate > 0, "Invalid replay case or rate")
    capture, calibration, first, slots, asset_index = _input(source)
    primary = calibration["camera_order"][0]
    schedule = sorted(_schedule(slots, first, primary, case), key=lambda item: item[0])
    available = {slot.sequence for _, slot, frames, _ in schedule if any(row.get("depth_path") for row in frames)}
    geometry_sequences = {slot: sequence for sequence, slot in enumerate(sorted(available))}
    header, local_from_source = _d_header(capture, calibration, first, primary, slots[0].frames[0])
    output.mkdir(parents=True)
    events_path = output / "receipts.jsonl"
    complete = 0
    with TemporaryDirectory(prefix=".replay-staging-", dir=output.parent) as tmp, \
            events_path.open("x", encoding="utf-8", buffering=1) as log:
        start = time.monotonic_ns()
        write_json(output / "feed.json", {
            "schema_version": "1.0", "case": case, "rate": rate, "primary_camera_id": primary,
            "capture_clock_domain": capture["clock_domain"], "first_capture_ns": str(first),
            "replay_start_monotonic_ns": str(start), "publish_clock_domain": "same_host_monotonic_ns",
            "publish_wall_clock_domain": "unix_epoch_ns", "receipt_log": "receipts.jsonl",
        })
        for delivery, (due, slot, frames, duplicate) in enumerate(schedule):
            deadline = start + math.ceil(due / rate)
            _wait_until(deadline)
            name = f"chunk-{delivery:06d}"
            staged = Path(tmp) / name
            staged.mkdir()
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
            segment = {**capture, "snapshot_id": f"{capture['snapshot_id']}-slot-{slot.sequence}",
                       "observation_cutoff_ns": str(slot.ready_ns), "frames": frames,
                       "view_requests": []}
            write_json(staged / "capture.json", segment)
            write_json(staged / "calibration.json", calibration)
            hashes.update({item: _sha((staged / item).read_bytes())
                           for item in ("capture.json", "calibration.json")})
            geometry = [frame for frame in frames if frame.get("depth_path")]
            packet = None
            if geometry:
                packet = "packet.json"
                keyframe = slot.sequence in {min(available), max(available), 49, 124, 136, 179, 182}
                write_json(staged / packet, _d_packet(header, local_from_source, calibration["cameras"],
                                                    geometry, hashes, geometry_sequences[slot.sequence], keyframe))
                hashes[packet] = _sha((staged / packet).read_bytes())
            write_json(staged / "chunk.json", {
                "chunk_id": f"slot-{slot.sequence:06d}", "capture_sequence": slot.sequence,
                "delivery_sequence": delivery, "duplicate": duplicate, "capture_clock_domain": capture["clock_domain"],
                "capture_ready_ns": str(slot.ready_ns), "source_frame_ids": [row["frame_id"] for row in frames],
                "primary_missing": not any(row["camera_id"] == primary for row in frames),
                "assets_sha256": hashes, "d_geometry_packet": packet,
            })
            digest = _sha((staged / "chunk.json").read_bytes())
            staged.rename(output / name)
            received, wall = time.monotonic_ns(), time.time_ns()
            log.write(json.dumps({
                "path": f"{name}/chunk.json", "chunk_sha256": digest,
                "capture_sequence": slot.sequence, "delivery_sequence": delivery,
                "capture_ready_ns": str(slot.ready_ns), "scheduled_monotonic_ns": str(deadline),
                "received_monotonic_ns": str(received), "received_wall_ns": str(wall),
            }) + "\n")
            complete += 1
        closing = max((slots[-1].sequence + 1) * PERIOD_NS, schedule[-1][0])
        if case == "pause-resume":
            closing = max(closing, (slots[-1].sequence + 1) * PERIOD_NS + 400_000_000)
        _wait_until(start + math.ceil(closing / rate))
    summary = {"case": case, "delivery_count": complete, "source_slots": len(slots), "rate": rate,
               "source_index_sha256": _sha((source / "SHA256SUMS").read_bytes()),
               "receipts_sha256": _sha(events_path.read_bytes()),
               "elapsed_monotonic_ns": str(time.monotonic_ns() - start)}
    write_json(output / "complete.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", choices=CASES, default="normal")
    parser.add_argument("--rate", type=float, default=1.)
    args = parser.parse_args()
    print(json.dumps(replay(args.input, args.output, args.case, args.rate)))


if __name__ == "__main__":
    main()
