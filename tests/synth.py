"""Smoke test without the depth model: a synthetic street canyon (road + two building walls + a box), seen by six
nuScenes-like cameras on a car driving forward and turning. If the geometry is right, the chase view shows one
coherent street whose checker pattern does not smear over time.

  python tests/synth.py --out out/synth
"""
import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run as R  # noqa: E402
from rv.geom import make_T, quat_to_rot  # noqa: E402

CAMS = [("CAM_FRONT_LEFT", 55), ("CAM_FRONT", 0), ("CAM_FRONT_RIGHT", -55), ("CAM_BACK_LEFT", 110),
        ("CAM_BACK", 180), ("CAM_BACK_RIGHT", -110)]


def cam_extr(yaw_deg):
    # camera looks along ego +x rotated by yaw; OpenCV axes: z fwd, x right, y down
    y = math.radians(yaw_deg)
    f = np.array([math.cos(y), math.sin(y), 0])
    r = np.array([math.sin(y), -math.cos(y), 0])
    d = np.array([0, 0, -1.0])
    return make_T(np.stack([r, d, f], 1), np.array([1.5, 0, 1.6]))


def raycast(T_wc, K, w, h):
    v, u = np.mgrid[0:h, 0:w].astype(np.float64)
    dirs_c = np.stack([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], np.ones_like(u)], -1)
    dirs = dirs_c @ T_wc[:3, :3].T
    o = T_wc[:3, 3]
    best = np.full((h, w), np.inf)
    col = np.zeros((h, w, 3), np.uint8)

    def hit(tv, pts_fn, color_fn):
        nonlocal best
        m = (tv > 0.05) & (tv < best)
        P = o + dirs * tv[..., None]
        ok = m & pts_fn(P)
        best = np.where(ok, tv, best)
        col[ok] = color_fn(P[ok])

    with np.errstate(divide="ignore", invalid="ignore"):
        tz = (0 - o[2]) / dirs[..., 2]
        hit(tz, lambda P: np.ones(P.shape[:2], bool),
            lambda P: np.where((((np.floor(P[:, 0] / 2) + np.floor(P[:, 1] / 2)) % 2) == 0)[:, None],
                               [90, 90, 95], [150, 150, 155]).astype(np.uint8))
        for wy, base in ((9.0, (190, 120, 80)), (-9.0, (80, 140, 190))):
            ty = (wy - o[1]) / dirs[..., 1]
            hit(ty, lambda P: P[..., 2] < 14,
                lambda P, b=base: (np.array(b) * (0.6 + 0.4 * ((np.floor(P[:, 0] / 3) % 2)[:, None]))).astype(np.uint8))
        # a box (parked van) at x=30..35, y=3..5
        for tx_plane in (30.0,):
            tx = (tx_plane - o[0]) / dirs[..., 0]
            hit(tx, lambda P: (P[..., 1] > 3) & (P[..., 1] < 5) & (P[..., 2] < 2.2),
                lambda P: np.tile([230, 200, 40], (len(P), 1)).astype(np.uint8))
    best[~np.isfinite(best)] = 0
    # depth along the optical axis (z), as a depth model reports it
    z = best  # dirs_c has z = 1, so the ray parameter is the z depth
    return z.astype(np.float32), col


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/synth")
    ap.add_argument("--n", type=int, default=36)
    ap.add_argument("--memory", default="fuse")
    args = ap.parse_args()
    w, h = 384, 216
    K = np.array([[300.0, 0, w / 2], [0, 300.0, h / 2], [0, 0, 1]])
    track, times = [], []
    x, y, yaw = 0.0, 0.0, 0.0
    for i in range(args.n):
        times.append(i / 12)
        track.append(make_T(quat_to_rot([math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]), np.array([x, y, 0.0])))
        x += 0.9 * math.cos(yaw)
        y += 0.9 * math.sin(yaw)
        yaw += 0.004 if i > 12 else 0

    def frames(i):
        out = []
        for _, yawd in CAMS:
            T_wc = track[i] @ cam_extr(yawd)
            d, c = raycast(T_wc, K, w, h)
            out.append((T_wc, K, d, c, None))
        return out

    a = argparse.Namespace(fuse_device="cpu", voxel=0.1, radius=70, max_age=12, W=640, H=360, fov=62, cam_back=10.5,
                           cam_up=4.8, out_fps=None, interp=1, ffmpeg="ffmpeg", stride=1, min_depth=1.0, max_depth=60,
                           splat=1.3, max_r=3, fill=2, fog=220, path_s=4.0, insets=1, inset_h=60, views="chase",
                           render="points", clean_views="", export_every=0, static="points", live="none",
                           memory=args.memory, wmax=8.0, gs_scale=0.7, ground=0, grade=1)
    os.makedirs(args.out, exist_ok=True)
    st = R.reality_loop(a, frames, track, times, os.path.join(args.out, "synth"), "synthetic street")
    print(st)


if __name__ == "__main__":
    main()
