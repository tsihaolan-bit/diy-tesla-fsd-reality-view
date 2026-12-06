"""Encode recorded live pixels against the saved map at precisely the displayed poses."""
import argparse
import bisect
import hashlib
import json
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
from factory_map import frame,load_poses,pixels
from welding_compare import encoder
from welding_mvsplat import follow,rasterizer,render,RoverMarker,sha,static_data
from welding_online import metrics


def distribution(values):
    return dict(n=len(values),p50=float(np.median(values)),p95=float(np.percentile(values,95)),
                max=float(max(values)))


@torch.inference_mode()
def publish(private,trial,out):
    out.mkdir(exist_ok=True,parents=True)
    w=private/"welding"; base=w/"full/train30000"
    baseline=json.loads((out.parent/"full/scores.json").read_bytes())
    assert sha(base/"static.npz")==baseline["files"]["static.npz"]
    assert sha(base/"map.spz")==baseline["files"]["map.spz"]
    static=static_data(base/"static.npz"); raster=rasterizer(private); marker=RoverMarker()
    poses=load_poses(w/"raw")
    for p in poses.values():
        p[:,:3,3]-=baseline["map"]["origin"]
    exe=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",22)
    small=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",18)
    data=dict(map_sha256=baseline["files"]["map.spz"],checkpoint_sha256=sha(w/"live-nvs/re10k.ckpt"),
              dataset_revision=baseline["dataset_revision"],modes={})
    for mode in ("follow","side"):
        folder=trial/mode; trace=json.loads((folder/"trace.json").read_bytes()); rows=trace["rows"]
        if not all(r["verified"] for r in rows):
            raise RuntimeError("Desktop marker missing; inspect raw traces before encoding")
        assert all(max(r["source"])<=r["pose"] for r in rows)
        times=[r["seen_s"] for r in rows]
        fresh=[r for r in rows if r["fresh"]]
        first,final=times[0],times[-1]
        stages={}
        for key,a,b in (("queue_ms","receipt_s","start_s"),("decode_and_encoder_ms","start_s","encoded_s"),
                        ("render_copy_marker_ms","encoded_s","ready_s"),("paint_ms","ready_s","submit_s"),
                        ("desktop_confirmation_ms","submit_s","seen_s"),("receive_to_ready_ms","receipt_s","ready_s"),
                        ("receive_to_desktop_ms","receipt_s","seen_s")):
            stages[key]=distribution([(r[b]-r[a])*1000 for r in fresh])
        delta=np.diff(times)
        summary=dict(stages=stages,published=len(rows),updates=len(fresh),pose_fps=(len(rows)-1)/(final-first),
                     unique_update_hz=(len(fresh)-1)/(fresh[-1]["seen_s"]-fresh[0]["seen_s"]),
                     publisher_lateness_ms=distribution([(r["receipt_s"]-(r["source"][-1]-90)/10)*1000 for r in fresh]),
                     first_visible_after_start_s=first,desktop_interval_ms=distribution(delta*1000),
                     skipped_pose_ticks=trace["dropped_pose_ticks"],peak_torch_bytes=trace["peak_allocated"],
                     camera_sha256=hashlib.sha256(np.array([r["target"] for r in rows],dtype="<f8").tobytes()).hexdigest())
        closest=min(range(len(rows)),key=lambda n:abs(rows[n]["pose"]-120))
        path=out/f"{mode}-comparison.mp4"
        # Keep each observed frame until the next desktop release, including stalls.
        count=int(np.ceil((final-first+.1)*25))
        last=-1
        with encoder(exe,path,1280,720,25) as stream:
            for n in range(count):
                j=max(0,bisect.bisect_right(times,first+n/25)-1)
                if j!=last:
                    r=rows[j];i=r["pose"];front=poses["lcam_front"][i]
                    target=follow(front) if mode=="follow" else poses["rcam_right"][i]
                    assert np.array_equal(target,np.array(r["target"]))
                    left=Image.open(folder/f"{j:03}.png").convert("RGB")
                    right=render(raster,target,static=static)
                    if mode=="follow":
                        right=marker.draw(raster,right,front,target)
                    canvas=Image.new("RGB",(1280,720),(22,29,34));canvas.paste(left,(0,44))
                    canvas.paste(Image.fromarray(right),(640,44));d=ImageDraw.Draw(canvas)
                    d.text((14,5),"在线 MVSplat  ·  "+("跟车" if mode=="follow" else "右侧视角"),font=font)
                    d.text((654,5),"同机位  ·  已保存的 30,000 步地图",font=font)
                    d.text((14,689),f"车姿 {i/10:.1f} s     最新输入 {r['source'][-1]/10:.1f} s",font=small)
                    d.text((654,689),"CMU TartanGround / CarWelding  ·  CC BY 4.0"+("  ·  橙色小车为位姿示意" if mode=="follow" else ""),font=small)
                    if j==closest:
                        canvas.save(out/f"{mode}-sample.jpg",quality=95)
                    if mode=="side" and i==120:
                        fixed=np.array(Image.open(out.parent/"full/final.png"))
                        assert np.abs(right.astype(int)-fixed).max()<=1
                        with zipfile.ZipFile(w/"raw/depth_rcam_right.zip") as z:
                            dep=pixels(frame({"depth_rcam_right":z},"depth","rcam_right",120)).view("<f4").reshape(640,640)
                        gt=np.array(Image.open(out.parent/"sensor.png"))
                        valid=(dep>.2)&(dep<32)&np.isfinite(dep)
                        summary["independent_frame120"]=dict(source=r["source"],live=metrics(np.array(left),gt,valid),
                                                             static=metrics(right,gt,valid))
                    payload=canvas.tobytes(); last=j
                stream.write(payload)
        summary.update(video_frames=count,sha256=sha(path))
        data["modes"][mode]=summary
        (out/f"{mode}-trace.json").write_bytes((folder/"trace.json").read_bytes())
    (out/"measurements.json").write_bytes((json.dumps(data,indent=2)+"\n").encode())
    print(json.dumps(data["modes"],indent=1))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("private","trial","out"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    publish(a.private.resolve(),a.trial.resolve(),a.out.resolve())
