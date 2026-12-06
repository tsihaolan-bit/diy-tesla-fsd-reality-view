"""Causal local Gaussian optimisation on one recorded passage of CarWelding."""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import sys
import time
import zipfile

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from factory_map import CAM,K,OPT,NED,frame,pixels,ply,lidar_samples,load_poses
from welding_fetch import CAMS, PASS, INDICES

VOXEL=.095
SIGMA=.062
LIMIT=14.
PATCH=320
DEADLINES=(1,5,15)
REFERENCE_SECONDS=120


def gpu(x):
    return torch.as_tensor(x,device='cuda',dtype=torch.float32).contiguous()


class LocalMap:
    def __init__(self,rasterize):
        self.rasterize=rasterize
        self.keys=torch.empty(0,device='cuda',dtype=torch.long)
        self.xyz=self.rgb=self.fixed=self.fixed_rgb=gpu(np.empty((0,3)))
        self.delta=torch.nn.Parameter(gpu(np.empty((0,14))))
        self.opt=None
        self.steps=0

    @torch.no_grad()
    def insert(self,xyz,rgb,voxel_key):
        keys=voxel_key(xyz)
        if len(self.keys):
            idx=torch.searchsorted(self.keys,keys).clamp(max=len(self.keys)-1)
            keep=self.keys[idx]!=keys
            xyz,rgb,keys=xyz[keep],rgb[keep],keys[keep]
        self.keys=torch.unique(torch.cat([self.keys,keys]))
        active=xyz[:,:2].abs().amax(1)<=LIMIT
        self.fixed=torch.cat([self.fixed,xyz[~active]])
        self.fixed_rgb=torch.cat([self.fixed_rgb,rgb[~active]])
        xyz,rgb=xyz[active],rgb[active]
        if not len(xyz): return
        self.xyz=torch.cat([self.xyz,xyz]);self.rgb=torch.cat([self.rgb,rgb])
        old=self.delta
        self.delta=torch.nn.Parameter(torch.cat([old.detach(),old.new_zeros((len(xyz),14))]))
        new=torch.optim.Adam([self.delta],lr=.009,eps=1e-10,fused=True)
        if self.opt and old in self.opt.state:
            s=self.opt.state[old]
            new.state[self.delta]={k:(torch.cat([v,v.new_zeros((len(xyz),14))]) if v.ndim==2 else v) for k,v in s.items()}
        self.opt=new

    def draw(self,pose,k,w,h,raw=False):
        d=self.delta
        pos=self.xyz if raw else self.xyz+.14*d[:,:3].clamp(-2.,2.)
        rgb=self.rgb if raw else (self.rgb+.32*d[:,3:6]).clamp(0,1)
        scale=torch.full_like(self.xyz,SIGMA) if raw else SIGMA*torch.exp(d[:,6:9].clamp(-2.5,1.7))
        q=d.new_zeros((len(d),4));q[:,0]=1
        if not raw:q=torch.nn.functional.normalize(q+d[:,9:13],dim=1)
        alpha=d.new_full((len(d),),.85) if raw else torch.sigmoid(1.7346+d[:,13])
        nf=len(self.fixed)
        if nf:
            pos=torch.cat([pos,self.fixed]);rgb=torch.cat([rgb,self.fixed_rgb])
            scale=torch.cat([scale,torch.full_like(self.fixed,SIGMA)])
            fq=d.new_zeros((nf,4));fq[:,0]=1
            q=torch.cat([q,fq]);alpha=torch.cat([alpha,d.new_full((nf,),.85)])
        im,_,_=self.rasterize(pos,q,scale,alpha,rgb,pose[None],k[None],w,h,near_plane=.2,far_plane=65.,packed=False)
        return im[0]

    def update(self,views,rng,ssim,k):
        if not views or self.opt is None:return
        pose,image,centers=views[rng.randrange(len(views))]
        u,v=centers[rng.randrange(len(centers))]
        x=int(np.clip(u-PATCH//2+rng.randint(-64,64),0,640-PATCH))
        y=int(np.clip(v-PATCH//2+rng.randint(-64,64),0,640-PATCH))
        kk=k.clone();kk[0,2]-=x;kk[1,2]-=y
        im=self.draw(pose,kk,PATCH,PATCH)
        gt=image[y:y+PATCH,x:x+PATCH].float()/255
        loss=.8*(im-gt).abs().mean()+.2*(1-ssim(im,gt).mean())
        self.opt.zero_grad(set_to_none=True);loss.backward();self.opt.step()
        self.steps+=1


def metrics(im,gt,valid):
    x,y=im.astype(np.float64)/255,gt.astype(np.float64)/255
    mse=np.mean((x[valid]-y[valid])**2)
    x=x@np.array([.299,.587,.114]);y=y@np.array([.299,.587,.114])
    blur=lambda a:cv2.GaussianBlur(a,(11,11),1.5)
    a,b=blur(x),blur(y)
    m=((2*a*b+.01**2)*(2*(blur(x*y)-a*b)+.03**2))/((a*a+b*b+.01**2)*(blur(x*x)-a*a+blur(y*y)-b*b+.03**2))
    interior=cv2.erode(valid.astype('uint8'),np.ones((11,11),np.uint8)).astype(bool)
    return dict(psnr=float(-10*np.log10(mse)),ssim=float(m[interior].mean()))


def run(private,out,strict45=False):
    out.mkdir(parents=True,exist_ok=False)
    raw=private/'welding/raw'; manifest=json.loads((raw/'manifest.json').read_bytes())
    diy=private/'kitti-v75/diy';sys.path[:0]=[str(diy),str(diy/'tools')]
    from rv.memory import PointMemory,transform,unproject
    spec=importlib.util.spec_from_file_location('gsplat_cuda',private/'kitti-v77/torch-ext/link-private/gsplat_cuda.pyd')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);sys.modules['gsplat.csrc']=mod
    from gsplat import rasterization
    from train_gs import ssim_map
    torch.manual_seed(19);rng=random.Random(19)
    model=LocalMap(rasterization);views=[];k=gpu(K);poses=load_poses(raw)
    origin=poses[CAM[0]][INDICES[0],:3,3].copy()
    for c in poses:poses[c][:,:3,3]-=origin
    held='rcam_right'
    target=gpu(np.linalg.inv(poses[held][PASS]))
    mem=PointMemory(voxel=VOXEL,device='cuda')
    # Build CUDA kernels and initialise Adam using synthetic data only, before clock start.
    warm=LocalMap(rasterization);warm.insert(gpu([[0,0,4],[1,1,4]]),gpu([[1,0,0],[0,1,0]]),mem._keys)
    warm.update([(gpu(np.eye(4)),torch.zeros((640,640,3),device='cuda',dtype=torch.uint8),[(320,320)])],rng,ssim_map,k)
    del warm
    arrivals=[];pubs=[];winners={};chosen={};last=None
    with ExitStack() as ctx:
        z={p.stem:ctx.enter_context(zipfile.ZipFile(p)) for p in raw.glob('*.zip')}
        def ingest(i):
            pc,colors=[],[];depths={};rgbs={};ext={}
            ego=poses[CAM[0]][i]@np.linalg.inv(OPT)@NED
            for cam in CAMS:
                rgb=pixels(frame(z,'image',cam,i))[:,:,::-1].copy()
                depth=pixels(frame(z,'depth',cam,i)).view('<f4').reshape(640,640).copy()
                depth[(~np.isfinite(depth))|(depth<.2)|(depth>32)]=0
                rgbs[cam]=rgb;depths[cam]=depth;ext[cam]=np.linalg.inv(ego)@poses[cam][i]
                T=gpu(poses[cam][i]);tex=torch.as_tensor(rgb,device='cuda')
                local,idx=unproject(gpu(depth),k,stride=3 if VOXEL<.05 else 5,min_depth=.2)
                world=transform(T,local);pc.append(world);colors.append(tex.reshape(-1,3)[idx])
                ids=idx[(world[:,:2].abs().amax(1)<LIMIT)][::300].cpu().numpy()
                if len(ids)>=4:views.append((gpu(np.linalg.inv(poses[cam][i])),tex,[(n%640,n//640) for n in ids]))
            cloud=ply(z['lidar'],i)
            hits,_=lidar_samples(cloud[:,[1,0,2]]*[1,-1,1],ext,depths,rgbs)
            for points,col in hits:
                pc.append(transform(gpu(ego),gpu(points)));colors.append(torch.as_tensor(col,device='cuda'))
            p=torch.cat(pc);c=torch.cat(colors)
            xyz,rgb,_,_=mem._reduce(p,c,p.new_zeros(len(p)),p.new_ones(len(p)))
            model.insert(xyz,rgb.float()/255,mem._keys)
            arrivals.append(i)

        def capture(label,now,online):
            with torch.no_grad():
                def rgb(base):
                    return (model.draw(target,k,640,640,raw=base).clamp(0,1)*255).round().byte().cpu().numpy()
                rendered=rgb(False);no_opt=rgb(True)
            target_file=out/f'{label}.png'
            Image.fromarray(rendered).save(target_file,compress_level=1)
            ready=now()
            entry=dict(label=label,ready_s=ready,steps=model.steps,last_frame=arrivals[-1],
                       active=len(model.xyz),frozen=len(model.fixed))
            if online:
                pubs.append(entry)
                for d in DEADLINES:
                    if ready<=d:
                        winners[d]=entry
                        chosen[d]=(rendered,no_opt)
            return rendered,entry

        torch.cuda.synchronize()
        start=time.perf_counter()+3.
        clock=lambda:time.perf_counter()-start
        next_pub=-2.9;cursor=0
        while clock()<15:
            t=clock()
            if len(model.xyz) and t>=next_pub:
                capture(f'live-{len(pubs):03}',clock,True)
                next_pub=clock()+.24
            elif cursor<len(INDICES) and (INDICES[cursor]-PASS)/10<=t:
                i=INDICES[cursor];cursor+=1
                if i!=PASS:ingest(i)
            elif views:
                model.update(views,rng,ssim_map,k)
                torch.cuda.synchronize()
            else:time.sleep(.001)
        if set(winners)!=set(DEADLINES):raise RuntimeError(('Missing on-time publication',pubs))
        for d,(im,base) in chosen.items():
            Image.fromarray(im).save(out/f'{d}s.png')
            Image.fromarray(base).save(out/f'{d}s-no-opt.png')
        print('On time:',winners,flush=True)
        if strict45:
            # Stop admitting fresh exposures at 15 s. Finish processing any already
            # arrived exposures before spending the remaining wall time on refinement.
            expected = [i for i in INDICES if i != PASS and (i-PASS)/10 < 15]
            assert arrivals == expected[:len(arrivals)]
            backlog = expected[len(arrivals):]
            for i in backlog:
                ingest(i)
            # Record a completed publication before the strict 45 s deadline.
            latest = None
            next_release = 43.
            while clock() < 45:
                if clock() >= next_release:
                    rendered, entry = capture(f'late-{len(pubs):03}',clock,False)
                    pubs.append(entry)
                    if entry["ready_s"] <= 45:
                        latest = rendered, entry
                    next_release = clock()+.18
                else:
                    model.update(views,rng,ssim_map,k)
                    torch.cuda.synchronize()
            if latest is None:
                raise RuntimeError("No completed release in the final two seconds")
            rendered,entry=latest
            Image.fromarray(rendered).save(out/"45s.png")
            (out/"deadlines.json").write_text(json.dumps(dict(results={**winners,45:entry},
                ingested=arrivals,cam_to_world=poses[held][PASS].tolist(),K=K.tolist(),
                inputs_revision=manifest["revision"],backlog_at_15=backlog),indent=2))
            return
        # No late observations in the longer reference; continue fitting the same local map.
        frozen_hash=hashlib.sha256(model.fixed.cpu().numpy().tobytes()+model.fixed_rgb.cpu().numpy().tobytes()).hexdigest()
        refclock=time.perf_counter()
        extra={}
        for mark in (30,60,REFERENCE_SECONDS):
            while time.perf_counter()-refclock<mark:
                model.update(views,rng,ssim_map,k);torch.cuda.synchronize()
            im,entry=capture(f'refine-plus-{mark}s',clock,False)
            extra[mark]=(im,entry)
            print('Refined',mark,model.steps,flush=True)
        assert frozen_hash==hashlib.sha256(model.fixed.cpu().numpy().tobytes()+model.fixed_rgb.cpu().numpy().tobytes()).hexdigest()
        # Holdout RGB and depth are read only after every optimisation step has finished.
        gt=pixels(frame(z,'image',held,PASS))[:,:,::-1].copy()
        dep=pixels(frame(z,'depth',held,PASS)).view('<f4').reshape(640,640)
        valid=(dep>.2)&(dep<32)&np.isfinite(dep)
        Image.fromarray(gt).save(out/'sensor.png')
        results={str(d):dict(**winners[d],trained=metrics(chosen[d][0],gt,valid),fusion=metrics(chosen[d][1],gt,valid)) for d in DEADLINES}
        for mark,(im,entry) in extra.items():
            results[f'plus{mark}']=dict(**entry,trained=metrics(im,gt,valid))
        distance=lambda i:float(np.linalg.norm(poses[CAM[0]][i,:3,3]-poses[CAM[0]][PASS,:3,3]))
        info=dict(scene=manifest['folder'],revision=manifest['revision'],pass_index=PASS,holdout=held,valid_pixels=int(valid.sum()),
                  cam_to_world=poses[held][PASS].tolist(),K=K.tolist(),voxel_m=VOXEL,initial_sigma_m=SIGMA,ingested=arrivals,displacement_m={str(d):distance(PASS+d*10) for d in DEADLINES},
                  frozen_hash_after_stream=frozen_hash,peak_torch_bytes=torch.cuda.max_memory_allocated(),publications=pubs,results=results)
        (out/'measurements.json').write_text(json.dumps(info,indent=2))
        make_sheet(out,chosen,extra[REFERENCE_SECONDS][0],gt,results)
        print(json.dumps(results,indent=2),flush=True)


def make_sheet(out,samples,reference,gt,results):
    panels=[('1 秒',samples[1][0]),('5 秒',samples[5][0]),('15 秒',samples[15][0]),
            ('15 秒 · 只融合',samples[15][1]),('同图再精修 120 秒',reference),('模拟相机原图',gt)]
    tile=420;sheet=Image.new('RGB',(3*tile,2*(tile+38)),(24,30,34));draw=ImageDraw.Draw(sheet)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',21)
    for j,(label,a) in enumerate(panels):
        x=(j%3)*tile;y=(j//3)*(tile+38)
        sheet.paste(Image.fromarray(a).resize((tile,tile),Image.Resampling.LANCZOS),(x,y+38))
        draw.text((x+10,y+4),label,font=font)
    sheet.save(out/'comparison.jpg',quality=94)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--film-density',action='store_true',help='Use the 4.5 cm seed grid of the earlier factory film')
    p.add_argument('--strict45',action='store_true',help='Publish a strict 45 s cutoff and stop')
    args=p.parse_args()
    if args.film_density:VOXEL,SIGMA=.045,.037
    run(args.private.resolve(),args.out.resolve(),args.strict45)
