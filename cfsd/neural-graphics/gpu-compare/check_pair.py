"""Decode both deliverables, compare every presentation timestamp and save the benchmark receipt."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import av
import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def probe(path, stamps):
    pts = []
    with av.open(str(path)) as movie:
        for frame in movie.decode(video=0):
            if (frame.width, frame.height) != (960, 540):
                raise ValueError("Unexpected output size")
            if frame.to_ndarray(format="gray").std() < 2:
                raise ValueError(f"Empty scene at frame {len(pts)}")
            pts.append(round(frame.pts * frame.time_base * 1_000_000))
    expected = [round((t-stamps[0])/1000) for t in stamps]
    if pts != expected or len(pts) != 51:
        raise ValueError(f"Presentation timestamps differ in {path}")
    return {"sha256":digest(path),"bytes":path.stat().st_size,"frames":len(pts),
            "first_last_seconds": [0,pts[-1]/1e6]}


def check(light, diy, rig, out):
    cameras = json.loads((light/"camera.json").read_bytes())
    project = json.loads((diy/"drive.vkgs").read_bytes())
    capture = json.loads((rig/"capture.json").read_bytes())
    ticks = [max(int(r["oxts_timestamp_ns"]),int(r["velodyne_timestamp_ns"]),
                 *(int(c["timestamp_ns"]) for c in r["cameras"].values())) for r in capture["frames"]]
    if [r["ts_ns"] for r in cameras] != ticks:
        raise ValueError("Sensor clock differs")
    basis = np.array([[1,0,0],[0,0,1],[0,-1,0]])
    for c,p in zip(cameras,project["cameras"],strict=True):
        m,k = np.asarray(c["T_wc"]),np.asarray(c["K"])
        assert np.allclose(basis@m[:3,3],p["eye"]) and np.allclose(-basis@m[:3,1],p["up"])
        assert np.allclose(basis@m[:3,2],np.asarray(p["ctr"])-p["eye"])
        assert np.isclose(270/np.tan(np.deg2rad(p["fov"]/2)),k[1,1])
    result={"input_sha256":digest(rig/"SHA256SUMS"),"camera_sha256":digest(light/"camera.json")}
    for label,folder,name in (("light",light,"Light.mp4"),("diy",diy,"DIY.mp4")):
        result[label] = probe(folder/name,ticks) | json.loads((folder/"events.json").read_bytes())
    log=(diy/"renderer.log").read_bytes().decode("utf8","replace")
    size=re.search(r"Created NGX SuperSampling Quality (\d+x\d+) -> (\d+x\d+)",log)
    if not size or "evaluation succeeded" not in log:
        raise ValueError("NGX SR Quality not confirmed")
    result["diy"].update(sr_input=size[1],sr_output=size[2],static_sha256=digest(diy/"scene/static.spz"))
    out.write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("light","diy","rig","out"):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    check(a.light,a.diy,a.rig,a.out)
