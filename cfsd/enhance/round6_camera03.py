"""Evaluate CAM02 single and frozen histories on KITTI's real right stereo camera."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from cfsd.sensors import kitti_clip as kitti
from cfsd.sensors.road_probe import _z_buffer
from PIL import Image

from .clip_quality import pixels, render, revealed
from .frames import read_json, write_json
from .robot_maps import raster
from .round6_maps import ledger, measures


def score(root, baseline, candidate, front_scores, output, label="b6"):
    sources, ref = ledger(root)
    front = read_json(front_scores)
    if (
        front["split"]["evaluation"]
        != hashlib.sha256((root / "evaluation/SHA256SUMS").read_bytes()).hexdigest()
    ):
        raise ValueError("unrelated front evaluation")
    raw = kitti._fetch(kitti.DRIVE + "/image_03/timestamps.txt", 100000)
    sha = hashlib.sha256(raw).hexdigest()
    if (
        sha
        != read_json(root / "kitti.json")["source"]["original_metadata_sha256"][
            "image_03"
        ]
    ):
        raise ValueError("unexpected right acquisition clock")
    stamps = kitti._clock(raw)
    cal = kitti._matrix(
        (root / "evaluation/metadata/calib_cam_to_cam.txt").read_bytes()
    )
    p2, p3 = (cal[k].reshape(3, 4) for k in ("P_rect_02", "P_rect_03"))
    right_from_left = np.eye(4)
    right_from_left[:3, 3] = np.linalg.solve(p3[:, :3], p3[:, 3]) - np.linalg.solve(
        p2[:, :3], p2[:, 3]
    )
    right_from_lidar = right_from_left @ np.asarray(
        read_json(root / "kitti.json")["source"]["rotation_translation_chain"][
            "T_camera_lidar"
        ]
    )
    rows = []
    for t, lock in zip(ref["frames"], front["rows"], strict=True):
        index = t["source_index"]
        assert t["frame_id"] == lock["target"]
        file = kitti._fetch(f"{kitti.DRIVE}/image_03/data/{index:010d}.png", 2500000)
        im = np.array(Image.open(BytesIO(file)).convert("RGB"))
        size = tuple(map(int, cal["S_rect_03"]))
        if im.shape[:2] != size[::-1]:
            raise ValueError("right image calibration mismatch")
        right = dict(
            t,
            camera_id="CAM03",
            timestamp_ns=str(stamps[index]),
            K=p3[:, :3].tolist(),
            T_source_world_camera=(
                t["T_source_world_camera"] @ np.linalg.inv(right_from_left)
            ).tolist(),
        )
        margin = min(
            int(right[k]) for k in ("timestamp_ns", "depth_timestamp_ns")
        ) - int(lock["source_ready_ns"])
        if margin < 0:
            raise ValueError("right evaluation would require a later observation")
        cloud = np.load(root / "evaluation" / t["lidar_path"], allow_pickle=False)
        z, _, _ = _z_buffer(
            cloud[:, :3], p3[:, :3] @ right_from_lidar[:3], right_from_lidar, size
        )
        last = sources[lock["source"]]
        left, sz = pixels(root / "observed", last)
        preds = [render([(last, left, sz)], right, 1)] + [
            raster(p / "session/build" / lock["snapshot"], right, ref)
            for p in (baseline, candidate)
        ]
        dis = revealed(right, z, last, sz)
        results = {}
        for arm, (pred, col) in zip(("single", "r5", label), preds):
            use = (z > 0) & (pred > 0)
            results[arm] = {
                "all": measures(pred, z, z > 0),
                "revealed": measures(pred, z, dis),
                "rgb_abs_channel_sum": int(
                    np.abs(col[use].astype(int) - im[use]).sum()
                ),
            }
        rows.append(
            {
                "target": t["frame_id"],
                "camera": "CAM03",
                "source": lock["source"],
                "snapshot": lock["snapshot"],
                "margin_ns": margin,
                "right_rgb_sha": hashlib.sha256(file).hexdigest(),
                "right_depth_sha": hashlib.sha256(z.tobytes()).hexdigest(),
                "metrics": results,
            }
        )
    write_json(
        output,
        {
            "source": kitti.REV,
            "split": front["split"],
            "right_clock_sha": sha,
            "right_from_left": right_from_left.tolist(),
            "rows": rows,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "baseline", "candidate", "front_scores", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--label", default="b6")
    score(**vars(parser.parse_args()))
