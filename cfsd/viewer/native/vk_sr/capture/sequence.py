"""Bind F's exact saved poses to the trained native pack, without resampling the camera."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vehicle_pose import add_motion


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def bind_capture(native, project, rows, layer_ids):
    manifest=json.loads((native/"replay.json").read_bytes())
    path_by_sha={item["sha256"]:item["file"] for item in manifest["assets"]}
    exposures=sorted((r for r in manifest["frames"] if r["view"]=="side"),key=lambda r:r["exposure"])
    if [r["exposure"] for r in exposures] != list(range(len(exposures))):
        raise ValueError("missing or duplicate source exposure")
    assets={}
    source=[]
    for row in exposures:
        sha=row["objects"]
        if sha and row["objectPoints"] and sha not in assets:
            path=native/path_by_sha[sha]
            if digest(path)!=sha:
                raise ValueError(f"vehicle layer SHA mismatch: {path}")
            assets[sha]={"id":len(assets)+1,"path":path_by_sha[sha]}
        source.append({"t":row["sourceTime"],"layer":assets[sha]["id"] if sha and row["objectPoints"] else 0})
    timeline={"splatSets":list(assets.values()),"diyReplay":source}
    tracks=None
    if manifest.get("tracks"):
        info=manifest["tracks"]
        path=native/info["file"]
        if digest(path)!=info["sha256"]:
            raise ValueError("tracks SHA mismatch")
        tracks=json.loads(path.read_bytes())
    add_motion(timeline,native,tracks)
    keys=[]
    for r in rows:
        idx=r["exposure"]
        if not 0<=idx<len(source):
            raise ValueError(f"unknown source exposure {idx}")
        expected=exposures[idx]["objects"] if exposures[idx]["objectPoints"] else None
        if expected!=r["objects"]:
            raise ValueError(f"trajectory disagrees with vehicle exposure {idx}")
        camera=r["camera"]
        keys.append(dict(t=r["time"]-rows[0]["time"],eye=camera["eye"],ctr=camera["ctr"],
                         layer=layer_ids.get(r["objects"],0),exposure=idx,boxes=source[idx]["boxes"]))
    project.update(diyCapture=True,diyReplay=keys,diyMotion=timeline["diyMotion"])
    return [{"step":i,"time":r["time"],"exposure":k["exposure"],"layer":k["layer"],
             "objectSPZ":r["objects"],"sourceTime":exposures[k["exposure"]]["sourceTime"],
             "boxSource":timeline["diyMotion"]["source"],"boxes":k["boxes"],
             "camera":r["camera"]} for i,(r,k) in enumerate(zip(rows,keys))]
