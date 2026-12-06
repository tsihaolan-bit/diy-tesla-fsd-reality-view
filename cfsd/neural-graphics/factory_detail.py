"""Track observed cable-drum texture through the turn against mapped surface projection."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree


def project(xyz,camera):
    eye=np.asarray(camera["eye"])
    forward=np.asarray(camera["ctr"])-eye;forward/=np.linalg.norm(forward)
    right=np.cross(forward,camera["up"]);right/=np.linalg.norm(right)
    up=np.cross(right,forward)
    relative=xyz-eye;depth=relative@forward;den=np.maximum(depth,1e-4)
    f=540/np.tan(np.deg2rad(camera["fov"])/2)
    return np.c_[960+f*(relative@right)/den,540-f*(relative@up)/den],depth


def gray(folder,i):
    with Image.open(folder/f"f{i:03}_main.png") as im:
        return np.asarray(im.convert("L"))


def track(work,folders):
    folders=[work/f for f in folders]
    cameras=json.loads((folders[0]/"film.vkgs").read_bytes())["cameras"]
    i0=100
    # Physical timber reel at 4.00 s, confined to the front face inside its silhouette.
    x,y,x1,y1=1290,264,1410,374
    image=gray(folders[0],i0)
    pattern=cv2.goodFeaturesToTrack(image[y:y1,x:x1],16,.035,7,blockSize=5)
    if pattern is None:raise ValueError("No reel texture detected")
    corners=pattern[:,0]+[x,y]
    source=np.load(work/"bundle/static.npz")["xyz"]
    xyz=source[:,[0,2,1]].copy();xyz[:,2]*=-1
    uv,z=project(xyz,cameras[i0]);valid=(z>.2)&(uv[:,0]>x-12)&(uv[:,0]<x1+12)&(uv[:,1]>y-12)&(uv[:,1]<y1+12)
    tree=cKDTree(uv[valid]); subset=xyz[valid]; depths=z[valid]
    # Choose the visible surface within 5 pixels (frontmost local cluster).
    pts=[]
    for corner in corners:
        close=np.asarray(tree.query_ball_point(corner,5),dtype=int)
        if len(close):
            cluster=close[depths[close]<depths[close].min()+.18]
            pts.append(subset[cluster[np.argmin(np.linalg.norm(uv[valid][cluster]-corner,axis=1))]])
    if not pts:raise ValueError("No sensor map anchors on the reel")
    pts=np.asarray(pts);result={}
    for folder in folders:
        assert cameras==json.loads((folder/"film.vkgs").read_bytes())["cameras"]
        uv,_=project(pts,cameras[i0]);q=uv.astype(np.float32).reshape(-1,1,2)
        old=gray(folder,i0);active=np.ones(len(q),bool);stats=[]
        for i in range(i0+1,176):
            im=gray(folder,i);expected,d=project(pts,cameras[i])
            nxt,ok,_=cv2.calcOpticalFlowPyrLK(old,im,q,None,winSize=(21,21),maxLevel=3)
            rev,back,_=cv2.calcOpticalFlowPyrLK(im,old,nxt,None,winSize=(21,21),maxLevel=3)
            active &= (ok.ravel()==1)&(back.ravel()==1)&(np.linalg.norm(rev[:,0]-q[:,0],axis=1)<1.5)
            active &= (d>.2)&(expected[:,0]>12)&(expected[:,0]<1908)&(expected[:,1]>12)&(expected[:,1]<1068)
            errors=np.linalg.norm(nxt[:,0]-expected,axis=1)[active]
            stats.append(dict(time=i/25,surviving=len(errors),median_px=float(np.median(errors)) if len(errors) else None))
            q=nxt;old=im
        result[str(folder.relative_to(work))]=dict(initial=len(q),roi=[x,y,x1,y1],start=i0/25,frames=stats)
    (work/"reel-tracking.json").write_text(json.dumps(result,indent=2))
    print([(k,v["frames"][-1]) for k,v in result.items()])


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("work",type=Path);p.add_argument("folders",nargs="+")
    a=p.parse_args();track(a.work.resolve(),a.folders)
