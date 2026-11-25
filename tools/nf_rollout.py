#!/usr/bin/env python3
"""Check the neural fixer over a long live-like rollout: frames t0..t1 from the Tesla view, with its previous output
fed back (as live) or not. Saves a strip of frames and prints mean brightness / distance to the raw render over time."""
import math
import os
import sys

import cv2
import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "rt"))
from server import Renderer, Scene  # noqa: E402

nf_path, bundle, out = sys.argv[1], sys.argv[2], sys.argv[3]
rend = Renderer(1280, 720, difix=None, car_mesh="", nf=nf_path, traffic_mesh="/workspace/traffic_mesh.npz")
sc = Scene(bundle)
rows = []
for feed in (True, False):
    rend.nf.reset()
    rend.nf.feedback = feed
    strip, stats = [], []
    for k in range(120):
        t = 4.0 + k / 30
        img, i, z, T, _ = rend.render(sc, t, math.pi + 0.3 * math.sin(k / 40), math.radians(28), 14.0, False)
        fx = rend.nf(img, z, T)
        stats.append((float(fx.mean()), float((fx - img).abs().mean())))
        if k in (0, 40, 80, 119):
            strip.append((torch.cat([img, fx], 0).clamp(0, 1) * 255).byte().cpu().numpy())
    rows.append(np.concatenate(strip, 1))
    s = np.array(stats)
    print(f"{'feedback' if feed else 'per-frame + TAA'}: brightness {s[0, 0]:.3f} -> {s[-1, 0]:.3f}; |fix - raw| {s[:10, 1].mean():.3f} (first 10) "
          f"-> {s[-10:, 1].mean():.3f} (last 10)")
im = np.concatenate(rows, 0)
cv2.imwrite(out, cv2.resize(im, (im.shape[1] // 3, im.shape[0] // 3))[..., ::-1])
