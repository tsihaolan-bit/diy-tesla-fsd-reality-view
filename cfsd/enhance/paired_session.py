"""Run one camera/voxel arm through D's packet and incremental session entry points."""

import argparse
from pathlib import Path
from time import perf_counter

from .frames import read_json, write_json

SLOTS = (0, 49, 100, 124, 125, 132, 179, 200, 299)


def run(rig, output, cameras, voxel):
    from cfsd.geometry.packets import packets
    from cfsd.geometry.session import apply

    output.mkdir(parents=True, exist_ok=False)
    doc = read_json(rig / "observations.json")
    if (
        doc["input_sha256"]
        != "1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad"
    ):
        raise ValueError("paired regression requires the frozen common route")
    origin = int(doc["origin_ns"])
    events = []
    start = perf_counter()
    for packet in packets(rig, output / "packets", cameras):
        p = read_json(packet)
        slot = (max(int(f["timestamp_ns"]) for f in p["frames"]) - origin) // 100000000
        p["keyframe"] = slot in SLOTS
        write_json(packet, p)
        result = apply(output / "session", packet, voxel=voxel)
        events.append(
            dict(slot=slot, frames=[f["frame_id"] for f in p["frames"]], **result)
        )
    write_json(
        output / "run.json",
        dict(
            input_sha256=doc["input_sha256"],
            voxel_m=voxel,
            cameras=cameras,
            wall_s=perf_counter() - start,
            events=events,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--cameras", nargs="+", required=True)
    p.add_argument("--voxel", type=float, required=True)
    run(**vars(p.parse_args()))
