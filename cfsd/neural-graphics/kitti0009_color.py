"""Colour a completed metric map from visible KITTI CAM02/03 pixels, preserving geometry."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image


def paint(points, output, score, world_camera, k, image, depth, mask, moving):
    # Compare optical Z in the same camera used to sample colour. Each splat
    # retains the best-supported exposure; moving returns only see their own pair.
    cw = np.linalg.inv(world_camera).astype(np.float32)
    height, width = image.shape[:2]
    dh, dw = depth.shape
    for start in range(0,len(points),180000):
        stop = min(start+180000,len(points))
        xyz = points[start:stop] @ cw[:3,:3].T + cw[:3,3]
        select = np.flatnonzero((xyz[:,2] > 1) & (xyz[:,2] < 35))
        if not len(select):
            continue
        proj = xyz[select] @ k.T
        uv = proj[:,:2] / proj[:,2:3]
        inside = (uv[:,0]>=.5) & (uv[:,0]<width-1) & (uv[:,1]>=.5) & (uv[:,1]<height-1)
        idx = select[inside]
        uv = uv[inside]
        z = xyz[idx,2]
        u = np.clip(np.rint(uv[:,0]*dw/width).astype(int),0,dw-1)
        v = np.clip(np.rint(uv[:,1]*dh/height).astype(int),0,dh-1)
        seen = depth[v,u].astype(np.float32)
        tolerance = .25 + .045*z
        error = np.abs(seen-z)
        supported = (seen>0) & (error<tolerance) & (mask[v,u].astype(bool)==moving)
        # Prefer small depth residuals, then closer cameras and interior pixels.
        border = np.minimum.reduce([uv[:,0]/width,1-uv[:,0]/width,uv[:,1]/height,1-uv[:,1]/height])
        quality = error/tolerance + .012*z + .08*(1-2*border)
        dest = start+idx
        update = supported & (quality<score[dest])
        dest = dest[update]
        pix = np.rint(uv[update]).astype(int)
        output[dest] = image[pix[:,1],pix[:,0]]
        score[dest] = quality[update]


def recolour(root):
    source = root/'bundle-surround'
    out = root/'bundle-color'
    shutil.copytree(source,out)
    with np.load(source/'static.npz') as data:
        static = dict(data)
    before = static['rgb'].copy()
    score = np.full(len(before), np.inf, np.float32)
    rig_dir = root/'four-rig'
    rig = json.loads((rig_dir/'rig.json').read_bytes())
    cache = root/'cache-lidar/v3_kitti0009-four_L_1024'
    layers = {cam: (np.load(cache/f'{cam}.depth.npy',mmap_mode='r'),
                    np.load(cache/f'{cam}.mask.npy',mmap_mode='r')) for cam in ('front','right')}
    timeline = json.loads((source/'timeline.json').read_bytes())
    dynamic_total = dynamic_painted = 0
    for i, frame in enumerate(timeline['frames']):
        obj = None
        if frame['objects']:
            with np.load(source/frame['objects']) as data:
                obj = dict(data)
            obj_score = np.full(len(obj['rgb']),np.inf,np.float32)
        for cam, (depth,mask) in layers.items():
            _, path, pose = rig['frames'][cam][i]
            info = rig['cams'][cam]
            wc = np.array(pose) @ np.array(info['T_ego_cam'])
            k = np.asarray(info['K'],np.float32)
            with Image.open(rig_dir/path) as png:
                rgb = np.asarray(png.convert('RGB'))
            paint(static['xyz'],static['rgb'],score,wc,k,rgb,depth[i],mask[i],False)
            if obj is not None:
                paint(obj['xyz'],obj['rgb'],obj_score,wc,k,rgb,depth[i],mask[i],True)
        if obj is not None:
            dynamic_total += len(obj_score)
            dynamic_painted += int(np.isfinite(obj_score).sum())
            np.savez(out/frame['objects'],**obj)
    np.savez(out/'static.npz',**static)
    measured = np.isfinite(score)
    stats = {'static':len(score), 'static_with_colour_observation':int(measured.sum()),
             'static_rgb_changed':int(np.any(static['rgb']!=before,axis=1).sum()),
             'dynamic_samples':dynamic_total,'dynamic_with_colour_observation':dynamic_painted,
             'colour_cameras':['CAM02','CAM03'],'frames_per_camera':len(timeline['frames'])}
    (root/'colour-evidence.json').write_text(json.dumps(stats,indent=2))
    print(stats,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    recolour(ap.parse_args().root.resolve())
