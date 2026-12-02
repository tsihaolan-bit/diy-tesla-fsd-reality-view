"""Compare paired runs and hash every published geometry, confidence mask and depth plane."""

import argparse
from pathlib import Path
import json
import hashlib
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def run(root):
    result = {}
    for label in (
        "bench-320x240-50",
        "bench-320x240-300",
        "bench-640x480-50",
        "bench-640x480-300",
        "dense",
    ):
        modes = {}
        for mode in ("baseline", "packed"):
            d = root / f"{label}-{mode}"
            data = read(d / "scores.json")
            files = {}
            for h in data["heldout"]:
                name = h["snapshot"]
                for sub in ("build", "web"):
                    for p in sorted((d / sub / name).rglob("*")):
                        if p.is_file() and p.suffix in (".spz", ".ply", ".npy", ".png"):
                            files[p.relative_to(d).as_posix()] = digest(p)
            events = [
                json.loads(l) for l in (d / "bench.jsonl").read_text().splitlines()
            ]
            data["geometry_files"] = len(files)
            data["geometry_sha256"] = hashlib.sha256(
                json.dumps(files, sort_keys=True).encode()
            ).hexdigest()
            data["first_seven_finish_ms"] = 600 + events[6]["arrival_to_ack_ms"]
            modes[mode] = data
        for field in (
            "geometry_sha256",
            "geometry_files",
            "heldout",
            "sampled",
            "discarded_samples",
            "evicted_voxels",
            "static_points",
        ):
            if modes["baseline"][field] != modes["packed"][field]:
                raise ValueError(f"mismatch in {label}: {field}")
        result[label] = modes
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    write(a.out, run(a.root))
