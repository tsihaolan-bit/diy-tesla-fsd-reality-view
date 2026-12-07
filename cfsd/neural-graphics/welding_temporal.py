"""Causal STTN on either the original MVSplat render or recent RGB-D surfaces."""
import argparse
from collections import deque
import json
from pathlib import Path
import queue
import sys
import threading
import time
import zipfile

import cv2
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import torch
import torch.nn.functional as F
from factory_map import CAM,K,WINDOW,frame,pixels,load_poses
from welding_mvsplat import (RoverMarker,Screen,follow,gather,image_tensor,infer,inputs,
                             load_model,rasterizer,sha,tensor)


class TemporalFill:
    def __init__(self,private):
        folder=private/"welding/temporal"
        sys.path.insert(0,str(folder/"STTN"))
        from model.sttn import InpaintGenerator
        weights=folder/"sttn.pth"
        assert sha(weights)=="25b0c2c30042d82efd1893bd42ec726764262d94115393a1718f8d65d2a7817b"
        self.model=InpaintGenerator().eval().cuda()
        self.model.load_state_dict(torch.load(weights,map_location="cpu",weights_only=True)["netG"],strict=True)
        self.history=deque(maxlen=3)

    def __call__(self,rgb,missing):
        size=(240,432)
        img=F.interpolate(rgb.permute(2,0,1)[None],size=size,mode="area")*2-1
        mask=F.adaptive_max_pool2d(missing.float()[None,None],size)
        mask=F.max_pool2d(mask,3,1,1)
        self.history.append((self.model.encoder(img*(1-mask)),mask))
        features,masks=zip(*self.history)
        out=self.model.infer(torch.cat(features),torch.cat(masks))
        pred=self.model.decoder(out[-1:]).tanh().add(1).mul(.5)
        pred=F.interpolate(pred,size=missing.shape,mode="bilinear",align_corners=False)[0].permute(1,2,0)
        return torch.where(missing[:,:,None],pred,rgb)


def byte(img):
    return (img.clamp(0,1)*255).round().byte().cpu().numpy()


