#!/usr/bin/env python3
"""Does baking diffusion keyframes into the splat colours help? Fixed eval views: Difix output = target. Then bake N
keyframes along a live-like path (other views), and compare the plain render to the targets before / after."""
import math
import os
import sys

import cv2
import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "rt"))
from server import Baker, Renderer, Scene  # noqa: E402
from rv.difix import Difix  # noqa: E402

bundle, weights, n_bake = sys.argv[1], sys.argv[2], int(sys.argv[3])
difix = Difix("nvidia/difix_ref", (768, 432), lora=weights, stabilize=0)
rend = Renderer(1280, 720, difix=None, car_mesh="", nf="", traffic_mesh="/workspace/traffic_mesh.npz")
sc = Scene(bundle)
baker = Baker(rend.spl.f, rend.W)
rng = np.random.default_rng(1)
evals = [(rng.uniform(0, sc.duration), rng.uniform(0, 2 * math.pi), math.radians(rng.uniform(10, 40)), rng.uniform(8, 20))
         for _ in range(20)]


def views():
    out = []
    for t, az, el, d in evals:
        img, i, z, T, _ = rend.render(sc, t, az, el, d, False)
        out.append((img.clone(), i))
    return out


def err(imgs, tgts):
    return float(np.mean([(a - b).abs().mean().item() for (a, _), b in zip(imgs, tgts)]))


before = views()
with torch.inference_mode():
    tgts = [difix(img, sc.front[i]) for img, i in before]
print(f"plain render vs Difix target, before baking: L1 {err(before, tgts):.4f}", flush=True)
for k in range(n_bake):
    t = (k * 0.05) % sc.duration
    az = math.pi + 0.8 * math.sin(k / 25)
    img, i, z, T, _ = rend.render(sc, t, az, math.radians(25 + 10 * math.sin(k / 40)), 14.0, False)
    with torch.inference_mode():
        out = difix(img, sc.front[i])
    baker(sc, out.clone(), z.clone(), T.clone())
    if (k + 1) % 100 == 0:
        print(f"  baked {k + 1}: L1 {err(views(), tgts):.4f}  (colour drift {float((sc.col - sc.col0).abs().mean()):.4f})", flush=True)
after = views()
strip = [torch.cat([b[0], a[0], t_], 0) for b, a, t_ in list(zip(before, after, tgts))[:4]]
im = (torch.cat(strip, 1).clamp(0, 1) * 255).byte().cpu().numpy()
cv2.imwrite("/workspace/bake_check.jpg", cv2.resize(im, (im.shape[1] // 3, im.shape[0] // 3))[..., ::-1])
