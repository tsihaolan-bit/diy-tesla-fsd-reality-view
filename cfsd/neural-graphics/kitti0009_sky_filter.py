"""Filter sky and unsupported depth before the original KITTI fusion consumes RGB."""
import argparse
import json
from pathlib import Path
import shutil
import sys

import cv2
import numpy as np
from PIL import Image


def other_view_support(uv, z, spec, pose, other_spec, other_pose, other_depth):
    pixels = np.column_stack((uv[:,1],uv[:,0],np.ones(len(z))))
    pc = (pixels @ np.linalg.inv(spec).T) * z[:,None]
    change = np.linalg.solve(other_pose,pose)
    xyz = pc @ change[:3,:3].T + change[:3,3]
    proj = xyz @ other_spec.T
    xy = np.rint(proj[:,:2]/np.maximum(proj[:,2:],1e-4)).astype(int)
    h,w = other_depth.shape
    good = (xyz[:,2]>.5)&(xy[:,0]>=1)&(xy[:,1]>=1)&(xy[:,0]<w-1)&(xy[:,1]<h-1)
    supported=np.zeros(len(z),bool)
    # A one-pixel reprojection tolerance accommodates depth sampling on edges.
    u,v=xy[good].T
    residual=np.min([np.abs(other_depth[v+dy,u+dx]-xyz[good,2]) for dy,dx in
                     ((0,0),(-1,0),(1,0),(0,-1),(0,1))],axis=0)
    supported[good]=residual < .22+.025*xyz[good,2]
    return supported


def run(work, diy, output):
    import torch
    sys.path[:0]=[str(diy/"tools"),str(diy),str(work/"b")]
    from train_gs import Seg
    from cfsd.sensors.kitti_multisensor import _at, _project
    metadata=json.loads((work/"rig/capture.json").read_bytes())
    cams=metadata["color_cameras"]
    rows=metadata["frames"]
    model=Seg()
    old=next((work/"cache").glob("v3_*"))
    dest=output/"cache"/old.name
    dest.mkdir(parents=True,exist_ok=False)
    depths={c:np.load(old/f"{c}.depth.npy",mmap_mode="r") for c in cams}
    images={c:np.load(old/f"{c}.rgb.npy",mmap_mode="r") for c in cams}
    K={c:np.asarray(metadata["calibration"][c]["K"]) for c in cams}
    poses=np.array([r["T_world_ego_at_oxts"] for r in rows])
    times=np.array([int(r["oxts_timestamp_ns"]) for r in rows])
    receipt={}
    for cam,other in (cams,cams[::-1]):
        out=np.lib.format.open_memmap(dest/f"{cam}.depth.npy",mode="w+",dtype="<f4",shape=depths[cam].shape)
        sky_masks=np.lib.format.open_memmap(output/f"{cam}.sky.npy",mode="w+",dtype="bool",shape=out.shape)
        for tail in ("json","rgb.npy","mask.npy"):
            shutil.copyfile(old/f"{cam}.{tail}",dest/f"{cam}.{tail}")
        n={"mapped":0,"sky":0,"boundary":0,"unsupported":0,"kept":0,"bright_non_sky_kept":0}
        for i,r in enumerate(rows):
            d=depths[cam][i]; rgb=images[cam][i]; h,w=d.shape
            with torch.inference_mode():
                code=model(torch.as_tensor(rgb.copy(),device="cuda")).cpu().numpy()
            sky=code==1
            sky_masks[i]=sky
            edge=cv2.dilate(sky.astype("uint8"),np.ones((7,7),np.uint8)).astype(bool)&~sky
            valid=(d>1)&(d<35)
            now=np.array(r["cameras"][cam]["T_world_camera"])
            lidar_pose=_at(poses,times,int(r["velodyne_timestamp_ns"])) @ np.array(metadata["T_ego_velodyne"])
            scan=np.fromfile(work/"rig"/r["velodyne_path"],dtype="<f4").reshape(-1,4)
            laser=_project(scan[:,:3],np.linalg.solve(now,lidar_pose),(K[cam],(w,h)))
            distance,labels=cv2.distanceTransformWithLabels((laser==0).astype("uint8"),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
            ztable=np.zeros(int(labels.max())+1,np.float32)
            ztable[labels[laser>0]]=laser[laser>0]
            measured=(distance<=7)&(np.abs(ztable[labels]-d)<.28+.028*d)
            uv=np.argwhere(valid)
            cross=np.zeros((h,w),bool)
            cross[valid]=other_view_support(uv,d[valid],K[cam],now,K[other],np.array(r["cameras"][other]["T_world_camera"]),depths[other][i])
            j=i-2 if i>=2 else i+2
            temporal=np.zeros_like(cross)
            temporal[valid]=other_view_support(uv,d[valid],K[cam],now,K[cam],np.array(rows[j]["cameras"][cam]["T_world_camera"]),depths[cam][j])
            # Dynamic bodies do not follow the static-world temporal transform.
            keep=valid & ~sky & (measured | (~edge & cross & (temporal | (code==2))))
            out[i]=np.where(keep,d,0)
            n["mapped"]+=int(valid.sum());n["sky"]+=int((valid&sky).sum())
            n["boundary"]+=int((valid&edge&~keep).sum());n["unsupported"]+=int((valid&~sky&~edge&~keep).sum())
            n["kept"]+=int(keep.sum()); n["bright_non_sky_kept"]+=int(((rgb.min(axis=2)>215)&keep).sum())
            if i==25 and cam==cams[0]:
                overlay=rgb.copy();overlay[sky]=(0.4*overlay[sky]+.6*np.array([230,40,120])).astype("uint8")
                Image.fromarray(np.vstack((rgb,overlay))).save(output/"sky-observation.jpg",quality=92)
        out.flush();sky_masks.flush();receipt[cam]=n;print(cam,n,flush=True)
    (output/"sky.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("work","diy","output"):parser.add_argument(name,type=Path)
    a=parser.parse_args()
    run(a.work.resolve(),a.diy.resolve(),a.output.resolve())
