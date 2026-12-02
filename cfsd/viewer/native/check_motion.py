"""Check guide conventions against adjacent camera samples using actual static centres (CPU)."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np


def basis(cam):
    eye = np.array(cam["eye"])
    forward = np.array(cam["ctr"])-eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, cam["up"])
    right /= np.linalg.norm(right)
    return eye, np.array([right, np.cross(right, forward), forward])


def project(xyz, cam, wh):
    eye, axes = basis(cam)
    v = (xyz-eye) @ axes.T
    fx = wh[1]/(2*np.tan(np.radians(cam["fov"])/2))
    uv = wh/2 + v[:, :2]/v[:, 2:3]*[fx, -fx]
    near, far = cam["clip"]
    depth = far/(far-near)*(1-near/v[:, 2])
    return uv, depth


def check(pack, query_time):
    manifest = json.loads((pack/"replay.json").read_bytes())
    blob = (pack/manifest["static"]["file"]).read_bytes()
    if hashlib.sha256(blob).hexdigest() != manifest["static"]["sha256"]:
        raise ValueError("static SPZ digest differs")
    raw = gzip.decompress(blob)
    count = int.from_bytes(raw[8:12], "little")
    octets = np.frombuffer(raw, np.uint8, count=9*count, offset=16).astype(np.int32).reshape((-1,3,3))
    ints = octets @ np.array([1,256,65536], np.int32)
    xyz = ((ints ^ 0x800000)-0x800000) / float(2**raw[13])
    xyz = xyz[:, [0,2,1]]
    xyz[:,2] *= -1
    data = (pack/"trajectory.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest["trajectorySHA256"]:
        raise ValueError("trajectory digest differs")
    rows = json.loads(data)
    wh = np.array([1280,720])  # CPU coordinate check only. GPU Quality uses queried input size.
    evidence = {}
    for shot in ["tesla", "side"]:
        candidates = [r for r in rows if r["view"] == shot and r["previous"] is not None]
        if not candidates:
            raise ValueError(f"{shot} has no consecutive samples for a motion check")
        row = min(candidates, key=lambda r: abs(r["time"] - query_time))
        prev = rows[row["previous"]]
        a, z = project(xyz, row["camera"], wh)
        b, zp = project(xyz, prev["camera"], wh)
        visible = (z>0) & (z<1) & (zp>0) & (zp<1)
        for uv in (a,b):
            visible &= np.all((uv>=0)&(uv<wh), axis=1)
        if not visible.any():
            raise ValueError(f"no common in-frustum centres in {shot}")
        # Independent inverse projection: recover the world hit from current device depth.
        cam = row["camera"]
        n, f = cam["clip"]
        ax = wh[1]/(2*np.tan(np.radians(cam["fov"])/2))
        rays = np.column_stack(((a[visible]-wh/2)/[ax,-ax], np.ones(visible.sum())))
        dist = f*n/(f-z[visible]*(f-n))
        eye, axes = basis(cam)
        hits = eye + (rays*dist[:,None]) @ axes
        prev_uv, _ = project(hits, prev["camera"], wh)
        motion = b[visible]-a[visible]
        err = float(abs((prev_uv-a[visible])-motion).max())
        if err > 1e-6:
            raise ValueError("depth reprojection differs from centre projection")
        evidence[shot] = {"previousTime":prev["time"], "currentTime":row["time"],
                          "commonInFrustumCentres":int(visible.sum()), "deviceDepthRange":[float(z[visible].min()),float(z[visible].max())],
                          "medianMotionPx":float(np.median(np.linalg.norm(motion,axis=1))), "maxReprojectionErrorPx":err}
    print(json.dumps({"source":"static centre projection only", "static":manifest["static"]["sha256"],
                      "trajectory":manifest["trajectorySHA256"], "inputPx":wh.tolist(), "shots":evidence}, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack", type=Path)
    p.add_argument("--time", type=float, default=2.0, help="nearest replay sample, in seconds")
    args = p.parse_args()
    check(args.pack, args.time)
