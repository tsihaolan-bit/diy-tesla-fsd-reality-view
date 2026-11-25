#!/usr/bin/env python3
"""Shareable video of a live scene at the best quality: every frame rendered (trained splats, traffic models, ego car,
path) at full size, cleaned by the fine-tuned Difix, steadied with the depth-reprojected temporal blend, camera feeds
on top, no debug text, x264 CRF 16.

  python tools/render_share.py --bundle /workspace/bundles_live/av2-04994d08 --src LOG --out OUT.mp4
"""
import argparse
import math
import os
import subprocess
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--src", required=True, help="source log (camera feeds on top)")
    ap.add_argument("--kind", default="av2")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--difix-size", default="1280x720")
    ap.add_argument("--difix-weights", default="/workspace/difix_ft/difix_ft.pt")
    ap.add_argument("--alpha", type=float, default=0.3, help="temporal blend per 1/60 s (0.3 -> 0.51 per frame at 30 fps)")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=-1.0)
    a = ap.parse_args()
    from rv.difix import Difix
    from rv.sources import load_av2, load_nuscenes, load_rig
    W, H = (int(v) for v in a.size.split("x"))
    dw, dh = (int(v) for v in a.difix_size.split("x"))
    difix = Difix("nvidia/difix_ref", (dw, dh), lora=a.difix_weights or None, stabilize=0)
    rend = Renderer(W, H, difix=None, car_mesh="/workspace/car_mesh.npz", nf="", traffic_mesh="/workspace/traffic_mesh.npz")
    rend.tblend.alpha = a.alpha
    sc = Scene(a.bundle)
    src = {"av2": lambda: load_av2(a.src), "nuscenes": lambda: load_nuscenes(a.src, ""),
           "rig": lambda: load_rig(a.src)}[a.kind]()
    feed_cams = [c for c in ("ring_side_left", "ring_front_left", "ring_front_center", "ring_front_right", "ring_side_right")
                 if c in src.cams] or src.cams[:5]
    fh = int(H * 0.17)
    t1 = sc.duration if a.t1 < 0 else a.t1
    n = int((t1 - a.t0) * a.fps)
    ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-", "-c:v", "libx264", "-preset", "slow",
                           "-crf", str(a.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out],
                          stdin=subprocess.PIPE)
    feed_cache = {}

    def feeds(i):
        if i in feed_cache:
            return feed_cache[i]
        m = src.master[min(i, len(src.master) - 1)][1]
        tiles = []
        for c in feed_cams:
            im = cv2.imread(src.frames[c][m[c]].path)[..., ::-1]
            h0, w0 = im.shape[:2]
            if h0 > w0:                                        # portrait front camera: a 4:3 band at the horizon
                bh = int(w0 * 3 / 4)
                y0 = int(np.clip(h0 * 0.45 - bh / 2, 0, h0 - bh))
                im = im[y0:y0 + bh]
            tw = int(fh * im.shape[1] / im.shape[0])
            tiles.append(cv2.resize(im, (tw, fh), interpolation=cv2.INTER_AREA))
        strip = np.concatenate([np.pad(t, ((0, 0), (3, 3), (0, 0))) for t in tiles], 1)
        feed_cache.clear()
        feed_cache[i] = strip
        return strip

    t_start = time.time()
    with torch.inference_mode():
        for k in range(n):
            t = a.t0 + k / a.fps
            az = math.pi + 0.10 * math.sin(2 * math.pi * k / (n * 1.0))      # a slow, slight sway for parallax
            img, i, z, T, (oc, oa) = rend.render(sc, t, az, math.radians(26), 13.5, False)
            dyn = rend.last_dyn
            small = F.interpolate(img.permute(2, 0, 1)[None], size=(dh, dw), mode="area")[0].permute(1, 2, 0)
            fx = difix(small.contiguous(), sc.front[i])
            fx = F.interpolate(fx.permute(2, 0, 1)[None], size=(H, W), mode="bicubic")[0].permute(1, 2, 0).clamp(0, 1)
            # keep the render's fine detail where the fixer is just a softer copy of it: add back the high band
            hp = img - F.interpolate(small.permute(2, 0, 1)[None], size=(H, W), mode="bilinear")[0].permute(1, 2, 0)
            fx = (fx + 0.5 * hp).clamp(0, 1)
            out, _ = rend.tblend(img, z, T, (fx, z, T, dyn), dyn, dt=1.0 / a.fps)
            out = oc + (1 - oa) * out
            frame = (out.clamp(0, 1) * 255).byte().cpu().numpy()
            strip = feeds(i)
            sh, sw = strip.shape[:2]
            x0, y0 = (W - sw) // 2, int(H * 0.02)
            bg = frame[y0 - 6:y0 + sh + 6, max(0, x0 - 6):x0 + sw + 6].astype(np.float32)
            frame[y0 - 6:y0 + sh + 6, max(0, x0 - 6):x0 + sw + 6] = (bg * 0.35).astype(np.uint8)
            frame[y0:y0 + sh, x0:x0 + sw] = strip
            ff.stdin.write(frame.tobytes())
            if k % 60 == 0:
                print(f"{k}/{n} frames, {(time.time() - t_start) / max(k, 1):.2f} s/frame", flush=True)
    ff.stdin.close()
    ff.wait()
    print(f"-> {a.out} ({n} frames, {time.time() - t_start:.0f} s)")


if __name__ == "__main__":
    main()
