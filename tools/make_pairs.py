#!/usr/bin/env python3
"""Stage-2 training pairs for the diffusion fixer: render the scene from a REAL camera that was held out of the map
(bundle built with --exclude-cams), and pair it with that camera's real photo (target) and the front photo (ref).

  python tools/make_pairs.py --kind av2 --src LOG --bundle BUNDLE --holdout ring_side_left,ring_rear_right --out DIR
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run as R  # noqa: E402
from rv.geom import inv_T  # noqa: E402
from rv.gs import GaussianRenderer  # noqa: E402
from rv.render import Splatter  # noqa: E402

DEV = torch.device("cuda")


def fit(img, K, W, H):
    """Resize to width W and centre-crop to H (or resize to H and crop width) - returns image and adjusted K."""
    h0, w0 = img.shape[:2]
    s = max(W / w0, H / h0)
    img = cv2.resize(img, (int(round(w0 * s)), int(round(h0 * s))), interpolation=cv2.INTER_AREA)
    K = K.copy()
    K[:2] *= s
    y0 = (img.shape[0] - H) // 2
    x0 = (img.shape[1] - W) // 2
    K[0, 2] -= x0
    K[1, 2] -= y0
    return img[y0:y0 + H, x0:x0 + W], K


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["av2", "nuscenes", "rig"])
    ap.add_argument("--src", required=True)
    ap.add_argument("--scene", default="")
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--holdout", required=True)
    ap.add_argument("--ref-cam", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=int, default=2)
    ap.add_argument("--size", default="768x432")
    a = ap.parse_args()
    from rv.sources import load_av2, load_nuscenes, load_rig
    sc = {"av2": lambda: load_av2(a.src), "nuscenes": lambda: load_nuscenes(a.src, a.scene),
          "rig": lambda: load_rig(a.src)}[a.kind]()
    W, H = (int(v) for v in a.size.split("x"))
    with open(os.path.join(a.bundle, "timeline.json")) as f:
        tl = json.load(f)
    st = np.load(os.path.join(a.bundle, "static.npz"))
    sxyz, srgb = torch.from_numpy(st["xyz"]).to(DEV), torch.from_numpy(st["rgb"]).to(DEV)
    sigma, osig = float(st["sigma"]), float(tl.get("obj_sigma", 0.028))
    ref_cam = a.ref_cam or sc.cams[0]
    os.makedirs(a.out, exist_ok=True)
    items = {}
    name = os.path.basename(os.path.normpath(a.bundle))
    for i in range(0, min(len(sc.master), len(tl["frames"])), a.every):
        fr = tl["frames"][i]
        xyz, rgb, sig = [sxyz], [srgb], [torch.full((len(sxyz),), sigma, device=DEV)]
        if fr.get("objects"):
            o = np.load(os.path.join(a.bundle, fr["objects"]))
            xyz.append(torch.from_numpy(o["xyz"]).to(DEV))
            rgb.append(torch.from_numpy(o["rgb"]).to(DEV))
            sig.append(torch.full((len(o["xyz"]),), osig, device=DEV))
        xyz, rgb, sig = torch.cat(xyz), torch.cat(rgb), torch.cat(sig)
        m = sc.master[i][1]
        rc = sc.frames[ref_cam][m[ref_cam]]
        ref = cv2.cvtColor(cv2.imread(rc.path), cv2.COLOR_BGR2RGB)
        if ref.shape[0] > ref.shape[1]:                      # portrait front camera: band around the horizon
            bh = int(ref.shape[1] * 9 / 16)
            y0 = int(np.clip(ref.shape[0] * 0.42 - bh / 2, 0, ref.shape[0] - bh))
            ref = ref[y0:y0 + bh]
        ref = cv2.resize(ref, (W, H), interpolation=cv2.INTER_AREA)
        for c in a.holdout.split(","):
            cf = sc.frames[c][m[c]]
            tgt = cv2.cvtColor(cv2.imread(cf.path), cv2.COLOR_BGR2RGB)
            tgt, K = fit(tgt, cf.K, W, H)
            T_cw = R.T32(inv_T(cf.T_world_ego @ cf.T_ego_cam), DEV)
            gr = GaussianRenderer(W, H, float(K[0, 0]))
            spl = Splatter(W, H, float(np.degrees(2 * np.arctan(W / 2 / K[0, 0]))), DEV)
            with torch.inference_mode():
                gc, ga, gz = gr.render(T_cw, xyz, rgb, sig, K=K)
                road = torch.tensor([0.42, 0.42, 0.44], device=DEV)
                bg, bz = R.sky_and_ground(spl, T_cw, fr["ground"], road, R.T32(np.array(fr["T_we"])[:2, 3], DEV), DEV)
                img = gc + (1 - ga) * bg.view(H, W, 3)
                z = torch.where(torch.isfinite(gz), gz, bz.view(H, W))
                fa = torch.where(torch.isfinite(z), torch.exp(-z.clamp(max=1e4) / 220.0), torch.ones_like(z))[..., None]
                img = R.grade((img * fa + spl.fog_color * (1 - fa)).clamp(0, 1))
            inp = (img * 255).byte().cpu().numpy()
            key = f"{name}_{c}_{i:05d}"
            for suf, im in (("in", inp), ("gt", tgt), ("ref", ref)):
                cv2.imwrite(os.path.join(a.out, f"{key}_{suf}.jpg"), im[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 95])
            items[key] = {"image": os.path.join(a.out, f"{key}_in.jpg"), "target_image": os.path.join(a.out, f"{key}_gt.jpg"),
                          "ref_image": os.path.join(a.out, f"{key}_ref.jpg"), "prompt": "remove degradation"}
    with open(os.path.join(a.out, "items.json"), "w") as f:
        json.dump(items, f)
    print(f"{name}: {len(items)} pairs -> {a.out}")


if __name__ == "__main__":
    main()
