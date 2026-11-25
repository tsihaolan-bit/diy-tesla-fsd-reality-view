"""Point splatting renderer (torch, z-buffered) + the ego car + the planned-path ribbon + HUD."""
import math

import numpy as np
import torch
import torch.nn.functional as F

from .memory import transform


class Splatter:
    def __init__(self, W=1280, H=720, fov_deg=62.0, device="cpu"):
        self.W, self.H = W, H
        self.f = W / 2 / math.tan(math.radians(fov_deg) / 2)
        self.dev = torch.device(device)
        yy = torch.linspace(0, 1, H, device=self.dev)[:, None, None]
        top = torch.tensor([0.34, 0.40, 0.50], device=self.dev)
        hor = torch.tensor([0.72, 0.75, 0.78], device=self.dev)
        self.bg = (top + (hor - top) * yy.clamp(0, 0.55) / 0.55).expand(H, W, 3).contiguous()
        self.fog_color = hor

    def project(self, T_cw, xyz):
        pc = transform(T_cw, xyz)
        z = pc[:, 2]
        zc = z.clamp(min=1e-3)
        u = self.f * pc[:, 0] / zc + self.W / 2
        v = self.f * pc[:, 1] / zc + self.H / 2
        return u, v, z

    def splat(self, T_cw, xyz, rgb, size_m, max_r=4):
        """Returns zbuf (H*W) and colour (H*W, 3) float 0..1; empty pixels have zbuf = inf."""
        W, H = self.W, self.H
        u, v, z = self.project(T_cw, xyz)
        ok = (z > 0.3) & (u > -8) & (u < W + 8) & (v > -8) & (v < H + 8)
        u, v, z, col = u[ok], v[ok], z[ok], rgb[ok]
        size = size_m[ok] if torch.is_tensor(size_m) and size_m.dim() else size_m
        r = (size * self.f / z / 2).clamp(0, max_r).round().long()
        ui, vi = u.round().long(), v.round().long()
        P, Z, C = [], [], []
        for rad in range(max_r + 1):
            m = r == rad
            if not m.any():
                continue
            uu, vv, zz, cc = ui[m], vi[m], z[m], col[m]
            rng = torch.arange(-rad, rad + 1, device=self.dev)
            dy, dx = torch.meshgrid(rng, rng, indexing="ij")
            disk = (dx ** 2 + dy ** 2) <= rad * rad + rad
            dx, dy = dx[disk], dy[disk]
            pu = (uu[:, None] + dx[None]).reshape(-1)
            pv = (vv[:, None] + dy[None]).reshape(-1)
            inb = (pu >= 0) & (pu < W) & (pv >= 0) & (pv < H)
            P.append((pv * W + pu)[inb])
            Z.append(zz[:, None].expand(-1, dx.numel()).reshape(-1)[inb])
            C.append(cc[:, None].expand(-1, dx.numel(), 3).reshape(-1, 3)[inb])
        zbuf = torch.full((H * W,), float("inf"), device=self.dev)
        color = torch.zeros(H * W, 3, device=self.dev)
        if not P:
            return zbuf, color
        P, Z, C = torch.cat(P), torch.cat(Z), torch.cat(C)
        zbuf = zbuf.scatter_reduce(0, P, Z, reduce="amin", include_self=True)
        win = Z <= zbuf[P]
        color[P[win]] = C[win].float() / 255.0
        return zbuf, color

    def fill_holes(self, zbuf, color, iters=2):
        """Fill empty pixels from the nearest (smallest z) 3x3 neighbour."""
        H, W = self.H, self.W
        z = zbuf.view(1, 1, H, W)
        c = color.view(H, W, 3).permute(2, 0, 1)[None]
        for _ in range(iters):
            zp = F.pad(z, (1, 1, 1, 1), value=float("inf"))
            cp = F.pad(c, (1, 1, 1, 1))
            zs = torch.stack([zp[..., dy:dy + H, dx:dx + W] for dy in range(3) for dx in range(3)], 0)
            cs = torch.stack([cp[..., dy:dy + H, dx:dx + W] for dy in range(3) for dx in range(3)], 0)
            zmin, arg = zs.min(0)
            empty = torch.isinf(z) & torch.isfinite(zmin)
            cmin = torch.gather(cs, 0, arg[None].expand(1, 1, 3, H, W))[0]
            z = torch.where(empty, zmin, z)
            c = torch.where(empty.expand_as(c), cmin, c)
        return z.view(-1), c[0].permute(1, 2, 0).reshape(-1, 3)

    def compose(self, zbuf, color, fog=220.0):
        img = self.bg.clone().view(-1, 3)
        hit = torch.isfinite(zbuf)
        a = torch.exp(-zbuf[hit] / fog)[:, None]
        img[hit] = color[hit] * a + self.fog_color * (1 - a)
        return img.view(self.H, self.W, 3)


