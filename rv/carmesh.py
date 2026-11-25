"""The ego car as a shaded triangle mesh (nvdiffrast, CUDA) for the live server: the same GLB car the browser viewer
shows, extracted from it in the ego frame (x forward, y left, z up, wheels on z=0) into an .npz:
  P (N,3) float32, N (N,3) normals, C (N,3) uint8 sRGB base colour, M (N,4) uint8 roughness/metalness/glass/emissive,
  I (F,3) int32 triangles.
Shading: hemisphere ambient + sun + a sky/ground reflection with Fresnel and a sun highlight - cheap and car-paint-like."""
import math

import numpy as np
import torch
import torch.nn.functional as F


class CarMesh:
    def __init__(self, path, device="cuda"):
        import nvdiffrast.torch as dr
        d = np.load(path)
        dev = torch.device(device)
        self.dr, self.ctx = dr, dr.RasterizeCudaContext(device=dev)
        self.P = torch.from_numpy(d["P"]).float().to(dev)
        self.N = F.normalize(torch.from_numpy(d["N"]).float().to(dev), dim=1)
        self.C = (torch.from_numpy(d["C"]).float().to(dev) / 255) ** 2.2          # linear base colour
        self.M = torch.from_numpy(d["M"]).float().to(dev) / 255
        self.I = torch.from_numpy(d["I"].astype(np.int32)).to(dev).contiguous()
        self.sun = F.normalize(torch.tensor([-0.35, 0.25, 0.9], device=dev), dim=0)
        self.sky = torch.tensor([0.62, 0.72, 0.86], device=dev)
        self.hor = torch.tensor([0.80, 0.82, 0.84], device=dev)
        self.gnd = torch.tensor([0.16, 0.16, 0.17], device=dev)

    @torch.no_grad()
    def render(self, T_cw, T_car, f, W, H, near=0.3, far=400.0):
        """T_cw world->camera (4,4 tensor), T_car ego->world (4,4 tensor), centred pinhole with focal f.
        Returns premultiplied colour (H, W, 3) in 0..1 (display sRGB), alpha (H, W, 1), camera depth (H, W) (inf = empty)."""
        R, t = T_car[:3, :3], T_car[:3, 3]
        return self.draw(T_cw, self.P @ R.T + t, self.N @ R.T, self.C, self.M, self.I, f, W, H, near, far)

    def draw(self, T_cw, pw, nw, C, M, I, f, W, H, near=0.3, far=400.0):
        """World-space vertices / normals, linear base colour C, material M (rough, metal, glass, emissive), faces I."""
        pc = pw @ T_cw[:3, :3].T + T_cw[:3, 3]
        z = pc[:, 2:3]
        clip = torch.cat([2 * f / W * pc[:, 0:1], 2 * f / H * pc[:, 1:2],
                          z * (far + near) / (far - near) - 2 * far * near / (far - near), z], 1)[None].contiguous()
        rast, _ = self.dr.rasterize(self.ctx, clip, I, resolution=[H, W])
        attr = torch.cat([pw, nw, C, M, z], 1)[None].contiguous()
        a, _ = self.dr.interpolate(attr, rast, I)
        a = a[0]
        hit = rast[0, ..., 3:4] > 0
        P, Nn, base, mat, zz = a[..., 0:3], F.normalize(a[..., 3:6], dim=-1), a[..., 6:9], a[..., 9:13], a[..., 13]
        rough, metal, glass, emis = mat[..., 0:1], mat[..., 1:2], mat[..., 2:3], mat[..., 3:4]
        eye = -T_cw[:3, :3].T @ T_cw[:3, 3]
        V = F.normalize(eye - P, dim=-1)
        ndv = (Nn * V).sum(-1, keepdim=True)
        Nn = torch.where(ndv < 0, -Nn, Nn)                       # two-sided
        ndv = ndv.abs().clamp(min=1e-3)
        ndl = (Nn * self.sun).sum(-1, keepdim=True).clamp(min=0)
        amb = 0.36 + 0.18 * Nn[..., 2:3]
        diff = base * (amb + 0.6 * ndl) * (1 - metal * 0.6)
        Rv = 2 * ndv * Nn - V                                     # reflection direction
        rz = Rv[..., 2:3]
        env = torch.where(rz > 0, self.hor + (self.sky - self.hor) * rz.clamp(0, 1) ** 0.6,
                          self.gnd + (self.hor - self.gnd) * (1 + rz).clamp(0, 1) ** 4)
        f0 = 0.04 * (1 - metal) + base * metal
        fres = f0 + (1 - f0) * (1 - ndv) ** 5
        gloss = (1 - rough).clamp(0, 1)
        spec_sun = ((Rv * self.sun).sum(-1, keepdim=True).clamp(min=0) ** (8 + 400 * gloss ** 3)) * gloss * 2.0
        refl = fres * env * (0.25 + 0.75 * gloss) + spec_sun * fres.clamp(min=0.15)
        col = diff + refl
        col = torch.where(glass > 0.5, 0.06 * base + fres.clamp(min=0.12) * env * 0.9 + spec_sun * 0.5, col)
        col = torch.where(emis > 0.5, base * 1.1, col)
        col = col.clamp(0, 1) ** (1 / 2.2)                       # display sRGB, like the splat colours
        out = torch.cat([col * hit, hit.float()], -1)[None].contiguous()
        self.last_tri = rast[0, ..., 3]                          # triangle id + 1 per pixel (0 = empty)
        out = self.dr.antialias(out, rast, clip, I)[0]           # smooth silhouette
        depth = torch.where(hit[..., 0], zz, torch.full_like(zz, float("inf")))
        return out[..., :3], out[..., 3:4], depth


