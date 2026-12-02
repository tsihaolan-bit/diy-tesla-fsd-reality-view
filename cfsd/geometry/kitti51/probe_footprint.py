"""Measure where current unmasked KITTI samples could contribute to F's native ROI."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import cv2
import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def run(rig, compare, camera_project, trajectory_module, output):
    if (
        hashlib.sha256(compare.read_bytes()).hexdigest()
        != "5c66c5e113d637b34b03c1afea45631483a8e84457aa8a971895591511f84a51"
    ):
        raise ValueError("Expected F's published three-panel 2.500 s PNG")
    spec = importlib.util.spec_from_file_location("e_trajectory", trajectory_module)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rg = read(rig / "rig.json")
    left = rg["frames"]["image_02"]
    origin = np.array(left[0][2])[:3, 3]
    frames = []
    for t, _, matrix in left:
        m = np.array(matrix)
        m[:3, 3] -= origin
        frames.append(dict(t=t - left[0][0], T_we=m.ravel().tolist(), ground=m[2, 3]))
    model = module.Trajectory(frames)
    prior = read(camera_project)["cameras"][-1]
    anchor, _ = model.sample(2.0, "side")
    if (
        np.linalg.norm(np.array(anchor["eye"])[[0, 2]] - np.array(prior["eye"])[[0, 2]])
        > 0.01
    ):
        raise ValueError("2.0 s anchor disagrees with F horizontal camera pose")
    offset = prior["eye"][1] - anchor["eye"][1]
    cam, frame = model.sample(2.5, "side")

    def world(p):
        return np.array([p[0], -p[2], p[1] + offset])

    eye, ctr = world(cam["eye"]), world(cam["ctr"])
    forward = ctr - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    basis = np.array([right, -np.cross(right, forward), forward])
    focal = 360 / np.tan(np.deg2rad(cam["fov"] * 0.5))
    native = cv2.imread(str(compare))[48:, :1280]
    roi = np.zeros(native.shape[:2], bool)
    roi[:265, 320:880] = True
    pale = roi & (native.min(2) > 202) & (np.ptp(native, axis=2) < 42)
    cover = np.zeros((720, 1280), np.uint8)
    near = 1e6
    for j in range(frame - 1, frame + 2):
        for c, d in rg["cams"].items():
            K = np.array(d["K"])
            depth = np.asarray(
                np.load(
                    next((rig / "cache").glob("*/" + c + ".depth.npy")), mmap_mode="r"
                )[j],
                np.float32,
            )
            y, x = np.nonzero((depth > 1) & (depth < 35))
            z = depth[y, x]
            p = np.c_[(x - K[0, 2]) * z / K[0, 0], (y - K[1, 2]) * z / K[1, 1], z]
            m = np.array(rg["frames"][c][j][2]) @ d["T_ego_cam"]
            p = p @ m[:3, :3].T + m[:3, 3] - origin
            # Include both neighbouring exposures, a +/-1 m ground-height sweep, and pixels just outside the image.
            pad = 80
            layer = np.zeros((720 + 2 * pad, 1280 + 2 * pad), np.uint8)
            for dz in np.linspace(-1, 1, 21):
                pc = (p - eye - [0, 0, dz]) @ basis.T
                uv = np.rint(
                    [640 + pad, 360 + pad]
                    + pc[:, :2] * focal / np.maximum(pc[:, 2:], 0.001)
                ).astype(int)
                hit = (
                    (pc[:, 2] > 0.1)
                    & (uv[:, 0] >= 0)
                    & (uv[:, 0] < layer.shape[1])
                    & (uv[:, 1] >= 0)
                    & (uv[:, 1] < layer.shape[0])
                )
                if hit.any():
                    near = min(near, float(pc[hit, 2].min()))
                    layer[uv[hit, 1], uv[hit, 0]] = 255
            cover |= cv2.dilate(layer, np.ones((2 * pad + 1, 2 * pad + 1), np.uint8))[
                pad:-pad, pad:-pad
            ]
    outside = pale & (cover == 0)
    result = dict(
        exposure=frame,
        ground_offset_from_2s_anchor_m=float(offset),
        height_sweep_m=[-1, 1],
        pixel_margin=80,
        nearest_visible_sample_m=near,
        roi=[320, 0, 880, 265],
        pale_pixels=int(pale.sum()),
        outside=int(outside.sum()),
        outside_fraction=float(outside.sum() / pale.sum()),
        reference_sha256=hashlib.sha256(compare.read_bytes()).hexdigest(),
    )
    output.mkdir(parents=True, exist_ok=True)
    vis = native.copy()
    marked = roi & (cover != 0)
    vis[marked] = (0.6 * vis[marked] + [65, 0, 0]).astype(np.uint8)
    cv2.rectangle(vis, (320, 0), (879, 264), (0, 160, 255), 2)
    cv2.imwrite(str(output / "current-footprint.jpg"), vis)
    (output / "current-footprint.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("rig", "compare", "camera_project", "trajectory_module", "output"):
        ap.add_argument(name, type=Path)
    run(**vars(ap.parse_args()))