class Scene:
    def __init__(self,private,kind,cams,poses):
        self.kind=kind
        self.cams=cams
        self.poses=poses
        self.raster=rasterizer(private)
        self.K=tensor(K)[None]
        self.fill=TemporalFill(private)
        if kind in ("splat","anchored"):
            self.model,self.step=load_model(private)
        self.clouds=deque(maxlen=3)
        self.stride=3
        v,u=torch.meshgrid(torch.arange(0,640,self.stride,device="cuda"),
                           torch.arange(0,640,self.stride,device="cuda"),indexing="ij")
        self.rays=torch.stack(((u-320)/320,(v-320)/320,torch.ones_like(u)),dim=-1)

    def depth_cloud(self,i,payload):
        chunks=[]
        for c in self.cams:
            d=pixels(payload["depth_"+c]).view("<f4").reshape(640,640)
            dep=tensor(d[::self.stride,::self.stride].copy())
            valid=(dep>.2)&(dep<32)&torch.isfinite(dep)
            pic=pixels(payload[c])[::self.stride,::self.stride,::-1].copy()
            color=tensor(pic)[valid]/255
            pose=self.poses[c][i]
            z=dep[valid]
            xyz=(self.rays[valid]*z[:,None])@tensor(pose[:3,:3]).T+tensor(pose[:3,3])
            q=tensor(Rotation.from_matrix(pose[:3,:3]).as_quat()[[3,0,1,2]]).expand(len(z),4)
            width=(.78*self.stride/320)*z
            chunks.append((xyz,q,torch.stack((width,width,width*.15),1),torch.full_like(z,.98),color))
        return tuple(torch.cat(x).contiguous() for x in zip(*chunks))

    def update(self,history):
        if self.kind in ("splat","anchored"):
            pair=[v[0] for v in history[-2:]]
            groups=[]
            for c in self.cams:
                source_poses=self.poses[c][pair]
                g=infer(self.model,self.step,[image_tensor(v[2][c]) for v in history[-2:]],source_poses)
                if self.kind=="anchored":
                    depths=[]
                    for _,_,pkt in history[-2:]:
                        depth=pixels(pkt["depth_"+c]).view("<f4").reshape(640,640)
                        depths.append(cv2.resize(depth,(256,256),interpolation=cv2.INTER_NEAREST_EXACT))
                    observed=tensor(np.stack(depths)).reshape(2,-1)
                    pos=g.means.reshape(2,256*256,3)
                    centers=tensor(source_poses[:,:3,3])[:,None]
                    ray=pos-centers
                    predicted=(ray*tensor(source_poses[:,:3,2])[:,None]).sum(-1)
                    valid=(observed>.2)&(observed<32)&(predicted>.05)
                    ratio=torch.where(valid,observed/predicted.clamp_min(.05),1.)
                    g.means=(centers+ray*ratio[:,:,None]).reshape_as(g.means)
                    # Relocating a far, broad Gaussian onto a nearby wall can cover the
                    # entire screen. Bound its projected footprint at the measured depth.
                    cov=g.covariances.reshape(2,-1,3,3)*ratio.clamp(.2,5.).square()[:,:,None,None]
                    radius=(observed.nan_to_num(1.).clamp(.2,32)/128).clamp_min(.003)
                    trace=cov.diagonal(dim1=-2,dim2=-1).sum(-1).clamp_min(1e-10)
                    cov=cov*(radius.square()*2.2/trace).clamp_max(1.)[:,:,None,None]
                    axes=tensor(source_poses[:,:3,:3])
                    footprint=(axes@torch.diag(tensor([.42,.42,.02]))@axes.transpose(1,2))[:,None]
                    g.covariances=(cov+radius.square()[:,:,None,None]*footprint).reshape_as(g.covariances)
                    g.opacities=g.opacities*valid.reshape_as(g.opacities)
                groups.append(g)
            self.gauss=gather(groups)
        else:
            seen=self.clouds[-1][0] if self.clouds else -1
            for i,_,payload in history[-3:]:
                if i>seen:
                    self.clouds.append((i,self.depth_cloud(i,payload)))

    def draw(self,pose):
        opts=dict(viewmats=tensor(np.linalg.inv(pose))[None],Ks=self.K,width=640,height=640,
                  near_plane=.2,far_plane=65.,packed=False)
        if self.kind in ("splat","anchored"):
            g=self.gauss
            col,a,_=self.raster(g.means[0],None,None,g.opacities[0],g.harmonics[0].transpose(1,2).contiguous(),
                                covars=g.covariances[0],sh_degree=4,**opts)
            base=col[0]
            missing=a[0,:,:,0]<.55
        else:
            # Prefer the freshest measured surface. Older surfaces only enter uncovered pixels.
            base=None
            for _,cloud in reversed(self.clouds):
                col,a,_=self.raster(*cloud,**opts)
                alpha=a[0,:,:,0]
                confident=alpha>=.60
                texture=(col[0]/alpha[:,:,None].clamp_min(.05)).clamp(0,1)
                if base is None:
                    base=torch.where(confident[:,:,None],texture,0.)
                    missing=~confident
                else:
                    base=torch.where((missing&confident)[:,:,None],texture,base)
                    missing=missing&~confident
        fixed=self.fill(base,missing)
        return byte(base),byte(fixed),missing.cpu().numpy()


def setup(private,kind,view):
    cams=CAM[:6] if kind=="depth" else (["lcam_front","lcam_bottom"] if view=="follow" else ["lcam_right"])
    w=private/"welding"
    poses,packets=inputs(w,cams)
    if kind in ("depth","anchored"):
        for cam in cams:
            key="depth_"+cam
            with zipfile.ZipFile(w/"raw"/(key+".zip")) as z:
                for i,packet in packets.items():
                    packet[key]=frame({key:z},"depth",cam,i)
    return cams,poses,packets,Scene(private,kind,cams,poses)


def factory_poses(private):
    poses=load_poses(private/"factory/raw")
    origin=poses[CAM[0]][WINDOW[0],:3,3].copy()
    for track in poses.values():
        track[:,:3,3]-=origin
    return poses


def factory_inputs(private):
    cams=CAM[:6]
    poses=factory_poses(private)
    packets={i:{} for i in range(335,481,5)}
    for c in cams:
        for channel in ("image","depth"):
            key=channel+"_"+c
            with zipfile.ZipFile(private/"factory/raw"/(key+".zip")) as archive:
                for i,payload in packets.items():
                    payload[c if channel=="image" else key]=frame({key:archive},channel,c,i)
    return cams,poses,packets,Scene(private,"depth",cams,poses)


