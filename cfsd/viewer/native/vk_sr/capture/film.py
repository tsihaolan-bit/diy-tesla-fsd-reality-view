"""Encode F's matched timestamps at source speed. Report layer and temporal interventions separately."""
import itertools
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sequence import digest

# The two red contour bands visible in F's 2.500s full-RT native panel.
# Coordinates are relative to one 1280x720 viewport, excluding the 48-pixel title.
REGIONS={"upper":[955,150,1065,198],"lower":[955,218,1065,265]}


def rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.int16)


def red_count(image):
    r,g,b=image.transpose(2,0,1)
    return int(((r>=85)&(r-g>=30)&(r-b>=25)).sum())


def render_movie(root, first, count, ffmpeg):
    rows=json.loads((root/"frames.json").read_bytes())
    if first<0 or count<2 or first+count>len(rows):
        raise ValueError("capture window outside rendered sequence")
    video=root/"trained-native-srq-1x.mp4"
    partial=video.with_suffix(".partial.mp4")
    font_path=Path("C:/Windows/Fonts/arial.ttf")
    font=ImageFont.truetype(str(font_path),24) if font_path.is_file() else ImageFont.load_default()
    cmd=[str(ffmpeg),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","2560x768",
         "-r","30","-i","-","-an","-c:v","libx264","-crf","17","-preset","fast",
         "-pix_fmt","yuv420p","-movflags","+faststart",str(partial)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        try:
            for i in range(first,first+count):
                t=rows[i]["time"]
                if abs(t-rows[first]["time"]-(i-first)/30)>1.1e-6:
                    raise ValueError("capture is not on the original 30 Hz clock")
                frame=Image.new("RGB",(2560,768),(29,31,34))
                labels=ImageDraw.Draw(frame)
                for panel,mode in enumerate(("native","srq")):
                    with Image.open(root/mode/f"f{i:03}_main.png") as im:
                        frame.paste(im.convert("RGB"),(panel*1280,48))
                    labels.text((panel*1280+15,9),f"{mode.upper()}  |  1x  |  t = {t:.3f} s",font=font)
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("ffmpeg failed")
    partial.rename(video)
    print(video, digest(video), flush=True)
    return video


def candidate_boxes(binding,region):
    camera=binding["camera"]
    eye=np.array(camera["eye"])
    forward=np.asarray(camera["ctr"],dtype=float)-eye
    forward/=np.linalg.norm(forward)
    right=np.cross(forward,camera["up"])
    right/=np.linalg.norm(right)
    up=np.cross(right,forward)
    focal=360/math.tan(math.radians(camera["fov"])/2)
    matches=[]
    for tid,x,y,z,yaw,hx,hy,hz in binding["boxes"]:
        c,s=math.cos(yaw),math.sin(yaw)
        corners=[]
        for a,b,d in itertools.product((-hx,hx),(-hy,hy),(-hz,hz)):
            ray=np.array([x+c*a+s*d,y+b,z-s*a+c*d])-eye
            depth=ray@forward
            if depth>camera["clip"][0]:
                corners.append([640+focal*(ray@right)/depth,360-focal*(ray@up)/depth])
        if corners:
            x0,y0=np.min(corners,axis=0)
            x1,y1=np.max(corners,axis=0)
            if x0<region[2] and x1>region[0] and y0<region[3] and y1>region[1]:
                matches.append(tid)
    return matches


def diagnose(full, controls, first, count):
    rows=json.loads((full/"exposures.json").read_bytes())
    if (full/"exposures.json").read_bytes()!=(controls/"exposures.json").read_bytes():
        raise ValueError("control time, camera, vehicle or transform differs")
    regions=REGIONS if json.loads((full/"frames.json").read_bytes())[first]["view"]=="side" else {"road":[630,495,840,630]}
    full_log=json.loads((full/"receipt.json").read_bytes())["modes"]["srq"]
    cold_log=json.loads((controls/"receipt.json").read_bytes())["modes"]["cold"]
    if full_log["raySampleAndJitter"]!=cold_log["raySampleAndJitter"]:
        raise ValueError("Warm/cold input sampling differs; see the individual receipts")
    records=[]
    for i in range(first,first+count):
        files={mode:base/mode/f"f{i:03}_main.png"
               for base,modes in ((full,("native","srq")),(controls,("cold","static","current"))) for mode in modes}
        images={mode:rgb(path) for mode,path in files.items()}
        results={}
        for name,(x,y,x1,y1) in regions.items():
            roi={mode:image[y:y1,x:x1] for mode,image in images.items()}
            # Warm vs reset-every-frame Quality keeps input size, source sample and jitter identical.
            delta=np.abs(roi["srq"]-roi["cold"]).mean(axis=2)
            results[name]={"projectedCandidateIDs":candidate_boxes(rows[i],(x,y,x1,y1)),
                           "darkPixelsMaxRGB8":{mode:int((image.max(axis=2)<=8).sum()) for mode,image in roi.items()},
                           "redPixels":{mode:red_count(image) for mode,image in roi.items()},
                           "warmColdMeanAbsRGB":round(float(delta.mean()),3),
                           "warmColdPixelsAbove16":int((delta>16).sum())}
        records.append({"binding":rows[i],"regions":results,"imageSHA256":{m:digest(p) for m,p in files.items()}})
    (full/"attribution.json").write_text(json.dumps({"viewport":[1280,720],"regions":regions,"frames":records},
                                                  indent=2),encoding="utf-8")
