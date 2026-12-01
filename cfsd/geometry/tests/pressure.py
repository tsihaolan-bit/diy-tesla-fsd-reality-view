"""Render fresh calibrated B observations on their native lattice for a CPU stress sweep."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import numpy as np
from PIL import Image
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import apply, digest, identity


def run(out, width, height, voxel, samples, points):
    from cfsd.sensors import capture_sequence as b

    out.mkdir(parents=True)
    first = (
        Path(__file__).resolve().parents[3]
        / "reports/DIY-D/round4/first-packet/packet.json"
    )
    header = read(first)["header"]
    header.update(
        snapshot_id=f"native-{width}",
        camera_directions={"front": "front", "left": "left"},
    )
    # Change the rasterizer dimensions before evaluating geometry, with fixed horizontal FOV.
    scale = width / b.SIZE[0]
    b.SIZE = (width, height)
    b.K = np.array(
        [[49 * scale, 0, (width - 1) / 2], [0, 49 * scale, (height - 1) / 2], [0, 0, 1]]
    )
    for view in header["views"]:
        view.update(K=b.K.tolist(), image_width=width, image_height=height)
    with TemporaryDirectory() as tmp, (out / "metrics.jsonl").open("w") as log:
        root = Path(tmp)
        for seq, slot in enumerate([0, 49, 124, 125, 132, 182, 299]):
            frames = []
            for cid, mount in b._mounts().items():
                if cid == "front" and slot in b.FRONT_GAP:
                    continue
                offset = 0 if cid == "front" else 0.007
                t = slot / 10 + offset
                ego = b._ego_at(t)
                rgb, z, _ = b._raster(ego @ mount, [*b._objects(42002), b._moving(t)])
                pic = root / (cid + ".png")
                dep = root / (cid + ".npy")
                Image.fromarray(rgb).save(pic)
                np.save(dep, z)
                local = ego.copy()
                local[:3, 3] -= b.ORIGIN
                stamp = str(b.EPOCH_NS + round(t * 1e9))
                frames.append(
                    dict(
                        frame_id=f"{cid}-{slot:04d}",
                        camera_id=cid,
                        K=b.K.tolist(),
                        image_width=width,
                        image_height=height,
                        T_we=local.tolist(),
                        T_ego_camera=mount.tolist(),
                        timestamp_ns=stamp,
                        depth_timestamp_ns=stamp,
                        depth_unit="mm",
                        depth_registration="rgb_aligned_optical_z",
                        depth_invalid_value=0,
                        rgb_path=pic.name,
                        depth_path=dep.name,
                        rgb_sha256=digest(pic),
                        depth_sha256=digest(dep),
                    )
                )
            msg = dict(
                format="diy-d-batch/1",
                header=header,
                sequence=seq,
                keyframe=seq in (0, 6),
                frames=frames,
            )
            path = root / "packet.json"
            write(path, msg)
            result = apply(out, path, voxel=voxel, samples=samples, points=points)
            result.update(
                slot=slot, input_sha256=identity(msg), camera_count=len(frames)
            )
            log.write(json.dumps(result) + "\n")
            log.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("width", type=int)
    p.add_argument("height", type=int)
    p.add_argument("voxel", type=float)
    p.add_argument("samples", type=int)
    p.add_argument("points", type=int)
    run(**vars(p.parse_args()))
