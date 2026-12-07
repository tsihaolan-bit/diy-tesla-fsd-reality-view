"""Timed six-camera sender and map receiver, using real loopback TCP with emulated link deadlines."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
import queue
import socket
import struct
import time
import zipfile

import cv2
import numpy as np
from scipy.spatial.transform import Rotation
import torch

from factory_map import CAM,K,frame,pixels
from welding_archive import Archive,Reader
from welding_explore import historical,motion
from welding_explore_ui import Window,Recorder,camera
from welding_mvsplat import rasterizer,tensor,follow
from welding_temporal import factory_poses


CAMS=CAM[:6]
IDS=list(range(340,481,5))
CLOCK=time.perf_counter


def capture_vehicle(private,origin,outbox,stride):
    poses=factory_poses(private)
    with ExitStack() as stack:
        archives={k:stack.enter_context(zipfile.ZipFile(private/"factory/raw"/(k+".zip")))
                  for cam in CAMS for k in ("image_"+cam,"depth_"+cam)}
        for idx in IDS:
            time.sleep(max(0,origin+(idx-IDS[0])/10-CLOCK()))
            stamp=CLOCK()
            raw_bytes=0
            body=io.BytesIO()
            with zipfile.ZipFile(body,"w",compression=zipfile.ZIP_STORED) as z:
                metadata=dict(frame=idx,capture=stamp-origin,stride=stride,K=K.tolist(),
                              poses={cam:poses[cam][idx].tolist() for cam in CAMS})
                z.writestr("camera.json",json.dumps(metadata,separators=(",",":")))
                for cam in CAMS:
                    pic=frame(archives,"image",cam,idx)
                    dep=frame(archives,"depth",cam,idx)
                    raw_bytes+=len(pic)+len(dep)
                    bgr=pixels(pic)[::stride,::stride]
                    depth=pixels(dep).view("<f4").reshape(640,640)[::stride,::stride]
                    mm=np.where((depth>.2)&(depth<32),depth*1000,0).round().astype("uint16")
                    for name,image,params in ((cam+".jpg",bgr,[cv2.IMWRITE_JPEG_QUALITY,88]),
                                              (cam+".png",mm,[cv2.IMWRITE_PNG_COMPRESSION,3])):
                        ok,encoded=cv2.imencode(name[-4:],image,params)
                        if not ok:raise RuntimeError(name)
                        z.writestr(name,encoded.tobytes())
            data=body.getvalue()
            packet=struct.pack("!I",len(data))+hashlib.sha256(data).digest()+data
            outbox.put((idx,packet,raw_bytes,CLOCK()-origin))
    outbox.put(None)


def link(sock,origin,outbox,delay,mbps):
    free=0.;stats=[]
    with sock:
        while True:
            item=outbox.get(timeout=90)
            if item is None:break
            idx,wire,raw,ready=item
            begin=max(free,ready)
            free=begin+len(wire)*8/(mbps*1e6)
            # Pipelined one-way propagation. No additional round trip per exposure.
            time.sleep(max(0,origin+free+delay-CLOCK()))
            sock.sendall(wire)
            stats.append(dict(frame=idx,encoded=ready,queue_s=begin-ready,wire=len(wire),raw_png=raw))
    return stats


def receive(sock,origin,inbox):
    with sock,sock.makefile("rb") as stream:
        while True:
            header=stream.read(36)
            if not header:break
            if len(header)!=36:raise ValueError("truncated header")
            size=struct.unpack("!I",header[:4])[0]
            if not 0<size<4_000_000:raise ValueError("invalid RGB-D packet length")
            data=stream.read(size)
            received=CLOCK()-origin
            if len(data)!=size or hashlib.sha256(data).digest()!=header[4:]:
                raise ValueError("incomplete or corrupt RGB-D packet")
            inbox.put((data,received))


def reconstruct(data):
    blocks=[]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        meta=json.loads(z.read("camera.json"))
        for cam in CAMS:
            pose=np.array(meta["poses"][cam])
            k=np.array(meta["K"])
            rgb=cv2.cvtColor(cv2.imdecode(np.frombuffer(z.read(cam+".jpg"),np.uint8),cv2.IMREAD_COLOR),cv2.COLOR_BGR2RGB)
            depth=cv2.imdecode(np.frombuffer(z.read(cam+".png"),np.uint8),cv2.IMREAD_UNCHANGED)
            v,u=np.nonzero(depth)
            d=depth[v,u].astype("float32")*.001
            xyz=np.stack(((u*meta["stride"]-k[0,2])/k[0,0]*d,
                          (v*meta["stride"]-k[1,2])/k[1,1]*d,d),axis=1)
            xyz=tensor(xyz)@tensor(pose[:3,:3]).T+tensor(pose[:3,3])
            quat=tensor(Rotation.from_matrix(pose[:3,:3]).as_quat()[[3,0,1,2]]).expand(len(d),4)
            radius=tensor(d)*(.78*meta["stride"]/k[0,0])
            blocks.append((xyz,quat,torch.stack((radius,radius,.15*radius),1),
                           torch.full_like(radius,.98),tensor(rgb[v,u])/255))
            if cam=="lcam_front":front_image=rgb
    return meta,tuple(torch.cat(parts) for parts in zip(*blocks)),front_image


def percentiles(values):
    return dict(zip(("p50","p95","max"),map(float,np.percentile(values,[50,95,100]))))


@torch.inference_mode()
def bench(private,out,delay,mbps,record,stride):
    archive=Archive(out/"map",private,"AbandonedFactory2/Data_diff/P1000")
    reader=Reader(archive.path,rasterizer(private))
    win=Window(IDS[0],IDS[-1],title="旧厂房")
    rec=Recorder() if record else None
    inbox=queue.Queue();outbox=queue.Queue()
    with socket.socket() as server:
        server.bind(("127.0.0.1",0));server.listen(1)
        tx=socket.create_connection(server.getsockname(),timeout=90)
        rx,_=server.accept()
    origin=CLOCK()+.15
    rows=[]
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            producer=pool.submit(capture_vehicle,private,origin,outbox,stride)
            sender=pool.submit(link,tx,origin,outbox,delay,mbps)
            receiver=pool.submit(receive,rx,origin,inbox)
            while len(rows)<len(IDS):
                win.root.update()
                for job in (producer,sender,receiver):
                    if job.done():job.result()
                try:data,arrival=inbox.get(timeout=.02)
                except queue.Empty:
                    if receiver.done():raise RuntimeError("link closed before all observations")
                    continue
                meta,cloud,rgb=reconstruct(data)
                idx=meta["frame"];assert idx==IDS[len(rows)]
                pose=np.array(meta["poses"]["lcam_front"])
                committed=archive.append(idx,pose,cloud)-origin
                reader.refresh()
                win.limit=idx
                pre=reader.draw(-1,camera(pose,.15,.38,1.9,[0,0,0]),224)
                if idx==390:
                    motion(win,"<Button-1>",win.tx(355),604)
                    motion(win,"<ButtonRelease-1>",win.tx(355),604)
                if idx in (395,400,405):
                    motion(win,"<Button-1>",245,250);motion(win,"<B1-Motion>",270,244)
                    motion(win,"<ButtonRelease-1>",270,244)
                if idx==435:motion(win,"<Button-1>",770,597)
                hist,main=historical(reader,win) if win.mode=="history" else (None,reader.draw(-1,follow(pose),504))
                for retry in range(12):
                    age=CLOCK()-origin-meta["capture"]
                    stamp=win.draw(main,rgb,pre,idx,len(reader.entries),reader.count,len(rows)+1,hist,
                                   age_label=f"最新观测距今 {age:.2f} 秒")
                    if stamp:break
                    win.root.update()
                    time.sleep(.05)
                if not stamp:raise RuntimeError("Map image not confirmed on desktop")
                if rec:rec.capture(stamp,win.desktop)
                rows.append(dict(frame=idx,capture=meta["capture"],received=arrival,committed=committed,
                                 preview=stamp-origin,history=hist,yaw=win.yaw,points=reader.count,
                                 verification_retries=retry))
            producer.result();wire=sender.result();receiver.result()
        if rec:
            exe=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
            rec.finish(exe,out/"delayed-review.mp4")
    finally:win.root.destroy()
    assert len(wire)==len(rows)
    for r,w in zip(rows,wire):
        assert r["frame"]==w["frame"]
        r.update(w)
    index=(archive.path/"index.json").read_bytes()
    summary=dict(one_way_s=delay,mbps=mbps,stride=stride,packets=len(rows),points=reader.count,
                 content_sha256=hashlib.sha256(index).hexdigest(),rows=rows,
                 wire_sustained_mbps=sum(r["wire"] for r in rows)*8/(.5*len(rows)*1e6),
                 raw_png_mbps=sum(r["raw_png"] for r in rows)*8/(.5*len(rows)*1e6),
                 encode_s=percentiles([r["encoded"]-r["capture"] for r in rows]),
                 capture_to_receiver_s=percentiles([r["received"]-r["capture"] for r in rows]),
                 receiver_to_map_readable_s=percentiles([r["committed"]-r["received"] for r in rows]),
                 receiver_to_preview_s=percentiles([r["preview"]-r["received"] for r in rows]),
                 capture_to_preview_s=percentiles([r["preview"]-r["capture"] for r in rows]),
                 final_age_s=rows[-1]["preview"]-rows[-1]["capture"])
    (out/"measurements.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!="rows"}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--delay",type=float,required=True);p.add_argument("--mbps",type=float,required=True)
    p.add_argument("--record",action="store_true")
    p.add_argument("--stride",type=int,choices=(3,5),default=3)
    a=p.parse_args()
    if a.delay<0 or a.mbps<=0:p.error("invalid link profile")
    bench(a.private.resolve(),a.out.resolve(),a.delay,a.mbps,a.record,a.stride)
