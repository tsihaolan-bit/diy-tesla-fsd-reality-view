"""Fetch a bounded fr1/xyz handheld RGB-D test clip and isolate temporal holdouts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from .d_export import digest
from .frames import write_json

SHA = "3acc1508e3c8a70274b569a9caf98910ce10ca77"
BASE = f"https://raw.githubusercontent.com/xixu-me/rgbd-slam/{SHA}/dataset/rgbd_dataset_freiburg1_xyz/"
K = np.array([[517.3, 0, 318.6], [0, 516.5, 255.3], [0, 0, 1.0]])
HW = (120, 160)


def samples(path):
    return [
        (int(Decimal(t) * 10**9), row)
        for t, *row in (
            line.split()
            for line in path.read_text().splitlines()
            if line and not line.startswith("#")
        )
    ]


def rectification():
    # Integer-centred virtual grid samples every fourth native pixel.
    v, u = np.indices(HW)
    x, y = (u * 4 - K[0, 2]) / K[0, 0], (v * 4 - K[1, 2]) / K[1, 1]
    r2 = x * x + y * y
    s = 1 + 0.2624 * r2 - 0.9531 * r2**2 + 1.1633 * r2**3
    p1, p2 = -0.0054, 0.0026
    xd = x * s + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
    yd = y * s + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    xx = np.rint(xd * K[0, 0] + K[0, 2]).astype(int)
    yy = np.rint(yd * K[1, 1] + K[1, 2]).astype(int)
    ok = (xx >= 0) & (xx < 640) & (yy >= 0) & (yy < 480)
    return np.clip(yy, 0, 479), np.clip(xx, 0, 639), ok


def build(output):
    raw = output / "raw"
    raw.mkdir(parents=True, exist_ok=False)

    def fetch(name):
        p = raw / name
        p.parent.mkdir(exist_ok=True)
        with urlopen(BASE + name, timeout=45) as response:
            p.write_bytes(response.read())
        return p

    rgb, depth, poses = [
        samples(fetch(f)) for f in ("rgb.txt", "depth.txt", "groundtruth.txt")
    ]
    series = {}
    selected = {}
    for label, offset in (("mapping", 0), ("evaluation", 3)):
        rows = []
        for i in range(49):
            t, (photo,) = rgb[8 * i + offset]
            td, (z,) = min(depth, key=lambda item: abs(item[0] - t))
            tp, pose = min(poses, key=lambda item: abs(item[0] - t))
            if abs(td - t) > 22_000_000 or abs(tp - t) > 15_000_000:
                raise ValueError(f"RGB/depth or mocap gap at {t}")
            rows.append((t, photo, td, z, tp, pose))
        selected[label] = {p for _, photo, _, z, _, _ in rows for p in (photo, z)}
        series[label] = rows
    if selected["evaluation"] & selected["mapping"]:
        raise ValueError("exposure reused across split")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(fetch, sorted(set.union(*selected.values()))))
    yy, xx, ok = rectification()
    for label, rows in series.items():
        dest = output / label
        dest.mkdir()
        frames = []
        for t, photo, td, z, tp, pose in rows:
            color = np.array(Image.open(raw / photo).convert("RGB"))[yy, xx]
            dist = np.array(Image.open(raw / z))[yy, xx].astype("float32") / 5000
            color[~ok], dist[~ok] = 0, 0
            T = np.eye(4)
            T[:3, :3] = Rotation.from_quat(np.asarray(pose[3:], float)).as_matrix()
            T[:3, 3] = pose[:3]
            Image.fromarray(color).save(dest / f"{t}.png")
            np.save(dest / f"{t}.npy", dist, allow_pickle=False)
            frames.append(
                {
                    "timestamp_ns": str(t),
                    "depth_timestamp_ns": str(td),
                    "pose_timestamp_ns": str(tp),
                    "rgb_path": f"{t}.png",
                    "depth_path": f"{t}.npy",
                    "depth_unit": "m",
                    "frame_id": f"fr1-{t}",
                    "camera_id": "kinect",
                    "K": (np.diag([0.25, 0.25, 1]) @ K).tolist(),
                    "image_width": 160,
                    "image_height": 120,
                    "T_source_world_camera": T.tolist(),
                }
            )
        manifest = {
            "scene_id": "TUM-fr1-xyz",
            "snapshot_id": "fr1-xyz-stride8",
            "source": "real_handheld_indoor",
            "clock_domain": "tum_freiburg",
            "frames": frames,
        }
        if label == "evaluation":
            manifest["reconstruction_input"] = False
        write_json(
            dest / ("capture.json" if label == "mapping" else "reference.json"),
            manifest,
        )
    write_json(
        output / "sources.json",
        {
            str(f.relative_to(raw)): digest(f)
            for f in sorted(raw.rglob("*"))
            if f.is_file()
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(**vars(parser.parse_args()))
