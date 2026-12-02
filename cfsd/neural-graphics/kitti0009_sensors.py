"""F's private stereo and LiDAR ablation, using the pinned B adapter and original DIY cache format."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

import numpy as np


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("action", choices=["stereo", "four", "lidar"])
    args = ap.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root / "b"))
    from cfsd.sensors import kitti_clip as b
    from cfsd.sensors.kitti_stereo import _project

    raw = root / "raw"
    observed = root / "kitti/observed"
    rows = json.loads((observed / "capture.json").read_bytes())["frames"]
    assert [r["source_index"] for r in rows] == [i for i in range(51) if i % 5 != 4]
    calib = {key: (raw / key).read_bytes() for key in b.CALIBRATION}
    cameras = [("front", "02"), ("right", "03"), ("mono_left", "00"), ("mono_right", "01")]
    cams = {name: b._calibration(calib, idx) for name, idx in cameras}
    if args.action == "four":
        out = root / "four-rig"
        shutil.copytree(root / "stereo-rig", out, dirs_exist_ok=True)
        rig = json.loads((out / "rig.json").read_bytes())
        rig["name"] = "kitti0009-four"
        rig["description"] = "CAM02/03 colour and CAM00/01 monochrome with recorded OXTS poses"
        for cam, idx in cameras[2:]:
            k, size, _, cam_body, _ = cams[cam]
            clock = b._clock((raw / b.DRIVE / f"image_{idx}/timestamps.txt").read_bytes())
            rig["cams"][cam] = {"K": k.tolist(), "size": size, "T_ego_cam": np.linalg.inv(cam_body).tolist()}
            def mono(row):
                i = row["source_index"]
                path = f"rgb/{cam}-{i:04}.png"
                dst = out / path
                if not dst.exists():
                    for attempt in range(5):
                        try:
                            data = b._fetch(f"{b.DRIVE}/image_{idx}/data/{i:010d}.png", 2_500_000)
                            dst.write_bytes(data)
                            break
                        except OSError:
                            if attempt == 4:
                                raise
                            time.sleep(2 ** attempt)
                return [(int(clock[i])-int(rows[0]["timestamp_ns"]))/1e9, path, row["T_world_ego"]]
            with ThreadPoolExecutor(max_workers=4) as pool:
                rig["frames"][cam] = list(pool.map(mono, rows))
        (out / "rig.json").write_text(json.dumps(rig, indent=2), encoding="utf-8")
        return
    if args.action == "stereo":
        out = root / "stereo-rig"
        (out / "rgb").mkdir(parents=True, exist_ok=True)
        rig = json.loads((root / "training-win/rig.json").read_bytes())
        rig["name"] = "kitti0009-stereo"
        rig["description"] = "41 paired mapping exposures, calibrated CAM02 and CAM03"
        right = cams["right"]
        rig["cams"]["right"] = {"K": right[0].tolist(), "size": right[1], "T_ego_cam": np.linalg.inv(right[3]).tolist()}
        clock = b._clock((raw / b.DRIVE / "image_03/timestamps.txt").read_bytes())
        expected = json.loads((root / "B-hashes.json").read_bytes())["evaluation"]["cam03_raw_png_sha256_by_source_index"]

        def prepare(row):
            i = row["source_index"]
            path = f"rgb/right-{i:04}.png"
            dst = out / path
            if not dst.exists():
                for attempt in range(5):
                    try:
                        data = b._fetch(f"{b.DRIVE}/image_03/data/{i:010d}.png", 2_500_000)
                        assert hashlib.sha256(data).hexdigest() == expected[str(i)]
                        dst.write_bytes(data)
                        break
                    except OSError:
                        if attempt == 4:
                            raise
                        time.sleep(2 ** attempt)
            assert hashlib.sha256(dst.read_bytes()).hexdigest() == expected[str(i)]
            shutil.copyfile(observed / row["rgb_path"], out / row["rgb_path"])
            return [(int(clock[i]) - int(rows[0]["timestamp_ns"])) / 1e9, path, row["T_world_ego"]]

        with ThreadPoolExecutor(max_workers=4) as pool:
            rig["frames"]["right"] = list(pool.map(prepare, rows))
        (out / "rig.json").write_text(json.dumps(rig, indent=2), encoding="utf-8")
        print("41 CAM03 hashes verified, baseline m", np.linalg.norm((right[3] @ np.linalg.inv(cams["front"][3]))[:3, 3]))
        return

    name = "v3_kitti0009-four_L_1024"
    source = root / "cache-four" / name
    target = root / "cache-lidar" / name
    shutil.copytree(source, target)
    counts = {}
    for cam, (k, size, camera_lidar, camera_body, lidar_body) in cams.items():
        path = target / f"{cam}.depth.npy"
        depth = np.load(path)
        _, h, w = depth.shape
        # Match run_multicam's scaled K at the stored resolution. Z-buffer original returns
        # directly on that grid; sky and unsupported pixels retain the network estimate.
        scaled = k.copy()
        scaled[0] *= w / size[0]
        scaled[1] *= h / size[1]
        counts[cam] = []
        for d, row in zip(depth, rows, strict=True):
            xyz = np.load(observed / row["lidar_path"])[:, :3]
            *_, measured = _project(xyz, (scaled, (w, h), camera_lidar, camera_body, lidar_body))
            valid = (measured > 1.0) & (measured < 35.0)
            d[valid] = measured[valid].astype(d.dtype)
            counts[cam].append(int(valid.sum()))
        np.save(path, depth)
    (target / "lidar-support.json").write_text(json.dumps(counts, indent=2))
    print({c: sum(v) for c, v in counts.items()})


if __name__ == "__main__":
    main()
