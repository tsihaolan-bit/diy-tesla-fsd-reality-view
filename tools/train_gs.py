#!/usr/bin/env python3
"""Stage 3: turn a scene bundle's fused splats into an optimised 3D Gaussian splat map (3DGS), then distil the fine-tuned
diffusion fixer into it (Difix3D+ style), so the browser viewer looks cleaner without running any diffusion.

  python tools/train_gs.py --kind av2 --src LOG --bundle BUNDLE --out OUT_BUNDLE [--difix-weights W] [--rounds 2]

1. Every camera photo of the drive is a training view; moving objects and sky are masked (SegFormer, ADE20k classes).
   Every --test-every-th frame is held out to measure the gain.
2. Start from the bundle's splats (highest fusion weight, up to --init), optimise position, anisotropic scale, rotation,
   opacity and colour against the photos (L1 + D-SSIM, per-photo exposure). gsplat's MCMC strategy keeps <= --cap splats,
   moving dead ones to where they are needed. Sky pixels push splats there to transparent.
3. --rounds N: render views no camera had (Tesla chase view and orbits around the car), clean them with the fine-tuned
   Difix (front photo as reference) and keep training on them as extra, lower-weight targets (only where the map has
   surface, so the fixer's guesses about empty space are not baked in).
Writes OUT/static.npz (xyz, rgb, w, sigma + scales, quats, opacity) and links to the bundle's objects, photos and timeline.
Run with the Difix venv python (it sees the system gsplat).
"""
import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import torch
import torch.nn.functional as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import run as R  # noqa: E402
from rv.geom import inv_T, look_at  # noqa: E402
from rv.render import Splatter  # noqa: E402

DEV = torch.device("cuda")
SH_C0 = 0.28209479177387814


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------------------------------------ data
def load_views(sc, n_frames, scale):
    items = [(i, c, sc.frames[c][sc.master[i][1][c]]) for i in range(n_frames) for c in sc.cams]

    def load(it):
        i, c, cf = it
        im = cv2.imread(cf.path)
        h0, w0 = im.shape[:2]
        W, H = int(round(w0 * scale)), int(round(h0 * scale))
        im = np.ascontiguousarray(cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)[..., ::-1])
        K = cf.K.astype(np.float64).copy()
        K[0] *= W / w0
        K[1] *= H / h0
        return dict(i=i, cam=c, img=torch.from_numpy(im), K=K, T_cw=inv_T(cf.T_world_ego @ cf.T_ego_cam), W=W, H=H)

    with ThreadPoolExecutor(16) as ex:
        views = list(ex.map(load, items))
    for v in views:
        v["img"] = v["img"].to(DEV)
        v["Kt"] = torch.tensor(v["K"], dtype=torch.float32, device=DEV)
        v["Tt"] = torch.tensor(v["T_cw"], dtype=torch.float32, device=DEV)
    return views


def ego_masks(sc, tl, views, margin=6):
    """Pixels where a camera sees our own car (hood, roof, trunk): the car moves with the cameras, so these must not be
    fitted. The car is two boxes in the ego frame (body up to hood height, cabin up to the roof) from timeline 'car'."""
    car = tl.get("car")
    if not car:
        return {}
    gz = float(np.median([fr["ground"] - fr["T_we"][2][3] for fr in tl["frames"]]))
    L, Wd, Hc, ro = car["length"], car["width"] / 2 + 0.08, car["height"], car.get("rear_overhang", 1.0)
    rear, front = -ro - 0.1, L - ro + 0.1
    boxes = [(rear, front, -Wd, Wd, gz, gz + 1.0), (rear + 0.6, front - 1.3, -Wd, Wd, gz, gz + Hc + 0.03)]
    g = np.linspace(0, 1, 12)
    pts = []
    for x0, x1, y0, y1, z0, z1 in boxes:
        X, Y, Z = np.meshgrid(x0 + g * (x1 - x0), y0 + g * (y1 - y0), z0 + g * (z1 - z0), indexing="ij")
        pts.append(np.stack([X, Y, Z], -1).reshape(-1, 3))
    out = {}
    for v in views:
        if v["cam"] in out:
            continue
        cf = sc.frames[v["cam"]][0]
        m = np.zeros((v["H"], v["W"]), np.uint8)
        Tce = np.linalg.inv(cf.T_ego_cam)
        for P in pts:
            pc = P @ Tce[:3, :3].T + Tce[:3, 3]
            pc = pc[pc[:, 2] > 0.05]
            if len(pc) < 4:
                continue
            uv = (pc @ v["K"].T)[:, :2] / pc[:, 2:3]
            uv = np.clip(uv, -1e5, 1e5).astype(np.float32)
            cv2.fillConvexPoly(m, cv2.convexHull(uv).astype(np.int32), 1)
        m = cv2.dilate(m, np.ones((2 * margin + 1, 2 * margin + 1), np.uint8))
        out[v["cam"]] = torch.from_numpy(m > 0).to(DEV)
    return out


