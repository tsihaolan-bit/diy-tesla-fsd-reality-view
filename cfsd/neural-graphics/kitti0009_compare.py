"""Package matching rendered frames once all KITTI object layers are resident."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image,ImageDraw,ImageFont
from kitti0009_srq import sha


def compare(root,ffmpeg):
    receipt=json.loads((root/"receipt.json").read_bytes())
    rows=json.loads((root/"frames.json").read_bytes())
    groups=("native","linear","srq")
    sizes={}
    first=0
    for group in groups:
        log=(root/group/"renderer.log").read_bytes().decode("utf-8","replace")
        # Discard loading and leave six full renders for stable history after last asset.
        index=-1; last=-1; uploads=0
        for line in log.splitlines():
            match=re.search(r"parser:.*--srStep (-?\d+)",line)
            if match:index=int(match[1])
            if "Start loading file " in line:last=index;uploads+=1
        if uploads!=1+receipt["object_layers"]:raise RuntimeError(f"{group}: unexpected number of asset loads: {uploads}")
        first=max(first,last+8)
        if group!="native":
            match=re.search(r"Created NGX SuperSampling Quality (\d+x\d+) -> (\d+x\d+)",log)
            if not match:raise ValueError("Missing optimal dimensions")
            sizes[group]=match.groups()
    if first>=len(rows)-3:raise ValueError("Too little motion after scene upload")
    metrics={}
    for name in groups:
        times=[ms for i,ms in receipt["modes"][name]["gpu_samples"] if i>=first]
        metrics[name]={"n":len(times),"mean_ms":float(np.mean(times)),
                       "p50_ms":float(np.median(times)),"p95_ms":float(np.percentile(times,95))}
    w,h=1280,720
    band=48
    frame_count=len(rows)-first
    dst=root/"KITTI-0009-SRQ.mp4"
    command=[str(ffmpeg),"-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{3*w}x{h+band}",
             "-r","15","-i","-","-an","-c:v","libx264","-preset","fast","-crf","17","-pix_fmt","yuv420p","-movflags","+faststart",str(dst)]
    labels=("Native 1280 x 720","Bilinear 853 x 480 to 720p","DLSS SR Quality 853 x 480 to 720p")
    font=ImageFont.load_default(size=24)
    with subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
        for i in range(first,len(rows)):
            board=Image.new("RGB",(3*w,h+band),(24,26,30))
            draw=ImageDraw.Draw(board)
            for col,(name,label) in enumerate(zip(groups,labels)):
                with Image.open(root/name/f"f{i:03}_main.png") as im:board.paste(im.convert("RGB"),(col*w,band))
                draw.text((col*w+15,9),label,fill="white",font=font)
                draw.text(((col+1)*w-154,9),f'{rows[i]["time"]:.3f} s',fill="white",font=font)
            if i==first+frame_count//2:
                board.save(root/"compare.png")
                board.resize((1536,round((h+band)*.4)),Image.Resampling.LANCZOS).save(root/"preview.jpg",quality=93)
            encoder.stdin.write(board.tobytes())
        encoder.stdin.close()
        if encoder.wait():raise RuntimeError("Video encoding failed")
    result={"map":receipt["map"],"project":receipt["project"],"trajectory":receipt["trajectory"],"exe":receipt["exe"],
            "guide_sizes":sizes,"first":first,"frames":frame_count,"source_hz":30,"playback_hz":15,
            "start_time":rows[first]["time"],"end_time":rows[-1]["time"],"gpu":metrics,
            "hashes":{p.name:sha(p) for p in (root/"receipt.json",root/"frames.json",root/"compare.png",dst)}}
    (root/"summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path);parser.add_argument("ffmpeg",type=Path)
    args=parser.parse_args();compare(args.root.resolve(),args.ffmpeg.resolve())
