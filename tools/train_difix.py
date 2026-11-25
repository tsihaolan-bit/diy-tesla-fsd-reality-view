#!/usr/bin/env python3
"""Stage 2: fine-tune NVIDIA Difix (difix_ref) on our own renders -> real photos (pairs from tools/make_pairs.py).
Same single-step forward as the inference pipeline (input + reference view through the multi-view UNet at t=199,
VAE decoder with encoder skip connections), trained with L2 + LPIPS. Runs in the Difix venv.

  python tools/train_difix.py --pairs /workspace/pairs --out /workspace/difix_ft --steps 3000
"""
import argparse
import glob
import json
import os
import random
import sys
import time

import cv2
import numpy as np
import torch
import torch.nn.functional as F


def load(p):
    im = cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)
    return torch.from_numpy(im).permute(2, 0, 1).float() / 127.5 - 1


class Pairs(torch.utils.data.Dataset):
    def __init__(self, items, flip=True):
        self.items, self.flip = items, flip

    def __len__(self):
        return len(self.items)

    def __getitem__(self, k):
        it = self.items[k]
        x, y, r = load(it["image"]), load(it["target_image"]), load(it["ref_image"])
        if self.flip and random.random() < 0.5:
            x, y, r = x.flip(-1), y.flip(-1), r.flip(-1)
        return x, r, y


def forward(pipe, x, r, emb, t):
    """x, r: (B, 3, H, W) in [-1, 1] -> fixed image (B, 3, H, W) in [-1, 1], with gradients."""
    B = x.shape[0]
    sf = pipe.vae.config.scaling_factor
    imgs = torch.stack([x, r], 1).flatten(0, 1)              # (b v): [x1, r1, x2, r2, ...] as the mv-UNet expects
    with torch.no_grad():
        lat = pipe.vae.encode(imgs).latent_dist.mode() * sf
        skips = [s[0::2] for s in pipe.vae.encoder.current_down_blocks]
    eps = pipe.unet(lat, t, encoder_hidden_states=emb.expand(2 * B, -1, -1), return_dict=False)[0]
    a = pipe.scheduler.alphas_cumprod.to(lat.device)[t].to(lat.dtype)
    if pipe.scheduler.config.prediction_type == "v_prediction":
        x0 = a.sqrt() * lat - (1 - a).sqrt() * eps
    else:                                                    # epsilon: one DDPM step from t to 0 = the x0 prediction
        x0 = (lat - (1 - a).sqrt() * eps) / a.sqrt()
    pipe.vae.decoder.incoming_skip_acts = skips
    return pipe.vae.decode(x0[0::2] / sf, return_dict=False)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True, help="folder with */items.json (one per scene)")
    ap.add_argument("--test-scenes", default="", help="comma list of scene-name prefixes held out for evaluation")
    ap.add_argument("--out", required=True)
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--lpips", type=float, default=1.0)
    ap.add_argument("--difix-src", default="/workspace/Difix3D/src")
    ap.add_argument("--eval-every", type=int, default=500)
    a = ap.parse_args()
    sys.path.insert(0, a.difix_src)
    from pipeline_difix import DifixPipeline
    import lpips

    items = {}
    for f in glob.glob(os.path.join(a.pairs, "*", "items.json")):
        items.update(json.load(open(f)))
    test_pref = [p for p in a.test_scenes.split(",") if p]
    test = [v for k, v in items.items() if any(k.startswith(p) for p in test_pref)]
    train = [v for k, v in items.items() if not any(k.startswith(p) for p in test_pref)]
    print(f"pairs: {len(train)} train, {len(test)} test", flush=True)
    os.makedirs(a.out, exist_ok=True)

    pipe = DifixPipeline.from_pretrained("nvidia/difix_ref", trust_remote_code=True).to("cuda")
    pipe.set_progress_bar_config(disable=True)
    emb = pipe.encode_prompt("remove degradation", "cuda", 1, False)[0].detach()
    t = torch.tensor(199, device="cuda")
    pipe.vae.requires_grad_(False)
    pipe.text_encoder.requires_grad_(False)
    pipe.unet.requires_grad_(True)
    pipe.unet.enable_gradient_checkpointing()
    skip = [m for n, m in pipe.vae.decoder.named_children() if n.startswith("skip_conv")]
    for m in skip:
        m.requires_grad_(True)
    params = [p for p in pipe.unet.parameters()] + [p for m in skip for p in m.parameters()]
    print(f"trainable: {sum(p.numel() for p in params) / 1e6:.0f}M params ({len(skip)} skip convs)", flush=True)
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=1e-2)
    lp = lpips.LPIPS(net="vgg").cuda().eval()
    for p_ in lp.parameters():
        p_.requires_grad_(False)
    dl = torch.utils.data.DataLoader(Pairs(train), batch_size=a.batch, shuffle=True, num_workers=8, drop_last=True,
                                     persistent_workers=True)

    def evaluate(tag):
        pipe.unet.eval()
        psnr, lps, n = 0.0, 0.0, 0
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
            for it in test[:120]:
                x, r, y = (v[None].cuda() for v in Pairs([it], flip=False)[0])
                o = forward(pipe, x, r, emb, t).float().clamp(-1, 1)
                mse = F.mse_loss((o + 1) / 2, (y + 1) / 2).item()
                psnr += -10 * np.log10(max(mse, 1e-10))
                lps += lp(o, y).item()
                n += 1
        pipe.unet.train()
        if n:
            print(f"[{tag}] test PSNR {psnr / n:.2f} dB, LPIPS {lps / n:.4f} ({n} pairs)", flush=True)

    evaluate("base")
    step, t0 = 0, time.time()
    pipe.unet.train()
    while step < a.steps:
        for x, r, y in dl:
            x, r, y = x.cuda(non_blocking=True), r.cuda(non_blocking=True), y.cuda(non_blocking=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                o = forward(pipe, x, r, emb, t).float()
                loss = F.mse_loss(o, y) + a.lpips * lp(o.clamp(-1, 1), y).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            step += 1
            if step % 50 == 0:
                print(f"step {step}/{a.steps} loss {loss.item():.4f} ({(time.time() - t0) / step:.2f} s/step)", flush=True)
            if step % a.eval_every == 0 or step == a.steps:
                evaluate(f"step {step}")
                sd = {f"unet.{k}": v.half() for k, v in pipe.unet.state_dict().items()}
                sd.update({f"vae.decoder.{n}.{k}": v.half() for n, m in pipe.vae.decoder.named_children()
                           if n.startswith("skip_conv") for k, v in m.state_dict().items()})
                torch.save(sd, os.path.join(a.out, "difix_ft.pt"))
            if step >= a.steps:
                break
    print("done", flush=True)


if __name__ == "__main__":
    main()
