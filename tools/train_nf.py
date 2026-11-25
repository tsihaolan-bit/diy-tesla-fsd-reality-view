#!/usr/bin/env python3
"""Train the real-time neural fixer (rv/nf.py) on tools/make_nf_data.py sequences (render, Difix output, depth, pose).

  python tools/train_nf.py --data /workspace/nfdata --out /workspace/nf.pt

Two-frame unroll per sequence: frame 1 sees the Difix output of frame 0 carried to its view (or nothing, 30 %),
frame 2 sees the net's own frame-1 output carried over. Loss: L1 + LPIPS to the Difix output of each frame, plus a
temporal term |out2 - warp(out1)| on pixels both frames see. Reports, on held-out sequences, distance to Difix and
the temporal error for: the raw render, Difix itself and the net."""
import argparse
import glob
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rv.nf import NFNet  # noqa: E402

DEV = torch.device("cuda")


def load(paths):
    def one(p):
        d = np.load(p, allow_pickle=True)
        dec = lambda b: cv2.imdecode(b, cv2.IMREAD_COLOR)[..., ::-1]
        return (np.stack([dec(b) for b in d["raw"]]), np.stack([dec(b) for b in d["tgt"]]), d["z"], d["T"], float(d["f"]))
    with ThreadPoolExecutor(16) as ex:
        items = list(ex.map(one, paths))
    raw = torch.from_numpy(np.stack([x[0] for x in items])).to(DEV)          # (S, L, H, W, 3) uint8
    tgt = torch.from_numpy(np.stack([x[1] for x in items])).to(DEV)
    z = torch.from_numpy(np.stack([x[2] for x in items])).to(DEV)            # (S, L, H, W) float16
    T = torch.from_numpy(np.stack([x[3] for x in items])).float().to(DEV)    # (S, L, 4, 4)
    return raw, tgt, z, T, items[0][4]


