"""Render the KITTI single-frame qualitative review and check D's official native session."""

import argparse
from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image

from .comparison_page import page
from .d_export import digest
from .frames import asset, read_json, write_json


def check(work):
    official = work / "official-native/build"
    local = work / "native-session-front-side-0.12/build"
    matches = []
    for record in read_json(official / "index.json")["snapshots"]:
        key = record["path"]
        layers = (
            "static.ply",
            "views/follow/depth.npy",
            "views/follow/rgb.png",
            "views/follow/support.png",
        )
        hashes = {name: digest(official / key / name) for name in layers}
        if read_json(local / key / "source.json")["snapshot_id"] != record[
            "snapshot_id"
        ] or any(digest(local / key / name) != h for name, h in hashes.items()):
            raise ValueError(f"official native geometry mismatch at {key}")
        matches.append(dict(snapshot_id=record["snapshot_id"], sha256=hashes))
    if len(matches) != 7:
        raise ValueError("incomplete 30-second native release")
    snapshot = work / "kitti/scene/build/s00000"
    s = read_json(snapshot / "source.json")
    if len(s["source_frames"]) != 1:
        raise ValueError("unexpected source count")
    view = s["views"]["front"]
    output = work / "kitti-review"
    output.mkdir()
    copyfile(asset(snapshot, s["originals"][0]["path"]), output / "cam2.png")
    copyfile(asset(snapshot, view["rgb"]), output / "geometry.png")
    copyfile(asset(snapshot, view["support"]), output / "support.png")
    observed = np.load(work / "kitti/calibrated/depth_sparse_m.npy", allow_pickle=False)
    Image.fromarray(np.uint8(observed > 0) * 255).save(output / "measured.png")
    Image.fromarray(np.uint8(observed == 0) * 255).save(output / "unmeasured.png")
    page(
        output,
        "KITTI 000008 · 单帧投影",
        [
            dict(
                name="CAM2 与同帧激光",
                source="真实道路 · 同源定性对照，无时间留出",
                layers={
                    "相机原片": "cam2.png",
                    "基础几何": "geometry.png",
                    "几何投影支持": "support.png",
                    "实测激光支持": "measured.png",
                    "未测量": "unmeasured.png",
                },
            )
        ],
    )
    write_json(
        work / "release-check.json",
        dict(
            official_native=matches,
            kitti=read_json(work / "kitti/result.json"),
            native_zip_sha256=digest(
                work / "D-end/reports/DIY-D/round4/live-dual-30.zip"
            ),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    check(p.parse_args().work)