class Seg:
    """SegFormer-B3 (ADE20k): sky and movable things (people, vehicles) per image."""

    def __init__(self, name="nvidia/segformer-b3-finetuned-ade-512-512"):
        from transformers import SegformerForSemanticSegmentation
        self.m = SegformerForSemanticSegmentation.from_pretrained(name).to(DEV).half().eval()
        lab = {v.split(";")[0].strip(): int(k) for k, v in self.m.config.id2label.items()}
        self.sky = lab["sky"]
        dyn = ["person", "car", "bus", "truck", "van", "bicycle", "minibike", "motorbike", "animal", "boat", "train"]
        self.dyn = torch.tensor([lab[n] for n in dyn if n in lab], device=DEV)
        self.mean = torch.tensor([0.485, 0.456, 0.406], device=DEV).view(1, 3, 1, 1).half()
        self.std = torch.tensor([0.229, 0.224, 0.225], device=DEV).view(1, 3, 1, 1).half()

    @torch.inference_mode()
    def __call__(self, img_u8):
        """-> uint8 (H, W) code: 0 static, 1 sky, 2 movable (dilated)."""
        H, W = img_u8.shape[:2]
        s = 768 / max(H, W)
        x = img_u8.permute(2, 0, 1)[None].half() / 255
        x = F.interpolate(x, size=(int(round(H * s / 32) * 32), int(round(W * s / 32) * 32)), mode="area")
        p = self.m(pixel_values=(x - self.mean) / self.std).logits.float().softmax(1)
        maps = torch.stack([p[:, self.sky], p[:, self.dyn].sum(1)], 1)
        maps = F.interpolate(maps, size=(H, W), mode="bilinear")[0]
        dyn = F.max_pool2d((maps[1] > 0.4).float()[None, None], 9, 1, 4)[0, 0] > 0
        code = torch.zeros(H, W, dtype=torch.uint8, device=DEV)
        code[maps[0] > 0.5] = 1
        code[dyn] = 2
        return code


def ref_photo(sc, i, W, H):
    """The front photo of frame i, cut to a 16:9 band around the horizon if portrait (as in tools/make_pairs.py)."""
    c = sc.cams[0]
    ref = cv2.cvtColor(cv2.imread(sc.frames[c][sc.master[i][1][c]].path), cv2.COLOR_BGR2RGB)
    if ref.shape[0] > ref.shape[1]:
        bh = int(ref.shape[1] * 9 / 16)
        y0 = int(np.clip(ref.shape[0] * 0.42 - bh / 2, 0, ref.shape[0] - bh))
        ref = ref[y0:y0 + bh]
    return cv2.resize(ref, (W, H), interpolation=cv2.INTER_AREA)


# ------------------------------------------------------------------------------------------------ model
def ssim_map(x, y):
    """x, y (H, W, 3) -> SSIM map (H, W)."""
    g = torch.exp(-(torch.arange(11, device=DEV) - 5.0) ** 2 / (2 * 1.5 ** 2))
    g = (g / g.sum())
    w = (g[:, None] * g[None, :]).expand(3, 1, 11, 11)
    x, y = x.permute(2, 0, 1)[None], y.permute(2, 0, 1)[None]

    def f(t):
        return F.conv2d(t, w, padding=5, groups=3)
    mx, my = f(x), f(y)
    sxx, syy, sxy = f(x * x) - mx * mx, f(y * y) - my * my, f(x * y) - mx * my
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    s = ((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))
    return s[0].mean(0)


