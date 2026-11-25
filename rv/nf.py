"""Real-time neural fixer: a small UNet distilled from the (fine-tuned) Difix, run on EVERY frame of the live stream.
Input: the raw render, the previous output carried to this view (depth reprojection) and its valid mask; output: the
render plus a correction. Seeing its own previous output makes it temporally stable (trained with a temporal loss).
Works at 768x432 (the diffusion size); the server adds the upsampled correction to the full-size render."""
import torch
import torch.nn as nn
import torch.nn.functional as F


def block(cin, cout):
    return nn.Sequential(nn.Conv2d(cin, cout, 3, padding=1), nn.GELU(), nn.Conv2d(cout, cout, 3, padding=1), nn.GELU())


class NFNet(nn.Module):
    def __init__(self, ch=(32, 64, 128, 256), cin=7):
        super().__init__()
        self.enc = nn.ModuleList()
        c = cin
        for k in ch:
            self.enc.append(block(c, k))
            c = k
        self.mid = block(ch[-1], ch[-1])
        self.dec = nn.ModuleList()
        for k in reversed(ch[:-1]):
            self.dec.append(block(c + k, k))
            c = k
        self.out = nn.Conv2d(c, 3, 1)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)

    def forward(self, raw, prev, mask):
        """raw, prev (B,3,H,W) 0..1, mask (B,1,H,W) -> (B,3,H,W) 0..1. H, W divisible by 8."""
        x = torch.cat([raw, prev * mask, mask], 1)
        skips = []
        for i, e in enumerate(self.enc):
            x = e(x)
            if i < len(self.enc) - 1:
                skips.append(x)
                x = F.avg_pool2d(x, 2)
        x = self.mid(x)
        for d in self.dec:
            s = skips.pop()
            x = F.interpolate(x, size=s.shape[-2:], mode="bilinear", align_corners=False)
            x = d(torch.cat([x, s], 1))
        return (raw + self.out(x)).clamp(0, 1)


class NeuralFixer:
    """Server side: keeps its own previous output, warps it with the reprojector, runs the net in half precision."""

    def __init__(self, path, reproj_small, size=(768, 432), device="cuda", feedback=False, taa=0.5):
        """feedback: give the net its own previous output (as trained with a 2-frame unroll; over long rollouts it
        builds up stripes and dark blobs). Default: the net sees only the current render, and its outputs are
        steadied TAA-style (warped history moved towards the new output by `taa` each frame), which cannot drift."""
        self.feedback, self.taa = feedback, taa
        ck = torch.load(path, map_location=device)
        self.net = NFNet(**ck.get("cfg", {})).to(device).eval().half()
        self.net.load_state_dict(ck["net"])
        self.w, self.h = size
        self.rp = reproj_small
        self.prev = None

    def reset(self):
        self.prev = None

    @torch.no_grad()
    def __call__(self, raw, z, T_cw):
        """raw (H,W,3) full-size render, z (H,W) its depth, T_cw -> fixed (H,W,3)."""
        H, W = raw.shape[:2]
        rs = F.interpolate(raw.permute(2, 0, 1)[None], size=(self.h, self.w), mode="area")
        zs = F.interpolate(torch.nan_to_num(z, posinf=1e4)[None, None], size=(self.h, self.w), mode="nearest")[0, 0]
        hist = self.rp.warp(self.prev, zs, T_cw) if self.prev is not None else None
        if self.feedback and hist is not None:
            prev, mask = hist[0].permute(2, 0, 1)[None], hist[1].permute(2, 0, 1)[None]
        else:
            prev, mask = torch.zeros_like(rs), torch.zeros_like(rs[:, :1])
        out = self.net(rs.half(), prev.half(), mask.half()).float()
        if not self.feedback and hist is not None and self.taa < 1:
            pw, pok = hist[0].permute(2, 0, 1)[None], hist[1].permute(2, 0, 1)[None]
            out = pok * (pw + self.taa * (out - pw)) + (1 - pok) * out
        self.prev = (out[0].permute(1, 2, 0), zs, T_cw)
        corr = F.interpolate(out - rs, size=(H, W), mode="bilinear", align_corners=False)[0].permute(1, 2, 0)
        return (raw + corr).clamp(0, 1)
