"""Independently score fixed D snapshots on KITTI 04 held-out color and sparse laser depth."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from .clip_quality import revealed, summary
from .d_export import digest
from .frames import read_json, write_json
from .robot_maps import raster


def score(raw, export, output):
    sequence = raw / "sequences/04"
    reference = read_json(export / "evaluation.json")
    size = reference["size"]
    P = {
        key: np.fromstring(val, sep=" ").reshape(3, 4)
        for key, val in (
            line.split(":", 1)
            for line in (sequence / "calib.txt").read_text().splitlines()
            if line.strip()
        )
    }
    K = P["P2"][:, :3]
    poses = np.loadtxt(raw / "poses/04.txt").reshape(-1, 3, 4)
    color_to_zero = np.eye(4)
    color_to_zero[:3, 3] = -np.linalg.solve(K, P["P2"][:, 3])

    def exposure(i):
        cam = np.vstack([poses[i], [0, 0, 0, 1]]) @ color_to_zero
        im = sequence / "image_2" / f"{i:06}.png"
        lidar = sequence / "velodyne" / f"{i:06}.bin"
        pts = np.fromfile(lidar, dtype="<f4").reshape(-1, 4).astype(float)
        pts[:, 3] = 1
        cam0 = pts @ P["Tr"].T
        uvz = np.column_stack((cam0, np.ones(len(pts)))) @ P["P2"].T
        uvz = uvz[uvz[:, 2] > 0]
        uv = np.floor(uvz[:, :2] / uvz[:, 2, None] + 0.5).astype(int)
        ok = ((uv >= 0) & (uv < size)).all(axis=1)
        depth = np.full(size[::-1], np.inf)
        x, y = uv[ok].T
        np.minimum.at(depth, (y, x), uvz[ok, 2])
        depth[~np.isfinite(depth)] = 0
        return (
            {
                "T_source_world_camera": cam.tolist(),
                "K": K.tolist(),
                "image_width": size[0],
                "image_height": size[1],
                "frame_id": f"kitti04-{i:06}",
                "photo_sha256": digest(im),
                "scan_sha256": digest(lidar),
            },
            np.array(Image.open(im).convert("RGB")),
            depth,
        )

    ids = [{"frame_id": f"kitti04-{r['frame']:06}"} for r in reference["holdout"]]
    split = {
        "frames": ids,
        "snapshot_id": "kitti04-first51",
        "clock_domain": "kitti_odometry_sequence_relative_ns",
    }
    scores = []
    for r in reference["holdout"]:
        target, rgb, z = exposure(r["frame"])
        target.update(
            timestamp_ns=r["timestamp_ns"], depth_timestamp_ns=r["timestamp_ns"]
        )
        snapshot = export / "scene/build" / r["snapshot"]
        src = read_json(snapshot / "source.json")["source_frames"][-1]["frame_id"]
        s, _, sd = exposure(int(src.split("-")[-1]))
        pred, col = raster(snapshot, target, split)
        stats = summary(pred, col, rgb, z, revealed(target, z, s, sd))
        if [stats[k] for k in ("supported", "measured", "common")] != [
            r[k] for k in ("map_supported", "measured", "paired")
        ]:
            raise ValueError("D and C independently projected different pixel counts")
        common = (z > 0) & (pred > 0)
        mae = float(abs(z[common] - pred[common]).mean())
        np.testing.assert_allclose(mae, r["mae_m"], atol=1e-5)
        scores.append(
            dict(
                id=target["frame_id"],
                snapshot=r["snapshot"],
                cutoff_ns=r["cutoff_ns"],
                time=r["timestamp_ns"],
                source=src,
                photo_sha256=target["photo_sha256"],
                scan_sha256=target["scan_sha256"],
                mae_m=mae,
                **stats,
            )
        )
    write_json(
        output,
        {
            "raw_hashes_sha256": digest(export / "raw-hashes.json"),
            "d_score_sha256": digest(export / "evaluation.json"),
            "sensor_span_ns": reference["sensor_span_ns"],
            "frames": scores,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "export", "output"):
        p.add_argument(k, type=Path)
    score(**vars(p.parse_args()))