class TrafficMeshes(CarMesh):
    """Other vehicles: template meshes (assets/traffic, extracted from the viewer into one npz: <type>_P/_N/_C/_M/_K/_I,
    template frame x forward, z up, footprint centred, wheels on z=0). K marks paint vertices: they take each
    vehicle's measured colour. render() draws every instance in one rasterisation."""

    def __init__(self, path, device="cuda"):
        import nvdiffrast.torch as dr
        d = np.load(path)
        dev = torch.device(device)
        self.dr, self.ctx, self.dev = dr, dr.RasterizeCudaContext(device=dev), dev
        self.sun = F.normalize(torch.tensor([-0.35, 0.25, 0.9], device=dev), dim=0)
        self.sky = torch.tensor([0.62, 0.72, 0.86], device=dev)
        self.hor = torch.tensor([0.80, 0.82, 0.84], device=dev)
        self.gnd = torch.tensor([0.16, 0.16, 0.17], device=dev)
        self.t = {}
        for ty in sorted({k.rsplit("_", 1)[0] for k in d.files}):
            g = lambda k: torch.from_numpy(d[f"{ty}_{k}"]).to(dev)
            self.t[ty] = dict(P=g("P").float(), N=F.normalize(g("N").float(), dim=1), C=(g("C").float() / 255) ** 2.2,
                              M=g("M").float() / 255, K=(g("K") > 127)[:, None], I=g("I").int())
            self.t[ty]["r"] = float(self.t[ty]["P"][:, :2].norm(dim=1).max())

    @torch.no_grad()
    def build(self, insts):
        """World-space buffers (P, N, C, M, I) for these instances, no culling: cache this for parked cars."""
        return self._build({ty: [[x, y, z, math.cos(yaw), math.sin(yaw), s * st, s, *col]
                                 for ty_, x, y, z, yaw, s, st, col in insts if ty_ == ty] for ty in self.t})

    @torch.no_grad()
    def render(self, T_cw, insts, f, W, H, near=0.3, far=400.0, max_dist=100.0, static=None):
        """insts: [(type, x, y, z, yaw, scale, stretch, (r, g, b) 0..255)] -> colour, alpha, depth like CarMesh.
        static: buffers from build() drawn as well (parked cars, built once)."""
        Tc = T_cw.detach().cpu().numpy() if torch.is_tensor(T_cw) else np.asarray(T_cw)
        eye, fwd = -Tc[:3, :3].T @ Tc[:3, 3], Tc[2, :3]
        groups = {}                                       # per type, built on the CPU: one upload per type
        for ty, x, y, z, yaw, s, st, col in insts:
            tp = self.t.get(ty)
            if tp is None:
                continue
            v = np.array([x, y, z]) - eye
            r = tp["r"] * s * st + 1.5
            if np.linalg.norm(v) > max_dist:
                continue
            pc = Tc[:3, :3] @ np.array([x, y, z + 0.8]) + Tc[:3, 3]           # outside the view frustum: skip
            if pc[2] < -r or abs(pc[0]) > max(pc[2], 0) * W / 2 / f + r or abs(pc[1]) > max(pc[2], 0) * H / 2 / f + r:
                continue
            groups.setdefault(ty, []).append([x, y, z, math.cos(yaw), math.sin(yaw), s * st, s, *col])
        P, N, C, M, I = self._build(groups)
        n_static = len(static[4]) if static is not None and len(static[0]) else 0
        self.last_dyn = None
        if static is not None and len(static[0]):
            I = torch.cat([static[4], I + len(static[0])]) if len(P) else static[4]
            P, N, C, M = (torch.cat([a, b]) if len(b) else a for a, b in zip(static[:4], (P, N, C, M)))
        if not len(P):
            return (torch.zeros(H, W, 3, device=self.dev), torch.zeros(H, W, 1, device=self.dev),
                    torch.full((H, W), float("inf"), device=self.dev))
        res = self.draw(T_cw, P, N, C, M, I.contiguous(), f, W, H, near, far)
        self.last_dyn = self.last_tri > n_static + 0.5        # pixels showing a MOVING vehicle (parked come first)
        return res

    def _build(self, groups):
        P, N, C, M, I, off = [], [], [], [], [], 0
        for ty, rows in groups.items():
            if not rows:
                continue
            tp = self.t[ty]
            g = torch.tensor(rows, device=self.dev, dtype=torch.float32)          # (k, 10)
            k, n = len(rows), len(tp["P"])
            cy, sy, S = g[:, 3:4, None], g[:, 4:5, None], torch.stack([g[:, 5], g[:, 6], g[:, 6]], 1)[:, None]
            loc = tp["P"][None] * S                                               # (k, n, 3)
            rot = lambda q: torch.stack([cy[..., 0] * q[..., 0] - sy[..., 0] * q[..., 1],
                                         sy[..., 0] * q[..., 0] + cy[..., 0] * q[..., 1], q[..., 2]], -1)
            P.append((rot(loc) + g[:, None, 0:3]).reshape(-1, 3))
            N.append(F.normalize(rot(tp["N"][None] / S), dim=-1).reshape(-1, 3))
            paint = ((g[:, 7:10] / 255) ** 2.2 * 0.9)[:, None]                     # (k, 1, 3)
            C.append(torch.where(tp["K"][None], paint, tp["C"][None]).reshape(-1, 3))
            M.append(tp["M"][None].expand(k, n, 4).reshape(-1, 4))
            I.append((tp["I"][None] + off + n * torch.arange(k, device=self.dev, dtype=torch.int32)[:, None, None]).reshape(-1, 3))
            off += k * n
        if not P:
            e = torch.zeros(0, 3, device=self.dev)
            return e, e, e, torch.zeros(0, 4, device=self.dev), torch.zeros(0, 3, device=self.dev, dtype=torch.int32)
        return torch.cat(P), torch.cat(N), torch.cat(C), torch.cat(M), torch.cat(I)