def render(p, T_cw, K, W, H, mode="RGB"):
    from gsplat import rasterization
    out, alpha, info = rasterization(p["means"], F.normalize(p["quats"], dim=-1), torch.exp(p["scales"]),
                                     torch.sigmoid(p["opacities"]), p["sh0"], T_cw[None], K[None], W, H, sh_degree=0,
                                     near_plane=0.2, far_plane=400.0, render_mode=mode, rasterize_mode="classic",
                                     packed=False)
    return out[0], alpha[0], info


def dilate(m, r):
    return F.max_pool2d(m.float()[None, None], 2 * r + 1, 1, r)[0, 0] > 0


def psnr_masked(img, gt, m):
    mse = (((img - gt) ** 2).mean(-1) * m).sum() / m.sum().clamp(min=1)
    return float(-10 * torch.log10(mse.clamp(min=1e-10)))


def pseudo_poses(fr, orbit_deg, radius, up):
    """Tesla chase view + orbit views around the car at frame fr (world->camera)."""
    T_we = np.array(fr["T_we"])
    pos = T_we[:3, 3].copy()
    pos[2] = fr["ground"]
    yaw = math.atan2(T_we[1, 0], T_we[0, 0])
    f = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    poses = [look_at(pos - 12.5 * f + np.array([0, 0, 7.8]), pos + 13.0 * f)]
    for d in orbit_deg:
        y = yaw + math.pi + math.radians(d)
        poses.append(look_at(pos + np.array([radius * math.cos(y), radius * math.sin(y), up]), pos + np.array([0, 0, 1.0])))
    return poses


