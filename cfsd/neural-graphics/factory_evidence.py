"""Summarize collected receipts and make a 1:1 edge crop from the three Vulkan runs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from PIL import Image,ImageDraw,ImageFont


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def summarize(private, report, stage, mode):
    work=private/"factory"
    names=["baseline/native",stage+"/native",stage+"/srq"]
    captures={name:read(work/name/"receipt.json") for name in names}
    assert len({r["camera_sha256"] for r in captures.values()})==1
    assert captures[names[1]]["map_sha256"]==captures[names[2]]["map_sha256"]
    for name, receipt in captures.items():
        log=(work/name/"renderer.log").read_text(encoding="utf8",errors="replace")
        samples=re.findall(r"CFSD_GPU step=(\d+) ms=([0-9.]+)",log)
        receipt["timestamp_samples"]=len(samples)
        receipt["distinct_timed_steps"]=len({int(step) for step,_ in samples})
    device=[float(r[1]) for r in csv.reader((work/"gpu.csv").read_text().splitlines()) if len(r)>=5]
    sr_log=(work/stage/"srq/renderer.log").read_text(encoding="utf8",errors="replace")
    sizes=re.findall(r"Created NGX SuperSampling Quality (\d+x\d+) -> (\d+x\d+)",sr_log)
    assert any(out=="1920x1080" for _,out in sizes) and "evaluation succeeded" in sr_log
    sr_input=next(size for size,out in sizes if out=="1920x1080")
    chart=Image.new("RGB",(1320,604),(25,32,37));draw=ImageDraw.Draw(chart)
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",20)
    for index,(name,title) in enumerate(zip(names,["融合 · 原生","训练 · 原生","训练 · DLSS Quality"])):
        x=index*440
        draw.text((x+10,6),title,font=font)
        for j,(n,rect,label) in enumerate([(100,(1120,200,1560,436),"4.00 s  木卷筒与立柱"),(320,(1090,130,1530,366),"12.80 s  窗墙")]):
            y=40+280*j
            with Image.open(work/name/f"f{n:03}_main.png") as im:
                chart.paste(im.crop(rect).convert("RGB"),(x,y))
            draw.text((x+10,y+239),label,font=font)
    chart.save(report/"factory-edges.jpg",quality=94)
    stats=read(work/"holdout.json")
    result=dict(stage=stage,mode=mode,training=read(work/"train30000/train_gs.json"),
        training_resources=read(work/"train30000/resources.json"),captures=captures,
        gpu_peak_device_sampled_MiB=max(device),device_samples=len(device),SR_input=sr_input,
        holdout={name:{k:v for k,v in item.items() if k!="views"} for name,item in stats.items()},
        executable_sha256=sha(private/"kitti-v77/film-temporal/renderer/_bin/Release/vk_gaussian_splatting.exe"),
        hash={f.name:sha(f) for f in report.glob("*.mp4")})
    (report/"measurements.json").write_text(json.dumps(result,indent=2)+"\n")
    (report/"holdout.json").write_bytes((work/"holdout.json").read_bytes())
    (report/"reel-tracking.json").write_bytes((work/"reel-tracking.json").read_bytes())
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("private",type=Path);p.add_argument("report",type=Path)
    p.add_argument("stage");p.add_argument("mode");a=p.parse_args();summarize(a.private.resolve(),a.report.resolve(),a.stage,a.mode)
