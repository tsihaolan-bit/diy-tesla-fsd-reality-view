"""Keep the dense sky-filtered geometry, transfer local checkpoint appearance and clean exposure layers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np
from scipy.spatial import cKDTree
import torch


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build(private):
    w = private / "kitti-v77"
    out = w / "film-repair"
    src = w / "sky-fix/scene"
    report = json.loads((w/"sky-fix/optimization/site/result.json").read_bytes())
    checkpoint = w / "sky-fix/optimization/checkpoint.pt"
    if sha(src/"static.spz") != report["input_spz_sha256"]:
        raise ValueError("Unexpected sky-fix baseline")
    expected = "37094d21d3af6391fc5e13bcc5b3e1445606a680a2a510e30163905e932b1b57"
    if sha(checkpoint) != expected:
        raise ValueError("Expected the local 1500-step checkpoint")
    state = torch.load(checkpoint, weights_only=False, map_location="cpu")
    if state["step"] != 1500:
        raise ValueError("Optimizer step mismatch")
    sys.path[:0] = [str(out/"D/cfsd/geometry/kitti51"), str(private/"kitti-v75/diy/tools")]
    from repair_geometry import Observations, Splat, clean
    from repair_objects import CurrentObjects
    from export_web3d import encode_spz
    obs = Observations(w)
    torch.set_num_threads(3)
    layer = Splat(src/"static.spz")
    votes = obs.evidence(layer.xyz, range(51))
    keep, radii, audit = clean(layer, votes, True)
    # Keep dense coverage except where independent exposures identify a moving surface.
    # Free-space-only votes can hit the boundary of thin walls, so leave such geometry intact.
    dynamic = (votes[3] >= 3) & (votes[2] == 0) & (votes[5] == 0)
    keep = ~((~keep) & dynamic)
    params = state["params"]
    means = params["means"].numpy()
    color = np.clip(params["sh0"].numpy()[:,0,:]*.28209479177387814+.5,0,1)
    valid = (torch.sigmoid(params["opacities"]).reshape(-1).numpy() > .4) & (
        np.exp(params["scales"].numpy()).max(1) <= .15)
    dist, nearest = cKDTree(means[valid]).query(layer.xyz)
    matched = (dist < .06) & keep & (votes[2] >= 2)
    delta = np.clip(color[valid][nearest[matched]] - layer.rgb[matched], -.10, .10)
    color_bytes = layer.fields[2].copy()
    adjusted = layer.rgb[matched] + .5*delta
    color_bytes[matched] = np.clip(np.rint(255*(.5+(.15/.28209479177387814)*(adjusted-.5))),0,255).astype(np.uint8)
    layer.fields[2] = color_bytes
    audit = dict(checkpoint=expected, steps=state["step"], input=sha(src/"static.spz"), d_static=audit,
                 dense_points=len(keep), retained=int(keep.sum()), dynamic_rejected=int((~keep).sum()),
                 checkpoint_color_matches=int(matched.sum()), exposures=[])
    tracks = json.loads((out/"tracks/tracks.json").read_bytes())
    objects = CurrentObjects(tracks)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dest = Path(tmp)/"scene"
        shutil.copytree(src, dest)
        tl = json.loads((src/"timeline.json").read_bytes())
        layer.write(dest/"static.spz", keep, radii)
        tl["n_static"] = int(keep.sum())
        counts = []
        for j, fr in enumerate(tl["frames"]):
            name = fr["objects"]
            if name != f"objects/f{j:05d}.spz":
                raise ValueError(f"Unexpected exposure mapping: {name}")
            item = Splat(src/name)
            ok, radius, stats = clean(item, obs.evidence(item.xyz,[j]), False)
            xyz, rgb, axis, num = objects.apply(j, fr["t"], item.xyz[ok], item.rgb[ok], radius[ok].max(1))
            if num:
                # A track can provide colour and shape only where this exposure still sees a surface.
                d,_ = cKDTree(item.xyz[ok]).query(xyz, distance_upper_bound=.12)
                present = np.isfinite(d)
                b = encode_spz(xyz[present],np.rint(255*rgb[present]).astype(np.uint8),tl["obj_sigma"],
                               scales=np.repeat(axis[present,None],3,axis=1),
                               alphas=np.full(int(present.sum()),float(np.median(item.fields[1]))/255))
                (dest/name).write_bytes(b)
                count=int(present.sum())
            else:
                item.write(dest/name,ok,radius)
                count=int(ok.sum())
            counts.append(count)
            audit["exposures"].append(dict(index=j,t=fr["t"],tracked=num,output=count,
                                           source_sha256=sha(src/name),output_sha256=sha(dest/name),**stats))
        tl["obj_cap"]=max(counts)
        # Tracks describe motion to E; its native renderer draws only the SPZ exposure layer.
        shutil.copyfile(out/"tracks/tracks.json",dest/"tracks.json")
        tl["tracks"]="tracks.json"
        (dest/"timeline.json").write_text(json.dumps(tl,separators=(",",":")),encoding="utf8")
        audit["map"]=sha(dest/"static.spz")
        audit["timeline"]=sha(dest/"timeline.json")
        (dest/"repair.json").write_text(json.dumps(audit,indent=2),encoding="utf8")
        os.rename(dest,out/"scene")
    print(audit["retained"],audit["checkpoint_color_matches"],audit["map"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    build(p.parse_args().private.resolve())
