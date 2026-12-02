"""C/A-only CAM03 references using fixed right exposures and same-index raw Velodyne."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from cfsd.sensors import kitti_clip as kitti
from cfsd.sensors.road_probe import _z_buffer
from PIL import Image

from .d_export import digest
from .frames import read_json, write_json
from .round7_inputs import camera_rows


def build(root, out, witness):
    out.mkdir(parents=True, exist_ok=False)
    sources = read_json(root / "kitti.json")["source"]
    cal = kitti._matrix((root / "observed/metadata/calib_cam_to_cam.txt").read_bytes())
    p2, p3 = [cal[k].reshape(3, 4) for k in ("P_rect_02", "P_rect_03")]
    shift = np.eye(4)
    shift[:3, 3] = np.linalg.solve(p3[:, :3], p3[:, 3]) - np.linalg.solve(
        p2[:, :3], p2[:, 3]
    )
    right_lidar = shift @ np.asarray(
        sources["rotation_translation_chain"]["T_camera_lidar"]
    )
    known = {int(r["target"][-4:]): r for r in read_json(witness)["rows"]}

    def one(pair):
        _, target = pair
        i = target["source_index"]
        name = target["frame_id"]
        img = out / (name + ".png")
        img.write_bytes(
            kitti._fetch(f"{kitti.DRIVE}/image_03/data/{i:010d}.png", 2500000)
        )
        with Image.open(img) as decoded:
            if decoded.size != (1242, 375):
                raise ValueError("wrong CAM03 image size")
        part = "evaluation" if i % 5 == 4 else "observed"
        cloud = np.load(
            root / part / f"lidar/kitti-0009-{i:04d}.npy", allow_pickle=False
        )
        z, _, _ = _z_buffer(
            cloud[:, :3], p3[:, :3] @ right_lidar[:3], right_lidar, (1242, 375)
        )
        depth = out / (name + ".npy")
        np.save(depth, z, allow_pickle=False)
        import hashlib

        sha = digest(img)
        if i in known and (
            sha != known[i]["right_rgb_sha"]
            or hashlib.sha256(z.tobytes()).hexdigest() != known[i]["right_depth_sha"]
        ):
            raise ValueError("R6 right exposure mismatch")
        return {
            "target": target,
            "rgb_sha": sha,
            "depth_sha": digest(depth),
            "time_holdout": i % 5 == 4,
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, camera_rows(root)))
    write_json(
        out / "truth.json",
        {
            "scene": "kitti-raw-0009",
            "camera": "CAM03",
            "mirror": kitti.REV,
            "rows": rows,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "out", "witness"):
        p.add_argument(k, type=Path)
    build(**vars(p.parse_args()))