class Warp:
    """Batched depth reprojection (same maths as rt/server.py Reprojector.warp)."""

    def __init__(self, W, H, f):
        v, u = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32),
                              torch.arange(W, device=DEV, dtype=torch.float32), indexing="ij")
        self.ray = torch.stack([(u - W / 2) / f, (v - H / 2) / f, torch.ones_like(u)], -1)
        self.W, self.H, self.f = W, H, f

    def __call__(self, src, sz, sT, z, T):
        """src (B,3,H,W), sz (B,H,W), sT (B,4,4) -> src seen from (z, T): (B,3,H,W), mask (B,1,H,W)."""
        zc = z.float().clamp(max=1e4)
        pc = self.ray[None] * zc[..., None]
        R, t = T[:, :3, :3], T[:, :3, 3]
        pw = torch.einsum("bhwj,bjk->bhwk", pc - t[:, None, None], R)
        pk = torch.einsum("bhwk,bjk->bhwj", pw, sT[:, :3, :3]) + sT[:, None, None, :3, 3]
        zk = pk[..., 2].clamp(min=1e-3)
        uk = self.f * pk[..., 0] / zk + self.W / 2
        vk = self.f * pk[..., 1] / zk + self.H / 2
        grid = torch.stack([uk / (self.W - 1) * 2 - 1, vk / (self.H - 1) * 2 - 1], -1)
        out = F.grid_sample(src, grid, align_corners=True)
        dk = F.grid_sample(sz.float().clamp(max=1e4)[:, None], grid, mode="nearest", align_corners=True)[:, 0]
        ok = (grid.abs() <= 1).all(-1) & (pk[..., 2] > 0.1) & ((dk - pk[..., 2]).abs() < 0.04 * pk[..., 2] + 0.25)
        m = -F.max_pool2d(-ok.float()[:, None], 5, 1, 2)
        m = F.avg_pool2d(m, 5, 1, 2)
        return out, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--batch", type=int, default=6)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--lpips", type=float, default=0.5)
    ap.add_argument("--temporal", type=float, default=1.0)
    ap.add_argument("--ch", default="32,64,128,256")
    a = ap.parse_args()
    torch.manual_seed(0)
    paths = sorted(glob.glob(os.path.join(a.data, "*.npz")))
    rng = np.random.default_rng(0)
    val = set(rng.choice(len(paths), max(8, len(paths) // 20), replace=False).tolist())
    t0 = time.time()
    raw, tgt, z, T, f = load(paths)
    S, L, H, W, _ = raw.shape
    tr_idx = torch.tensor([k for k in range(S) if k not in val], device=DEV)
    va_idx = torch.tensor(sorted(val), device=DEV)
    print(f"{S} sequences x {L} frames {W}x{H} loaded in {time.time() - t0:.0f} s ({len(va_idx)} held out)", flush=True)
    warp = Warp(W, H, f)
    cfg = {"ch": tuple(int(c) for c in a.ch.split(","))}
    net = NFNet(**cfg).to(DEV).to(memory_format=torch.channels_last)
    print(f"net: {sum(p.numel() for p in net.parameters()) / 1e6:.2f} M parameters", flush=True)
    import lpips
    lp = lpips.LPIPS(net="vgg", verbose=False).to(DEV).eval()
    for p in lp.parameters():
        p.requires_grad_(False)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.steps, pct_start=0.05)
    img = lambda x: x.permute(0, 3, 1, 2).float() / 255                  # (B,H,W,3) uint8 -> (B,3,H,W)

    def unroll(b, train=True):
        r1, r2 = img(raw[b, 1]), img(raw[b, 2])
        g0, g1, g2 = img(tgt[b, 0]), img(tgt[b, 1]), img(tgt[b, 2])
        p1, m1 = warp(g0, z[b, 0], T[b, 0], z[b, 1], T[b, 1])
        if train:
            m1 = m1 * (torch.rand(len(b), 1, 1, 1, device=DEV) > 0.3).float()
        with torch.autocast("cuda", dtype=torch.bfloat16):
            o1 = net(r1, p1, m1).float()
        p2, m2 = warp(o1.detach(), z[b, 1], T[b, 1], z[b, 2], T[b, 2])
        with torch.autocast("cuda", dtype=torch.bfloat16):
            o2 = net(r2, p2, m2).float()
        return (r1, r2), (g1, g2), (o1, o2), (p2, m2)

    def evaluate():
        net.eval()
        acc = {k: [] for k in ("raw_l1", "net_l1", "raw_lp", "net_lp", "tmp_net", "tmp_difix", "tmp_raw")}
        with torch.no_grad():
            for k in range(0, len(va_idx), 8):
                b = va_idx[k:k + 8]
                (r1, r2), (g1, g2), (o1, o2), (p2, m2) = unroll(b, train=False)
                acc["raw_l1"].append(float((r2 - g2).abs().mean()))
                acc["net_l1"].append(float((o2 - g2).abs().mean()))
                acc["raw_lp"].append(float(lp(r2 * 2 - 1, g2 * 2 - 1).mean()))
                acc["net_lp"].append(float(lp(o2 * 2 - 1, g2 * 2 - 1).mean()))
                ms = m2.sum().clamp(min=1)
                acc["tmp_net"].append(float(((o2 - p2).abs().mean(1, keepdim=True) * m2).sum() / ms) * 255)
                gw, gm = warp(g1, z[b, 1], T[b, 1], z[b, 2], T[b, 2])
                acc["tmp_difix"].append(float(((g2 - gw).abs().mean(1, keepdim=True) * gm).sum() / gm.sum().clamp(min=1)) * 255)
                rw, rm = warp(r1, z[b, 1], T[b, 1], z[b, 2], T[b, 2])
                acc["tmp_raw"].append(float(((r2 - rw).abs().mean(1, keepdim=True) * rm).sum() / rm.sum().clamp(min=1)) * 255)
        net.train()
        return {k: float(np.mean(v)) for k, v in acc.items()}

    t1 = time.time()
    for step in range(a.steps + 1):
        if step % 1000 == 0:
            e = evaluate()
            print(f"[{step}] to Difix: L1 raw {e['raw_l1']:.4f} net {e['net_l1']:.4f} | LPIPS raw {e['raw_lp']:.3f} net "
                  f"{e['net_lp']:.3f} | temporal err (0-255): raw {e['tmp_raw']:.2f} difix {e['tmp_difix']:.2f} net "
                  f"{e['tmp_net']:.2f}", flush=True)
            torch.save({"net": net.state_dict(), "cfg": cfg, "step": step, "eval": e}, a.out)
        if step == a.steps:
            break
        b = tr_idx[torch.randint(len(tr_idx), (a.batch,), device=DEV)]
        _, (g1, g2), (o1, o2), (p2, m2) = unroll(b)
        loss = 0
        for o, g in ((o1, g1), (o2, g2)):
            loss = loss + (o - g).abs().mean() + a.lpips * lp(o * 2 - 1, g * 2 - 1).mean()
        loss = loss + a.temporal * ((o2 - p2).abs().mean(1, keepdim=True) * m2).sum() / m2.sum().clamp(min=1)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        sched.step()
        if step % 250 == 0:
            print(f"step {step} loss {float(loss):.4f} ({(time.time() - t1) / max(step, 1) * 1e3:.0f} ms/step)", flush=True)
    # speed at inference (half, 1 frame)
    net.eval().half()
    x = torch.rand(1, 3, H, W, device=DEV).half()
    m = torch.ones(1, 1, H, W, device=DEV).half()
    with torch.no_grad():
        for _ in range(10):
            net(x, x, m)
        torch.cuda.synchronize()
        t2 = time.time()
        for _ in range(50):
            net(x, x, m)
        torch.cuda.synchronize()
    print(f"inference {(time.time() - t2) / 50 * 1e3:.2f} ms/frame at {W}x{H} (fp16)", flush=True)
    print("NF_DONE", flush=True)


if __name__ == "__main__":
    main()
