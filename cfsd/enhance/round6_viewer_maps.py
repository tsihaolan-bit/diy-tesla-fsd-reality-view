"""Run E's published field replay unchanged and on identical packets at the R5 budget."""

import argparse
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from cfsd.geometry.session import apply
from cfsd.viewer.tests import road_session

from .d_export import digest
from .frames import read_json, write_json


def run(root, output, profile):
    output.mkdir(parents=True, exist_ok=False)
    events = []

    def measure(out, path, **opts):
        packet = read_json(path)
        ids = [f["frame_id"] for f in packet["frames"]]
        if profile == "r5":
            opts = {"voxel": 0.055, "samples": 16000, "points": 65000, "packed": True}
        start = perf_counter()
        e = apply(out, path, **opts)
        events.append(
            {
                "packet_sha": digest(path),
                "source_sha": digest(path),
                "ids": ids,
                "sequence": e["sequence"],
                "cutoff_ns": e["cutoff_ns"],
                "snapshot": e["snapshot"],
                "wall_s": perf_counter() - start,
                "fusion_ms": e["fusion_ms"],
                "export_ms": e["build_export_ms"],
                "params": opts,
            }
        )

    with patch.object(road_session, "apply", measure):
        road_session.replay(root / "rig", output / "session")
    write_json(output / "events.json", events)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "output"):
        p.add_argument(arg, type=Path)
    p.add_argument("profile", choices=("r5", "e6"))
    run(**vars(p.parse_args()))
