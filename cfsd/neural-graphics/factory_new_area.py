"""Replay previously unused P1000 exposures and test the old map at their world poses."""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import time
import zipfile

import numpy as np
import torch
from PIL import Image,ImageDraw,ImageFont
from scipy.spatial.transform import Rotation,Slerp
from factory_map import CAM,K,NED,OPT,WINDOW,frame,fuse_frames,load_poses,pixels


def make_view(private,out):
    """Open the measured new-area SPZ with its own pose track in the same local viewer."""
    factory=private/'factory'
    info=json.loads((out/'new-area.json').read_bytes())
    indices=info['new_indices']
    cloud=out/f'map-through-{indices[-1]}.spz'
    if hashlib.sha256(cloud.read_bytes()).hexdigest()!=info['versions'][-1]['sha256']:
        raise ValueError('New map does not match its publication receipt')
    scene=json.loads((factory/'viewer/Factory.vkgs').read_bytes())
    scene['splatSets'][0]['path']=cloud.name
    scene['splatSets'][1]['path']=os.path.relpath(factory/'robot/body-local.spz',out).replace('\\','/')
    world=load_poses(factory/'raw')[CAM[0]]@np.linalg.inv(OPT)@NED
    world[:,:3,3]-=world[WINDOW[0],:3,3].copy()
    drive=world[indices[0]:indices[-1]+1]
    stamps=np.arange(len(drive))*.1
    rot=Slerp(stamps,Rotation.from_matrix(drive[:,:3,:3]))
    to_view=Rotation.from_euler('x',-90,degrees=True)
    scene['splats']=scene['splats'][:1]
    keys=[]
    for i,t in enumerate(np.arange(0,stamps[-1],.04)):
        p=to_view.apply([np.interp(t,stamps,v) for v in drive[:,:3,3].T])
        body=rot(t);pose=to_view*body
        scene['splats'].append(dict(splatSetId=1,name=f'rover-{i}',position=p.tolist(),
            rotation=pose.as_euler('xyz',degrees=True).tolist(),scale=[1,1,1],show=i==0))
        center=p+pose.apply([0,0,-.34]);yaw=float(np.arctan2(body.as_matrix()[1,0],body.as_matrix()[0,0]))
        keys.append(dict(t=float(t),eye=(p+[-2,1.4,0]).tolist(),ctr=p.tolist(),layer=i+1,
                         exposure=round(t*10),boxes=[[1,*center.tolist(),yaw,.34,.29,.25]]))
    scene['diyReplay']=keys
    scene['camera'].update(eye=keys[0]['eye'],ctr=keys[0]['ctr'])
    scene['cameras']=[scene['camera']]
    (out/'Factory.vkgs').write_text(json.dumps(scene,separators=(',',':')))


