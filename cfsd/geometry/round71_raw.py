"""Replay only the verified B CAM02 packets with reviewed current-vehicle masks."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .export_worker import worker
from .session import apply
from .round7_rig import OBSERVED, digest, put
from .vehicle_track import raw09_vehicle


def run(feed, observed, out):
    if digest(observed / "SHA256SUMS") != OBSERVED:
        raise ValueError("expected fixed R6 observed index")
    index = dict(
        line.split("  ", 1)[::-1]
        for line in (observed / "SHA256SUMS").read_text().splitlines()
    )
    by_id = {
        f["frame_id"]: f
        for f in json.loads((observed / "capture.json").read_text())["frames"]
    }
    lines = (feed / "receipts.jsonl").read_text().splitlines()
    if len(lines) != 41 or len(by_id) != 41:
        raise ValueError("expected 41 CAM02 observations")
    out.mkdir(parents=True, exist_ok=False)
    with worker() as exporter, TemporaryDirectory(dir=out) as tmp:
        for seq, line in enumerate(lines):
            r = json.loads(line)
            path = feed / r["path"]
            if digest(path) != r["chunk_sha256"]:
                raise ValueError("changed B chunk")
            chunk = json.loads(path.read_text())
            packet_path = path.parent / chunk["d_geometry_packet"]
            if digest(packet_path) != chunk["assets_sha256"][packet_path.name]:
                raise ValueError("changed D packet")
            packet = json.loads(packet_path.read_text())
            f = packet["frames"][0]
            row = by_id[f["frame_id"]]
            if (
                packet["sequence"] != seq
                or r["capture_ready_ns"] != chunk["capture_ready_ns"]
            ):
                raise ValueError("clock/ordinal mismatch")
            stage = Path(tmp)
            for kind in ["rgb", "depth", "valid"]:
                rel = f[kind + "_path"]
                src = path.parent / rel
                canonical = row["support_path" if kind == "valid" else kind + "_path"]
                if digest(src) != index[canonical]:
                    raise ValueError("source asset mismatch")
                (stage / rel).parent.mkdir(exist_ok=True)
                shutil.copyfile(src, stage / rel)
            mask = raw09_vehicle(np.load(stage / f["depth_path"]), row["source_index"])
            mp = stage / "vehicle.png"
            Image.fromarray(mask.astype("u1") * 255).save(mp)
            packet["header"]["vehicle_layers"] = "measured_current_v1"
            packet["header"]["snapshot_id"] += "-current-vehicle"
            f["vehicle_mask"] = dict(
                path=mp.name, sha256=digest(mp), timestamp_ns=f["timestamp_ns"]
            )
            put(stage / "packet.json", packet)
            for name, n in [("fixed", 48000), ("high", 120000)]:
                apply(
                    out / name,
                    stage / "packet.json",
                    voxel=0.075,
                    samples=7000,
                    points=n,
                    packed=True,
                    checkpoint_every=20,
                    available_at_ns=r["capture_ready_ns"],
                    exporter=exporter,
                )
    for name in ["fixed", "high"]:
        p = out / name / "build/s00040/bundle/static.npz"
        with np.load(p) as a:
            print(
                name,
                hashlib.sha256(
                    b"".join(a[k].tobytes() for k in ("xyz", "rgb", "w", "sigma"))
                ).hexdigest(),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("feed", "observed", "out"):
        p.add_argument(key, type=Path)
    run(**vars(p.parse_args()))