def car_points(length=4.65, width=1.9, rear=-1.0, density=0.03, paint=(232, 234, 238)):
    """A stylised sedan as a shaded point cloud in the ego frame (x fwd, y left, z up; origin rear axle at ground).
    Built from a side-profile silhouette: trunk, rear window, roof, windscreen, hood."""
    prof = np.array([[0.00, 0.92], [0.30, 0.99], [0.85, 1.03], [1.55, 1.44], [2.70, 1.46], [3.30, 1.02],
                     [4.20, 0.86], [4.65, 0.62]])
    prof[:, 0] *= length / 4.65
    zb = 0.24                                    # underbody

    def ztop(xr):
        return np.interp(xr, prof[:, 0], prof[:, 1])

    def half_w(z):                               # cabin tumblehome above the belt line
        return width / 2 - np.clip(z - 1.0, 0, None) * 0.42

    pts, nrm, kind = [], [], []                  # kind: 0 paint, 1 glass, 2 tyre, 3 tail light, 4 trim

    def add(P, N, K):
        pts.append(P)
        nrm.append(N)
        kind.append(K)

    xs = np.arange(0, length, density)
    zt = ztop(xs)
    slope = np.gradient(zt, xs)
    # roof / hood / trunk surface with a slight crown
    for x, z, sl in zip(xs, zt, slope):
        hw = half_w(z)
        ys = np.arange(-hw, hw, density)
        zz = z - 0.06 * (ys / hw) ** 2
        n = np.stack([np.full_like(ys, -sl), ys / hw * 0.35, np.ones_like(ys)], 1)
        glass = ((x > 0.85 * length / 4.65) & (x < 1.55 * length / 4.65)) | ((x > 2.70 * length / 4.65) & (x < 3.30 * length / 4.65))
        add(np.stack([np.full_like(ys, x), ys, zz], 1), n, np.full(len(ys), 1 if glass else 0))
    # sides
    for x, z in zip(xs, zt):
        zs = np.arange(zb, z, density)
        for sgn in (-1, 1):
            hw = half_w(zs)
            n = np.stack([np.zeros_like(zs), np.full_like(zs, sgn), np.clip(zs - 1.0, 0, None) * 0.9], 1)
            k = np.where((zs > 1.04) & (x > 1.0 * length / 4.65) & (x < 3.2 * length / 4.65) & (zs < z - 0.06), 1, 0)
            k = np.where((zs > 0.98) & (zs < 1.03), 4, k)
            add(np.stack([np.full_like(zs, x), sgn * hw, zs], 1), n, k)
    # rear and front faces
    for x, sgn in ((0.0, -1), (length, 1)):
        z1 = ztop(x)
        gy, gz = np.meshgrid(np.arange(-width / 2, width / 2, density), np.arange(zb, z1, density))
        gy, gz = gy.ravel(), gz.ravel()
        k = np.zeros(gy.size, int)
        if sgn < 0:
            k[(gz > 0.72) & (gz < 0.86) & (np.abs(gy) > 0.42) & (np.abs(gy) < 0.88)] = 3
            k[(gz > 0.80) & (gz < 0.84) & (np.abs(gy) <= 0.42)] = 3
            k[gz < 0.42] = 4
        add(np.stack([np.full(gy.size, x), gy, gz], 1), np.tile([sgn, 0, 0.2], (gy.size, 1)), k)
    # tyres
    a = np.linspace(0, 2 * np.pi, 120)
    rr = np.linspace(0.0, 0.35, 10)
    ga, gr = np.meshgrid(a, rr)
    for wx in (-rear, -rear + 2.75 * length / 4.65):
        for sgn in (-1, 1):
            n = ga.size
            add(np.stack([wx + gr.ravel() * np.cos(ga.ravel()), np.full(n, sgn * (width / 2 + 0.015)),
                          0.35 + gr.ravel() * np.sin(ga.ravel())], 1), np.tile([0, sgn, 0], (n, 1)),
                np.where(gr.ravel() < 0.2, 4, 2))
    P = np.concatenate(pts).astype(np.float32)
    P[:, 0] += rear
    N = np.concatenate(nrm).astype(np.float32)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    Kd = np.concatenate(kind)
    light = np.array([-0.35, 0.45, 0.82])
    light /= np.linalg.norm(light)
    shade = 0.5 + 0.5 * np.clip(N @ light, 0, 1)
    base = np.array([paint, (38, 46, 58), (24, 24, 26), (210, 24, 30), (60, 62, 66)], dtype=np.float32)[Kd]
    C = np.clip(base * shade[:, None], 0, 255)
    C[Kd == 3] = (235, 30, 38)
    return P, C.astype(np.uint8)


