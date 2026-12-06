"""Measure the orange rover roof in the rendered pixels, independently of the pose file."""
import argparse
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from factory_capture import FPS
from factory_detail import project


def measure(folder):
    scene=json.loads((folder/'film.vkgs').read_bytes())
    receipt=json.loads((folder/'receipt.json').read_bytes())
    centers=[]
    for i,(key,cam) in enumerate(zip(scene['diyReplay'],scene['cameras'])):
        box=np.array(key['boxes'][0][1:4])
        uv,depth=project(box[None],cam)
        x,y=np.rint(uv[0]).astype(int)
        r=int(np.ceil(560/depth[0]))
        left,top=max(0,x-r),max(0,y-r)
        with Image.open(folder/f'f{i:03}_main.png') as im:
            part=np.asarray(im.crop((left,top,min(1920,x+r),min(1080,y+r))).convert('RGB'))
        mask=cv2.inRange(part,(212,136,24),(240,160,52))
        count,_,stats,centroids=cv2.connectedComponentsWithStats(mask)
        if count<2 or max(stats[1:,cv2.CC_STAT_AREA])<150:
            raise ValueError(f'No visible orange roof in {folder.name} frame {i}')
        j=1+np.argmax(stats[1:,cv2.CC_STAT_AREA])
        centers.append(centroids[j]+[left,top])
    assert len(centers)==receipt['frames']
    # Constant observer mode, before the move towards the side camera.
    start,stop=int(.4*FPS),int(4.4*FPS)
    dev=np.linalg.norm(np.diff(centers[start:stop],n=2,axis=0),axis=1)
    return dict(visible_frames=len(centers),start_seconds=start/FPS,end_exclusive_seconds=stop/FPS,
                p95_second_difference_px=float(np.percentile(dev,95)),median_second_difference_px=float(np.median(dev)))


def compare(stage, dest):
    control, fixed = stage/'follow-snap-control', stage/'follow-native'
    a,b = [json.loads((path/'film.vkgs').read_bytes()) for path in (control,fixed)]
    n=len(a['cameras'])
    if a['cameras']!=b['cameras'][:n]:
        raise ValueError('Comparison requires identical cameras')
    receipts=[json.loads((path/'receipt.json').read_bytes()) for path in (control,fixed)]
    assert receipts[0]['map_sha256']==receipts[1]['map_sha256'] and all(r['mode']=='native' for r in receipts)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
    encoder=stage.parents[1]/'kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
    tmp=dest.with_suffix('.partial.mp4')
    cmd=[str(encoder),'-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s','1200x520',
         '-r',str(FPS),'-i','-','-an','-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as pipe:
        for i in range(n):
            key=b['diyReplay'][i]
            uv,_=project(np.array([key['boxes'][0][1:4]]),b['cameras'][i])
            x,y=np.rint(uv[0]).astype(int)
            rect=(x-300,y-215,x+300,y+215)
            canvas=Image.new('RGB',(1200,520),(23,30,36))
            for j,folder in enumerate([control,fixed]):
                with Image.open(folder/f'f{i:03}_main.png') as img:
                    canvas.paste(img.crop(rect).convert('RGB'),(600*j,0))
            draw=ImageDraw.Draw(canvas)
            draw.text((15,443),'原更新方式 · 就近取 10 Hz 车姿',font=font)
            draw.text((617,443),'修复后 · 每个画面时刻计算车姿',font=font)
            draw.text((15,482),'同机位原生渲染  /  CMU TartanGround · AbandonedFactory2/P1000 · CC BY 4.0',font=font)
            pipe.stdin.write(canvas.tobytes())
        pipe.stdin.close()
        if pipe.wait(): raise RuntimeError('FFmpeg comparison encode failed')
    tmp.replace(dest)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',type=Path)
    p.add_argument('folders',nargs='+')
    p.add_argument('--comparison',type=Path)
    a=p.parse_args()
    result={f:measure(a.stage/f) for f in a.folders}
    (a.stage/'follow-roof.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if a.comparison: compare(a.stage.resolve(),a.comparison.resolve())