def run(private,out,kind,view,factory=False):
    out.mkdir(parents=True,exist_ok=False)
    if factory and (kind,view)!=("depth","follow"):
        raise ValueError("Factory replay uses six RGB-D directions and the follow camera")
    cams,poses,packets,scene=factory_inputs(private) if factory else setup(private,kind,view)
    first,last=min(packets),max(packets)
    marker=RoverMarker()
    screen=Screen()
    scene_name="AbandonedFactory2" if factory else "CarWelding"
    screen.root.title(scene_name+"  |  "+kind+" + STTN")
    # Prewarm on fake packet content, then erase all transient geometry and temporal features.
    grey=cv2.imencode(".png",np.full((640,640,3),127,np.uint8))[1].tobytes()
    depth=cv2.imencode(".png",np.full((640,640),4,np.float32).view("uint8").reshape(640,640,4))[1].tobytes()
    fake={k:(depth if k.startswith("depth_") else grey) for k in packets[first]}
    scene.update([(first,0,fake),(first+5,0,fake)])
    _,warm,_=scene.draw(follow(poses["lcam_front"][first+5]))
    screen.show(warm,0)
    scene.clouds.clear();scene.fill.history.clear()
    events=queue.Queue()
    origin=time.perf_counter()+.1
    def produce():
        for i in range(first,last+1):
            time.sleep(max(0,origin+(i-first)/10-time.perf_counter()))
            events.put((i,time.perf_counter(),packets.get(i)))
        events.put(None)
    source=threading.Thread(target=produce)
    source.start()
    rows=[]; images=[]; history=[]; previous=None; done=False
    try:
        while not done:
            item=events.get()
            if item is None:break
            batch=[item]
            while not events.empty():
                item=events.get_nowait()
                if item is None:
                    done=True;break
                batch.append(item)
            history.extend(o for o in batch if o[2] is not None)
            if len(history)<2:continue
            pose_id=batch[-1][0]
            latest,receipt,_=history[-1]
            begin=time.perf_counter()
            fresh=latest!=previous
            if fresh:
                scene.update(history)
            torch.cuda.synchronize()
            updated=time.perf_counter()
            front=poses["lcam_front"][pose_id]
            target=follow(front) if view=="follow" else poses["rcam_right"][pose_id]
            raw,fixed,holes=scene.draw(target)
            if view=="follow":
                displayed=marker.draw(scene.raster,fixed,front,target)
            else:
                displayed=fixed
            ready=time.perf_counter()
            submit,seen,ok=screen.show(displayed,len(rows)+1)
            rows.append(dict(pose=pose_id,source=latest,fresh=fresh,target=target.tolist(),verified=ok,
                             receipt=receipt-origin,start=begin-origin,updated=updated-origin,
                             ready=ready-origin,submit=submit-origin,seen=seen-origin,hole_fraction=float(holes.mean())))
            images.append((displayed,raw,fixed,holes))
            previous=latest
    finally:
        source.join();screen.root.destroy()
    for j,(displayed,raw,fixed,holes) in enumerate(images):
        Image.fromarray(displayed).save(out/f"{j:03}.png",compress_level=1)
        Image.fromarray(raw).save(out/f"{j:03}-raw.png",compress_level=1)
        Image.fromarray(holes).save(out/f"{j:03}-mask.png")
    (out/"trace.json").write_text(json.dumps(dict(scene=scene_name,kind=kind,view=view,cameras=cams,rows=rows,
          packet_ids=sorted(packets),peak_allocated=torch.cuda.max_memory_allocated()),indent=2))
    print(kind,view,len(rows),"verified",sum(r["verified"] for r in rows),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--kind",choices=("depth","splat","anchored"),required=True)
    p.add_argument("--view",choices=("follow","side"),default="follow")
    p.add_argument("--factory",action="store_true",help="Use the earlier AbandonedFactory2 drive")
    a=p.parse_args()
    with torch.inference_mode():
        run(a.private.resolve(),a.out.resolve(),a.kind,a.view,a.factory)
