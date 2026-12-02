"""Extend the four-camera bundle with repeated, out-of-view Velodyne observations."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np


def transform(points, matrix):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def keys(xyz):
    # 17 bits per signed axis at 16 cm is ample for this 5 s local map.
    q = np.floor(xyz / .16).astype(np.int64) + 65536
    if np.any(q < 0) or np.any(q > 131071):
        raise ValueError("Position outside local grid")
    return (q[:, 0] << 34) | (q[:, 1] << 17) | q[:, 2]


def extend(root):
    obs = root / "kitti/observed"
    frames = json.loads((obs / "capture.json").read_bytes())["frames"]
    rig = json.loads((root / "four-rig/rig.json").read_bytes())
    extr = json.loads((obs / "calibration.json").read_bytes())
    body_lidar = np.array(extr["lidars"]["velodyne"]["T_ego_sensor"])
    cams = [(np.linalg.inv(np.array(cam["T_ego_cam"])), np.array(cam["K"]), cam["size"])
            for cam in rig["cams"].values()]
    points, intensities, cell_ids, scans = [], [], [], []
    for index, frame in enumerate(frames):
        scan = np.load(obs / frame["lidar_path"])
        body = transform(scan[:, :3], body_lidar)
        distance = np.linalg.norm(body, axis=1)
        keep = (distance > 3.5) & (distance < 35)
        for camera_body, k, (w, h) in cams:
            proj = transform(body, camera_body) @ k.T
            x, y, z = proj.T
            keep &= ~((z > 0) & (x >= 0) & (y >= 0) & (x < w*z) & (y < h*z))
        xyz = transform(body[keep], np.array(frame["T_world_ego"]))
        cell, ids = np.unique(keys(xyz), return_index=True)
        points.append(xyz[ids])
        intensities.append(scan[keep,3][ids])
        cell_ids.append(cell)
        scans.append(np.full(len(ids),index))
    codes, inverse, count = np.unique(np.concatenate(cell_ids), return_inverse=True, return_counts=True)
    first, last = np.full(len(codes),len(frames)),np.zeros(len(codes),int)
    np.minimum.at(first,inverse,np.concatenate(scans))
    np.maximum.at(last,inverse,np.concatenate(scans))
    bundle = root / "bundle-lidar"
    with np.load(bundle / "static.npz") as data:
        base = dict(data)
    # Unknown dynamic returns outside all cameras have no semantic mask. Keep only
    # repeated cells spanning multiple exposures, excluding cells already textured.
    kept = (count >= 3) & (last-first >= 4) & ~np.isin(codes,keys(base["xyz"]))
    samples = np.concatenate(points)
    pos = np.column_stack([np.bincount(inverse, weights=v)/count for v in samples.T])[kept]
    intensity = (np.bincount(inverse,weights=np.concatenate(intensities))/count)[kept]
    gray = (55+130*np.sqrt(intensity.clip(0,1))).round().astype(np.uint8)
    base["xyz"] = np.concatenate((base["xyz"],pos.astype(np.float32)))
    base["rgb"] = np.concatenate((base["rgb"],np.repeat(gray[:,None],3,axis=1)))
    base["w"] = np.concatenate((base["w"],count[kept].astype(np.float32)))
    out = root / "bundle-surround"
    shutil.copytree(bundle, out)
    np.savez(out / "static.npz", **base)
    print(json.dumps({"extra_lidar_cells":len(pos),"total_static":len(base["w"]),
                      "min_scans":3,"min_index_span":4,"voxel_m":.16}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    extend(parser.parse_args().root.resolve())
