"""Render held-out evaluation cameras using only B's pinned synthetic recording recipe."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import read_json, write_json


def render(recording, snapshots, output):
    from cfsd.sensors import capture_sequence as b

    record = read_json(recording / "recording.json")
    capture = read_json(recording / "capture.json")
    if (record["seed"], record["variant"], record["recording"], digest(recording / "SHA256SUMS")) != (
            b.SEED, "full", b.NAME, "1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad"):
        raise ValueError("this analytic renderer applies only to B's pinned synthetic full sequence")
    manifest = {name: sha for sha, name in (line.split(maxsplit=1) for line in
                                             (recording / "SHA256SUMS").read_text().splitlines())}
    for name in ("capture.json", "recording.json"):
        if digest(recording / name) != manifest[name]:
            raise ValueError(f"synthetic recipe metadata changed: {name}")
    if output.exists() or output.resolve().is_relative_to(recording.resolve()):
        raise ValueError("use a new evaluation-only directory outside the recording")
    objects = b._objects(b.SEED)
    rows = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "eval"
        stage.mkdir()
        for seq, snap in enumerate(read_json(snapshots)["snapshots"]):
            ns = snap["observation_cutoff_ns"]
            t = (int(ns) - b.EPOCH_NS) / 1e9
            for request in capture["view_requests"]:
                kind = request["view_type"]
                K = np.asarray(request["K"])
                pose = np.asarray(request["T_world_camera"])
                if not np.array_equal(K, b.K) or tuple(b.SIZE) != (request["image_width"], request["image_height"]):
                    raise ValueError("B raster intrinsics or image size changed")
                rgb, mm, labels = b._raster(pose, [*objects, b._moving(t)])
                prefix = f"{seq:02d}-{kind}"
                Image.fromarray(rgb).save(stage / f"{prefix}-rgb.png")
                Image.fromarray(labels).save(stage / f"{prefix}-objects.png")
                Image.fromarray(np.where(mm > 0, 1, 2).astype('uint8')).save(stage / f"{prefix}-state.png")
                np.save(stage / f"{prefix}-z.npy", mm.astype('float32') * np.float32(.001), allow_pickle=False)
                rows.append(dict(snapshot_id=snap["snapshot_id"], view=kind, exposure_ns=ns,
                                 camera_id=f"eval-{kind}", frame_id=f"eval-{prefix}", K=K.tolist(),
                                 T_source_world_camera=pose.tolist(), depth=f"{prefix}-z.npy", rgb=f"{prefix}-rgb.png",
                                 state=f"{prefix}-state.png", objects=f"{prefix}-objects.png"))
        write_json(stage / "index.json", dict(schema="diy-c-evaluation/1", source="synthetic",
                   recording_id=capture["snapshot_id"], scene=capture["scene_id"], clock=capture["clock_domain"],
                   depth="optical_z_m", pixel_center="integer", max_z_m=16.0, moving_label=len(objects)+2,
                   capture_sha256=digest(recording / "capture.json"), views=rows))
        stage.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("recording", "snapshots", "output"):
        p.add_argument(name, type=Path)
    render(**vars(p.parse_args()))
