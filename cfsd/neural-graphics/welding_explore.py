"""Replay CarWelding at 1x, persist observed surfaces, and inspect them during exploration."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import queue
import threading
import time

import cv2
import numpy as np
import torch
from welding_temporal import setup
from welding_archive import Archive,Reader
from welding_explore_ui import Window,Recorder,camera,SIDE
from welding_mvsplat import RoverMarker,follow,rasterizer,sha


def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding="utf-8")


def historical(reader,win):
    ids=[e["frame"] for e in reader.entries]
    idx=max(0,bisect_right(ids,win.selected)-1)
    base=np.array(reader.entries[idx]["pose"])
    pose=camera(base,win.yaw,win.pitch,win.radius,win.pan)
    return ids[idx],reader.draw(idx,pose,SIDE)


def motion(win,kind,x,y,**extra):
    win.c.event_generate(kind,x=int(x),y=int(y),**extra)


def gestures(win):
    # Use exactly the bindings available to a user dragging the timeline and viewport.
    return iter([
        (100,"<Button-1>",win.tx(100),604,{}),(101,"<ButtonRelease-1>",win.tx(100),604,{}),
        (109,"<Button-1>",770,597,{}),(110,"<ButtonRelease-1>",770,597,{}),
        (139,"<Button-1>",win.tx(135),604,{}),(142,"<B1-Motion>",win.tx(126),604,{}),
        (146,"<B1-Motion>",win.tx(116),604,{}),(149,"<B1-Motion>",win.tx(105),604,{}),
        (150,"<ButtonRelease-1>",win.tx(105),604,{}),(151,"<Button-1>",255,260,{}),
        (154,"<B1-Motion>",285,250,{}),(157,"<B1-Motion>",309,237,{}),
        (161,"<B1-Motion>",340,245,{}),(162,"<ButtonRelease-1>",340,245,{}),
        (165,"<MouseWheel>",250,250,{"delta":120}),(168,"<Button-3>",252,250,{}),
        (172,"<B3-Motion>",284,246,{}),(173,"<ButtonRelease-3>",284,246,{}),
        (185,"<Button-1>",770,597,{}),(186,"<ButtonRelease-1>",770,597,{})])


def warm(scene,poses,keys):
    grey=cv2.imencode(".png",np.full((640,640,3),127,np.uint8))[1].tobytes()
    depth=cv2.imencode(".png",np.full((640,640),4,np.float32).view("uint8").reshape(640,640,4))[1].tobytes()
    fake={k:(depth if k.startswith("depth_") else grey) for k in keys}
    scene.update([(90,0,fake),(95,0,fake)])
    for _ in range(3):scene.draw(follow(poses["lcam_front"][95]))
    scene.clouds.clear();scene.fill.history.clear()


def explore(private,out,demo):
    out.mkdir(parents=True,exist_ok=False)
    cams,poses,packets,scene=setup(private,"depth","follow")
    front=poses["lcam_front"]
    warm(scene,poses,packets[90])
    marker=RoverMarker()
    archive=Archive(out/"map",private)
    reader=Reader(archive.path,scene.raster)
    win=Window(90,210)
    replay=queue.Queue()
    stop=threading.Event()
    rec=Recorder() if demo else None
    origin=time.perf_counter()+.18
    def producer():
        for i in range(90,211):
            if stop.wait(max(0,origin+(i-90)/10-time.perf_counter())):return
            replay.put((i,time.perf_counter(),packets.get(i)))
    source=threading.Thread(target=producer)
    source.start()
    poses_seen={};published={};rows=[]
    commands=gestures(win) if demo else iter(())
    cmd=next(commands,None)
    i=89
    try:
        while not win.closed:
            win.root.update()
            batch=[]
            try:
                batch.append(replay.get(timeout=.012))
                while not replay.empty():batch.append(replay.get_nowait())
            except queue.Empty:pass
            if not batch and (not win.dirty or not reader.entries):continue
            fresh=False
            for i,arrived,payload in batch:
                poses_seen[i]=arrived-origin
                if payload is None:continue
                cloud=scene.depth_cloud(i,payload)
                scene.clouds.append((i,cloud))
                published[i]=archive.append(i,front[i],cloud)-origin
                fresh=True
            if fresh:
                reader.refresh()
                win.limit=reader.entries[-1]["frame"]
                latest=np.array(reader.entries[-1]["pose"])
                preview=reader.draw(-1,camera(latest,.15,.38,1.9,[0,0,0]),224)
            if not reader.entries:continue
            if batch:
                target=follow(front[i])
                _,fixed,_=scene.draw(target)
                live=marker.draw(scene.raster,fixed,front[i],target)
            while cmd and i>=cmd[0]:
                _,kind,x,y,extra=cmd
                motion(win,kind,x,y,**extra)
                cmd=next(commands,None)
            hist,main=historical(reader,win) if win.mode=="history" else (None,live)
            seen=win.draw(main,live,preview,i,len(reader.entries),reader.count,len(rows)+1,hist,verify=demo)
            win.dirty=False
            rows.append(dict(pose=i,map=win.limit,main_history=hist,mode=win.mode,
                seen=seen-origin if seen else None,yaw=win.yaw,pitch=win.pitch,radius=win.radius,
                displacement_m=float(np.linalg.norm(front[i,:3,3]-front[hist,:3,3])) if hist else None))
            if rec:rec.capture(seen,win.desktop)
            if demo and i==210:break
        if demo and rec:
            exe=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
            media=rec.finish(exe,out/"exploration.mp4")
            for goal,name in ((170,"history"),(197,"live")):
                row=min((r for r in rows if r["seen"] is not None),key=lambda r:abs(r["pose"]-goal))
                _,jpg=min(rec.frames,key=lambda p:abs(p[0]-origin-row["seen"]-.04))
                (out/(name+".jpg")).write_bytes(jpg.tobytes())
        else:media=None
    finally:
        stop.set();source.join()
        win.root.destroy()
        write(out/"trace.json",dict(cameras=cams,passage=poses_seen,published=published,rows=rows,
              actions=[dict(a,time=a["time"]-origin) for a in win.actions]))
    visible=[r for r in rows if r["seen"] is not None]
    def collect(ids,table):
        values=[]
        for i in ids:
            k=next((j for j in table if j>=i),None)
            if k is not None:values.append((table[k]-poses_seen[i])*1000)
        return dict(n=len(values),p50_ms=float(np.median(values)),p95_ms=float(np.percentile(values,95)),
                    max_ms=float(max(values))) if values else dict(n=0)
    shown={}
    for r in visible:shown.setdefault(r["map"],r["seen"])
    probe=next((r for r in visible if r["main_history"]==100),None)
    metrics=dict(poses=len(poses_seen),chunks=len(published),surfels=reader.count,
        archive_bytes=sum(p.stat().st_size for p in archive.path.iterdir()),index_sha256=sha(archive.path/"index.json"),
        desktop_frames=len(visible),attempted_frames=len(rows),capture=media,
        observation_to_disk=collect(published,published),observation_to_screen=collect(published,shown),
        passage_to_disk=collect(poses_seen,published),passage_to_screen=collect(poses_seen,shown),
        frame100_main_ms=(probe["seen"]-poses_seen[100])*1000 if probe else None,
        peak_allocated_bytes=torch.cuda.max_memory_allocated())
    write(out/"metrics.json",metrics)
    print(json.dumps(metrics),flush=True)


def reopen(private,folder,check):
    reader=Reader(folder,rasterizer(private))
    reader.refresh()
    if not reader.entries:raise ValueError("No saved observations yet")
    first,last=reader.entries[0]["frame"],reader.entries[-1]["frame"]
    name=json.loads((folder/"index.json").read_bytes())["scene"]
    win=Window(first,max(last,first+1),offline=True,title="旧厂房" if name.startswith("AbandonedFactory2/") else "焊装厂")
    win.limit=win.selected=last
    pose=np.array(reader.entries[-1]["pose"])
    thumb=reader.draw(-1,follow(pose),224)
    seq=0;checks=[]
    try:
        while not win.closed:
            win.root.update()
            if win.dirty:
                hist,im=historical(reader,win)
                seen=win.draw(im,thumb,thumb,last,len(reader.entries),reader.count,seq+1,hist,verify=check)
                checks.append((hist,seen is not None,float(im.mean())))
                seq+=1;win.dirty=False
                if check:
                    if seq==1:motion(win,"<Button-1>",win.tx(first),604)
                    elif seq==2:
                        motion(win,"<Button-1>",250,250);motion(win,"<B1-Motion>",309,233)
                    else:break
            time.sleep(.012)
    finally:win.root.destroy()
    if check:
        assert all(v[1] for v in checks) and checks[0][0]==last and checks[1][0]==first and checks[1][2]!=checks[2][2],checks
        print("verified reopen",checks,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("output",type=Path)
    modes=p.add_mutually_exclusive_group()
    for flag in ("--demo","--open","--open-check"):modes.add_argument(flag,action="store_true")
    a=p.parse_args()
    with torch.inference_mode():
        if a.open or a.open_check:reopen(a.private.resolve(),a.output.resolve(),a.open_check)
        else:explore(a.private.resolve(),a.output.resolve(),a.demo)
