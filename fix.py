#!/usr/bin/env python3
"""Single-step diffusion clean-up of rendered views with NVIDIA Difix3D+ (SD-Turbo based, ~1B, 1 step).
Runs in its own venv (Difix pins diffusers 0.25 / huggingface-hub 0.25; Depth Pro 2 needs hub >= 1.0).

  python fix.py --clean out/reality_av2-04994d08_tesla_clean.mp4 --ref out/reality_av2-04994d08_ref.mp4 \
                --model nvidia/difix_ref --difix-src /workspace/Difix3D/src
Writes <clean minus _clean>_fix.mp4 (fixed) and _cmp.mp4 (raw | fixed) and prints ms/frame.
"""
import argparse
import json
import os
import sys
import time

import av
import cv2
import numpy as np
import torch
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rv.render import FFmpegWriter, draw_hud  # noqa: E402


def frames(path):
    with av.open(path) as c:
        for f in c.decode(video=0):
            yield f.to_ndarray(format="rgb24")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--model", default="nvidia/difix_ref")
    ap.add_argument("--difix-src", default="/workspace/Difix3D/src")
    ap.add_argument("--size", default="1024x576", help="model input size")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--fp16", type=int, default=1)
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--fast", type=int, default=1, help="cached prompt embedding + GPU tensors in/out")
    ap.add_argument("--compile", type=int, default=0, help="torch.compile the UNet and VAE")
    ap.add_argument("--tag", default="", help="suffix for output names (benchmarks)")
    ap.add_argument("--seed", type=int, default=0, help="same noise every frame; -1 = random")
    ap.add_argument("--stabilize", type=float, default=10.0,
                    help="temporal stabiliser: where the raw render changed less than this (0-255), keep more of the "
                         "previous fixed frame (0 = off)")
    ap.add_argument("--stab-min", type=float, default=0.2, help="smallest weight of the new frame")
    ap.add_argument("--label", type=int, default=1, help="0 = no text on the fixed video (for sharing)")
    ap.add_argument("--overlay", default=None, help="video to copy a region from onto every fixed frame "
                                                      "(e.g. the HUD render's camera strip)")
    ap.add_argument("--overlay-rect", default="0,0,1280,118", help="x,y,w,h of that region")
    ap.add_argument("--cmp", type=int, default=1, help="also write the before/after video")
    ap.add_argument("--weights", default="", help="fine-tuned weights from tools/train_difix.py (stage 2)")
    a = ap.parse_args()
    sys.path.insert(0, a.difix_src)
    from pipeline_difix import DifixPipeline

    pipe = DifixPipeline.from_pretrained(a.model, trust_remote_code=True)
    pipe.to("cuda")
    if a.weights:
        sd = torch.load(a.weights, map_location="cuda")
        pipe.unet.load_state_dict({k[5:]: v for k, v in sd.items() if k.startswith("unet.")}, strict=False)
        pipe.vae.decoder.load_state_dict({k[12:]: v for k, v in sd.items() if k.startswith("vae.decoder.")}, strict=False)
        print("loaded fine-tuned weights", a.weights, flush=True)
    if a.fp16:
        pipe.to(dtype=torch.float16)
    pipe.set_progress_bar_config(disable=True)
    torch.backends.cudnn.benchmark = True
    torch.backends.cuda.matmul.allow_tf32 = True
    emb = None
    if a.fast:
        emb = pipe.encode_prompt("remove degradation", "cuda", 1, False)[0]
    if a.compile:
        pipe.unet = torch.compile(pipe.unet, mode="max-autotune-no-cudagraphs")
        pipe.vae.decoder = torch.compile(pipe.vae.decoder, mode="max-autotune-no-cudagraphs")
        pipe.vae.encoder = torch.compile(pipe.vae.encoder, mode="max-autotune-no-cudagraphs")
    dt = torch.float16 if a.fp16 else torch.float32

    def gpu(arr):
        t = torch.from_numpy(np.ascontiguousarray(arr)).cuda(non_blocking=True).permute(2, 0, 1)[None].to(dt) / 255
        return torch.nn.functional.interpolate(t, size=(mh, mw), mode="area")
    mw, mh = (int(v) for v in a.size.split("x"))
    with av.open(a.clean) as c:
        s = c.streams.video[0]
        fps = float(s.average_rate)
        W, H = s.codec_context.width, s.codec_context.height
    base = a.clean[: -len("_clean.mp4")] if a.clean.endswith("_clean.mp4") else a.clean[:-4]
    base += a.tag
    w_fix = FFmpegWriter(base + "_fix.mp4", W, H, fps, ffmpeg=a.ffmpeg)
    w_cmp = FFmpegWriter(base + "_cmp.mp4", W, H * 2 if H * 2 <= 2160 else H, fps, ffmpeg=a.ffmpeg) if a.cmp else None
    ovl = frames(a.overlay) if a.overlay else None
    ox, oy, ow, oh = (int(v) for v in a.overlay_rect.split(","))
    refs = frames(a.ref) if a.ref and "ref" in a.model else None
    times = []
    n = 0
    prev_raw = prev_fix = None
    for img in frames(a.clean):
        ref = next(refs) if refs is not None else None
        if a.seed >= 0:
            kw0 = {"generator": torch.Generator("cuda").manual_seed(a.seed)}
        else:
            kw0 = {}
        torch.cuda.synchronize()
        t = time.time()
        if a.fast:
            kw = {"ref_image": gpu(ref)} if ref is not None else {}
            with torch.inference_mode():
                out = pipe(prompt_embeds=emb, image=gpu(img), num_inference_steps=1, timesteps=[199], guidance_scale=0.0,
                           output_type="pt", **kw, **kw0).images[0]
                out = (out.clamp(0, 1) * 255).round().byte().permute(1, 2, 0).cpu().numpy()
        else:
            x = Image.fromarray(cv2.resize(img, (mw, mh), interpolation=cv2.INTER_AREA))
            kw = {}
            if ref is not None:
                kw["ref_image"] = Image.fromarray(cv2.resize(ref, (mw, mh), interpolation=cv2.INTER_AREA))
            with torch.inference_mode():
                out = np.asarray(pipe("remove degradation", image=x, num_inference_steps=1, timesteps=[199],
                                      guidance_scale=0.0, **kw, **kw0).images[0])
        torch.cuda.synchronize()
        times.append(time.time() - t)
        fixed = cv2.resize(out, (W, H), interpolation=cv2.INTER_CUBIC)
        if a.stabilize > 0:
            cur_raw = torch.from_numpy(img).cuda().float()
            cur_fix = torch.from_numpy(fixed).cuda().float()
            if prev_fix is not None:
                change = (cur_raw - prev_raw).abs().amax(-1, keepdim=True)
                change = torch.nn.functional.max_pool2d(change.permute(2, 0, 1)[None], 9, 1, 4)[0].permute(1, 2, 0)
                w = (change / a.stabilize).clamp(a.stab_min, 1.0)
                cur_fix = w * cur_fix + (1 - w) * prev_fix
            prev_raw, prev_fix = cur_raw, cur_fix
            fixed = cur_fix.round().clamp(0, 255).byte().cpu().numpy()
        out_f = fixed.copy()
        if ovl is not None:
            o = next(ovl, None)
            if o is not None:
                out_f[oy:oy + oh, ox:ox + ow] = o[oy:oy + oh, ox:ox + ow]
        if a.label:
            out_f = draw_hud(out_f, [f"Difix ({a.model.split('/')[-1]}) 1-step  {times[-1] * 1e3:.0f} ms"])
        w_fix.write(out_f)
        if w_cmp is not None:
            both = np.concatenate([draw_hud(img, ["geometry only (depth + colour points/mesh)"]),
                                   draw_hud(fixed, ["+ 1-step diffusion fix (Difix)"])], 0)
            w_cmp.write(both)
        n += 1
        if n % 50 == 0:
            print(f"  {n} frames, {np.mean(times[5:]) * 1e3:.0f} ms/frame", flush=True)
        if a.max_frames and n >= a.max_frames:
            break
    w_fix.close()
    if w_cmp is not None:
        w_cmp.close()
    st = {"frames": n, "seed": a.seed, "stabilize": a.stabilize, "model": a.model, "size": a.size, "fp16": a.fp16, "fast": a.fast, "compile": a.compile,
          "ms_per_frame": float(np.median(times[10:]) * 1e3) if len(times) > 10 else None,
          "gpu": torch.cuda.get_device_name(0)}
    print(json.dumps(st))
    with open(base + "_fix.json", "w") as f:
        json.dump(st, f)


if __name__ == "__main__":
    main()
