"""Measure the published same-map native/SR video and locate a shared contour in exposure time."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image,ImageDraw
from film import REGIONS,red_count
from sequence import digest

MOVIE="211a227b27784a3c2dcdb0661e78e561f905ca96fd72c8913a66f203d4bb5efd"


def run(movie,clock,out,ffmpeg="ffmpeg"):
    if digest(movie)!=MOVIE:
        raise ValueError("expected F's published trained Native/SR A/B")
    times=[]
    for line in clock.read_text().splitlines():
        h,m,s=line.split()[1].split(":")
        times.append(int((Decimal(h)*3600+Decimal(m)*60+Decimal(s))*10**9))
    if len(times)!=51 or any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError("expected 51 ordered KITTI exposures")
    data=subprocess.check_output([ffmpeg,"-v","error","-i",movie,"-f","rawvideo","-pix_fmt","rgb24","-"])
    images=np.frombuffer(data,np.uint8).reshape((-1,768,2560,3))
    if len(images)!=29:
        raise ValueError("expected 29 recorded frames")
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    for i,frame in enumerate(images):
        tick=61+i
        exposure=min(range(51),key=lambda j:abs(30*(times[j]-times[0])-tick*10**9))
        result={}
        for panel,mode in enumerate(("native","srq")):
            image=frame[48:,panel*1280:(panel+1)*1280].astype(np.int16)
            result[mode]={k:red_count(image[y:y1,x:x1]) for k,(x,y,x1,y1) in REGIONS.items()}
        records.append({"frame":i,"time":tick/30,"nearestCAM02":exposure,"redPixels":result})
        if tick==75:
            # Display the two output regions with their surrounding context, using integer enlargement.
            board=Image.new("RGB",(1040,380),(29,31,34))
            labels=ImageDraw.Draw(board)
            for j,label in enumerate(("Native","SR Quality")):
                panel=Image.fromarray(frame[48:,j*1280:(j+1)*1280])
                draw=ImageDraw.Draw(panel)
                for x,y,x1,y1 in REGIONS.values():
                    draw.rectangle((x-2,y-2,x1+1,y1+1),outline=(255,221,105),width=1)
                crop=panel.crop((870,112,1130,284)).resize((520,344),Image.Resampling.NEAREST)
                board.paste(crop,(j*520,36))
                labels.text((j*520+8,10),f"F baseline | {label} | 2.500 s | exposure {exposure:02}",fill="white")
            board.save(out/"native-sr-2p500.png")
    evidence={"source":"F c35dbffa3a28e55ce5663989fd30a459c32f46ab","videoSHA256":MOVIE,
              "clockSHA256":digest(clock),"pixelRule":"R >=85, R-G >=30, R-B >=25",
              "viewportROIs":REGIONS,"rows":records,"snapshotSHA256":digest(out/"native-sr-2p500.png")}
    (out/"baseline.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(records[14]))
    return evidence


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("movie","clock","out"): p.add_argument(name,type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    args=p.parse_args()
    run(args.movie,args.clock,args.out,args.ffmpeg)
