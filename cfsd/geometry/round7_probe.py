"""CPU integration checks for the B training rig, upstream view loader and trained SPZ streams."""

import argparse
import gzip
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch

from rv.sources import load_rig
from tools import train_gs
from tools.export_web3d import decode_spz
from .round7_rig import ROOT, digest, put


def verify_export(directory, package):
    directory.mkdir()
    src = directory / "bundle"
    src.mkdir()
    shutil.copyfile(package / "bundle/timeline.json", src / "timeline.json")
    # Synthetic impulses away from the ego corridor, deliberately unsorted.
    xyz = np.array([[9, 5, 0], [5, 5, 0], [7, 5, 0]], np.float32)
    scales = np.array([[0.05, 0.13, 0.08], [0.12, 0.06, 0.21], [0.09, 0.16, 0.25]])
    quats = np.array([[-0.8, 0.6, 0, 0], [1.0, 0, 0, 0], [0.6, 0, 0, 0.8]])
    opacity = np.array([0.17, 0.91, 0.52])
    np.savez(
        src / "static.npz",
        xyz=xyz,
        rgb=np.full((3, 3), 128, dtype=np.uint8),
        w=np.ones(3),
        sigma=0.08,
        scales=scales,
        quats=quats,
        opacity=opacity,
    )
    web = directory / "web"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/export_web3d.py"), str(src), str(web)],
        check=True,
    )
    data = (web / "static.spz").read_bytes()
    positions, _, alpha, _ = decode_spz(data)
    raw = gzip.decompress(data)
    n = struct.unpack_from("<I", raw, 8)[0]
    if n != 3 or len(raw) != 16 + n * 19:
        raise ValueError("unexpected SPZ v2 field layout")
    order = [np.flatnonzero((xyz == p).all(axis=1)).item() for p in positions]
    buf = np.frombuffer(raw, dtype=np.uint8, offset=16 + 13 * n)
    linear = np.exp(buf[: 3 * n].reshape(n, 3).astype(float) / 16 - 10)
    rotation = buf[3 * n :].reshape(n, 3) / 127.5 - 1
    expected = (quats * np.sign(quats[:, :1]))[order, 1:]
    errors = [
        float(abs(linear / scales[order] - 1).max()),
        float(abs(rotation - expected).max()),
        float(abs(alpha - opacity[order]).max()),
    ]
    if any(
        e > t
        for e, t in zip(errors, [np.expm1(1 / 32), 1 / 255 + 1e-8, 0.5 / 255 + 1e-7])
    ):
        raise ValueError(f"anisotropic field quantization mismatch {errors}")
    return dict(
        points=n,
        spz_sha256=digest(web / "static.spz"),
        bytes=len(data),
        max_scale_relative_error=errors[0],
        max_quat_xyz_error=errors[1],
        max_opacity_error=errors[2],
    )


def probe(b_training, package, out):
    b_index = digest(b_training / "SHA256SUMS")
    if b_index != "1271eccfdeffd3af9a353c37389162560dd0525d00c79cfcde62b4c008200bd1":
        raise ValueError("unexpected B v7 training index")
    for line in (b_training / "SHA256SUMS").read_text().splitlines():
        expected, path = line.split("  ", 1)
        if digest(b_training / path) != expected:
            raise ValueError(f"B asset mismatch: {path}")
    b, d = load_rig(str(b_training)), load_rig(str(package / "rig"))
    if len(b.master) != len(d.master) or len(d.master) != 41:
        raise ValueError("timeline truncated")
    for src, dst in zip(b.frames["front"], d.frames["CAM02"], strict=True):
        k = src.K.copy()
        k[:2, 2] += 0.5
        if not (
            np.array_equal(k, dst.K)
            and src.t == dst.t
            and np.array_equal(src.T_world_ego, dst.T_world_ego)
            and np.array_equal(src.T_ego_cam, dst.T_ego_cam)
            and digest(Path(src.path)) == digest(Path(dst.path))
        ):
            raise ValueError("B CAM02 training rig diverges")
    # Select CPU storage solely for the original photo-loader and mask projection.
    train_gs.DEV = torch.device("cpu")
    views = train_gs.load_views(d, len(d.master), 0.5)
    masks = train_gs.ego_masks(
        d, json.loads((package / "bundle/timeline.json").read_text()), views
    )
    out.mkdir(parents=True, exist_ok=False)
    result = dict(
        b_training_index=b_index,
        matched_exposures=len(views),
        training_rgb_shape=list(views[0]["img"].shape),
        ego_mask_pixels=int(masks["CAM02"].sum()),
        anisotropic_export=verify_export(out / "diagnostic", package),
    )
    put(out / "probe.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("b_training", "package", "out"):
        p.add_argument(key, type=Path)
    probe(**vars(p.parse_args()))
