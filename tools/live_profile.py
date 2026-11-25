#!/usr/bin/env python3
"""Where does a live frame's time go? Renderer pieces timed with CUDA syncs (no Difix running)."""
import math
import os
import sys
import time

import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "rt"))
from server import Renderer, Scene  # noqa: E402

rend = Renderer(1280, 720, difix=None, car_mesh="/workspace/car_mesh.npz", nf="", traffic_mesh=sys.argv[2] if len(sys.argv) > 2 else "")
sc = Scene(sys.argv[1])


def bench(fn, n=40):
    for _ in range(5):
        fn()
    torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(n):
        fn()
    torch.cuda.synchronize()
    return (time.time() - t0) / n * 1e3


k = [0]


def frame():
    k[0] += 1
    return rend.render(sc, 5 + k[0] / 60, math.pi, math.radians(28), 14.0, False)


print(f"traffic={'on' if rend.traffic else 'off'}: render {bench(frame):.1f} ms", flush=True)
img, i, z, T, _ = frame()
if rend.traffic:
    tv = sc.traffic_at(8.0)
    print(f"  traffic only ({len(tv)} vehicles): {bench(lambda: rend.traffic.render(T, tv, rend.spl.f, 1280, 720)):.1f} ms")
key = (img.clone(), z.clone(), T.clone())
print(f"  temporal blend: {bench(lambda: rend.tblend(img, z, T, key)):.1f} ms")
