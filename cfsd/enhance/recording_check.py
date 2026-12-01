"""Prove that the captured exposure ledger, D rebuild, and delivered C products match."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import asset, read_json, write_json


def check(capture, build, rebuild, package, output):
    recording = read_json(capture/"recording.json")
    hashes = digest(capture/"SHA256SUMS")
    for line in (capture/"SHA256SUMS").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        assert digest(asset(capture,name.strip())) == expected
    ledger = {f["frame_id"]: f for f in read_json(capture/"capture.json")["frames"]}
    groups = read_json(build/"trajectory.json")["groups"]
    seq = [f for g in groups for f in g["observations"]]
    assert Counter(f["frame_id"] for f in seq) == Counter(list(ledger))
    for f in seq:
        assert all(f[k] == ledger[f["frame_id"]][k] for k in ("camera_id","timestamp_ns"))
    pk = read_json(package/"index.json")
    inputs = pk["input_files_sha256"]
    mismatches = [name for name, sha in inputs.items() if digest(asset(rebuild,name)) != sha]
    originals, missing = [], []
    for r in read_json(build/"index.json")["snapshots"]:
        folder = build/r["path"]
        src = read_json(folder/"source.json")
        for f in src["originals"]:
            if not f["available"]:
                missing.append([r["path"], f["camera_id"]])
                continue
            actual = asset(folder, f["path"])
            b = asset(capture, ledger[f["frame_id"]]["rgb_path"])
            with Image.open(actual) as dimage, Image.open(b) as bimage:
                np.testing.assert_array_equal(np.array(dimage.convert("RGB")),np.array(bimage.convert("RGB")))
            originals.append(dict(frame_id=f["frame_id"], d_sha256=digest(actual), b_sha256=digest(b)))
    report = dict(recording=recording, b_checksums_sha256=hashes, exposure_count=len(seq),
                  slots=len(groups), sync=read_json(build/"trajectory.json")["sync"],
                  snapshots=[r["path"] for r in read_json(build/"index.json")["snapshots"]],
                  missing_originals=missing, checked_originals=originals, rebuild_input_files=len(inputs),
                  rebuild_mismatches=mismatches, c_build_sha256=pk["build_sha256"],
                  c_package_index_sha256=digest(package/"index.json"))
    write_json(output,report)
    if mismatches:
        raise ValueError(f"{len(mismatches)} D rebuild inputs differ; inspect output")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("capture","build","rebuild","package","output"):
        p.add_argument(k,type=Path)
    check(**vars(p.parse_args()))
