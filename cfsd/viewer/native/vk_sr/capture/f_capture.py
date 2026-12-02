"""Run F's fixed camera and exposure sequence through the capture-enabled native renderer."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image
from sequence import bind_capture


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def benchmark(native, output, exe, count, load_frames=None, view="side", start=1.5,
              modes=("native", "srq"), reference=None, pipeline=2, prepare_only=False, expected_map=None, fixed_configs=None):
    output.mkdir(parents=True, exist_ok=False)
    trajectory = json.loads((native/"trajectory.json").read_bytes())
    source_view = "tesla" if view == "follow-rear" else view
    rows = [dict(r) for r in trajectory if r["view"] == source_view and r["time"] >= start][:count]
    if len(rows) != count or count < 2:
        raise ValueError("Insufficient trajectory frames")
    if reference:
        anchors = json.loads(reference.read_bytes())
        if [(r["time"], r["view"], r["exposure"]) for r in rows] != [
            (r["time"], r["view"], r["exposure"]) for r in anchors]:
            raise ValueError("Capture clock or exposure differs from the reference")
        for row, anchor in zip(rows, anchors):
            row["camera"] = anchor["camera"]
    if view == "follow-rear":
        for row in rows:
            camera = dict(row["camera"])
            eye, center = np.array(camera["eye"]), np.array(camera["ctr"])
            # Ease out to a mild rear-quarter view over the recorded drive.
            u = min(1., max(0., (row["time"] - start) / 3.))
            angle = np.deg2rad(18. * u*u*(3.-2.*u))
            dx, dz = (eye-center)[[0,2]]
            eye[[0,2]] = center[[0,2]] + [dx*np.cos(angle)-dz*np.sin(angle),
                                         dx*np.sin(angle)+dz*np.cos(angle)]
            camera["eye"] = eye.tolist()
            row["camera"] = camera
    project = json.loads((native/f"handoff-{source_view}.vkgs").read_bytes())
    project["camera"] = rows[0]["camera"]
    project["cameras"] = [r["camera"] for r in rows]
    source = {s["name"]:s for s in project["splats"]}
    project["splats"] = [source["static"]]
    project["splatSets"] = [s for s in project["splatSets"] if s["id"] == source["static"]["splatSetId"]]
    static = native/project["splatSets"][0]["path"]
    map_sha=sha(static)
    if expected_map is not None and expected_map!=map_sha:
        raise ValueError(f"project binds static map {map_sha}, expected {expected_map}")
    objects = list(dict.fromkeys(r["objects"] for r in rows))
    objects = [a for a in objects if a is not None]
    layer_ids = {sha:i for i,sha in enumerate(objects,1)}
    for index, asset in enumerate(objects,1):
        asset_path = native/"assets"/(asset+".spz")
        if sha(asset_path)!=asset: raise ValueError(asset)
        project["splatSets"].append({"id":index,"path":"assets/"+asset_path.name})
        obj = deepcopy(source.get("current",source["static"]))
        obj.update(splatSetId=index,name=f"exposure-{index}",show=index==1)
        project["splats"].append(obj)
    for layer in project["splatSets"]:
        layer["path"]=Path(os.path.relpath(native/layer["path"],output)).as_posix()
    scene=output/"survey.vkgs"
    project["renderer"]["pipeline"] = pipeline
    bindings=bind_capture(native,project,rows,layer_ids)
    (output/"exposures.json").write_text(json.dumps(bindings,indent=2),encoding="utf-8")
    scene.write_text(json.dumps(project,separators=(",",":")),encoding="utf-8")
    (output/"frames.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    receipt={"pipeline":pipeline,"map":map_sha,"exe":sha(exe) if exe else None,"project":sha(scene),"trajectory":sha(native/"trajectory.json"),
             "sampled_trajectory":sha(output/"frames.json"),"object_layers":len(objects),"modes":{}}
    receipt["motion"]=sha(output/"exposures.json")
    (output/"receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    for name,enable,linear in (("native",0,0),("linear",1,1),("srq",1,0),("cold",1,0),
                               ("static",0,0),("current",0,0)):
        if name not in modes:
            continue
        work=output/name
        work.mkdir()
        commands=['SEQUENCE "load"','--inputProject "../survey.vkgs"',f'--sequenceframes {load_frames or 3*len(objects)+8}','--sequenceaverages 1',
                  'SEQUENCE "warmup"',f'--pipeline {pipeline}',f'--srBilinear {linear}',f'--dlssEnable {enable}',
                  '--updateData','--sequenceframes 16']
        for i,row in enumerate(rows):
            commands.extend([f'SEQUENCE "pose {i}"'])
            if i: commands.extend(['--saveImageBuffer 0',f'--saveImage "f{i-1:03}.png"'])
            commands.extend([f'--activateCameraPreset {i}',f'--srExposure {layer_ids.get(row["objects"],0)}',
                             f'--srStep {i}','--sequenceframes 1'])
        commands.extend(['SEQUENCE "finish"','--saveImageBuffer 0',f'--saveImage "f{len(rows)-1:03}.png"',
                         '--srStep -1','--sequenceframes 5'])
        config=work/"compare.cfg";config.write_text("\n".join(commands)+"\n",encoding="ascii")
        if fixed_configs and name in fixed_configs:
            windows_config = ("\r\n".join(commands)+"\r\n").encode("ascii")
            if hashlib.sha256(windows_config).hexdigest()!=fixed_configs[name]:
                raise ValueError(f"{name}: sequence differs from F's fixed capture")
        log=work/"renderer.log"
        extra = {"cold":["--captureCold","1"],"static":["--captureLayers","1"],
                 "current":["--captureLayers","2"]}.get(name,[])
        if prepare_only:
            continue
        with log.open("wb") as stream:
            subprocess.run([str(exe),"--headless","1","--benchmark","1","--size","1280","720",
                            "--sequencefile",config.name,*extra],cwd=work,stdout=stream,stderr=subprocess.STDOUT,
                           timeout=900,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        frames=sorted(work.glob("f*_main.png"))
        if len(frames)!=len(rows):raise RuntimeError(f"{name}: saved {len(frames)}/{len(rows)} frames")
        data=log.read_text(encoding="utf-8",errors="replace")
        if ("evaluation succeeded" in data)!=(name in ("srq","cold")) or "out of range" in data.lower() or "Denoise failed" in data:
            raise RuntimeError(f"{name}: unexpected execution, see {log}")
        capture=re.findall(r"CFSD_CAPTURE step=(\d+) ready=(\d+) pipeline=(\d+) layer=(\d+) sr=(\d+)",data)
        expected_sr = int(name in ("srq", "cold"))
        if data.count("Start loading file ") != 1 + len(objects):
            raise RuntimeError(f"{name}: incomplete asset load; see {log}")
        if {int(record[0]) for record in capture} != set(range(len(rows))):
            raise RuntimeError(f"{name}: capture steps differ from trajectory; see {log}")
        for step,ready,pipe,layer,sr in capture:
            expected = (1, pipeline, bindings[int(step)]["layer"], expected_sr)
            if tuple(map(int,(ready,pipe,layer,sr))) != expected:
                raise RuntimeError(f"{name}: unexpected capture binding at step {step}; see {log}")
        samples={}
        if expected_sr:
            for step,sample,x,y in re.findall(r"CFSD_SR_INPUT step=(\d+) sample=(-?\d+) jitter=([^,]+),([^\s]+)",data):
                value=[int(sample),float(x),float(y)]
                if step in samples and samples[step]!=value:
                    raise RuntimeError(f"{name}: repeated step has different renderer inputs: {step}")
                samples[step]=value
            if set(map(int,samples))!=set(range(len(rows))):
                raise RuntimeError(f"{name}: missing SR sample index or projection jitter; see {log}")
        measured=[(int(i),float(ms)) for i,ms in re.findall(r"CFSD_GPU step=(\d+) ms=([0-9.]+)",data)]
        durations=[ms for i,ms in measured if 0 <= i < len(rows)]
        if set(i for i,ms in measured)!=set(range(len(rows))):raise RuntimeError("Missing GPU timestamp")
        for frame in frames:
            with Image.open(frame) as im:
                if im.size!=(1280,720) or (name!="current" and np.asarray(im.convert("RGB")).std()<2):raise RuntimeError(frame)
        receipt["modes"][name]={"config":sha(config),"log":sha(log),"gpu_samples":measured,
                                "p50_ms":float(np.median(durations)),"p95_ms":float(np.percentile(durations,95)),
                                "raySampleAndJitter":samples,"frames":{p.name:sha(p) for p in frames}}
        (output/"receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(name,len(frames),receipt["modes"][name]["p50_ms"],flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("native","output","exe"):ap.add_argument(key,type=Path)
    ap.add_argument("--count",type=int,default=45)
    ap.add_argument("--load-frames",type=int,help="Override initial load duration to reproduce an earlier capture")
    ap.add_argument("--start", type=float, default=1.5)
    ap.add_argument("--view", choices=["side", "tesla", "follow-rear"], default="side")
    ap.add_argument("--mode", choices=["native","linear","srq","cold","static","current"], action="append")
    ap.add_argument("--pipeline", type=int, choices=(2,3), default=2, help="2: primary-ray 3DGRT; 3: hybrid 3DGS+3DGRT")
    ap.add_argument("--reference", type=Path, help="Freeze exact cameras from a past frames.json")
    args=ap.parse_args()
    benchmark(args.native.resolve(),args.output.resolve(),args.exe.resolve(),args.count,args.load_frames,
              args.view,args.start,args.mode or ("native","srq"),args.reference,args.pipeline)
