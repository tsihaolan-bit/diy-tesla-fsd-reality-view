"""Adapt TartanGround optical poses and measured planar depths to DIY's native fusion."""
import argparse
import io
import itertools
import json
from pathlib import Path
import sys
import time
import zipfile

import cv2
import numpy as np
from scipy.spatial.transform import Rotation
import torch

CAM = [a+"_"+b for a in ("lcam","rcam") for b in ("front","right","back","left","top","bottom")]
NED = np.diag([1.,-1.,-1.,1.])
OPT = np.array([[0,0,1,0],[1,0,0,0],[0,1,0,0],[0,0,0,1.]])
K = np.array([[320.,0,320],[0,320.,320],[0,0,1]])
WINDOW = list(range(320,506,5))


def load_poses(raw):
    poses={}
    with zipfile.ZipFile(raw/"metadata.zip") as z:
        for cam in CAM:
            q=np.loadtxt(z.open("pose_"+cam+".txt"))
            t=np.tile(np.eye(4),(len(q),1,1))
            t[:,:3,:3]=Rotation.from_quat(q[:,3:]).as_matrix()
            t[:,:3,3]=q[:,:3]
            poses[cam]=NED@t@OPT
    return poses


def frame(archives,kind,cam,i):
    key=kind+"_"+cam
    suffix="_depth" if kind=="depth" else ""
    return archives[key].read(f"{key}/{i:06}_{cam}{suffix}.png")


def pixels(data):
    return cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_UNCHANGED)


def ply(archive,i):
    data=archive.read(f"lidar/{i:06}_lcam_front_lidar.ply")
    header,points=data.split(b"end_header\n",1)
    assert b"format binary_little_endian" in header and header.count(b"property float")==3
    return np.frombuffer(points,"<f4").reshape(-1,3)


def save_imu(work):
    with zipfile.ZipFile(work/"raw/imu.zip") as z:
        def array(name):
            return np.load(io.BytesIO(z.read("imu/"+name+".npy")))
        times=array("cam_time");clock=array("imu_time")
        selected=(clock>=times[WINDOW[0]])&(clock<=times[WINDOW[-1]])
        np.savez(work/"imu-window.npz",time=clock[selected],gyro=array("gyro")[selected],
                 acc=array("acc")[selected],ori_global=array("ori_global")[selected],
                 camera_time=times[WINDOW],source_indices=WINDOW)
        return times,clock


def lidar_samples(xyz, extr, dep, rgb=None):
    """Use a simulated return only if it hits the visible measured RGB-D surface."""
    out=[]; errors=[]
    for cam in CAM[:6]:
        c=extr[cam]
        local=(xyz-c[:3,3])@c[:3,:3]
        x,y,z=local.T
        idx=np.flatnonzero((z>.15)&(abs(x)<z*.995)&(abs(y)<z*.995))
        u=np.rint(320*x[idx]/z[idx]+320).astype(int)
        v=np.rint(320*y[idx]/z[idx]+320).astype(int)
        residual=np.abs(dep[cam][v,u]-z[idx])
        errors.extend(residual[np.isfinite(residual)])
        if rgb is not None:
            ok=residual<.10
            out.append((xyz[idx[ok]],rgb[cam][v[ok],u[ok]]))
    return out, errors


