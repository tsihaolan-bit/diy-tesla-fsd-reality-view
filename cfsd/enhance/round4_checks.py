"""Verify D's separately published geometry and local model preflight/fallback evidence."""

import argparse
from pathlib import Path
import json
import subprocess
import sys

from .d_export import digest
from .frames import read_json, write_json
from .run import run


def verify(work):
    common = []
    independent = work / "dual-0.12/session/build"
    published = work / "published/build"
    shadows = {
        s["snapshot_id"]: s["path"]
        for s in read_json(independent / "index.json")["snapshots"]
    }
    for entry in read_json(published / "index.json")["snapshots"]:
        sid = entry["snapshot_id"]
        if sid not in shadows:
            continue
        keys = ["static.ply"] + [
            f"views/{kind}/{name}"
            for kind in ("follow", "side", "bev")
            for name in ("rgb.png", "depth.npy", "support.png")
        ]
        hashes = {k: digest(published / entry["path"] / k) for k in keys}
        if any(digest(independent / shadows[sid] / k) != v for k, v in hashes.items()):
            raise ValueError(
                "independent reconstruction differs from official D product"
            )
        common.append(dict(snapshot=sid, files=hashes))
    if len(common) != 5:
        raise ValueError("expected five shared cutoffs")
    preflight = {}
    # Sequence path is genuine and exists; checkpoints intentionally absent.
    seq = work / "model-sequence.json"
    write_json(seq, dict(frames=["official-mock/s00000/follow/geometry.json"]))
    run(seq, work / "model-baseline", mode="off")
    for mode in ("nf", "difix"):
        cmd = [
            sys.executable,
            "-B",
            "-m",
            "cfsd.enhance.laptop_v2",
            str(seq),
            str(work / f"device-{mode}"),
            "--mode",
            mode,
            "--weights",
            str(work / "absent.weights"),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        preflight[mode] = json.loads(proc.stdout)
        if (
            proc.returncode != 2
            or preflight[mode]["status"] != "failed"
            or (work / f"device-{mode}").exists()
        ):
            raise ValueError(
                "CPU-only missing-weight preflight failed to decline inference"
            )
    write_json(
        work / "crosscheck.json",
        dict(
            shared_snapshots=common,
            model_preflight=preflight,
            dual_archive_sha256=digest(
                work / "D-published/reports/DIY-D/round4/dual-30.zip"
            ),
            indoor_spz_sha256=digest(work / "redwood-live/web/s00003/static.spz"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    verify(p.parse_args().work)
