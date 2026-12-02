"""Report the original run.py artifacts before releasing the untrained map."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def inspect(cache, bundle):
    folder = cache / "v3_kitti-raw-0009-cam02-mapping_L_1024"
    meta = json.loads((folder / "front.json").read_text())
    if (meta["model"], meta["n"]) != ("L", 41) or not meta["device"].startswith("cuda"):
        raise ValueError(f"Unexpected Depth Pro cache metadata: {meta}")
    depth = np.load(folder / "front.depth.npy", mmap_mode="r")
    masks = np.load(folder / "front.mask.npy", mmap_mode="r")
    if depth.shape != masks.shape or depth.shape[0] != 41:
        raise ValueError(f"Incompatible depth/mask shapes: {depth.shape}, {masks.shape}")
    timeline = json.loads((bundle / "timeline.json").read_text())
    if len(timeline["frames"]) != 41:
        raise ValueError("Incomplete 41-frame timeline")
    with np.load(bundle / "static.npz") as static:
        count = len(static["xyz"])
        if count == 0 or len(static["rgb"]) != count:
            raise ValueError("Empty or incomplete static map")
    frames = []
    for i, frame in enumerate(timeline["frames"]):
        if not (bundle / frame["front"]).is_file():
            raise FileNotFoundError(frame["front"])
        points = 0
        if frame["objects"]:
            with np.load(bundle / frame["objects"]) as objects:
                points = len(objects["xyz"])
        frames.append({"frame": i, "t": frame["t"], "depth_pixels": int(np.count_nonzero(depth[i])),
                       "mask_pixels": int(np.count_nonzero(masks[i])), "object_points": points})
    return {"training_steps": 0, "depth": meta, "static_points": count, "frames": frames,
            "frames_with_objects": sum(f["object_points"] > 0 for f in frames),
            "timeline_sha256": hashlib.sha256((bundle / "timeline.json").read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.cache, args.bundle), indent=2))
