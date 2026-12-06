"""Run the original DIY rig trainer with the existing private Windows CUDA backend."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import time


def train(private,steps,initial,cap,scale,work=None):
    import cv2
    import numpy as np
    import torch
    root=work if work is not None else private/"factory"; old=private/"kitti-v75"; diy=old/"diy"
    os.environ.update(HF_HOME=str(old/"hf"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",TOKENIZERS_PARALLELISM="false")
    def imread(path,flags=cv2.IMREAD_COLOR):
        return cv2.imdecode(np.fromfile(path,np.uint8),flags)
    def imwrite(path,image,params=()):
        ok,data=cv2.imencode(Path(path).suffix,image,params)
        if ok:data.tofile(path)
        return ok
    cv2.imread,cv2.imwrite=imread,imwrite
    dll=private/"kitti-v77/torch-ext/link-private/gsplat_cuda.pyd"
    spec=importlib.util.spec_from_file_location("gsplat_cuda",dll)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);sys.modules["gsplat.csrc"]=module
    out=root/f"train{steps}";out.mkdir(exist_ok=True)
    for sub in ("front","objects"):(out/sub).mkdir(exist_ok=True)
    shutil.copyfile(root/"bundle/timeline.json",out/"timeline.json")
    script=diy/"tools/train_gs.py";sys.path[:0]=[str(diy),str(diy/"tools")]
    sys.argv=[str(script),"--kind","rig","--src",str(root/"rig"),"--bundle",str(root/"bundle"),"--out",str(out),
        "--init",str(initial),"--cap",str(cap),"--steps",str(steps),"--scale",str(scale),"--rounds","0"]
    start=time.monotonic();torch.cuda.reset_peak_memory_stats()
    def save_stage(parameters, step):
        if step not in (1000,4000,12000):
            return
        with torch.no_grad():
            path=root/f"train{step}"
            path.mkdir(exist_ok=True)
            opa=parameters["opacities"].sigmoid()
            mask=opa>.02
            scales=parameters["scales"][mask].exp()
            np.savez(path/"static.npz",xyz=parameters["means"][mask].cpu().numpy(),
                     rgb=((parameters["sh0"][mask,0]*.28209479177387814+.5).clamp(0,1)*255).round().byte().cpu().numpy(),
                     w=opa[mask].cpu().numpy(),sigma=np.float32(float(scales.median())),
                     voxel=np.float32(.045),scales=scales.cpu().numpy(),opacity=opa[mask].cpu().numpy(),
                     quats=torch.nn.functional.normalize(parameters["quats"][mask],dim=-1).cpu().numpy())
            (path/"milestone.json").write_text(json.dumps(dict(steps=step,seconds=time.monotonic()-start,
                peak_reserved=torch.cuda.max_memory_reserved(),peak_allocated=torch.cuda.max_memory_allocated())))
    # Add read-only intermediate exports to the unmodified training update.
    source=script.read_text(encoding="utf8")
    marker="        strat.step_post_backward(p, opt, sstate, step, info, lr=lr)"
    if source.count(marker)!=1:raise ValueError("unexpected upstream trainer")
    source=source.replace(marker,marker+"\n        save_stage(p,step+1)")
    exec(compile(source,str(script),"exec"),dict(__name__="__main__",__file__=str(script),save_stage=save_stage))
    (out/"resources.json").write_text(json.dumps(dict(seconds=time.monotonic()-start,steps=steps,
        initial=initial,cap=cap,scale=scale,peak_allocated=torch.cuda.max_memory_allocated(),
        peak_reserved=torch.cuda.max_memory_reserved()),indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("private",type=Path);p.add_argument("steps",type=int)
    p.add_argument("--init",type=int,default=550000);p.add_argument("--cap",type=int,default=800000)
    p.add_argument("--scale",type=float,default=1.0)
    args=p.parse_args();train(args.private.resolve(),args.steps,args.init,args.cap,args.scale)
