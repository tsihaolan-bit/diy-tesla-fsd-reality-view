"""Synthetic scene bundle for the browser viewer (tools/export_web3d.py + viewer/viewer3d.html).

A 150 m street: road with lane marks, sidewalks, two windowed building walls, some boxes, an ego car driving along it
and two moving "cars" as object points, 60 frames @ 12 fps. Same format as run.py --bundle.

  python tests/web3d_synth.py BUNDLE_DIR [--scale 1.0]
  python tools/export_web3d.py BUNDLE_DIR OUT_DIR
  python -m http.server 8801 --directory <parent of OUT_DIR>   ->   viewer3d.html?d=OUT_DIR (copy viewer3d.html next to it)
"""
import argparse
import json
import math
import os

import numpy as np

V = 0.08          # static grid
VO = 0.04         # object grid
L = 150.0         # street length (m)


def grid(x0, x1, y0, y1, z0, z1, step):
    """Points of an axis-aligned rectangle (exactly one of the three ranges is degenerate)."""
    ax = [np.arange(a, b + 1e-6, step) if b > a else np.array([a]) for a, b in ((x0, x1), (y0, y1), (z0, z1))]
    g = np.meshgrid(*ax, indexing="ij")
    return np.stack([c.reshape(-1) for c in g], 1).astype(np.float32)


def box_surface(c, size, step):
    cx, cy, cz = c
    sx, sy, sz = size
    faces = [grid(cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz + s * sz / 2, cz + s * sz / 2, step) for s in (-1, 1)]
    faces += [grid(cx - sx / 2, cx + sx / 2, cy + s * sy / 2, cy + s * sy / 2, cz - sz / 2, cz + sz / 2, step) for s in (-1, 1)]
    faces += [grid(cx + s * sx / 2, cx + s * sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2, step) for s in (-1, 1)]
    return np.concatenate(faces)