@torch.no_grad()
def experiment(private,out):
    out.mkdir(parents=True,exist_ok=False)
    factory=private/'factory'
    diy=private/'kitti-v75/diy'
    sys.path[:0]=[str(diy),str(diy/'tools')]
    from rv.memory import PointMemory
    from export_web3d import encode_spz,decode_spz
    indices=list(range(730,826,5))
    poses=load_poses(factory/'raw')
    origin=poses[CAM[0]][WINDOW[0],:3,3].copy()
    for cam in CAM: poses[cam][:,:3,3]-=origin
    optical={c:poses[c][indices] for c in CAM}
    ego=optical[CAM[0]]@np.linalg.inv(OPT)@NED
    old_path=poses[CAM[0]][WINDOW,:3,3]
    separation=np.linalg.norm(ego[:,None,:3,3]-old_path[None,:,:],axis=-1).min(axis=1)
    alignment=json.loads((factory/'map.json').read_bytes())['lidar_alignment']
    mem=PointMemory(voxel=.045,radius=100,device='cuda')
    rows=[]
    with ExitStack() as ctx:
        z={p.stem:ctx.enter_context(zipfile.ZipFile(p)) for p in (factory/'raw').glob('*.zip')}
        times=np.load(io.BytesIO(z['imu'].read('imu/cam_time.npy')))
        torch.cuda.synchronize()
        start=time.perf_counter()
        def await_exposure(i):
            remaining=float(times[i]-times[indices[0]])-(time.perf_counter()-start)
            if remaining>0: time.sleep(remaining)
        for j,i,_,_ in fuse_frames(None,optical,ego,mem,z,times,indices,alignment,await_exposure):
            if j%4!=0 and j!=len(indices)-1: continue
            xyz=mem.xyz.cpu().numpy()
            rgb=mem.rgb.cpu().numpy()
            blob=encode_spz(xyz,rgb,.037,level=1)
            path=out/f'map-through-{i}.spz'
            tmp=out/'map.partial'
            tmp.write_bytes(blob);tmp.replace(path)
            pub=time.perf_counter()-start
            obs=float(times[i]-times[indices[0]])
            rows.append(dict(last_source_index=i,elapsed_s=pub,observation_s=obs,lag_s=pub-obs,
                             splats=len(xyz),bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()))
            print(i,len(xyz),round(pub-obs,3),'s',flush=True)
        last=indices[-1]+1
        old=np.load(factory/'train30000/static.npz')
        # Verify the actual published file and render its decoded values.
        new_xyz,new_rgb,new_alpha,new_sigma=decode_spz(path.read_bytes())
        assert len(new_xyz)==rows[-1]['splats']
        spec=importlib.util.spec_from_file_location('gsplat_cuda',private/'kitti-v77/torch-ext/link-private/gsplat_cuda.pyd')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);sys.modules['gsplat.csrc']=mod
        from gsplat import rasterization
        def tensor(x): return torch.as_tensor(x,device='cuda',dtype=torch.float32).contiguous()
        old_args=[tensor(old[k]) for k in ('xyz','quats','scales','opacity')]+[tensor(old['rgb'])/255]
        q=torch.zeros((len(new_xyz),4),device='cuda');q[:,0]=1
        new_args=[tensor(new_xyz),q,tensor(new_sigma[:,None].repeat(3,axis=1)),tensor(new_alpha),tensor(new_rgb)/255]
        scores={}; photos={}
        for c in CAM[:6]:
            gt=pixels(frame(z,'image',c,last))[:,:,::-1].copy()
            depths=pixels(frame(z,'depth',c,last)).view('<f4').reshape(640,640)
            valid=(depths>.2)&(depths<32)&np.isfinite(depths)
            photos[c]=[Image.fromarray(gt)]
            scores[c]={}
            for name,args in [('old',old_args),('new',new_args)]:
                im,alpha,_=rasterization(*args,tensor(np.linalg.inv(poses[c][last]))[None],tensor(K)[None],
                                         640,640,near_plane=.2,far_plane=65,packed=False)
                arr=im[0].clamp(0,1).cpu().numpy()
                mse=np.mean(((arr-gt/255.)[valid])**2)
                scores[c][name]=dict(psnr=float(-10*np.log10(mse)),coverage=float(np.mean(alpha[0,:,:,0].cpu().numpy()[valid]>.5)))
                photos[c].append(Image.fromarray((arr*255).round().astype('uint8')))
    sheet=Image.new('RGB',(1080,812),(23,30,36));draw=ImageDraw.Draw(sheet)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
    for y,c in enumerate([CAM[0],CAM[3]]):
        for x,(im,title) in enumerate(zip(photos[c],['模拟相机原图','旧区域 · 30,000 步','新区域 · 0 步快速融合'])):
            sheet.paste(im.resize((360,360),Image.Resampling.LANCZOS),(360*x,406*y+42))
            draw.text((360*x+6,406*y+8),('前视' if y==0 else '左视')+'  /  '+title,font=font)
    sheet.save(out/'new-area.jpg',quality=93)
    info=dict(dataset='TartanGround AbandonedFactory2 P1000',train_window=[320,505],new_indices=indices,
              evaluation_frame=last,min_distance_from_old_path_m=float(separation.min()),max_distance_from_old_path_m=float(separation.max()),
              clock='1x local disk replay, publication after atomic SPZ rename; excludes initialization, network, viewer',
              versions=rows,heldout=scores)
    (out/'new-area.json').write_text(json.dumps(info,indent=2))
    make_view(private,out)
    print('Finished',out,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--view-only',action='store_true')
    a=p.parse_args();(make_view if a.view_only else experiment)(a.private.resolve(),a.output.resolve())
