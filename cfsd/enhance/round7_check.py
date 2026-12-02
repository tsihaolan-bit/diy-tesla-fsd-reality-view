"""Verify the condition package and decode cameras using the pinned upstream CPU reader."""

import argparse
import subprocess
import sys
from pathlib import Path

import av
import numpy as np

from .d_export import digest
from .frames import read_json, write_json
from .model_readback import PINS, anyview, street


def check(root, work, upstream, output):
    lock = read_json(work / "window.json")
    method = lock["method"]
    pin = subprocess.check_output(
        ["git", "-C", upstream, "rev-parse", "HEAD"], text=True
    ).strip()
    if (
        pin != PINS[method]
        or digest(root / "observed/capture.json") != lock["capture_sha"]
    ):
        raise ValueError("upstream or capture identity mismatch")
    src = {
        r["frame_id"]: dict(r, path=root / "observed" / r["rgb_path"])
        for r in read_json(root / "observed/capture.json")["frames"]
    }
    actual = {
        str(p.relative_to(work)): digest(p)
        for p in sorted((work / "input").rglob("*"))
        if p.is_file()
    }
    if actual != lock["files"] or digest(work / "diy/diy.mp4") != lock["fallback_sha"]:
        raise ValueError("conditions or geometry fallback changed")
    for r in lock["frames"]:
        if digest(src[r["source"]]["path"]) != r["source_rgb_sha"] or int(
            r["source_ready_ns"]
        ) > min(int(r["target_ns"]), int(r["lidar_ns"])):
            raise ValueError("unknown source pixels or future per-frame source")
        for ext, key in (("png", "diy_rgb_sha"), ("npy", "diy_depth_sha")):
            if digest(work / "diy" / (r["target"] + "." + ext)) != r[key]:
                raise ValueError("changed geometry raster")
    sys.path.insert(0, str(upstream.resolve()))
    if method == "anyview":
        result = anyview(upstream.resolve(), work / "input", src, lock["frames"])
    else:
        cams = read_json(work / "input/camera_data.json")["0"]["target"]
        np.testing.assert_allclose(
            cams["c2w_per_frame"], [r["target_c2w"] for r in lock["frames"]]
        )
        np.testing.assert_allclose(cams["intrinsics"], lock["frames"][0]["target_K"])
        result = street(work / "input", lock["frames"])
        with av.open(str(work / "input/unknown.mp4")) as mask:
            decoded = mask.decode(video=0)
            for row, frame in zip(lock["frames"], decoded, strict=True):
                depth = np.load(
                    work / "diy" / (row["target"] + ".npy"), allow_pickle=False
                )
                np.testing.assert_array_equal(
                    frame.to_ndarray(format="rgb24")[:, :, 0],
                    (depth == 0).astype("uint8") * 255,
                )
        result["mask_mismatch_pixels"] = 0
    write_json(
        output,
        {
            "upstream": pin,
            "window_sha": digest(work / "window.json"),
            "method": method,
            "count": len(lock["frames"]),
            "camera": "CAM03",
            "selection": "DIY",
            "fallback_sha": lock["fallback_sha"],
            "reader": result,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "work", "upstream", "output"):
        p.add_argument(k, type=Path)
    check(**vars(p.parse_args()))
