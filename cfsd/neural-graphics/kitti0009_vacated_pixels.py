"""Measure residual moving-layer influence where a previously visible vehicle has left."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image


def moving_points(xyz, boxes, moving):
    selected=np.zeros(len(xyz),bool)
    for tid,x,y,z,a,l,h,w in boxes:
        if tid not in moving:continue
        dx,dy,dz=(xyz-np.array([x,y,z])).T
        c,s=np.cos(a),np.sin(a)
        selected |= (np.abs(dx*c-dz*s)<=l+.1)&(np.abs(dy)<=h+.1)&(np.abs(dx*s+dz*c)<=w+.1)
    return xyz[selected]


def project(xyz, camera):
    eye=np.array(camera["eye"])
    f=np.array(camera["ctr"])-eye
    f/=np.linalg.norm(f)
    right=np.cross(f,camera["up"])
    right/=np.linalg.norm(right)
    up=np.cross(right,f)
    pts=xyz-eye
    depth=pts@f
    focal=360/np.tan(np.deg2rad(camera["fov"]*.5))
    uv=np.rint(np.column_stack([640+focal*(pts@right)/np.maximum(.1,depth),
                                360-focal*(pts@up)/np.maximum(.1,depth)])).astype(int)
    valid=(depth>.1)&(uv[:,0]>=0)&(uv[:,0]<1280)&(uv[:,1]>=0)&(uv[:,1]<720)
    return uv,valid


def read(root,mode,i):
    with Image.open(root/mode/f"f{i:03}_main.png") as im:
        return np.asarray(im.convert("RGB"),np.int16)


def measure(root):
    shared=root.parent/"film-repair"
    sys.path.insert(0,str(shared/"D/cfsd/geometry/kitti51"))
    from repair_geometry import Splat
    rows=json.loads((root.parent/"sky-fix/follow-all/frames.json").read_bytes())
    drive=json.loads((root/"drive-new/drive.vkgs").read_bytes())
    tracks=json.loads((shared/"tracks/tracks.json").read_bytes())
    moving={t["id"]+1 for t in tracks["tracks"] if not t["static"]}
    frame_data=[]
    for k in drive["diyReplay"]:
        path=root/"drive-new"/drive["splatSets"][k["layer"]]["path"]
        src=Splat(path).xyz
        native=src[:,[0,2,1]].copy()
        native[:,2]*=-1
        frame_data.append((native,moving_points(native,k["boxes"],moving)))
    residual=[]
    samples=[]
    for i in range(1,len(rows)):
        j=rows[i]["exposure"]
        if j==rows[i-1]["exposure"]:continue
        old=frame_data[rows[i-1]["exposure"]][1]
        old_uv,seen=project(old,rows[i-1]["camera"])
        # Require the old surface to have contributed real color to the preceding native render.
        prev_effect=np.abs(read(root,"new-native",i-1)-read(root,"new-native-static",i-1)).max(2)
        idx=np.flatnonzero(seen)
        old=old[idx[prev_effect[old_uv[idx,1],old_uv[idx,0]]>12]]
        uv,visible=project(old,rows[i]["camera"])
        prev=np.zeros((720,1280),np.uint8)
        prev[uv[visible,1],uv[visible,0]]=1
        uv,visible=project(frame_data[j][0],rows[i]["camera"])
        cur=np.zeros_like(prev)
        cur[uv[visible,1],uv[visible,0]]=1
        cur=cv2.dilate(cur,np.ones((7,7),np.uint8))
        mask=prev.astype(bool)&~cur.astype(bool)
        now=read(root,"new-native",i)
        static=read(root,"new-native-static",i)
        mask &= (np.abs(now-static).max(2)<=4)&(static.max(2)>12)
        if not mask.any():continue
        effect=np.abs(read(root,"new-srq",i)-read(root,"new-srq-static",i)).max(2)[mask]
        residual.append(effect)
        samples.append(dict(seconds=rows[i]["time"],pixels=len(effect),above16=int((effect>16).sum()),
                            p95=float(np.percentile(effect,95))))
    if not residual:raise RuntimeError("No independently visible, vacated pixels")
    v=np.concatenate(residual)
    stats=dict(pixel_samples=len(v),transitions=len(samples),mean=float(v.mean()),p95=float(np.percentile(v,95)),
               above16=int((v>16).sum()),per_transition=samples)
    (root/"vacated.json").write_text(json.dumps(stats,indent=2),encoding="utf8")
    print({k:x for k,x in stats.items() if k!="per_transition"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    measure(p.parse_args().root.resolve())
