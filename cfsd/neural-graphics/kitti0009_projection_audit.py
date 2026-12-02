"""Project the old and repaired static maps into the 102 original KITTI exposures."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch


def audit(work, upstream, repair):
    # niconielsen32/open-reality-view cc9fc1d, change_detect.py, PolyForm Noncommercial 1.0.0.
    sys.path.insert(0, str(upstream))
    from change_detect import map_depth

    ledger = json.loads((work / "rig/capture.json").read_bytes())
    result = {}
    for label, bundle in (("before", work / "bundle"), ("after", repair / "bundle")):
        with np.load(bundle / "static.npz") as archive:
            points = torch.as_tensor(archive["xyz"], device="cuda", dtype=torch.float32)
        counts = {"sky_pixels": 0, "sky_with_near_geometry": 0, "other_with_near_geometry": 0}
        for cam in ledger["color_cameras"]:
            masks = np.load(repair / f"{cam}.sky.npy", mmap_mode="r")
            intrinsics = np.array(ledger["calibration"][cam]["K"], dtype=np.float32)
            intrinsics[:2, 2] += 0.5  # map_depth floors, KITTI pixel centres are integer.
            intrinsic = torch.as_tensor(intrinsics, device="cuda")
            for i, row in enumerate(ledger["frames"]):
                transform = np.linalg.inv(row["cameras"][cam]["T_world_camera"])
                sky = torch.as_tensor(masks[i].copy(), device="cuda")
                depth = map_depth(points, torch.as_tensor(transform, device="cuda"),
                                  intrinsic, *sky.shape, close=1)
                near = (depth > 1) & (depth < 35)
                counts["sky_pixels"] += int(sky.sum())
                counts["sky_with_near_geometry"] += int((near & sky).sum())
                counts["other_with_near_geometry"] += int((near & ~sky).sum())
        result[label] = counts
    result["upstream_change_detect_sha256"] = hashlib.sha256(
        (upstream / "change_detect.py").read_bytes()).hexdigest()
    (repair / "projection.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "upstream", "repair"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    audit(args.work, args.upstream, args.repair)
