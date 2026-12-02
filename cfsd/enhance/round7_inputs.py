"""Build CAM03 model conditions from CAM02 source pixels and pose-only target records."""

import argparse
import hashlib
from pathlib import Path
from time import perf_counter

import numpy as np
from cfsd.sensors import kitti_clip as kitti
from PIL import Image

from .clip_quality import pixels, render
from .d_export import digest
from .frames import read_json, write_json
from .model_windows import condition, episode, video
from .round6_maps import ledger
from .round6_split import ready

INDEXES = {
    "observed": "d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba",
    "evaluation": "f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea",
}


def camera_rows(root):
    src, ref = ledger(root)
    all_rows = sorted([*src.values(), *ref["frames"]], key=lambda r: r["source_index"])
    if [r["source_index"] for r in all_rows] != list(range(51)):
        raise ValueError("expected all 51 original source indices")
    header = read_json(root / "kitti.json")["source"]
    raw = kitti._fetch(kitti.DRIVE + "/image_03/timestamps.txt", 100000)
    if (
        hashlib.sha256(raw).hexdigest()
        != header["original_metadata_sha256"]["image_03"]
    ):
        raise ValueError("right clock hash mismatch")
    stamps = kitti._clock(raw)
    cal_file = root / "observed/metadata/calib_cam_to_cam.txt"
    if digest(cal_file) != header["original_metadata_sha256"][cal_file.name]:
        raise ValueError("camera calibration hash mismatch")
    cal = kitti._matrix(cal_file.read_bytes())
    p2, p3 = (cal[k].reshape(3, 4) for k in ("P_rect_02", "P_rect_03"))
    right_from_left = np.eye(4)
    right_from_left[:3, 3] = np.linalg.solve(p3[:, :3], p3[:, 3]) - np.linalg.solve(
        p2[:, :3], p2[:, 3]
    )
    width, height = map(int, cal["S_rect_03"])
    pairs = []
    for i in range(1, 50):
        orig = all_rows[i]
        t = {
            "camera_id": "CAM03",
            "frame_id": f"cam03-{i:04d}",
            "source_index": i,
            "timestamp_ns": str(stamps[i]),
            "depth_timestamp_ns": orig["depth_timestamp_ns"],
            "image_width": width,
            "image_height": height,
            "K": p3[:, :3].tolist(),
            "T_source_world_camera": (
                orig["T_source_world_camera"] @ np.linalg.inv(right_from_left)
            ).tolist(),
        }
        limit = min(int(t["timestamp_ns"]), int(t["depth_timestamp_ns"]))
        source = max((r for r in src.values() if ready(r) <= limit), key=ready)
        pairs.append((source, t))
    return pairs


def build(root, out, method, targets=None, d_queries=None):
    start = perf_counter()
    if any(
        digest(root / k / "SHA256SUMS") != v
        for k, v in INDEXES.items()
        if targets is None or k == "observed"
    ):
        raise ValueError("unexpected B package")
    from .round7_queries import allowed_pairs

    pairs = (
        allowed_pairs(root, targets, method, d_queries)
        if targets
        else camera_rows(root)
    )
    if method == "anyview" and targets is None:
        pairs = [(s, t) for s, t in pairs if t["source_index"] % 5 == 4][:9]
    out.mkdir(parents=True, exist_ok=False)
    fallback = out / "diy"
    fallback.mkdir()
    times = [int(t["timestamp_ns"]) for _, t in pairs]
    fps = (len(times) - 1) * 1e9 / (times[-1] - times[0])
    if method == "anyview":
        episode(root / "observed", pairs, out / "input", fps, 0.0625)
    else:
        condition(root / "observed", pairs, out / "input", fps)
    rows = []
    for s, t in pairs:
        pred, col = render([(s, *pixels(root / "observed", s))], t, 1)
        prefix = fallback / t["frame_id"]
        Image.fromarray(col).save(prefix.with_suffix(".png"))
        np.save(prefix.with_suffix(".npy"), pred, allow_pickle=False)
        rows.append(
            {
                "source": s["frame_id"],
                "source_ns": s["timestamp_ns"],
                "source_ready_ns": str(ready(s)),
                "source_rgb_sha": digest(root / "observed" / s["rgb_path"]),
                "target": t["frame_id"],
                "target_ns": t["timestamp_ns"],
                "target_K": t["K"],
                "target_c2w": t["T_source_world_camera"],
                "source_index": t["source_index"],
                "camera": "CAM03",
                "lidar_ns": t["depth_timestamp_ns"],
                "diy_rgb_sha": digest(prefix.with_suffix(".png")),
                "diy_depth_sha": digest(prefix.with_suffix(".npy")),
            }
        )
    if targets:
        for row, (_, query) in zip(rows, pairs, strict=True):
            row["trajectory"] = query["trajectory"]
    video(
        fallback / "diy.mp4",
        (np.array(Image.open(fallback / (r["target"] + ".png"))) for r in rows),
        fps,
    )
    lock = {
        "method": method,
        "scene": "kitti-raw-0009",
        "source_camera": "CAM02",
        "target_camera": "CAM03",
        "native_wh": [1242, 375],
        "capture_sha": digest(root / "observed/capture.json"),
        "indexes": INDEXES,
        "frames": rows,
        "fps": fps,
        "latest_source_ready_ns": str(max(ready(s) for s, _ in pairs)),
        "trajectory": "measured",
        "mode": "offline_full_window",
        "fallback_sha": digest(fallback / "diy.mp4"),
        "files": {
            str(p.relative_to(out)): digest(p)
            for p in sorted((out / "input").rglob("*"))
            if p.is_file()
        },
    }
    if targets:
        lock["indexes"] = {
            "observed": INDEXES["observed"],
            "pose_only": digest(targets / "SHA256SUMS"),
        }
        if d_queries:
            lock["indexes"]["d_pose_only"] = digest(d_queries)
        lock["trajectory"] = (
            "mixed" if any(r["trajectory"] == "planned" for r in rows) else "measured"
        )
    write_json(out / "window.json", lock)
    write_json(
        out / "prepare.json",
        {
            "seconds": perf_counter() - start,
            "frames": len(pairs),
            "window_sha": digest(out / "window.json"),
            "bytes": sum(p.stat().st_size for p in out.rglob("*") if p.is_file()),
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "out"):
        p.add_argument(k, type=Path)
    p.add_argument("method", choices=["anyview", "street"])
    p.add_argument("--targets", type=Path)
    p.add_argument("--d-queries", type=Path)
    build(**vars(p.parse_args()))
