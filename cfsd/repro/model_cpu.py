"""Run only the pinned CPU input readers and AnyView camera preprocessing."""

import argparse
import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from .__main__ import REPO, write_json
from .model_inputs import MODELS
from .offline import digest


def probe_anyview(code, assets, torch):
    spec = importlib.util.spec_from_file_location("anyview_official_infer", code / "scripts/infer.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    from anyview.cameras import normalize_world2cam, plucker_video, scale_intrinsics

    if (assets / "rgb/cam0").exists():
        raise ValueError("Holdout pixels must remain outside the inference episode")
    rgb, cameras, target_hw = entry.load_episode(str(assets), num_frames=41)
    poses = normalize_world2cam([cameras["world2cam"][role] for role in (0, 1)])
    if not torch.allclose(poses[0][0], torch.eye(4), atol=1e-5):
        raise ValueError("Official target reference pose is not normalized")
    grid = (48, 64)
    channels = [
        plucker_video(scale_intrinsics(cameras["intrinsics"][idx], target_hw, grid), pose, grid,
                      scale_factor=cameras["scale_factor"])
        for idx, pose in enumerate(poses)
    ]
    max_ray_error = max((item[:3].float().norm(dim=0) - 1).abs().max().item() for item in channels)
    if max_ray_error > .006 or any(item.device.type != "cpu" for item in channels):
        raise ValueError("AnyView Plücker ray validation failed")
    return {
        "entry": "scripts/infer.py:load_episode; anyview.cameras:plucker_video",
        "frames_rgb_shape": list(rgb.shape), "target_native_hw": list(target_hw),
        "grid_hw": list(grid), "ray_shapes": [list(item.shape) for item in channels],
        "max_ray_unit_error": max_ray_error, "scale_factor": cameras["scale_factor"],
        "episode_metadata_sha256": digest(assets / "metadata.json"),
        "has_holdout_rgb": False,
    }


def probe_street(assets):
    from streetnvs.data import load_sample

    with (assets / "metadata_cond.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    target, = [row for row in rows if row["cond_video"]]
    refs = tuple(row["camera_id"] for row in rows if row["video"])
    with np.load(assets / "metric.npz", allow_pickle=False) as metric:
        support = metric["support"].astype(bool)
    count, height, width = support.shape
    sample, _ = load_sample(assets, scene=target["scene_id"], camera=target["camera_id"],
                            start=int(target["start_frame"]), refs=refs, num_frames=count,
                            height=height, width=width)
    displayed = np.stack([np.asarray(frame.convert("L")) == 0 for frame in sample["cond_video_mask"]])
    wrong = int(np.count_nonzero(displayed != support))
    if wrong:
        raise ValueError(f"StreetNVS option failed mask polarity: {wrong} pixels")
    return {
        "entry": "streetnvs.data:load_sample", "frames": count, "dimensions_hw": [height, width],
        "reference_ids": list(refs), "camera_w2c_shape": list(sample["camera_w2cs"].shape),
        "projection_mask_pixels_checked": int(support.size), "misaligned_mask_pixels": wrong,
        "metadata_sha256": digest(assets / "metadata_cond.csv"),
        "metric_sha256": digest(assets / "metric.npz"), "has_target_rgb": bool(target["video"]),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("method", choices=MODELS)
    for name in ("upstream", "assets", "out"):
        cli.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    args = cli.parse_args()
    if any(args.out.is_relative_to(root) for root in (REPO, args.upstream, args.assets)):
        cli.error("Write the CPU receipt in a private output path")
    expected = MODELS[args.method]
    head = subprocess.check_output(["git", "-C", args.upstream, "rev-parse", "HEAD"], text=True).strip()
    if head != expected or subprocess.check_output(
            ["git", "-C", args.upstream, "status", "--porcelain", "--untracked-files=no"], text=True).strip():
        cli.error("Use the clean pinned upstream checkout")
    sys.path.insert(0, str(args.upstream))
    import torch

    torch.set_num_threads(1)
    proof = probe_anyview(args.upstream, args.assets, torch) if args.method == "AnyView-DVS" else probe_street(args.assets)
    result = {"status": "passed", "upstream_commit": head, "method": args.method, "torch": torch.__version__,
              "ran_inference": False, "used_weights": False, **proof}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
