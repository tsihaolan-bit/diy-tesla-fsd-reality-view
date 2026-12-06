"""Record the same factory drive in the already-built F/E Vulkan renderer."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np
from scipy.spatial.transform import Rotation,Slerp
from scipy.spatial import cKDTree
from factory_map import load_poses,OPT,NED,WINDOW

FPS=25
START=340
END=480


def rover():
    # Illustrative differential-drive chassis, sized for indoor clearance.
    rng=np.random.default_rng(20); points=[]; colors=[]
    def box(center,size,color,n):
        a=rng.uniform(-.5,.5,(n,3))
        dim=rng.integers(0,3,n);a[np.arange(n),dim]=rng.choice([-.5,.5],n)
        points.extend(a*size+center);colors.extend([color]*n)
    box([0,0,-.33],[.64,.34,.19],[44,61,67],6300)
    box([.03,0,-.21],[.48,.31,.06],[226,148,37],4200)
    box([.16,0,-.15],[.10,.16,.09],[44,53,60],1200)
    for x in [-.2,.2]:
        for y in [-.205,.205]:
            a=rng.uniform(0,2*np.pi,1700);r=np.sqrt(rng.random(1700))*.127
            coords=np.stack([x+r*np.cos(a),np.full(len(a),y+np.sign(y)*.028),-.47+r*np.sin(a)],1)
            points.extend(coords);colors.extend(np.where((r<.052)[:,None],[121,132,132],[34,37,38]))
            points.extend(np.stack([x+.127*np.cos(a),y+rng.uniform(-.029,.029,len(a)),-.47+.127*np.sin(a)],1))
            colors.extend([[44,46,47]]*len(a))
    return np.asarray(points),np.asarray(colors,np.uint8)


def setup(private,stage):
    w=private/"factory";dest=w/stage;dest.mkdir(exist_ok=True)
    sys.path.insert(0,str(private/"kitti-v75/diy/tools"))
    from export_web3d import encode_spz
    seed=w/("bundle" if stage=="baseline" else stage)/"static.npz"
    map_path=dest/"map.spz"
    fingerprint=dest/"map-source.sha256"
    with seed.open("rb") as f:
        source_sha=hashlib.file_digest(f,"sha256").hexdigest()
    if not (map_path.is_file() and fingerprint.is_file() and fingerprint.read_text()==source_sha):
        with np.load(seed) as st:
            opt=dict(scales=st["scales"],quats=st["quats"],alphas=st["opacity"]) if "scales" in st else {}
            tmp=map_path.with_suffix(".partial")
            tmp.write_bytes(encode_spz(st["xyz"],st["rgb"],float(st["sigma"]),**opt))
        tmp.replace(map_path)
        fingerprint.write_text(source_sha)
    world=load_poses(w/"raw")["lcam_front"]@np.linalg.inv(OPT)@NED
    world[:,:3,3]-=world[WINDOW[0],:3,3].copy()
    drive=world[START:END+1]
    track=Slerp(np.arange(len(drive)),Rotation.from_matrix(drive[:,:3,:3]))
    tree=cKDTree(np.load(w/"bundle/static.npz")["xyz"][::4])
    assets=w/"robot";assets.mkdir(exist_ok=True)
    shape,color=rover()
    layers=[dict(id=0,path="../map.spz")]
    instances=[]
    for i,T in enumerate(drive):
        path=assets/f"e{i:03}.spz"
        if not path.exists():path.write_bytes(encode_spz(shape@T[:3,:3].T+T[:3,3],color,.009))
        layers.append(dict(id=i+1,path=f"../../robot/{path.name}"))
    for layer in layers:
        idx=layer["id"]
        instances.append(dict(splatSetId=idx,name="static" if idx==0 else f"robot-{idx}",show=idx<=1,
                              position=[0,0,0],rotation=[-90,0,0],scale=[1,1,1]))
    view=lambda v:[float(v[0]),float(v[2]),float(-v[1])]
    cameras=[]; keys=[];clearance=[]
    for n in range((END-START)*FPS//10):
        t=n/FPS;f=t*10;i=int(np.floor(f));a=f-i;idx=int(np.rint(f))
        center=(1-a)*drive[i,:3,3]+a*drive[i+1,:3,3];rot=track(f).as_matrix()
        eye=center+rot@np.array([-1.24,.78+.16*np.sin(t*.38),.38])
        target=center+rot@np.array([1,0,-.27])
        clearance.append(float(tree.query(eye)[0]))
        camera=dict(eye=view(eye),ctr=view(target),up=[0,1,0],fov=66,clip=[.07,65],dofMode=0)
        cameras.append(camera)
        car=drive[idx];pos=view(car[:3,3]+car[:3,:3]@[0,0,-.34])
        yaw=float(np.arctan2(car[1,0],car[0,0]))
        keys.append(dict(t=t,eye=camera["eye"],ctr=camera["ctr"],layer=idx+1,exposure=idx,
                         boxes=[[1,*pos,yaw,.34,.29,.25]]))
    if min(clearance)<.12:raise ValueError(("camera too close to map", min(clearance)))
    return dict(version=8,camera=cameras[0],cameras=cameras,renderer=dict(pipeline=3,lightingEnabled=False,dlssEnabled=False,dlssSizeMode=1),
                splatSets=layers,splats=instances,diyCapture=True,diyReplay=keys,diyMotion=dict(version=1,source="illustrative-robot")),clearance


def capture(private,stage,mode,*,project_data=None,folder=None):
    import PIL.Image
    w=private/"factory"; start=time.monotonic()
    project,clearance=setup(private,stage) if project_data is None else project_data
    work=w/stage/(folder or mode);work.mkdir(exist_ok=True)
    sr=int(mode=="srq");project["renderer"]["dlssEnabled"]=bool(sr)
    (work/"film.vkgs").write_text(json.dumps(project,separators=(",",":")))
    keys=project["diyReplay"]
    cfg=['SEQUENCE "load"','--inputProject "film.vkgs"','--sequenceframes 550','--sequenceaverages 1',
         'SEQUENCE "warmup"','--pipeline 3',f'--dlssEnable {sr}','--updateData','--sequenceframes 20']
    for i,key in enumerate(keys):
        cfg.append(f'SEQUENCE "pose {i}"')
        if i:cfg.extend(['--saveImageBuffer 0',f'--saveImage "f{i-1:03}.png"'])
        cfg.extend([f'--activateCameraPreset {i}',f'--srExposure {key["layer"]}',f'--srStep {i}','--sequenceframes 1'])
    cfg.extend(['SEQUENCE "finish"','--saveImageBuffer 0',f'--saveImage "f{len(keys)-1:03}.png"','--srStep -1','--sequenceframes 5'])
    (work/"capture.cfg").write_text("\n".join(cfg)+"\n",encoding="ascii")
    exe=private/"kitti-v77/film-temporal/renderer/_bin/Release/vk_gaussian_splatting.exe"
    with (work/"renderer.log").open("wb") as log:
        subprocess.run([str(exe),"--headless","1","--benchmark","1","--size","1920","1080","--sequencefile","capture.cfg"],
            cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1200,creationflags=subprocess.CREATE_NO_WINDOW)
    log=(work/"renderer.log").read_text("utf8",errors="replace")
    rows=re.findall(r"CFSD_CAPTURE step=(\d+) ready=(\d+) pipeline=(\d+) layer=(\d+) sr=(\d+)",log)
    assert {int(row[0]) for row in rows}==set(range(len(keys)))
    assert all([int(x) for x in row[1:]]==[1,3,keys[int(row[0])]["layer"],sr] for row in rows)
    assert ("evaluation succeeded" in log)==bool(sr)
    files=list(work.glob("f*_main.png"));assert len(files)==len(keys)
    for file in files:
        with PIL.Image.open(file) as im:
            assert im.size==(1920,1080) and im.convert("L").resize((48,27)).getextrema()[1]>40
    ms=[float(x) for x in re.findall(r"CFSD_GPU step=\d+ ms=([0-9.]+)",log)]
    (work/"receipt.json").write_text(json.dumps(dict(seconds=time.monotonic()-start,frames=len(files),
        mean_ms=np.mean(ms),p95_ms=np.percentile(ms,95),min_clearance_m=min(clearance),
        camera_sha256=hashlib.sha256(json.dumps(project["cameras"]).encode()).hexdigest(),
        map_sha256=hashlib.sha256((work.parent/"map.spz").read_bytes()).hexdigest(),mode=mode),indent=2))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("private",type=Path);ap.add_argument("stage");ap.add_argument("mode",choices=["native","srq"])
    a=ap.parse_args();capture(a.private.resolve(),a.stage,a.mode)