def fuse_frames(rig,optical,track,mem,archives,times,indices,alignment=None,before=None,cameras=CAM):
    from rv.memory import transform,unproject
    lidar_points=0
    for j,i in enumerate(indices):
        if before is not None: before(i)
        points=[];colors=[];depths={};rgbs={};extr={}
        for c in cameras:
            d=pixels(frame(archives,"depth",c,i)).view("<f4").reshape(640,640).copy()
            d[(~np.isfinite(d))|(d>32)|(d<.15)]=0
            data=(rig/c/f"{i:06}.png").read_bytes() if rig else frame(archives,"image",c,i)
            rgb=pixels(data)[:,:,::-1].copy()
            T=optical[c][j]
            pc,idx=unproject(torch.as_tensor(d,device="cuda"),torch.as_tensor(K,dtype=torch.float32,device="cuda"),stride=3,min_depth=.15)
            points.append(transform(torch.as_tensor(T,dtype=torch.float32,device="cuda"),pc))
            colors.append(torch.as_tensor(rgb,device="cuda").reshape(-1,3)[idx])
            depths[c]=d;rgbs[c]=rgb;extr[c]=np.linalg.inv(track[j])@T
        cloud=ply(archives["lidar"],i)
        if alignment is None:
            options=[]
            for perm in itertools.permutations(range(3)):
                for signs in itertools.product((-1,1),repeat=3):
                    _,err=lidar_samples(cloud[::18,perm]*signs,extr,depths)
                    options.append((float(np.mean(np.asarray(err)<.12)),perm,signs))
            options.sort(reverse=True)
            alignment=options[0]
            if alignment[0]<.60 or alignment[0]-options[1][0]<.03:raise ValueError(options[:4])
            print("LiDAR alignment",options[:2],flush=True)
        _,perm,signs=alignment
        hits,_=lidar_samples(cloud[:,perm]*signs,extr,depths,rgbs)
        for xyz,rgb in hits:
            p=torch.as_tensor(xyz,dtype=torch.float32,device="cuda")
            points.append(transform(torch.as_tensor(track[j],device="cuda",dtype=torch.float32),p))
            colors.append(torch.as_tensor(rgb,device="cuda"))
            lidar_points+=len(xyz)
        mem.fuse_insert(torch.cat(points),torch.cat(colors),float(times[i]))
        yield j,i,alignment,lidar_points


def build(private):
    sys.path.insert(0,str(private/"kitti-v75/diy"))
    from rv.sources import load_rig
    from rv.memory import PointMemory
    work=private/"factory"; raw=work/"raw"; rig=work/"rig"; bundle=work/"bundle"
    for p in (rig,bundle,bundle/"objects",bundle/"front"):p.mkdir(exist_ok=True)
    start=time.monotonic()
    poses=load_poses(raw)
    times,imu=save_imu(work)
    ego=poses["lcam_front"]@np.linalg.inv(OPT)@NED
    cams={};frames={}
    archives={p.stem:zipfile.ZipFile(p) for p in raw.glob("*.zip")}
    for c in CAM:
        ext=np.linalg.inv(ego[0])@poses[c][0]
        cams[c]=dict(T_ego_cam=ext.tolist(),K=K.tolist(),size=[640,640])
        frames[c]=[]
        (rig/c).mkdir(exist_ok=True)
        for i in WINDOW:
            path=f"{c}/{i:06}.png"
            (rig/path).write_bytes(frame(archives,"image",c,i))
            frames[c].append([float(times[i]),path,(poses[c][i]@np.linalg.inv(ext)).tolist()])
    (rig/"rig.json").write_text(json.dumps(dict(name="Factory2_P1000",cams=cams,frames=frames)))
    sc=load_rig(str(rig)); track=sc.ego_track()
    mem=PointMemory(voxel=.045,radius=100,device="cuda")
    lidar_points=0; timeline=[]; alignment=None
    optical={c:[f.T_world_ego@f.T_ego_cam for f in sc.frames[c]] for c in CAM}
    for j,i,alignment,lidar_points in fuse_frames(rig,optical,track,mem,archives,times,WINDOW):
        timeline.append(dict(t=float(times[i]-times[WINDOW[0]]),T_we=track[j].tolist(),ground=float(track[j][2,3]-.60),objects=None))
        if j%10==0:print("fused",i,len(mem),flush=True)
    np.savez(bundle/"static.npz",xyz=mem.xyz.cpu().numpy(),rgb=mem.rgb.cpu().numpy(),w=mem.w.cpu().numpy(),sigma=np.float32(.037),voxel=np.float32(.045))
    (bundle/"timeline.json").write_text(json.dumps(dict(title="TartanGround AbandonedFactory2 P1000",fps=2,frames=timeline)))
    (work/"map.json").write_text(json.dumps(dict(frames=WINDOW,cameras=CAM,imu_samples=int(((imu>=times[WINDOW[0]])&(imu<=times[WINDOW[-1]])).sum()),lidar_points=lidar_points,lidar_alignment=alignment,splats=len(mem),seconds=time.monotonic()-start,peak_allocated=torch.cuda.max_memory_allocated()),indent=2))
    for archive in archives.values():archive.close()


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("private",type=Path)
    build(p.parse_args().private.resolve())
