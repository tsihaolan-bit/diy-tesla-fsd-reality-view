"""Check KITTI 04 van and background measurement support in the delivered static SPZ."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from tools.export_web3d import decode_spz


def frame(folder, lock):
    src = json.loads((folder / "source.json").read_text())
    measured = src["registered_measurements"]["front"]
    depth = np.load(folder / measured["depth"])
    k = np.array(measured["K"])
    pose = np.array(measured["T_world_camera"])

    def region(box, center=None):
        x, y, x1, y1 = box
        patch = depth[y:y1, x:x1]
        valid = np.isfinite(patch) & (patch > 0)
        if center is not None:
            valid &= np.abs(patch - center) <= lock["surface_tolerance_m"]
        v, u = np.nonzero(valid)
        z = patch[v, u]
        optical = np.column_stack(((u + x + .5 - k[0, 2]) * z / k[0, 0],
                                   (v + y + .5 - k[1, 2]) * z / k[1, 1], z))
        return optical @ pose[:3, :3].T + pose[:3, 3]

    x, y, x1, y1 = lock["van_seed_xyxy"]
    seed = depth[y:y1, x:x1]
    center = float(np.median(seed[np.isfinite(seed) & (seed > 0)]))
    rear = region(lock["van_extent_xyxy"], center)
    controls = {key: region(box) for key, box in lock["control_rois"].items()
                if "frame0_only" not in key or folder.name == "s00000"}
    return dict(id=src["current_frames"][0], depth=depth, k=k, pose=pose, rear=rear,
                range_m=center, controls=controls, folder=folder)


def clear_rays(points, frame, margin):
    # The original optical raster uses half-integer pixel centers. Only count a ray
    # with a measured surface farther than the old point at the projected pixel.
    camera = (points - frame["pose"][:3, 3]) @ frame["pose"][:3, :3]
    z = camera[:, 2]
    uvz = camera @ frame["k"].T
    uv = np.floor(uvz[:, :2] / np.where(z != 0, z, 1)[:, None]).astype(int)
    u, v = uv.T
    h, w = frame["depth"].shape
    inside = (z > 0) & (u >= 0) & (v >= 0) & (u < w) & (v < h)
    selected = np.flatnonzero(inside)
    measured = frame["depth"][v[inside], u[inside]]
    clear = np.zeros(len(points), dtype=bool)
    clear[selected] = np.isfinite(measured) & (measured > z[inside] + margin)
    return clear


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_web", type=Path, help="Original nine RGB/depth checkpoints")
    parser.add_argument("map_web", type=Path, help="Web directory of the SPZ being evaluated")
    parser.add_argument("lock", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    lock = json.loads(args.lock.read_bytes())
    frames = [frame(p, lock) for p in sorted(args.reference_web.glob("s[0-9]*")) if p.is_dir()]
    rows = []
    radius = .22
    for index in (0, len(frames) // 2, len(frames) - 1):
        current = frames[index]
        path = args.map_web / current["folder"].name / "static.spz"
        blob = path.read_bytes()
        xyz, _, _, _ = decode_spz(blob)
        tree = cKDTree(xyz)
        tl = json.loads((path.parent / "timeline.json").read_bytes())
        obj_path = path.parent / tl["frames"][0]["objects"]
        obj_blob = obj_path.read_bytes()
        obj_xyz = decode_spz(obj_blob)[0]
        current_map = cKDTree(np.concatenate([xyz, obj_xyz]))

        def support(points, target=tree):
            d = target.query(points)[0]
            return {"measured": len(d), "within_22cm": int(np.sum(d <= radius))}

        traces = []
        for i, previous in enumerate(frames[:index]):
            old = previous["rear"]
            separated = cKDTree(current["rear"]).query(old)[0] > lock["protect_current_m"]
            clear = np.logical_or.reduce([clear_rays(old, f, lock["surface_tolerance_m"])
                                          for f in frames[i + 1:index + 1]])
            witness = old[separated & clear]
            if len(witness):
                traces.append({"source": previous["id"], **support(witness)})
        rows.append({"snapshot": current["folder"].name, "source": current["id"],
                     "spz_sha256": hashlib.sha256(blob).hexdigest(), "splats": len(xyz),
                     "object_sha256": hashlib.sha256(obj_blob).hexdigest(), "object_splats": len(obj_xyz),
                     "van_seed_depth_m": current["range_m"], "current_rear": support(current["rear"], current_map),
                     "current_rear_static_only": support(current["rear"]),
                     "controls": {key: support(points) for key, points in current["controls"].items()},
                     "cleared_old_rear_by_source": traces})
    args.out.write_text(json.dumps({"lock_sha256": hashlib.sha256(args.lock.read_bytes()).hexdigest(),
                                   "neighbor_radius_m": radius, "rows": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
