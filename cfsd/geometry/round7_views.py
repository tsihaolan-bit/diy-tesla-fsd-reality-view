"""G-only paired renders from initial/trained Gaussians using pose-only evaluation requests."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from tools.train_gs import SH_C0, render
from rv.geom import inv_T
from .round7_rig import digest, put


@torch.inference_mode()
def views(model, requests, out):
    if not torch.cuda.is_available() or "4090" not in torch.cuda.get_device_name():
        raise RuntimeError("requires G's designated RTX 4090")
    if (
        digest(requests)
        != "1004a9531fc9887d1180b54076239320d65b6fe846e09590fe18432e0590230b"
    ):
        raise ValueError("unexpected evaluation camera requests")

    def tensor(x):
        return torch.as_tensor(x, dtype=torch.float32, device="cuda")

    with np.load(model) as d:
        means = tensor(d["xyz"])
        if "scales" in d:
            scales, quats = tensor(d["scales"]).log(), tensor(d["quats"])
            opacity = tensor(d["opacity"]).clamp(1e-7, 1 - 1e-7).logit()
        else:
            scales = torch.full_like(means, float(np.log(d["sigma"])))
            quats = tensor([1, 0, 0, 0]).repeat(len(means), 1)
            opacity = torch.full_like(means[:, 0], float(np.log(0.85 / 0.15)))
        params = dict(
            means=means,
            scales=scales,
            quats=quats,
            opacities=opacity,
            sh0=((tensor(d["rgb"]) / 255 - 0.5) / SH_C0)[:, None, :],
        )
    out.mkdir(parents=True, exist_ok=False)
    rows = {}
    for r in json.loads(requests.read_text()):
        cw = tensor(inv_T(np.array(r["T_world_camera"])))
        img, alpha, _ = render(
            params, cw, tensor(r["K_edge"]), *r["size"], mode="RGB+ED"
        )
        comp = (img[..., :3] + (1 - alpha) * 0.5).clamp(0, 1)
        path = out / (r["id"] + ".npz")
        np.savez_compressed(
            path,
            rgb=(comp * 255).round().byte().cpu().numpy(),
            z=img[..., 3].cpu().numpy(),
            alpha=alpha[..., 0].cpu().numpy(),
        )
        rows[r["id"]] = digest(path)
    put(
        out / "render.json",
        dict(input_sha256=digest(model), poses_sha256=digest(requests), frames=rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("model", "requests", "out"):
        p.add_argument(key, type=Path)
    views(**vars(p.parse_args()))
