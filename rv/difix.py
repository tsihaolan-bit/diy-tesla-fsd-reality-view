"""NVIDIA Difix3D+ 1-step fixer as a reusable, stateful module (GPU tensors in/out, cached prompt embedding,
optional torch.compile, temporal stabiliser). Runs in the Difix venv (diffusers 0.25)."""
import os
import sys

import torch
import torch.nn.functional as F


class Difix:
    def __init__(self, model="nvidia/difix_ref", size=(768, 432), compile=False, difix_src="/workspace/Difix3D/src",
                 lora=None, stabilize=10.0, stab_min=0.2):
        sys.path.insert(0, difix_src)
        from pipeline_difix import DifixPipeline
        self.pipe = DifixPipeline.from_pretrained(model, trust_remote_code=True).to("cuda")
        self.pipe.to(dtype=torch.float16)
        self.pipe.set_progress_bar_config(disable=True)
        if lora and os.path.exists(lora):
            self.load_lora(lora)
        torch.backends.cudnn.benchmark = True
        self.emb = self.pipe.encode_prompt("remove degradation", "cuda", 1, False)[0]
        if compile:
            mode = compile if isinstance(compile, str) else "max-autotune-no-cudagraphs"
            self.pipe.unet = torch.compile(self.pipe.unet, mode=mode)
            self.pipe.vae.decoder = torch.compile(self.pipe.vae.decoder, mode=mode)
            self.pipe.vae.encoder = torch.compile(self.pipe.vae.encoder, mode=mode)
        self.use_ref = "ref" in model
        self.mw, self.mh = size
        self.stabilize, self.stab_min = stabilize, stab_min
        self.prev_in = self.prev_out = None

    def load_lora(self, path):
        """Fine-tuned weights from tools/train_difix.py: 'unet.*' and 'vae.decoder.skip_conv_*' tensors."""
        sd = torch.load(path, map_location="cuda")
        u = {k[5:]: v for k, v in sd.items() if k.startswith("unet.")}
        d = {k[12:]: v for k, v in sd.items() if k.startswith("vae.decoder.")}
        r1 = self.pipe.unet.load_state_dict(u, strict=False)
        r2 = self.pipe.vae.decoder.load_state_dict(d, strict=False)
        print(f"difix: fine-tuned weights {path}: unet {len(u)} tensors ({len(r1.missing_keys)} missing), "
              f"decoder skips {len(d)}", flush=True)

    def reset(self):
        self.prev_in = self.prev_out = None

    @torch.inference_mode()
    def __call__(self, img, ref=None, seed=0):
        """img: (H, W, 3) float 0..1 CUDA tensor (the render); ref: (h, w, 3) uint8/float photo or None.
        Returns (H, W, 3) float 0..1."""
        H, W = img.shape[:2]
        x = F.interpolate(img.permute(2, 0, 1)[None].half(), size=(self.mh, self.mw), mode="area")
        kw = {}
        if self.use_ref and ref is not None:
            r = ref if torch.is_tensor(ref) else torch.from_numpy(ref).cuda()
            r = r.permute(2, 0, 1)[None].half()
            if r.max() > 1.5:
                r = r / 255
            kw["ref_image"] = F.interpolate(r, size=(self.mh, self.mw), mode="area")
        g = torch.Generator("cuda").manual_seed(seed)
        out = self.pipe(prompt_embeds=self.emb, image=x, num_inference_steps=1, timesteps=[199], guidance_scale=0.0,
                        output_type="pt", generator=g, **kw).images[0:1]
        out = F.interpolate(out.float(), size=(H, W), mode="bicubic").clamp(0, 1)[0].permute(1, 2, 0)
        if self.stabilize > 0 and self.prev_out is not None and self.prev_out.shape == out.shape:
            change = (img - self.prev_in).abs().amax(-1, keepdim=True) * 255
            change = F.max_pool2d(change.permute(2, 0, 1)[None], 9, 1, 4)[0].permute(1, 2, 0)
            w = (change / self.stabilize).clamp(self.stab_min, 1.0)
            out = w * out + (1 - w) * self.prev_out
        self.prev_in, self.prev_out = img.clone(), out.clone()
        return out