def ribbon_points(track_xyz, ground_z, width=1.3, step=0.08, chevron_every=4.0):
    """A path ribbon along future ego positions (N, 3) -> points, per-point alpha (fades out) and a chevron flag
    (white '>' marks every few metres, like Tesla's path arrows)."""
    empty = (np.zeros((0, 3), np.float32), np.zeros(0, np.float32), np.zeros(0, np.float32))
    if len(track_xyz) < 2:
        return empty
    seg = np.diff(track_xyz[:, :2], axis=0)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(seg, axis=1))])
    if L[-1] < 1:
        return empty
    s = np.arange(0, L[-1], step)
    x = np.interp(s, L, track_xyz[:, 0])
    y = np.interp(s, L, track_xyz[:, 1])
    dx, dy = np.gradient(x), np.gradient(y)
    n = np.stack([-dy, dx], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    offs = np.arange(-width / 2, width / 2 + 1e-6, step)
    P = np.stack([x[:, None] + n[:, :1] * offs[None], y[:, None] + n[:, 1:] * offs[None],
                  np.full((len(s), len(offs)), ground_z + 0.04)], -1).reshape(-1, 3)
    edge = np.abs(offs)[None].repeat(len(s), 0).reshape(-1) / (width / 2)
    fade = np.clip(1.0 - s / max(L[-1], 1e-3), 0, 1)[:, None].repeat(len(offs), 1).reshape(-1)
    alpha = (0.35 + 0.35 * (edge > 0.8)) * np.clip(fade * 1.5, 0, 1)
    # chevrons: |lateral offset| = 0.75 * (tip - along) within a 0.6 m deep '>' shape
    along = s[:, None].repeat(len(offs), 1).reshape(-1)
    lat = np.abs(offs)[None].repeat(len(s), 0).reshape(-1)
    ph = (along % chevron_every)
    tip = 0.6
    chev = (ph < tip) & (np.abs(lat - 0.75 * (tip - ph)) < 0.09) & (lat < width / 2 - 0.08) & (along > 1.0)
    alpha = np.where(chev, 0.9 * np.clip(fade * 1.5, 0, 1), alpha)
    return P.astype(np.float32), alpha.astype(np.float32), chev.astype(np.float32)


def draw_hud(img, text_lines, insets=None, inset_h=150):
    """img uint8 (H, W, 3) RGB. insets: list of RGB images shown in a strip at the top."""
    import cv2
    out = img.copy()
    H, W = out.shape[:2]
    if insets:
        x = 12
        for im in insets:
            h = inset_h
            w = int(im.shape[1] * h / im.shape[0])
            if x + w > W - 12:
                break
            small = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
            out[12:12 + h, x:x + w] = small
            cv2.rectangle(out, (x - 1, 11), (x + w, 12 + h), (255, 255, 255), 1)
            x += w + 6
    y = H - 20 - 30 * (len(text_lines) - 1)
    for line in text_lines:
        cv2.putText(out, line, (24, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(out, line, (24, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        y += 30
    return out


class FFmpegWriter:
    def __init__(self, path, W, H, fps, ffmpeg="ffmpeg", crf=19):
        import subprocess
        self.p = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                   "-s", f"{W}x{H}", "-r", f"{fps:g}", "-i", "-", "-c:v", "libx264", "-preset",
                                   "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
                                  stdin=subprocess.PIPE)

    def write(self, rgb_uint8):
        self.p.stdin.write(np.ascontiguousarray(rgb_uint8).tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()
