"""Live surfaces as triangle meshes: each camera's depth map becomes a grid mesh (two triangles per pixel cell),
with triangles across depth discontinuities and grazing (stretched) triangles removed. Rasterised with nvdiffrast
(CUDA) - solid surfaces instead of dots. Memory (what the cameras no longer see) stays as points."""
import torch

from .memory import transform


def grid_faces(h, w, device):
    """Two triangles per cell of an (h, w) vertex grid -> (2*(h-1)*(w-1), 3) int32."""
    idx = torch.arange(h * w, device=device, dtype=torch.int32).view(h, w)
    a, b = idx[:-1, :-1].reshape(-1), idx[:-1, 1:].reshape(-1)
    c, d = idx[1:, :-1].reshape(-1), idx[1:, 1:].reshape(-1)
    return torch.cat([torch.stack([a, c, b], 1), torch.stack([b, c, d], 1)])


def depth_mesh(depth, K, T_wc, rgb, max_ratio=1.06, min_cos=0.12, min_depth=1.0, max_depth=60.0, mask=None):
    """depth (h, w) 0=invalid, K 3x3, T_wc 4x4, rgb (h, w, 3) uint8 -> world verts (N,3), colors (N,3) 0..1, faces (F,3).
    mask (h, w) bool: keep only faces whose three corners are inside it (e.g. moving objects)."""
    h, w = depth.shape
    dev = depth.device
    v, u = torch.meshgrid(torch.arange(h, device=dev), torch.arange(w, device=dev), indexing="ij")
    d = depth
    pc = torch.stack([(u - K[0, 2]) / K[0, 0] * d, (v - K[1, 2]) / K[1, 1] * d, d], -1).view(-1, 3)
    faces = grid_faces(h, w, dev)
    dv = d.reshape(-1)[faces.long()]                                  # (F, 3)
    ok = (dv.min(1).values > min_depth) & (dv.max(1).values < max_depth)
    ok &= dv.max(1).values <= dv.min(1).values * max_ratio            # no faces across depth edges
    if mask is not None:
        ok &= mask.reshape(-1)[faces.long()].all(1)
    p = pc[faces.long()]                                              # (F, 3, 3) camera coords
    n = torch.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0], dim=1)
    ray = p.mean(1)
    cos = (n * ray).sum(1).abs() / (n.norm(dim=1) * ray.norm(dim=1) + 1e-9)
    ok &= cos > min_cos                                               # drop faces seen edge-on (stretched)
    faces = faces[ok]
    verts = transform(T_wc, pc)
    cols = rgb.reshape(-1, 3).float() / 255.0
    # world-space face normals oriented towards the source camera, for back-face culling from other viewpoints
    tri = verts[faces.long()]
    fc = tri.mean(1)
    fn = torch.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0], dim=1)
    flip = ((T_wc[:3, 3] - fc) * fn).sum(1) < 0
    fn = torch.where(flip[:, None], -fn, fn)
    return verts, cols, faces, fn, fc


class MeshRenderer:
    def __init__(self, W, H, f, near=0.3, far=400.0):
        import nvdiffrast.torch as dr
        self.dr = dr
        self.ctx = dr.RasterizeCudaContext()
        self.W, self.H, self.f, self.near, self.far = W, H, f, near, far

    def render(self, T_cw, verts, cols, faces, fn=None, fc=None):
        """Returns zbuf (H*W) camera-z (inf = empty) and colour (H*W, 3) for the given world-space meshes.
        fn/fc (oriented face normals / centres) cull faces seen from behind (e.g. a facade from inside)."""
        W, H, f, n, fa = self.W, self.H, self.f, self.near, self.far
        if fn is not None:
            eye = -T_cw[:3, :3].T @ T_cw[:3, 3]
            faces = faces[((eye - fc) * fn).sum(1) > 0]
        if faces.shape[0] == 0:
            return (torch.full((H * W,), float("inf"), device=verts.device), torch.zeros(H * W, 3, device=verts.device))
        pc = transform(T_cw, verts)
        z = pc[:, 2:3]
        clip = torch.cat([2 * f / W * pc[:, 0:1], 2 * f / H * pc[:, 1:2],    # y down maps to row index directly
                          z * (fa + n) / (fa - n) - 2 * fa * n / (fa - n), z], 1)[None].contiguous()
        rast, _ = self.dr.rasterize(self.ctx, clip, faces.contiguous(), resolution=[H, W])
        attr = torch.cat([cols, z], 1)[None].contiguous()
        out, _ = self.dr.interpolate(attr, rast, faces.contiguous())
        hit = rast[0, ..., 3] > 0
        zb = torch.where(hit, out[0, ..., 3], torch.full_like(out[0, ..., 3], float("inf")))
        return zb.reshape(-1), out[0, ..., :3].reshape(-1, 3)