@torch.no_grad()
def make_pseudo(p, sc, tl, difix, seg, a, round_no):
    """Render unseen views, fix them with Difix, return training targets (restricted to pixels the map covers)."""
    W, H = (int(v) for v in a.pseudo_size.split("x"))
    spl = Splatter(W, H, 62.0, DEV)
    K = torch.tensor([[spl.f, 0, W / 2], [0, spl.f, H / 2], [0, 0, 1.0]], device=DEV)
    road = torch.tensor([0.42, 0.42, 0.44], device=DEV)
    out = []
    n = min(len(tl["frames"]), len(sc.master))
    orbit = [float(v) for v in a.orbit.split(",")] if a.orbit else []
    for i in range(round_no % a.pseudo_every, n, a.pseudo_every):
        fr = tl["frames"][i]
        ref = torch.from_numpy(ref_photo(sc, i, W, H)).to(DEV)
        for T in pseudo_poses(fr, orbit, a.orbit_r, a.orbit_up):
            Tt = torch.tensor(T, dtype=torch.float32, device=DEV)
            out_ed, alpha, _ = render(p, Tt, K, W, H, mode="RGB+ED")
            rgb, ed, al = out_ed[..., :3], out_ed[..., 3], alpha[..., 0]
            bg, bz = R.sky_and_ground(spl, Tt, fr["ground"], road, R.T32(np.array(fr["T_we"])[:2, 3], DEV), DEV)
            img = rgb + (1 - alpha) * bg.view(H, W, 3)
            z = torch.where(al > 0.5, ed, bz.view(H, W))             # gsplat ED is already depth / alpha
            fa = torch.where(torch.isfinite(z), torch.exp(-z.clamp(max=1e4) / 220.0), torch.ones_like(z))[..., None]
            img = R.grade((img * fa + spl.fog_color * (1 - fa)).clamp(0, 1))
            fixed = difix(img, ref)
            tgt = (fixed * 255).round().byte()
            code = seg(tgt)
            cover = dilate(al > 0.5, 3) & (code == 0)
            out.append(dict(img=tgt, Kt=K, Tt=Tt, W=W, H=H, mask=cover, sky=code == 1, inp=(img * 255).byte()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["av2", "nuscenes", "rig"])
    ap.add_argument("--src", required=True)
    ap.add_argument("--scene", default="")
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scale", type=float, default=0.5, help="photo downscale for training")
    ap.add_argument("--init", type=int, default=3_200_000, help="start from this many bundle splats (highest weight)")
    ap.add_argument("--cap", type=int, default=4_000_000, help="max splats (the browser export keeps <= 4M)")
    ap.add_argument("--steps", type=int, default=12000)
    ap.add_argument("--lr-means", type=float, default=4e-4, help="metres per Adam step at the start (decays 100x)")
    ap.add_argument("--noise-lr", type=float, default=5e4)
    ap.add_argument("--test-every", type=int, default=10)
    ap.add_argument("--sky-w", type=float, default=0.15)
    ap.add_argument("--opa-reg", type=float, default=0.003)
    ap.add_argument("--scale-reg", type=float, default=0.003)
    ap.add_argument("--rounds", type=int, default=2, help="Difix pseudo-view rounds (0 = plain 3DGS)")
    ap.add_argument("--difix-model", default="nvidia/difix_ref")
    ap.add_argument("--difix-weights", default="")
    ap.add_argument("--pseudo-size", default="1024x576")
    ap.add_argument("--pseudo-every", type=int, default=4, help="frames between pseudo-view sets")
    ap.add_argument("--orbit", default="-150,-90,-40,40,90,150", help="orbit yaw offsets (deg) around the car")
    ap.add_argument("--orbit-r", type=float, default=9.0)
    ap.add_argument("--orbit-up", type=float, default=5.0)
    ap.add_argument("--pseudo-p", type=float, default=0.35, help="share of steps on pseudo views once there are some")
    ap.add_argument("--pseudo-w", type=float, default=0.5)
    a = ap.parse_args()
    torch.manual_seed(0)
    from gsplat.strategy import MCMCStrategy
    from rv.sources import load_av2, load_nuscenes, load_rig

    t0 = time.time()
    sc = {"av2": lambda: load_av2(a.src), "nuscenes": lambda: load_nuscenes(a.src, a.scene),
          "rig": lambda: load_rig(a.src)}[a.kind]()
    tl = json.load(open(os.path.join(a.bundle, "timeline.json")))
    n_frames = min(len(sc.master), len(tl["frames"]))
    views = load_views(sc, n_frames, a.scale)
    log(f"{len(views)} photos ({len(sc.cams)} cams x {n_frames} frames) loaded in {time.time() - t0:.0f} s")
    seg = Seg()
    ego = ego_masks(sc, tl, views)
    for v in views:
        v["code"] = seg(v["img"]).clone()
        if v["cam"] in ego:
            v["code"][ego[v["cam"]]] = 2
    log(f"masks done ({time.time() - t0:.0f} s); own car: " +
        ", ".join(f"{c} {float(m.float().mean()) * 100:.0f}%" for c, m in ego.items()))
    os.makedirs(a.out, exist_ok=True)
    tiles = []
    for c in sc.cams:                         # mask preview: red = own car / movable, blue = sky
        v = next(v for v in views if v["cam"] == c)
        im = v["img"].float().clone()
        im[v["code"] == 2] = im[v["code"] == 2] * 0.4 + torch.tensor([255.0, 0, 0], device=DEV) * 0.6
        im[v["code"] == 1] = im[v["code"] == 1] * 0.4 + torch.tensor([0, 0, 255.0], device=DEV) * 0.6
        im = cv2.resize(im.byte().cpu().numpy(), (256, int(256 * v["H"] / v["W"])))
        tiles.append(np.pad(im, ((0, 340 - im.shape[0]), (0, 0), (0, 0))))
    cv2.imwrite(os.path.join(a.out, "masks.jpg"), np.concatenate(tiles, 1)[..., ::-1])

    st = np.load(os.path.join(a.bundle, "static.npz"))
    xyz, rgb, w, sigma = st["xyz"], st["rgb"], st["w"], float(st["sigma"])
    n0 = len(xyz)
    k = min(a.init, n0)
    keep = np.argpartition(-w, k - 1)[:k] if k < n0 else np.arange(n0)
    grow = min(1.8, (n0 / k) ** 0.25)
    N = len(keep)
    p = torch.nn.ParameterDict({
        "means": torch.nn.Parameter(torch.from_numpy(xyz[keep]).float().to(DEV)),
        "scales": torch.nn.Parameter(torch.full((N, 3), math.log(sigma * grow), device=DEV)),
        "quats": torch.nn.Parameter(torch.tensor([1.0, 0, 0, 0], device=DEV).repeat(N, 1)),
        "opacities": torch.nn.Parameter(torch.full((N,), math.log(0.85 / 0.15), device=DEV)),
        "sh0": torch.nn.Parameter(((torch.from_numpy(rgb[keep]).float().to(DEV) / 255 - 0.5) / SH_C0)[:, None, :]),
    })
    lrs = {"means": a.lr_means, "scales": 5e-3, "quats": 1e-3, "opacities": 5e-2, "sh0": 2.5e-3}
    opt = {n: torch.optim.Adam([{"params": p[n], "lr": lrs[n], "name": n}], eps=1e-15) for n in p}
    expo = torch.nn.Parameter(torch.zeros(len(views), 2, 3, device=DEV))      # per photo: gain - 1, bias
    opt_e = torch.optim.Adam([expo], lr=1e-3)
    strat = MCMCStrategy(cap_max=a.cap, noise_lr=a.noise_lr, refine_start_iter=500,
                         refine_stop_iter=int(a.steps * 0.85), refine_every=100, min_opacity=0.005)
    strat.check_sanity(p, opt)
    sstate = strat.initialize_state()

    test = [j for j, v in enumerate(views) if v["i"] % a.test_every == a.test_every // 2]
    train = [j for j in range(len(views)) if j not in set(test)]
    with torch.no_grad():                    # where the starting map has surface (no loss far beyond it)
        for v in views:
            _, al, _ = render(p, v["Tt"], v["Kt"], v["W"], v["H"])
            v["cover"] = dilate(al[..., 0] > 0.3, 8)

    def evaluate():
        ps = []
        with torch.no_grad():
            for j in test:
                v = views[j]
                img, al, _ = render(p, v["Tt"], v["Kt"], v["W"], v["H"])
                gt = v["img"].float() / 255
                m = (v["code"] == 0) & v["cover"]
                ps.append(psnr_masked((img + (1 - al) * 0.5).clamp(0, 1), gt, m))
        return float(np.mean(ps))

    p0 = evaluate()
    log(f"start: {N:,} splats (of {n0:,}, scale x{grow:.2f}); test PSNR {p0:.2f} dB on {len(test)} held-out photos; "
        f"{len(train)} training photos")

    difix = None
    pseudo = []
    starts = [int(a.steps * (0.45 + 0.25 * r)) for r in range(a.rounds)]
    if a.rounds:
        from rv.difix import Difix
        Wp, Hp = (int(v) for v in a.pseudo_size.split("x"))
        difix = Difix(a.difix_model, (Wp, Hp), lora=a.difix_weights or None, stabilize=0)
    lr_end = a.lr_means * 0.01
    t1 = time.time()
    for step in range(a.steps):
        if step in starts:
            r = starts.index(step)
            tp = time.time()
            pseudo = make_pseudo(p, sc, tl, difix, seg, a, r)
            log(f"round {r + 1}: {len(pseudo)} Difix pseudo views in {time.time() - tp:.0f} s")
            os.makedirs(a.out, exist_ok=True)
            for q in range(0, len(pseudo), max(1, len(pseudo) // 3))[:3]:
                both = torch.cat([pseudo[q]["inp"], pseudo[q]["img"]], 0).cpu().numpy()
                cv2.imwrite(os.path.join(a.out, f"pseudo_r{r + 1}_{q}.jpg"), both[..., ::-1])
        lr = a.lr_means * (lr_end / a.lr_means) ** (step / a.steps)
        for g in opt["means"].param_groups:
            g["lr"] = lr
        use_pseudo = pseudo and np.random.rand() < a.pseudo_p
        if use_pseudo:
            v = pseudo[np.random.randint(len(pseudo))]
            m, wt, j = v["mask"], a.pseudo_w, None
            sky = v["sky"]                    # what the fixer shows as sky: floaters there should go
        else:
            j = train[np.random.randint(len(train))]
            v = views[j]
            m, wt = (v["code"] == 0) & v["cover"], 1.0
            sky = v["code"] == 1
        img, al, info = render(p, v["Tt"], v["Kt"], v["W"], v["H"])
        comp = img + (1 - al) * torch.rand(3, device=DEV)
        if j is not None:
            comp = comp * (1 + expo[j, 0]) + expo[j, 1]
        gt = v["img"].float() / 255
        mf = m.float()
        msum = mf.sum().clamp(min=1)
        l1 = ((comp - gt).abs().mean(-1) * mf).sum() / msum
        ss = (ssim_map(comp, gt) * mf).sum() / msum
        loss = wt * (0.8 * l1 + 0.2 * (1 - ss))
        if sky is not None and sky.any():
            loss = loss + a.sky_w * al[..., 0][sky].mean()
        loss = loss + a.opa_reg * torch.sigmoid(p["opacities"]).mean() + a.scale_reg * torch.exp(p["scales"]).mean()
        loss.backward()
        for o in opt.values():
            o.step()
            o.zero_grad(set_to_none=True)
        opt_e.step()
        opt_e.zero_grad(set_to_none=True)
        strat.step_post_backward(p, opt, sstate, step, info, lr=lr)
        if step % 1000 == 0 or step == a.steps - 1:
            log(f"step {step}/{a.steps} loss {float(loss):.4f} splats {len(p['means']):,} "
                f"({(time.time() - t1) / max(step, 1) * 1e3:.0f} ms/step)")
        if step and step % 4000 == 0:
            log(f"  test PSNR {evaluate():.2f} dB")
    p1 = evaluate()
    log(f"done: test PSNR {p0:.2f} -> {p1:.2f} dB, {len(p['means']):,} splats, {time.time() - t0:.0f} s total")

    # previews: held-out photo, start vs now is in the log; here the trained render next to the photo
    os.makedirs(a.out, exist_ok=True)
    with torch.no_grad():
        for j in test[::max(1, len(test) // 4)][:4]:
            v = views[j]
            img, al, _ = render(p, v["Tt"], v["Kt"], v["W"], v["H"])
            im = ((img + (1 - al) * 0.5).clamp(0, 1) * 255).byte()
            both = torch.cat([v["img"], im], 1).cpu().numpy()
            cv2.imwrite(os.path.join(a.out, f"test_{v['cam']}_{v['i']:04d}.jpg"), both[..., ::-1])
        op = torch.sigmoid(p["opacities"])
        k = op > 0.02
        sc_ = torch.exp(p["scales"][k])
        np.savez(os.path.join(a.out, "static.npz"),
                 xyz=p["means"][k].cpu().numpy().astype(np.float32),
                 rgb=((p["sh0"][k, 0] * SH_C0 + 0.5).clamp(0, 1) * 255).round().byte().cpu().numpy(),
                 w=op[k].cpu().numpy().astype(np.float32), sigma=np.float32(float(sc_.median())),
                 voxel=np.float32(st["voxel"]), scales=sc_.cpu().numpy().astype(np.float32),
                 quats=F.normalize(p["quats"][k], dim=-1).cpu().numpy().astype(np.float32),
                 opacity=op[k].cpu().numpy().astype(np.float32))
    for name in ("objects", "front", "timeline.json"):
        dst = os.path.join(a.out, name)
        if not os.path.lexists(dst):
            os.symlink(os.path.abspath(os.path.join(a.bundle, name)), dst)
    json.dump({"test_psnr_start": p0, "test_psnr_end": p1, "splats": int(k.sum()), "steps": a.steps, "rounds": a.rounds,
               "seconds": round(time.time() - t0)}, open(os.path.join(a.out, "train_gs.json"), "w"))
    log(f"-> {a.out}/static.npz ({int(k.sum()):,} splats)")


if __name__ == "__main__":
    main()
