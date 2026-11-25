#!/usr/bin/env python3
"""Training data for the real-time neural fixer (rv/nf.py): short camera sequences through the live scenes, rendered
exactly like the live server (world only, no car / path), each frame paired with the fine-tuned Difix output.
Camera paths mimic a viewer: the drive plays, the orbit angle / height / distance drift.
  python tools/make_nf_data.py --bundles /workspace/bundles_live --out /workspace/nfdata --seqs 500 --difix-weights W
Writes one npz per sequence: raw, tgt (jpg bytes, 768x432), z (float16, 768x432), T (4x4 world->camera), f (focal)."""
import argparse
import math
import os
import sys
import time

import cv2
import numpy as np
import torch
import torch.nn.functional as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "rt"))
from server import Renderer, Scene  # noqa: E402


def jpg(x):
    return np.frombuffer(cv2.imencode(".jpg", (x.clamp(0, 1) * 255).byte().cpu().numpy()[..., ::-1],
                                      [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes(), np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundles", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seqs", type=int, default=500, help="sequences per scene")
    ap.add_argument("--len", type=int, default=3)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--difix-model", default="nvidia/difix_ref")
    ap.add_argument("--difix-weights", default="")
    ap.add_argument("--size", default="768x432")
    a = ap.parse_args()
    from rv.difix import Difix
    w, h = (int(v) for v in a.size.split("x"))
    difix = Difix(a.difix_model, (w, h), lora=a.difix_weights or None, stabilize=0)
    rend = Renderer(1280, 720, difix=None, car_mesh="")
    fs = rend.spl.f * w / 1280
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(0)
    t0 = time.time()
    for name in sorted(os.listdir(a.bundles)):
        if not os.path.exists(os.path.join(a.bundles, name, "timeline.json")):
            continue
        sc = Scene(os.path.join(a.bundles, name))
        for s in range(a.seqs):
            fn = os.path.join(a.out, f"{name}_{s:04d}.npz")
            if os.path.exists(fn):
                continue
            t = rng.uniform(0, sc.duration - a.len / a.fps)
            az, el = rng.uniform(0, 2 * math.pi), math.radians(rng.uniform(6, 50))
            dist = math.exp(rng.uniform(math.log(6), math.log(30)))
            daz, del_, ddist = rng.normal(0, 0.6), rng.normal(0, 0.15), rng.normal(0, 2.0)   # per second
            speed = rng.choice([0.0, 1.0, 1.0, 2.0])
            raw, tgt, zz, TT = [], [], [], []
            for k in range(a.len):
                dt = k / a.fps
                img, i, z, T, _ = rend.render(sc, t + speed * dt, az + daz * dt, el + del_ * dt,
                                              max(4.0, dist + ddist * dt), False)
                with torch.inference_mode():
                    rs = F.interpolate(img.permute(2, 0, 1)[None], size=(h, w), mode="area")[0].permute(1, 2, 0)
                    out = difix(rs.contiguous(), sc.front[i])
                    zs = F.interpolate(torch.nan_to_num(z, posinf=1e4)[None, None], size=(h, w), mode="nearest")[0, 0]
                raw.append(jpg(rs))
                tgt.append(jpg(out))
                zz.append(zs.half().cpu().numpy())
                TT.append(T.cpu().numpy())
            np.savez(fn, raw=np.array(raw, dtype=object), tgt=np.array(tgt, dtype=object), z=np.stack(zz),
                     T=np.stack(TT), f=np.float32(fs))
            if s % 100 == 0:
                print(f"{time.strftime('%H:%M:%S')} {name} {s}/{a.seqs} ({time.time() - t0:.0f} s)", flush=True)
    print("NF_DATA_DONE", flush=True)


if __name__ == "__main__":
    main()
