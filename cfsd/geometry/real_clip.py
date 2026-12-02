"""Reconstruct a recorded B rig, retain its calibration per checkpoint and render aligned views."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image
from .demo import render
from .inputs import read, write
from .packets import packets
from .session import apply, digest
from .session_export import seal


def build(rig, out, mutate_after=None):
    doc = read(rig / "observations.json")
    rows = sorted(doc["observations"], key=lambda f: int(f["timestamp_ns"]))
    count = len(rows)
    if len({row["camera_id"] for row in rows}) != 1:
        raise ValueError("expected the single camera robot recording")
    out.mkdir(parents=True)
    bindings = out / "bindings"
    bindings.mkdir()
    mutated = 0
    with TemporaryDirectory(dir=out) as tmp:
        for path in packets(rig, Path(tmp)):
            packet = read(path)
            i = packet["sequence"]
            key = f"s{i:05d}"
            packet["keyframe"] = i in {round(k * (count - 1) / 6) for k in range(7)}
            if mutate_after is not None and i > mutate_after:
                for f in packet["frames"]:
                    photo = path.parent / f["rgb_path"]
                    Image.new(
                        "RGB", (f["image_width"], f["image_height"]), (11, 22, 33)
                    ).save(photo)
                    dp = path.parent / f["depth_path"]
                    if dp.suffix == ".npy":
                        np.save(dp, np.load(dp) * 0.75)
                    else:
                        with Image.open(dp) as im:
                            z = np.asarray(im)
                        Image.fromarray((z * 0.75).astype(np.uint16)).save(dp)
                    for kind, p in [("rgb", photo), ("depth", dp)]:
                        f[kind + "_sha256"] = digest(p)
                    mutated += 1
            write(path, packet)
            ack = apply(
                out / "live",
                path,
                voxel=0.055,
                samples=16000,
                points=65000,
                packed=True,
            )
            if ack["snapshot"]:
                write(bindings / (key + ".json"), packet)
    seal(out / "live", out / "scene")
    render(out / "scene", out / "demo", bindings)
    write(
        out / "record.json",
        dict(
            mapping_frames=count,
            modified_future=mutated,
            rig_observations_sha256=digest(rig / "observations.json"),
            index_sha256=digest(out / "scene/web/index.json"),
            trajectory_sha256=digest(out / "scene/web/trajectory.json"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--mutate-after", type=int)
    build(**vars(p.parse_args()))
