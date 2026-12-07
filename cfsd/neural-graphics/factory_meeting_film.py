"""Create a short lab-meeting film using a trained factory map and measured online footage."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation,RotationSpline
import torch

from welding_compare import encoder
from welding_mvsplat import rasterizer,static_data,tensor
from welding_temporal import factory_poses


W,H,FPS=1600,900,25
PAPER="#f2f0e6"
MINT="#a9e8d2"
SOFT="#bfcac5"
DARK="#101d21"


def font(name,size):
    return ImageFont.truetype("C:/Windows/Fonts/"+name,size)


CN=font("msyh.ttc",30)
SMALL=font("msyh.ttc",24)
TITLE=font("msyhbd.ttc",60)
HERO=font("msyhbd.ttc",76)
NUMBER=font("bahnschrift.ttf",100)
UNIT=font("bahnschrift.ttf",45)


def label(draw,xy,text,face=CN,color=PAPER):
    draw.text(xy,text,font=face,fill=color,anchor="lt")


def route_panel(draw,poses,track_id,history_id):
    coords=poses[340:481,:2,3]
    # Floor-plan projection with equal metres per pixel in both axes.
    coords=(coords-coords.min(0))*min(490/max(np.ptp(coords[:,0]),.01),140/max(np.ptp(coords[:,1]),.01))
    coords[:,1]=140-coords[:,1]
    coords+=np.array([90,592])
    line=[tuple(pt) for pt in coords[:track_id-340+1]]
    draw.line(line,fill="#75948c",width=4,joint="curve")
    for i,color in ((track_id,MINT),(history_id,"#f1bb78")):
        if i is None:continue
        x,y=coords[i-340]
        draw.ellipse((x-9,y-9,x+9,y+9),fill=color)
    label(draw,(84,776),"● 最新收到的位置",SMALL,MINT)
    if history_id is not None:label(draw,(338,776),"● 正在回看的位置",SMALL,"#f1bb78")


def panel(pic,title,metric,unit,caption,desc,poses,track_id,history_id=None):
    page=Image.new("RGB",(W,H),DARK)
    # Keep the whole square viewport, including the near floor and camera extremes.
    page.paste(pic.resize((780,780),Image.Resampling.LANCZOS),(760,60))
    d=ImageDraw.Draw(page)
    d.rectangle((84,95,129,99),fill=MINT)
    label(d,(84,142),title,TITLE)
    label(d,(84,266),metric,NUMBER,MINT)
    advance=d.textlength(metric,font=NUMBER)
    label(d,(100+advance,307),unit,UNIT,MINT)
    label(d,(84,391),caption)
    label(d,(84,457),desc,SMALL,SOFT)
    route_panel(d,poses,track_id,history_id)
    return page


@torch.inference_mode()
def produce(private,report,out):
    out.mkdir(exist_ok=True,parents=True)
    raw=private/"factory"
    poses=factory_poses(private)["lcam_front"]
    knots=np.arange(365,426,4)
    positions=CubicSpline(knots,poses[knots,:3,3],axis=0)
    headings=RotationSpline(knots,Rotation.from_matrix(poses[knots,:3,:3]))
    raster=rasterizer(private)
    surfaces=static_data(raw/"train30000/static.npz")
    k=tensor([[1120,0,W/2],[0,1120,H/2],[0,0,1]])[None]
    # Only feather a title backing on the left edge, never synthesize scene pixels.
    grad=Image.fromarray(np.tile((np.clip(1-np.arange(W)/910,0,1)**1.6*175).astype("uint8"),(H,1)))
    dark=Image.new("RGB",(W,H),(11,19,21))
    def map_shot(t,opening):
        j=(372+31*t) if opening else (403+14*t)
        base=headings(j).as_matrix()
        camera=np.eye(4)
        camera[:3,3]=positions(j)+base@np.array([.20,-.44,-.15])
        camera[:3,:3]=base@Rotation.from_euler("yx",[25+7*t if opening else 32+2*t,-3],degrees=True).as_matrix()
        col,_,_=raster(*surfaces,tensor(np.linalg.inv(camera))[None],k,W,H,packed=False,near_plane=.15,far_plane=65.)
        im=Image.fromarray((col[0].clamp(0,1)*255).round().byte().cpu().numpy())
        im=Image.composite(dark,im,grad)
        d=ImageDraw.Draw(im)
        d.rectangle((85,82,129,87),fill=MINT)
        label(d,(85,108),"离线优化地图   /   自由视角",CN)
        if opening:
            label(d,(80,597),"小车走过的地方",HERO)
            label(d,(86,714),"旧厂房空间回看",CN)
        else:
            label(d,(83,650),"回到木卷筒旁",TITLE)
        label(d,(86,805),"旧厂房仿真   ·   地图优化 47 分 46 秒",SMALL)
        if not opening:
            label(d,(86,850),"CMU AirLab  ·  TartanGround / AbandonedFactory2  ·  CC BY 4.0",font("bahnschrift.ttf",19))
        return im

    live=json.loads((report/"follow-trace.json").read_bytes())["rows"]
    live_stats=json.loads((report/"metrics.json").read_bytes())
    assert all(r["verified"] for r in live)
    live_times=[r["seen"]-live[0]["seen"] for r in live]
    net=json.loads((report/"network-10mbps.json").read_bytes())
    rows=net["rows"];net_times=[r["preview"]-rows[0]["preview"] for r in rows]
    recording=cv2.VideoCapture(str(report/"delayed-review.mp4"))
    assert recording.isOpened() and recording.get(cv2.CAP_PROP_FPS)==20
    exe=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    dest=out/"factory-briefing.mp4"
    clips=[("map",112),("live",112),("history",130),("end",71)]
    with encoder(exe,dest,W,H,FPS) as stream:
        for kind,length in clips:
            prev=None
            for f in range(length):
                if kind in ("map","end"):
                    im=map_shot(f/(length-1),kind=="map")
                elif kind=="live":
                    t=2.4+f/FPS
                    j=bisect_right(live_times,t)-1
                    if j!=prev:
                        with Image.open(raw/"meeting-live01"/f"{j:03}.png") as source:
                            im=panel(source,"探索中跟车",f"{live_stats['p50_ms']:.0f}","ms",
                                "新观测首次显示 · 中位延迟","六向 RGB-D + STTN  ·  本机仿真回放",
                                poses,live[j]["pose"])
                        prev=j
                else:
                    frame=int((3.82+f/FPS)*20)
                    if frame!=prev:
                        recording.set(cv2.CAP_PROP_POS_FRAMES,frame);ok,rgb=recording.read()
                        if not ok:raise RuntimeError("Missing recorded desktop frame")
                        src=Image.fromarray(cv2.cvtColor(rgb[58:562,14:518],cv2.COLOR_BGR2RGB))
                        row=rows[bisect_right(net_times,frame/20)-1]
                        title="回看刚走过的位置" if row["history"] else "查看最新地图"
                        im=panel(src,title,f"{net['capture_to_preview_s']['p50']:.2f}","s",
                            "车端采集到地图可见 · 中位延迟","模拟单程延迟 2 秒  ·  带宽 10 Mbps",
                            poses,row["frame"],row["history"])
                        prev=frame
                if kind=="map" and f==55:im.save(out/"factory-cover.jpg",quality=94)
                stream.write(im.tobytes())
    recording.release()
    return dest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("report",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();print(produce(a.private.resolve(),a.report.resolve(),a.out.resolve()))
