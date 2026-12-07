"""Append-only measured surfels. A separate renderer consumes only published disk chunks."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
import torch
from welding_mvsplat import tensor
from factory_map import K


def publish(path,write):
    tmp=path.with_suffix(path.suffix+".partial")
    with tmp.open("wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)


class Archive:
    def __init__(self,path,private,scene="CarWelding/Data_diff/P1000"):
        path.mkdir(parents=True,exist_ok=False)
        sys.path.insert(0,str(private/"kitti-v75/diy"))
        from rv.memory import PointMemory
        self.grid=PointMemory(voxel=.035,device="cuda")
        self.path=path
        self.keys=torch.empty(0,dtype=torch.int64,device="cuda")
        self.manifest=dict(version=1,scene=scene,voxel_m=.035,entries=[])
        self.index()

    def index(self):
        publish(self.path/"index.json",lambda f:f.write(json.dumps(self.manifest,separators=(",",":")).encode()))

    def append(self,i,pose,cloud):
        xyz,q,scale,_,rgb=cloud
        keys,order=self.grid._keys(xyz).sort(stable=True)
        keep=torch.ones_like(keys,dtype=torch.bool)
        keep[1:]=keys[1:]!=keys[:-1]
        keys,order=keys[keep],order[keep]
        if len(self.keys):
            ix=torch.searchsorted(self.keys,keys).clamp_max(len(self.keys)-1)
            keep=self.keys[ix]!=keys
            keys,order=keys[keep],order[keep]
        name=f"obs-{i:03}.npz"
        # Store a measured sample per occupied voxel. Keep the scene-space radius
        # large enough to represent its occupied cell after decimation.
        radii=scale[order,0].clamp_min(self.grid.voxel*.60)
        data=dict(xyz=xyz[order].cpu().numpy(),rgb=(rgb[order]*255).round().byte().cpu().numpy(),
                  radius=radii.half().cpu().numpy(),quat=q[order].half().cpu().numpy())
        path=self.path/name
        publish(path,lambda f:np.savez(f,**data))
        entry=dict(frame=i,pose=pose.tolist(),file=name,n=len(order),
                   sha256=hashlib.sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size)
        self.manifest["entries"].append(entry)
        self.index()
        self.keys=torch.cat((self.keys,keys)).sort()[0]
        return time.perf_counter()


class Reader:
    def __init__(self,folder,raster):
        self.folder=folder
        self.raster=raster
        self.entries=[]
        self.ends=[]
        self.storage=[]
        self.capacity=self.count=0

    def refresh(self):
        entries=json.loads((self.folder/"index.json").read_bytes())["entries"]
        for entry in entries[len(self.entries):]:
            path=self.folder/entry["file"]
            assert path.parent==self.folder and path.name==f"obs-{entry['frame']:03}.npz"
            assert hashlib.sha256(path.read_bytes()).hexdigest()==entry["sha256"]
            with np.load(path,allow_pickle=False) as data:
                radius=tensor(data["radius"].astype("float32"))
                q=torch.nn.functional.normalize(tensor(data["quat"].astype("float32")),dim=1)
                vals=[tensor(data["xyz"]),q,torch.stack((radius,radius,.15*radius),1),
                      torch.full_like(radius,.98),tensor(data["rgb"])/255]
            n=entry["n"]
            assert len(radius)==n and (not self.entries or self.entries[-1]["frame"]<entry["frame"])
            if self.count+n>self.capacity:
                self.capacity=max(self.capacity*2,self.count+n,1)
                arrays=[v.new_empty((self.capacity,*v.shape[1:])) for v in vals]
                for old,new in zip(self.storage,arrays):
                    new[:self.count]=old[:self.count]
                self.storage=arrays
            for dest,val in zip(self.storage,vals):
                dest[self.count:self.count+n]=val
            self.count+=n
            self.ends.append(self.count)
            self.entries.append(entry)

    def draw(self,idx,pose,size):
        n=self.ends[idx]
        k=K.copy();k[:2]*=size/640
        col,alpha,_=self.raster(*[v[:n] for v in self.storage],
            tensor(np.linalg.inv(pose))[None],tensor(k)[None],size,size,packed=False,
            near_plane=.2,far_plane=65.)
        # Leave unobserved areas dark. No generated content is written back to the map.
        a=alpha[0]
        rgb=col[0]+(1-a)*tensor([.045,.065,.085])
        return (rgb.clamp(0,1)*255).round().byte().cpu().numpy()
