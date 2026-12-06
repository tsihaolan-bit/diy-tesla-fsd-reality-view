"""Score maps against actual simulator exposures excluded from both fusion and training."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import cv2
import numpy as np
import torch
from factory_map import CAM,K,WINDOW,frame,pixels,load_poses


@torch.no_grad()
def evaluate(private,stages):
    old=private/"kitti-v75";work=private/"factory"
    sys.path[:0]=[str(old/"diy"),str(old/"diy/tools")]
    spec=importlib.util.spec_from_file_location("gsplat_cuda",private/"kitti-v77/torch-ext/link-private/gsplat_cuda.pyd")
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);sys.modules["gsplat.csrc"]=module
    from gsplat import rasterization
    poses=load_poses(work/"raw")
    origin=poses[CAM[0]][WINDOW[0],:3,3].copy()
    archives={k+"_"+c:zipfile.ZipFile(work/"raw"/(k+"_"+c+".zip")) for k in ("image","depth") for c in CAM[:6]}
    tensor=lambda x:torch.as_tensor(x,device="cuda",dtype=torch.float32).contiguous()
    result={}
    for stage in stages:
        st=np.load(work/("bundle" if stage=="baseline" else stage)/"static.npz")
        xyz=tensor(st["xyz"]);rgb=tensor(st["rgb"])/255;N=len(xyz)
        if "scales" in st:
            scales=tensor(st["scales"]);quat=tensor(st["quats"]);opacity=tensor(st["opacity"])
        else:
            scales=torch.full((N,3),float(st["sigma"]),device="cuda");quat=torch.zeros((N,4),device="cuda");quat[:,0]=1
            opacity=torch.full((N,),.9,device="cuda")
        rows=[]
        for i in (342,367,392,417,442,467):
            assert i not in WINDOW
            for c in CAM[:6]:
                cam=poses[c][i].copy();cam[:3,3]-=origin
                im,alpha,_=rasterization(xyz,quat,scales,opacity,rgb,tensor(np.linalg.inv(cam))[None],tensor(K)[None],640,640,near_plane=.2,far_plane=65,packed=False)
                rgb_out=im[0].clamp(0,1).cpu().numpy()
                gt=pixels(frame(archives,"image",c,i))[:,:,::-1].astype(np.float32)/255
                depth=pixels(frame(archives,"depth",c,i)).view("<f4").reshape(640,640)
                valid=(depth>.2)&(depth<32)&np.isfinite(depth)
                diff=(rgb_out-gt)[valid]
                rows.append(dict(frame=i,cam=c,psnr=float(-10*np.log10(np.mean(diff**2))),
                                 coverage=float(np.mean(alpha[0,:,:,0].cpu().numpy()[valid]>.5))))
        result[stage]=dict(n=N,mean_psnr=float(np.mean([r["psnr"] for r in rows])),mean_coverage=float(np.mean([r["coverage"] for r in rows])),views=rows)
        print(stage,result[stage]["mean_psnr"],result[stage]["mean_coverage"],flush=True)
        del xyz,rgb,scales,quat,opacity
    for z in archives.values():z.close()
    (work/"holdout.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("private",type=Path);p.add_argument("stages",nargs="+")
    a=p.parse_args();evaluate(a.private.resolve(),a.stages)
