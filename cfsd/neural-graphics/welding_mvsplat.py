"""Causal MVSplat live rendering and a pose-matched offline map comparison."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import queue
import threading
import time
import types
import zipfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
from factory_map import K, OPT, NED, frame, load_poses, pixels
from factory_capture import rover
from welding_compare import encoder


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tensor(x):
    return torch.as_tensor(x,device="cuda",dtype=torch.float32).contiguous()


def load_model(private):
    home=private/"welding/live-nvs"
    repo=home/"mvsplat"
    sys.path[:0]=[str(home/"deps"),str(repo)]
    # Only import the inference encoder: the package initializers eagerly import
    # training datasets and W&B visualizers that are unnecessary for camera packets.
    for name in ("src.dataset","src.model.encoder"):
        module=types.ModuleType(name)
        module.__path__=[str(repo.joinpath(*name.split(".")))]
        sys.modules[name]=module
    from omegaconf import OmegaConf
    from src.global_cfg import set_cfg
    from src.model.encoder.encoder_costvolume import EncoderCostVolume
    cfg=OmegaConf.merge(OmegaConf.load(repo/"config/model/encoder/costvolume.yaml"),
                        OmegaConf.load(repo/"config/experiment/re10k.yaml").model.encoder)
    set_cfg(OmegaConf.create({"mode":"test","dataset":{"view_sampler":{"num_context_views":2}}}))
    model=EncoderCostVolume(cfg)
    weights=home/"re10k.ckpt"
    assert sha(weights)=="83d0d9eaa753fa4a1f925288dc1f90b8c3297fad0ab0f6ed1f11a1c5946da25a"
    ckpt=torch.load(weights,map_location="cpu",weights_only=True)
    model.load_state_dict({k[8:]:v for k,v in ckpt["state_dict"].items() if k.startswith("encoder.")},strict=True)
    return model.eval().cuda(),ckpt["global_step"]


def rasterizer(private):
    dll=private/"kitti-v77/torch-ext/link-private/gsplat_cuda.pyd"
    spec=importlib.util.spec_from_file_location("gsplat_cuda",dll)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules["gsplat.csrc"]=mod
    from gsplat import rasterization
    return rasterization


def image_tensor(data):
    rgb=cv2.resize(pixels(data),(256,256),interpolation=cv2.INTER_AREA)[:,:,::-1].copy()
    return tensor(rgb).permute(2,0,1)/255


def infer(model,step,inputs,poses):
    ctx=dict(image=torch.stack(inputs)[None],extrinsics=tensor(np.stack(poses))[None],
             intrinsics=tensor(K/np.array([[640],[640],[1]]))[None,None].expand(1,2,3,3),
             near=tensor([[1.,1.]]),far=tensor([[100.,100.]]))
    return model(ctx,step,deterministic=True)


def render(raster,pose,gauss=None,static=None):
    options=dict(viewmats=tensor(np.linalg.inv(pose))[None],Ks=tensor(K)[None],
                 width=640,height=640,near_plane=.2,far_plane=65.,packed=False)
    if gauss is None:
        rgb,_,_=raster(*static,**options)
    else:
        rgb,_,_=raster(gauss.means[0],None,None,gauss.opacities[0],
                       gauss.harmonics[0].transpose(1,2).contiguous(),covars=gauss.covariances[0],
                       sh_degree=4,**options)
    return (rgb[0].clamp(0,1)*255).round().byte().cpu().numpy()


def follow(pose):
    # Optical +Z forward, +Y down. Camera follows behind the rover at a fixed offset.
    eye=pose[:3,3]-1.3*pose[:3,2]-.70*pose[:3,1]
    aim=pose[:3,3]+1.3*pose[:3,2]+.22*pose[:3,1]
    z=aim-eye
    z/=np.linalg.norm(z)
    x=np.cross(pose[:3,1],z)
    x/=np.linalg.norm(x)
    result=np.eye(4)
    result[:3,:3]=np.column_stack((x,np.cross(z,x),z))
    result[:3,3]=eye
    return result


def smoke(private):
    model,step=load_model(private)
    raster=rasterizer(private)
    w=private/"welding"; poses=load_poses(w/"raw")["lcam_front"]
    with zipfile.ZipFile(w/"raw/image_lcam_front.zip") as z:
        inputs=[image_tensor(frame({"image_lcam_front":z},"image","lcam_front",i)) for i in (90,95)]
    g=infer(model,step,inputs,poses[[90,95]])
    im=render(raster,follow(poses[95]),gauss=g)
    Image.fromarray(im).save(w/"live-nvs/smoke.png")
    print("MVSplat",step,g.means.shape,im.mean(),flush=True)


class Screen:
    """Verify the unique frame token in our own visible window on the composited desktop."""
    def __init__(self):
        import tkinter as tk
        from PIL import ImageTk
        self.make=ImageTk.PhotoImage
        self.user=ctypes.windll.user32
        self.user.SetProcessDPIAware()
        self.root=tk.Tk()
        self.root.title("CarWelding | LIVE MVSplat")
        self.root.geometry("+32+42")
        self.root.attributes("-topmost",True)
        self.label=tk.Label(self.root,borderwidth=0,highlightthickness=0)
        self.label.pack()
        self.root.update()
        self.hwnd=self.user.GetAncestor(self.label.winfo_id(),2)
        self.user.WindowFromPoint.argtypes=[wintypes.POINT]
        self.user.GetDC.restype=wintypes.HDC
        self.user.ReleaseDC.argtypes=[wintypes.HWND,wintypes.HDC]
        self.gdi=ctypes.windll.gdi32
        self.gdi.GetPixel.argtypes=[wintypes.HDC,ctypes.c_int,ctypes.c_int]
        self.gdi.GetPixel.restype=wintypes.COLORREF

    def show(self,rgb,seq):
        color=((seq*61)%251,(seq*107)%251,(seq*181)%251)
        im=Image.new("RGB",(640,656))
        im.paste(Image.fromarray(rgb),(0,16))
        ImageDraw.Draw(im).rectangle((0,0,47,15),fill=color)
        photo=self.make(im)
        self.label.configure(image=photo)
        self.photo=photo
        self.root.update()
        submitted=time.perf_counter()
        x,y=self.label.winfo_rootx()+20,self.label.winfo_rooty()+7
        match=False
        for _ in range(3):
            if ctypes.windll.dwmapi.DwmFlush()!=0:
                break
            if self.user.GetAncestor(self.user.WindowFromPoint(wintypes.POINT(x,y)),2)!=self.hwnd:
                break
            dc=self.user.GetDC(0)
            pixel=self.gdi.GetPixel(dc,x,y)
            self.user.ReleaseDC(0,dc)
            match=pixel==color[0]+(color[1]<<8)+(color[2]<<16)
            if match:
                break
        return submitted,time.perf_counter(),match


def static_data(path):
    with np.load(path) as data:
        vals=[tensor(data[key]) for key in ("xyz","quats","scales","opacity","rgb")]
    vals[-1]/=255
    return vals


class RoverMarker:
    def __init__(self):
        xyz,rgb=rover()
        self.local=tensor(xyz)
        n=len(xyz)
        q=torch.zeros((n,4),device="cuda");q[:,0]=1
        self.props=[q,torch.full((n,3),.009,device="cuda"),torch.full((n,),.9,device="cuda"),tensor(rgb)/255]

    def draw(self,raster,rgb,front,target):
        ego=front@np.linalg.inv(OPT)@NED
        xyz=self.local@tensor(ego[:3,:3]).T+tensor(ego[:3,3])
        color,alpha,_=raster(xyz,*self.props,tensor(np.linalg.inv(target))[None],tensor(K)[None],640,640,packed=False)
        # Common pose illustration on top of both images, excluded from scene quality metrics.
        a=alpha[0].cpu().numpy()
        return np.rint(color[0].cpu().numpy()*255+(1-a)*rgb).clip(0,255).astype("uint8")


def inputs(w,cam):
    poses=load_poses(w/"raw")
    meta=json.loads((w/"full/map.json").read_bytes())
    for track in poses.values():
        track[:,:3,3]-=meta["origin"]
    indices=[i for i in meta["indices"] if 90<=i<=210]
    # The producer below releases compressed bytes only at their recorded timestamps.
    packets={}
    for c in cam:
        with zipfile.ZipFile(w/f"raw/image_{c}.zip") as z:
            for i in indices:
                packets.setdefault(i,{})[c]=frame({"image_"+c:z},"image",c,i)
    return poses,packets


def gather(g):
    return types.SimpleNamespace(**{k:torch.cat([getattr(v,k) for v in g],dim=1)
                                     for k in ("means","covariances","opacities","harmonics")})


def record(private,output,mode):
    out=output/mode
    out.mkdir(parents=True,exist_ok=False)
    cams=["lcam_front","lcam_bottom"] if mode=="follow" else ["lcam_right"]
    w=private/"welding"
    model,step=load_model(private)
    raster=rasterizer(private)
    poses,packets=inputs(w,cams)
    marker=RoverMarker()
    screen=Screen()
    z=torch.zeros((3,256,256),device="cuda")
    # Warm kernels on synthetic images without consuming future observations.
    g=infer(model,step,[z,z],poses[cams[0]][[90,95]])
    demo=render(raster,follow(poses["lcam_front"][95]),gauss=g)
    screen.show(demo,0)
    del g
    events=queue.Queue()
    tick=time.perf_counter()+.10
    def produce():
        for i in range(90,211):
            delay=tick+(i-90)/10-time.perf_counter()
            if delay>0:
                time.sleep(delay)
            events.put((i,time.perf_counter(),packets.get(i)))
        events.put(None)
    source=threading.Thread(target=produce)
    source.start()
    history=[]
    rows=[]; images=[]; pending=[]; dropped_ticks=0
    last_pair=None; scene=None; done=False
    try:
        while not done:
            item=events.get()
            if item is None:
                break
            batch=[item]
            while not events.empty():
                item=events.get_nowait()
                if item is None:
                    done=True
                    break
                batch.append(item)
            dropped_ticks+=len(batch)-1
            for i,receipt,payload in batch:
                if payload is not None:
                    history.append((i,receipt,payload))
                    pending.append(i)
            i,pose_time,_=batch[-1]
            if len(history)<2:
                continue
            pair=tuple(o[0] for o in history[-2:])
            fresh=pair!=last_pair
            begin=time.perf_counter()
            if fresh:
                new=[]
                for c in cams:
                    imgs=[image_tensor(o[2][c]) for o in history[-2:]]
                    new.append(infer(model,step,imgs,poses[c][list(pair)]))
                scene=gather(new) if len(new)>1 else new[0]
                last_pair=pair
            torch.cuda.synchronize()
            encoded=time.perf_counter()
            front=poses["lcam_front"][i]
            target=follow(front) if mode=="follow" else poses["rcam_right"][i]
            im=render(raster,target,gauss=scene)
            if mode=="follow":
                im=marker.draw(raster,im,front,target)
            ready=time.perf_counter()
            submitted,seen,ok=screen.show(im,len(rows)+1)
            received=history[-1][1]
            rows.append(dict(pose=i,source=list(pair),fresh=fresh,verified=ok,pending_samples=pending[:],
                             receipt_s=received-tick,pose_receipt_s=pose_time-tick,
                             start_s=begin-tick,encoded_s=encoded-tick,ready_s=ready-tick,
                             submit_s=submitted-tick,seen_s=seen-tick,target=target.tolist()))
            images.append(im);pending=[]
    finally:
        source.join()
        screen.root.destroy()
    if not rows:
        raise RuntimeError("No replay frames")
    for j,im in enumerate(images):
        Image.fromarray(im).save(out/f"{j:03}.png",compress_level=1)
    result=dict(rows=rows,dropped_pose_ticks=dropped_ticks,packet_ids=sorted(packets),cameras=cams,
                peak_allocated=torch.cuda.max_memory_allocated(),step=step)
    (out/"trace.json").write_text(json.dumps(result,indent=2))
    print(mode,len(rows),"verified",sum(r["verified"] for r in rows),flush=True)


def review(private,check=False):
    """Orbit the saved map using historical vehicle poses; no neural checkpoint needed."""
    w=private/"welding"
    raster=rasterizer(private)
    static=static_data(w/"full/train30000/static.npz")
    meta=json.loads((w/"full/map.json").read_bytes())
    poses=load_poses(w/"raw")["lcam_front"]
    poses[:,:3,3]-=meta["origin"]
    win="CarWelding 30k | drag: orbit | wheel: zoom | space: play | Esc: close"
    state=dict(yaw=0.,pitch=.39,radius=1.8,drag=None,dirty=True,play=False)
    def mouse(event,x,y,flags,param):
        if event==cv2.EVENT_LBUTTONDOWN:
            state["drag"]=x,y
        elif event==cv2.EVENT_LBUTTONUP:
            state["drag"]=None
        elif event==cv2.EVENT_MOUSEMOVE and state["drag"] is not None:
            a,b=state["drag"]
            state.update(yaw=state["yaw"]-(x-a)*.008,pitch=np.clip(state["pitch"]+(y-b)*.007,-1.4,1.4),drag=(x,y),dirty=True)
        elif event==cv2.EVENT_MOUSEWHEEL:
            state.update(radius=np.clip(state["radius"]*(.88 if flags>0 else 1.14),.4,15),dirty=True)
    cv2.namedWindow(win,cv2.WINDOW_AUTOSIZE)
    cv2.createTrackbar("frame from 90",win,30,175,lambda n:state.update(dirty=True))
    cv2.setMouseCallback(win,mouse)
    shots=[]
    last=time.perf_counter()
    try:
        while cv2.getWindowProperty(win,cv2.WND_PROP_VISIBLE)>=1:
            n=cv2.getTrackbarPos("frame from 90",win)
            if state["dirty"]:
                front=poses[n+90]
                target=front[:3,3]+.2*front[:3,1]
                y,p,r=state["yaw"],state["pitch"],state["radius"]
                eye=target+r*front[:3,:3]@np.array([np.sin(y)*np.cos(p),-np.sin(p),-np.cos(y)*np.cos(p)])
                z=target-eye;z/=np.linalg.norm(z)
                x=np.cross(front[:3,1],z);x/=np.linalg.norm(x)
                view=np.eye(4);view[:3,3]=eye;view[:3,:3]=np.column_stack((x,np.cross(z,x),z))
                rgb=render(raster,view,static=static)
                cv2.imshow(win,rgb[:,:,::-1])
                state["dirty"]=False
                if check:
                    shots.append((view.copy(),rgb))
            key=cv2.waitKey(20)&255
            if key in (27,ord("q")):
                break
            if key==32:
                state["play"]=not state["play"]
            if check:
                if len(shots)==2:
                    assert np.mean(np.abs(shots[0][1].astype(float)-shots[1][1]))>5
                    print("reloaded 30k map; two distinct orbit poses rendered",flush=True)
                    break
                mouse(cv2.EVENT_LBUTTONDOWN,150,100,0,None)
                mouse(cv2.EVENT_MOUSEMOVE,230,113,1,None)
                mouse(cv2.EVENT_LBUTTONUP,230,113,0,None)
                cv2.setTrackbarPos("frame from 90",win,42)
            if state["play"] and time.perf_counter()-last>=.1:
                cv2.setTrackbarPos("frame from 90",win,(n+1)%176)
                last=time.perf_counter()
    finally:
        cv2.destroyAllWindows()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("private",type=Path)
    p.add_argument("--record",choices=("follow","side"))
    p.add_argument("--out",type=Path)
    p.add_argument("--review",action="store_true")
    p.add_argument("--review-check",action="store_true")
    args=p.parse_args()
    with torch.inference_mode():
        if args.review or args.review_check:
            review(args.private.resolve(),args.review_check)
        elif args.record:
            record(args.private.resolve(),args.out.resolve(),args.record)
        else:
            smoke(args.private.resolve())
