"""Static world as Gaussian splats (gsplat, CUDA): every fused voxel becomes a small isotropic Gaussian, alpha-blended
and anti-aliased - no dots, no holes between points, smooth under camera motion."""
import torch


class GaussianRenderer:
    def __init__(self, W, H, f, near=0.3, far=400.0):
        from gsplat import rasterization
        self.rasterization = rasterization
        self.W, self.H, self.f, self.near, self.far = W, H, f, near, far

    def render(self, T_cw, xyz, rgb_u8, sigma, opacity=0.92, near_fade=None, K=None, quats=None):
        """Returns premultiplied colour (H, W, 3), alpha (H, W, 1) and expected depth (H, W) (inf where alpha < .5).
        sigma: one size, per-splat (N,) or per-splat anisotropic scales (N, 3) with quats (N, 4, w x y z) - trained
        maps from tools/train_gs.py, which are drawn in gsplat's classic mode as they were trained.
        near_fade=(d0, d1): splats closer than d0 metres to the camera vanish, fully opaque from d1 (camera collision)."""
        dev = xyz.device
        op = None
        if near_fade:
            eye = -T_cw[:3, :3].T @ T_cw[:3, 3]
            d0, d1 = near_fade
            op = (((xyz - eye).norm(dim=1) - d0) / max(d1 - d0, 1e-3)).clamp(0, 1) * opacity
            keep = op > 0.01
            xyz, rgb_u8, op = xyz[keep], rgb_u8[keep], op[keep]
            if torch.is_tensor(sigma) and sigma.dim():
                sigma = sigma[keep]
            if quats is not None:
                quats = quats[keep]
        n = xyz.shape[0]
        W, H, f = self.W, self.H, self.f
        if n == 0:
            return (torch.zeros(H, W, 3, device=dev), torch.zeros(H, W, 1, device=dev),
                    torch.full((H, W), float("inf"), device=dev))
        mode = "antialiased" if quats is None else "classic"
        if quats is None:
            quats = torch.zeros(n, 4, device=dev)
            quats[:, 0] = 1
        if torch.is_tensor(sigma) and sigma.dim() == 2:
            scales = sigma.contiguous()
        elif torch.is_tensor(sigma) and sigma.dim():
            scales = sigma[:, None].expand(n, 3).contiguous()
        else:
            scales = torch.full((n, 3), float(sigma), device=dev)
        if K is None:
            K = torch.tensor([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]], device=dev)
        else:
            K = torch.as_tensor(K, dtype=torch.float32, device=dev)
        if op is not None:
            ops = op
        elif torch.is_tensor(opacity) and opacity.dim():
            ops = opacity
        else:
            ops = torch.full((n,), float(opacity), device=dev)
        out, alpha, _ = self.rasterization(xyz.contiguous(), quats, scales, ops,
                                           (rgb_u8 if rgb_u8.is_floating_point() else rgb_u8.float() / 255.0), T_cw[None].contiguous(), K[None], W, H,
                                           near_plane=self.near, far_plane=self.far, render_mode="RGB+ED",
                                           rasterize_mode=mode)
        col, ed, a = out[0, ..., :3], out[0, ..., 3], alpha[0]
        depth = torch.where(a[..., 0] > 0.5, ed, torch.full_like(ed, float("inf")))
        return col, a, depth