def street(scale, rng):
    s = V / scale
    pts, cols = [], []

    def add(p, f):
        pts.append(p)
        cols.append(np.clip(f(p), 0, 255).astype(np.uint8))

    # road (z = 0) with dashed centre line and edge lines, asphalt noise
    def road(p):
        c = np.tile(np.array([[72, 72, 76]], np.float32), (len(p), 1)) + rng.normal(0, 4, (len(p), 1))
        dash = (np.abs(p[:, 1]) < 0.08) & ((p[:, 0] % 6) < 3)
        edge = (np.abs(np.abs(p[:, 1]) - 4.6) < 0.08)
        c[dash | edge] = (235, 235, 225)
        return c
    add(grid(-30, L, -5, 5, 0, 0, s), road)
    # sidewalks (slightly raised)
    for sgn in (-1, 1):
        y0, y1 = sorted((sgn * 5.0, sgn * 8.0))
        add(grid(-30, L, y0, y1, 0.15, 0.15, s), lambda p: np.where(((p[:, 0] // 1.2 + p[:, 1] // 1.2) % 2 > 0)[:, None], 150, 135) * np.ones((1, 3)))
        add(grid(-30, L, sgn * 5.0, sgn * 5.0, 0, 0.15, s), lambda p: np.full((len(p), 3), 120.0))
    # building walls with window grid; each building another tint
    tints = [(176, 98, 70), (190, 180, 160), (110, 130, 160), (200, 160, 90), (150, 150, 150)]
    for sgn, h in ((-1, 14.0), (1, 18.0)):
        y = sgn * 8.0
        for k, x0 in enumerate(np.arange(-30, L, 30.0)):
            tint = np.array(tints[(k + (sgn > 0) * 2) % len(tints)], np.float32)

            def wall(p, tint=tint):
                u, v = p[:, 0] % 3.0, p[:, 2] % 3.2
                win = (u > 0.7) & (u < 2.3) & (v > 1.0) & (v < 2.6) & (p[:, 2] > 2.5)
                c = np.tile(tint, (len(p), 1))
                c[win] = (60, 85, 120) if k % 2 else (230, 210, 140)
                return c
            add(grid(x0, x0 + 30, y, y, 0.15, h, s), wall)
    # a few boxes: parked cars and a bus stop on the sidewalks, a tree trunk + crown
    for x, sgn, col in ((20, 1, (180, 40, 40)), (45, -1, (40, 90, 170)), (70, 1, (230, 230, 235)), (100, -1, (30, 30, 34)), (125, 1, (210, 170, 40))):
        add(box_surface((x, sgn * 3.4, 0.75), (4.2, 1.8, 1.4), s), lambda p, col=col: np.tile(np.array(col, np.float32), (len(p), 1)))
    for x in (35, 85, 115):
        add(box_surface((x, -6.5, 1.5), (0.4, 0.4, 3.0), s), lambda p: np.tile(np.array([90, 60, 40], np.float32), (len(p), 1)))
        add(box_surface((x, -6.5, 4.0), (2.4, 2.4, 2.4), s), lambda p: np.tile(np.array([50, 130, 60], np.float32), (len(p), 1)) + rng.normal(0, 12, (len(p), 1)))
    xyz = np.concatenate(pts)
    rgb = np.concatenate(cols)
    xyz += rng.normal(0, 0.008, xyz.shape).astype(np.float32)
    w = rng.uniform(1, 40, len(xyz)).astype(np.float32)
    return xyz, rgb, w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--scale", type=float, default=1.0, help="point density factor (1 = 0.08 m grid)")
    ap.add_argument("--frames", type=int, default=60)
    a = ap.parse_args()
    rng = np.random.default_rng(1)
    for d in ("objects", "front"):
        os.makedirs(os.path.join(a.out, d), exist_ok=True)
    xyz, rgb, w = street(a.scale, rng)
    np.savez(os.path.join(a.out, "static.npz"), xyz=xyz, rgb=rgb, w=w, sigma=np.float32(V * 0.7), voxel=np.float32(V))
    print(f"static: {len(xyz):,} points")
    fps, frames = 12.0, []
    for i in range(a.frames):
        t = i / fps
        x = 2.0 + 9.0 * t                                    # ~32 km/h
        y = -1.8 + 0.6 * math.sin(x / 14.0)                  # gentle weave
        yaw = math.atan2(0.6 / 14.0 * math.cos(x / 14.0), 1.0)
        c, s = math.cos(yaw), math.sin(yaw)
        T = [[c, -s, 0, x], [s, c, 0, y], [0, 0, 1, 0.0], [0, 0, 0, 1]]
        objs = None
        # a lead car (same lane, 18 m ahead, slightly slower) and an oncoming car in the other lane
        lead = box_surface((x + 18 - 1.0 * t, -1.8, 0.72), (4.4, 1.8, 1.4), VO)
        lead_c = np.tile(np.array([200, 30, 30], np.float32), (len(lead), 1))
        lead_c[(lead[:, 2] > 1.0) & (lead[:, 2] < 1.4)] = (40, 50, 70)
        onc = box_surface((x + 60 - 14.0 * t, 1.8, 0.72), (4.4, 1.8, 1.4), VO)
        onc_c = np.tile(np.array([30, 120, 210], np.float32), (len(onc), 1))
        pts = np.concatenate([lead, onc]) + rng.normal(0, 0.004, (len(lead) + len(onc), 3)).astype(np.float32)
        cols = np.concatenate([lead_c, onc_c]).astype(np.uint8)
        objs = f"objects/f{i:05d}.npz"
        np.savez(os.path.join(a.out, objs), xyz=pts.astype(np.float32), rgb=cols)
        # front photo stand-in
        import cv2
        img = np.zeros((360, 640, 3), np.uint8)
        img[:] = np.linspace((200, 170, 130), (120, 110, 100), 360, dtype=np.float32)[:, None, :].astype(np.uint8)
        cv2.fillPoly(img, [np.array([[180, 360], [460, 360], [330, 200], [310, 200]])], (76, 72, 72))
        cv2.putText(img, f"front cam  frame {i}  t={t:.2f}s", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        cv2.imwrite(os.path.join(a.out, "front", f"f{i:05d}.jpg"), img)
        frames.append({"t": t, "T_we": sum(T, []), "ground": 0.0, "objects": objs, "front": f"front/f{i:05d}.jpg"})
    json.dump({"title": "synthetic street", "fps": fps, "voxel": V, "sigma": V * 0.7, "obj_voxel": VO, "obj_sigma": VO * 0.7,
               "car": {"length": 4.65, "width": 1.9, "height": 1.47, "rear_overhang": 1.0}, "frames": frames},
              open(os.path.join(a.out, "timeline.json"), "w"))


if __name__ == "__main__":
    main()
