"""Post-seal, offline-only held-out geometry comparison using pinned B and C readers."""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from cfsd.enhance.clip_quality import camera
from cfsd.enhance.round7_inputs import camera_rows
from cfsd.sensors import kitti_clip as kitti
from cfsd.sensors.road_probe import _z_buffer
from .cloud import project
from .round7_rig import OBSERVED, checked, digest, put


def raster(data, cam):
    idx, y, x, z = project(data["xyz"], cam)
    depth = np.zeros((cam["image_height"], cam["image_width"]), dtype=np.float32)
    color = np.zeros((*depth.shape, 3), dtype=np.uint8)
    depth[y, x], color[y, x] = z, data["rgb"][idx]
    return depth, color


def measures(pred, gt, use):
    depth, color = pred
    z, rgb = gt
    valid = use & (depth > 0)
    dz = depth[valid] - z[valid]
    dc = color[valid].astype(int) - rgb[valid]
    return np.array(
        [
            use.sum(),
            valid.sum(),
            abs(dz).sum(dtype=np.float64),
            abs(dc).sum(),
            (dz < -1.0).sum(),
        ],
        dtype=float,
    )


def summary(v):
    eligible, n, dz, dc, front = v
    return dict(
        eligible=int(eligible),
        pixels=int(n),
        coverage=float(n / eligible) if eligible else None,
        depth_mae_m=float(dz / n) if n else None,
        rgb_mae_255=float(dc / (3 * n)) if n else None,
        foreground_over_1m_fraction=float(front / n) if n else None,
    )


def evaluate(root, fixed, high, c_reference, out):
    ref = root / "evaluation"
    ledger = json.loads(c_reference.read_text())
    if (
        digest(root / "observed/SHA256SUMS") != OBSERVED
        or digest(ref / "SHA256SUMS") != ledger["split"]["evaluation"]
    ):
        raise ValueError("evaluation ledger mismatch")
    idx = dict(
        line.split("  ", 1)[::-1]
        for line in (ref / "SHA256SUMS").read_text().splitlines()
    )
    targets = json.loads(checked(ref, idx, "reference.json").read_text())["frames"]
    models = {}
    for key, package in (("fixed", fixed), ("high", high)):
        receipt = json.loads((package / "input.json").read_text())
        path = package / "bundle/static.npz"
        if receipt["input_npz_sha256"] != digest(path):
            raise ValueError("unsealed initializer")
        with np.load(path) as d:
            models[key] = {name: d[name] for name in ("xyz", "rgb")}
    out.mkdir(parents=True, exist_ok=False)
    right = {r["source_index"]: r for _, r in camera_rows(root)}
    right_lidar = np.array(ledger["right_from_left"]) @ np.array(
        json.loads((root / "kitti.json").read_text())["source"][
            "rotation_translation_chain"
        ]["T_camera_lidar"]
    )
    totals, poses, truths = {}, [], []
    for row, lock in zip(targets, ledger["rows"], strict=True):
        i = row["source_index"]
        if row["frame_id"] != lock["target"]:
            raise ValueError("CAM03 target order differs")
        rgb = checked(ref, idx, row["rgb_path"])
        depth = np.load(checked(ref, idx, row["depth_path"]))
        pairs = [("CAM02", row, np.array(Image.open(rgb)), depth, digest(rgb))]
        if i < 49:  # exact nine CAM03 evaluation instants in C's round 7 AnyView window
            r = right[i]
            file = kitti._fetch(f"{kitti.DRIVE}/image_03/data/{i:010d}.png", 2500000)
            rgb_hash = hashlib.sha256(file).hexdigest()
            cloud = np.load(checked(ref, idx, row["lidar_path"]))
            z, _, _ = _z_buffer(
                cloud[:, :3],
                np.array(r["K"]) @ right_lidar[:3],
                right_lidar,
                (r["image_width"], r["image_height"]),
            )
            if (
                rgb_hash != lock["right_rgb_sha"]
                or hashlib.sha256(z.tobytes()).hexdigest() != lock["right_depth_sha"]
            ):
                raise ValueError("right image or laser projection differs from C")
            pairs.append(("CAM03", r, np.array(Image.open(BytesIO(file))), z, rgb_hash))
        for name, r, im, z, rgb_hash in pairs:
            cam = camera(r)
            label = f"{name}-{i:04d}"
            poses.append(
                dict(
                    id=label,
                    timestamp_ns=r["timestamp_ns"],
                    size=[r["image_width"], r["image_height"]],
                    K_edge=cam["K"].tolist(),
                    T_world_camera=cam["T_world_camera"].tolist(),
                )
            )
            truths.append(
                dict(
                    id=label,
                    rgb_sha256=rgb_hash,
                    z_float32_sha256=hashlib.sha256(z.tobytes()).hexdigest(),
                )
            )
            truth_dir = out / "private-truth"
            truth_dir.mkdir(exist_ok=True)
            np.savez_compressed(truth_dir / (label + ".npz"), rgb=im, z=z)
            pred = {key: raster(data, cam) for key, data in models.items()}
            y, x = np.ogrid[: z.shape[0], : z.shape[1]]
            # Right-side car and post beside it, hand-marked from the held-out CAM02 frame 34.
            regions = {
                "all": z > 0,
                "shared": (z > 0) & (pred["fixed"][0] > 0) & (pred["high"][0] > 0),
            }
            if name == "CAM02" and i == 34:
                regions["front_vehicle_roi"] = (
                    (z > 0) & (x >= 696) & (x < 875) & (y >= 175) & (y < 267)
                )
                regions["roadside_post_roi"] = (
                    (z > 0) & (x >= 904) & (x < 919) & (y >= 58) & (y < 219)
                )
                canvas = Image.new("RGB", (864, 266), "white")
                draw = ImageDraw.Draw(canvas)
                for j, (title, pixels) in enumerate(
                    [
                        ("CAM02 measured", im),
                        ("48k geometry", pred["fixed"][1]),
                        ("120k geometry", pred["high"][1]),
                    ]
                ):
                    tile = Image.fromarray(pixels).crop((656, 40, 944, 280))
                    td = ImageDraw.Draw(tile)
                    for bounds in ((696, 175, 874, 266), (904, 58, 918, 218)):
                        x0, y0, x1, y1 = bounds
                        td.rectangle(
                            (x0 - 656, y0 - 40, x1 - 656, y1 - 40), outline="orange"
                        )
                    canvas.paste(tile, (288 * j, 26))
                    draw.text((288 * j + 6, 7), title, fill="black")
                canvas.save(out / "frame34-rois.png")
            for region, mask in regions.items():
                for key, pr in pred.items():
                    k = f"{name}/{region}/{key}"
                    totals[k] = totals.get(k, np.zeros(5)) + measures(pr, (z, im), mask)
    put(out / "target-poses.json", poses)
    put(
        out / "measurements.json",
        dict(
            mode="offline_full_sequence_metric_point_projection",
            truth=truths,
            scores={k: summary(v) for k, v in totals.items()},
            target_poses_sha256=digest(out / "target-poses.json"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "fixed", "high", "c_reference", "out"):
        p.add_argument(arg, type=Path)
    evaluate(**vars(p.parse_args()))
