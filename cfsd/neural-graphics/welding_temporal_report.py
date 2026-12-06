"""Compare only actual display releases with equal poses and equal exposure cutoffs."""
import argparse
import bisect
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from factory_map import frame,pixels
from welding_compare import encoder
from welding_online import metrics
from welding_mvsplat import sha


def edge_error(im,gt,valid):
    def edges(rgb):
        mono=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        return (cv2.Canny(cv2.GaussianBlur(mono,(3,3),0),45,100)>0)&valid
    pred,ref=edges(im),edges(gt)
    def unmatched(a,b):
        dist=cv2.distanceTransform((~b).astype(np.uint8),cv2.DIST_L2,5)
        return float((dist[a]>3).mean())
    return dict(spurious_edge_fraction=unmatched(pred,ref),missed_edge_fraction=unmatched(ref,pred))


def publish(private,out,anchor):
    w=private/"welding"
    t=w/"temporal/test01"
    old=w/"live-nvs/trial02"
    paths={"original":old/"follow","fill":t/"splat","surface":t/"depth","anchored":anchor/"anchored",
           "side-original":old/"side","side-surface":t/"side","side-anchored":anchor/"side-anchored"}
    out.mkdir(parents=True,exist_ok=True)
    tables={};stats={}
    for name,folder in paths.items():
        tr=json.loads((folder/"trace.json").read_bytes())
        rows=tr["rows"];old_style="seen_s" in rows[0]
        def timestamp(r,key):
            return r[key+"_s" if old_style else key]
        assert all(r["verified"] for r in rows)
        fresh=[r for r in rows if r["fresh"]]
        latency=[1000*(timestamp(r,"seen")-timestamp(r,"receipt")) for r in fresh]
        tables[name]={(r["pose"],r["source"][-1] if old_style else r["source"]):(j,r) for j,r in enumerate(rows)}
        assert all(a>=b for a,b in tables[name])
        stats[name]=dict(views=len(rows),updates=len(fresh),p50_ms=float(np.median(latency)),
            p95_ms=float(np.percentile(latency,95)),fps=(len(rows)-1)/(timestamp(rows[-1],"seen")-timestamp(rows[0],"seen")),
            peak_torch_bytes=tr["peak_allocated"])
        if not old_style:
            stats[name]["mean_generated_region"]=float(np.mean([r["hole_fraction"] for r in rows]))
            shutil.copyfile(folder/"trace.json",out/f"{name}-trace.json")
    labels={"fill":"MVSplat + 时序补洞","surface":"六向 RGB-D + 时序补洞","anchored":"MVSplat 深度校正 + 时序补洞"}
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",22)
    small=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",17)
    ffmpeg=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    def photo(name,key,suffix=""):
        j=tables[name][key][0]
        return Image.open(paths[name]/f"{j:03}{suffix}.png").convert("RGB")
    for name in labels:
        keys=sorted(tables[name].keys() & tables["original"].keys())
        assert len(keys)>20
        pose_ids=[key[0] for key in keys]
        nearblack=[];oldblack=[]; hashes=hashlib.sha256()
        for key in keys:
            left=tables["original"][key][1]["target"]
            assert np.array_equal(left,tables[name][key][1]["target"])
            hashes.update(np.asarray(left,dtype="<f8").tobytes())
        frames=pose_ids[-1]-pose_ids[0]+1
        path=out/f"{name}.mp4"
        with encoder(ffmpeg,path,1280,720,10) as stream:
            last=None
            for i in range(pose_ids[0],pose_ids[-1]+1):
                key=keys[bisect.bisect_right(pose_ids,i)-1]
                if last!=key:
                    before=photo("original",key);after=photo(name,key)
                    oldblack.append(float((np.asarray(before).max(2)<8).mean()))
                    nearblack.append(float((np.asarray(after).max(2)<8).mean()))
                    canvas=Image.new("RGB",(1280,720),(21,27,31));d=ImageDraw.Draw(canvas)
                    canvas.paste(before,(0,44));canvas.paste(after,(640,44))
                    d.text((12,5),"原版 MVSplat",font=font);d.text((652,5),labels[name],font=font)
                    d.text((12,690),f"同一车姿 {key[0]/10:.1f} s    最新观测 {key[1]/10:.1f} s",font=small)
                    d.text((652,690),"橙色小车为位姿示意   ·   CMU TartanGround   ·   CC BY 4.0",font=small)
                    if key==(120,115):
                        canvas.save(out/f"{name}.jpg",quality=96)
                        if name=="surface":
                            mask=np.array(photo(name,key,"-mask"))[:,:,0]>0
                            color=np.asarray(after).copy()
                            color[mask]=(.5*color[mask]+.5*np.array([240,0,170])).astype("uint8")
                            Image.fromarray(color).save(out/"generated-area.png")
                    buf=canvas.tobytes();last=key
                stream.write(buf)
        stats[name].update(matched=len(keys),video_frames=frames,matched_camera_sha256=hashes.hexdigest(),
                           original_nearblack=float(np.mean(oldblack)),new_nearblack=float(np.mean(nearblack)),video_sha256=sha(path))
    gt=np.array(Image.open(out.parent/"sensor.png"))
    with zipfile.ZipFile(w/"raw/depth_rcam_right.zip") as z:
        dep=pixels(frame({"depth_rcam_right":z},"depth","rcam_right",120)).view("<f4").reshape(640,640)
    valid=(dep>.2)&(dep<32)&np.isfinite(dep)
    photos=[("留出相机",gt)];key=(120,115)
    for name in ("side-original","side-anchored","side-surface"):
        if key not in tables[name]:
            continue
        im=np.array(photo(name,key))
        stats[name]["holdout120"]={**metrics(im,gt,valid),**edge_error(im,gt,valid)}
        if name!="side-original":
            base=np.array(photo(name,key,"-raw"))
            stats[name]["before_STTN"]=metrics(base,gt,valid)
            mask=np.array(photo(name,key,"-mask"))[:,:,0]>0
            assert np.array_equal(base[~mask],im[~mask])
        photos.append(({"side-original":"原版","side-anchored":"深度校正 MVSplat","side-surface":"实测表面 + STTN"}[name],im))
    sheet=Image.new("RGB",(len(photos)*320,358),(21,27,31))
    for j,(label,im) in enumerate(photos):
        sheet.paste(Image.fromarray(im).resize((320,320),Image.Resampling.LANCZOS),(j*320,38))
        ImageDraw.Draw(sheet).text((j*320+6,2),label,font=font)
    sheet.save(out/"holdout.jpg",quality=96)
    prior=json.loads((out.parent/"full/scores.json").read_bytes())
    for filename in ("map.spz","static.npz"):
        assert sha(w/"full/train30000"/filename)==prior["files"][filename]
    (out/"metrics.json").write_bytes((json.dumps(stats,indent=2)+"\n").encode())
    print(json.dumps(stats,indent=1))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("private","out","anchor"):
        p.add_argument(n,type=Path)
    a=p.parse_args()
    publish(a.private.resolve(),a.out.resolve(),a.anchor.resolve())
