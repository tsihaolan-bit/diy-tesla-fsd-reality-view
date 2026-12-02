"""Capture E's replay guides at the original 151 camera transforms and exposure timestamps."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def capture(root, kind, mode, static_only=False):
    pack = root/("drive-"+kind)
    work = root/(kind+"-"+mode+("-static" if static_only else ""))
    work.mkdir(exist_ok=False)
    rows=json.loads((root.parent/"sky-fix/follow-all/frames.json").read_bytes())
    project=json.loads((pack/"drive.vkgs").read_bytes())
    project["cameras"]=[r["camera"] for r in rows]
    project["camera"]=project["cameras"][0]
    for layer in project["splatSets"]:
        layer["path"]="../"+pack.name+"/"+layer["path"]
    keys=project["diyReplay"]
    if static_only:
        project["splats"] = project["splats"][:1]
        project["splatSets"] = project["splatSets"][:1]
        for key in keys:
            key.update(layer=0, boxes=[])
    assert len(rows)==151 and all(abs(r["time"]-i/30)<1e-9 for i,r in enumerate(rows))
    assert all(min(range(len(keys)),key=lambda j:abs(keys[j]["t"]-r["time"]))==r["exposure"] for r in rows)
    enable = int(mode=="srq")
    project["renderer"].update(pipeline=3,dlssEnabled=bool(enable),dlssSizeMode=1)
    (work/"capture.vkgs").write_text(json.dumps(project,separators=(",",":")),encoding="utf8")
    commands=['SEQUENCE "load"','--inputProject "capture.vkgs"',
              f'--sequenceframes {3*len(keys)+12}','--sequenceaverages 1',
              'SEQUENCE "warmup"','--pipeline 3',f'--dlssEnable {enable}','--updateData','--sequenceframes 16']
    for i in range(len(rows)):
        commands.append(f'SEQUENCE "camera {i}"')
        if i:
            commands.extend(['--saveImageBuffer 0',f'--saveImage "f{i-1:03}.png"'])
        commands.extend([f'--activateCameraPreset {i}',f'--srStep {i}','--sequenceframes 1'])
    commands.extend(['SEQUENCE "finish"','--saveImageBuffer 0','--saveImage "f150.png"','--srStep -1','--sequenceframes 5'])
    (work/"capture.cfg").write_text("\n".join(commands)+"\n",encoding="ascii")
    exe=root.parent/"film-repair/renderer/_bin/Release/vk_gaussian_splatting.exe"
    with (work/"renderer.log").open("wb") as log:
        subprocess.run([str(exe),"--headless","1","--benchmark","1","--size","1280","720",
                        "--sequencefile","capture.cfg"],cwd=work,stdout=log,stderr=subprocess.STDOUT,
                       check=True,timeout=1100,creationflags=subprocess.CREATE_NO_WINDOW)
    log=(work/"renderer.log").read_bytes().decode("utf8","replace")
    guides={int(i):(int(j),int(b),int(c)) for i,j,b,c in re.findall(
        r"CFSD_GUIDE step=(\d+) exposure=(\d+) boxes=(\d+) cut=(\d+)",log)}
    if len(guides)!=151 or any(guides[i][0]!=r["exposure"] for i,r in enumerate(rows)):
        raise RuntimeError("Exposure or guide mismatch")
    if ("evaluation succeeded" in log)!=bool(enable) or "Denoise failed" in log or "out of range" in log:
        raise RuntimeError("Unexpected renderer or NGX status")
    timing={int(i):float(ms) for i,ms in re.findall(r"CFSD_GPU step=(\d+) ms=([\d.]+)",log)}
    if set(timing)!=set(guides):
        raise RuntimeError("Missing GPU timestamps")
    frames=sorted(work.glob("f*_main.png"))
    if len(frames)!=151: raise ValueError("Incomplete film")
    for frame in frames:
        with Image.open(frame) as im:
            if im.size!=(1280,720) or np.asarray(im.convert("L")).std()<2:raise ValueError(frame)
    report=dict(exe=sha(exe),project=sha(work/"capture.vkgs"),config=sha(work/"capture.cfg"),
                log=sha(work/"renderer.log"),trajectory=sha(root.parent/"sky-fix/follow-all/frames.json"),
                static=sha(pack/json.loads((pack/"drive.vkgs").read_bytes())["splatSets"][0]["path"]),
                tracks=project.get("diyMotion"),cuts=sum(v[2] for v in guides.values()),
                frames_with_boxes=sum(bool(v[1]) for v in guides.values()),frames=len(frames),
                mean_ms=float(np.mean(list(timing.values()))),p95_ms=float(np.percentile(list(timing.values()),95)))
    (work/"verified.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(kind,mode,report,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("kind",choices=["base","new"])
    p.add_argument("mode",choices=["native","srq"])
    p.add_argument("--static-only",action="store_true")
    a=p.parse_args()
    capture(a.root.resolve(),a.kind,a.mode,a.static_only)
