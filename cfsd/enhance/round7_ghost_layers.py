"""Verify D's reconstructed bytes against its published archive and score the combined layers."""

import argparse
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.spatial import cKDTree

from .d_export import digest
from .frames import read_json, write_json
from .round7_ghost import (
    compare,
    exposures,
    independent_old_sites,
    pixel_slice,
    raster,
    xyz_blocks,
)


def verify(raw, baseline, split, k09, side, lock04, lock09, out):
    out.mkdir(parents=True, exist_ok=False)
    lock = read_json(lock04)
    K, frames = exposures(raw, range(51), lock, read_json(baseline / "raw-hashes.json"))
    evidence = []
    for scene, settings in (("04", lock), ("09", read_json(lock09))):
        layerlock = {
            k: settings[k]
            for k in ("canvas", "scene", "eye_world_flu", "target_world_flu")
        }
        layerlock["layers"] = {}
        for i, snap in enumerate(settings["snapshots"]):
            root = (split / "scene/web" if scene == "04" else k09 / "fixed/web") / snap
            spz, obj = root / "static.spz", root / "objects/f00000.spz"
            static = xyz_blocks(spz.read_bytes())[2]
            dyn = xyz_blocks(obj.read_bytes())[2]
            if scene == "04":
                with ZipFile(side / "kitti04-web.zip") as z:
                    for p in (
                        spz,
                        obj,
                        root / "timeline.json",
                        root / "originals/c00.png",
                    ):
                        if z.read(f"{snap}/{p.relative_to(root)}") != p.read_bytes():
                            raise ValueError("D archive differs")
                old_path = baseline / "scene/web" / snap / "static.spz"
                if digest(old_path) != lock["snapshots"][snap]:
                    raise ValueError("baseline differs")
                old = xyz_blocks(old_path.read_bytes())[2]
                combined = np.concatenate((static, dyn))
                cur, test = lock["heldout_pairs"][i]
                car = frames[cur][2]
                measurements = {}
                for role, j in (("source", cur), ("holdout", test)):
                    pose, z, _, photo = frames[j]
                    pre, post = (raster(points, K, pose) for points in (old, combined))
                    areas = {
                        "all": [0, 0, 1226, 370],
                        "van": lock["van_extent_xyxy"],
                        **lock["control_rois"],
                    }
                    if j != 0:
                        del areas["forecourt_cars_frame0_only"]
                    measurements[role] = {
                        "frame": j,
                        "photo": digest(photo),
                        "areas": {
                            n: compare(pre, post, z, pixel_slice(box))
                            for n, box in areas.items()
                        },
                    }
                evidence.append(
                    {
                        "snapshot": snap,
                        "cutoff": read_json(root / "source.json")[
                            "observation_cutoff_ns"
                        ],
                        "old_sites": [
                            independent_old_sites(points, frames, cur, lock)
                            for points in (old, combined)
                        ],
                        "measured_current_returns": len(car),
                        "current_matches_baseline_static_rebuilt_static_object": [
                            int((cKDTree(points).query(car)[0] <= 0.15).sum())
                            for points in (old, static, dyn)
                        ],
                        "measurements": measurements,
                    }
                )
            else:
                for tier in ("fixed", "high"):
                    ref = read_json(side / f"raw09-{tier}.json")["snapshots"][i]
                    path = k09 / tier / "web" / snap
                    if (
                        digest(path / "static.spz") != ref["fixed_static_sha256"]
                        or digest(path / "objects/f00000.spz")
                        != ref["current_spz_sha256"]
                    ):
                        raise ValueError(
                            "D 0009 replay differs from released layer hash"
                        )
            layerlock["layers"][snap] = {
                "static_sha": digest(spz),
                "object_sha": digest(obj),
                "static_count": len(static),
                "object_count": len(dyn),
            }
        write_json(out / f"layers-{scene}.json", layerlock)
    write_json(
        out / "04-quality.json",
        {
            "lock_sha": digest(lock04),
            "d_zip_sha": digest(side / "kitti04-web.zip"),
            "snapshots": evidence,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("raw", "baseline", "split", "k09", "side", "lock04", "lock09", "out"):
        p.add_argument(arg, type=Path)
    verify(**vars(p.parse_args()))
