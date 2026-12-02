"""Save the finished colour map and causal survey checkpoints as immutable local SPZ files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from PIL import Image
from kitti0009_surround import keys, transform


def write_atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
        name = temp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def save_map(folder, blob):
    sha = hashlib.sha256(blob).hexdigest()
    path = folder / (sha + ".spz")
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Archive file damaged: {path.name}")
    else:
        write_atomic(path, blob)
    return {"file": "maps/" + path.name, "sha256": sha, "bytes": len(blob)}


def legacy_input(root):
    from cfsd.sensors.kitti_clip import _clock
    obs = root / "kitti/observed"
    rows = json.loads((obs / "capture.json").read_bytes())["frames"]
    rig = json.loads((root / "four-rig/rig.json").read_bytes())
    cal = json.loads((obs / "calibration.json").read_bytes())
    body_lidar = np.array(cal["lidars"]["velodyne"]["T_ego_sensor"])
    sensors = {"front":"02", "right":"03", "mono_left":"00", "mono_right":"01"}
    raw_drive = root / "raw/2011_09_26_drive_0009_sync"
    clocks = {c:_clock((raw_drive / f"image_{idx}/timestamps.txt").read_bytes()) for c,idx in sensors.items()}
    mask_dir = root / "cache-four/v3_kitti0009-four_L_1024"
    masks = {c:np.load(mask_dir/f"{c}.mask.npy", mmap_mode="r") for c in sensors}
    input_rows = []
    for i,row in enumerate(rows):
        cameras = []
        for c in sensors:
            r = rig["frames"][c][i]
            spec = rig["cams"][c]
            cameras.append((spec, np.array(r[2]) @ np.array(spec["T_ego_cam"]),
                            masks[c][i], root/"four-rig"/r[1] if c in ("front","right") else None))
        cutoff = max(int(row["lidar_timestamp_ns"]),int(row["pose_timestamp_ns"]),
                     *(int(v[row["source_index"]]) for v in clocks.values()))
        input_rows.append((obs/row["lidar_path"],np.array(row["T_world_ego_at_lidar"]),
                           cameras,cutoff,np.array(row["T_world_ego"])))
    return input_rows, body_lidar, int(rows[0]["timestamp_ns"]), root/"site/color-locked"


def multisensor_input(root):
    from cfsd.sensors.kitti_multisensor import _at
    rig = root/"rig"
    meta = json.loads((rig/"capture.json").read_bytes())
    rows = meta["frames"]
    poses = np.array([r["T_world_ego_at_oxts"] for r in rows])
    times = np.array([int(r["oxts_timestamp_ns"]) for r in rows])
    cache = root/"cache/v3_kitti-0009-multisensor_S_768"
    masks = {c:np.load(cache/f"{c}.mask.npy",mmap_mode="r") for c in meta["color_cameras"]}
    result = []
    for i,r in enumerate(rows):
        laser_time = int(r["velodyne_timestamp_ns"])
        pose = _at(poses,times,laser_time)
        cameras = [(meta["calibration"][c], np.array(r["cameras"][c]["T_world_camera"]),
                    mask[i],rig/r["cameras"][c]["image"]) for c,mask in masks.items()]
        # Include the next OXTS observation if it contributed to pose interpolation.
        latest = max(laser_time,int(times[i]),*(int(v["timestamp_ns"]) for v in r["cameras"].values()))
        cutoff = max(latest,int(times[min(len(times)-1,np.searchsorted(times,latest))]))
        result.append((rig/r["velodyne_path"],pose,cameras,cutoff,poses[i]))
    return result,np.array(meta["T_ego_velodyne"]),int(meta["timestamp_origin_ns"]),root/"site/color"


def build(root, diy):
    sys.path[:0] = [str(diy / "tools"), str(root / "b")]
    from export_web3d import encode_spz
    folder = root / "site/archive"
    maps = folder / "maps"
    maps.mkdir(parents=True, exist_ok=True)
    is_full = (root/"rig/capture.json").exists()
    rows, body_lidar, t0, dense = (multisensor_input if is_full else legacy_input)(root)
    positions, colours, ids, scans, has_colour = [], [], [], [], []
    snapshots = []
    for i, (path, lidar_pose, cameras, cutoff, pose) in enumerate(rows):
        scan = np.fromfile(path,dtype="<f4").reshape(-1,4) if path.suffix == ".bin" else np.load(path)
        body = transform(scan[:,:3], body_lidar)
        world = transform(body,lidar_pose)
        distance = np.linalg.norm(body, axis=1)
        valid = (distance < 35) & (distance > 3.5)
        moving = np.zeros(len(body), bool)
        coloured = np.zeros(len(body), bool)
        shade = (55+130*np.sqrt(scan[:,3].clip(0,1))).astype(np.uint8)
        rgb = np.repeat(shade[:,None],3,axis=1)
        for info,wc,mask,image_path in cameras:
            v = transform(world, np.linalg.inv(wc))
            w,h = info["size"]
            k = np.array(info["K"])
            ix = np.flatnonzero(valid & (v[:,2] > 0.1))
            uv = np.rint((v[ix] @ k.T)[:,:2] / v[ix,2:3]).astype(int)
            inside = (uv[:,0]>=0)&(uv[:,0]<w)&(uv[:,1]>=0)&(uv[:,1]<h)
            ix,uv = ix[inside],uv[inside]
            # Only near-surface laser returns get the colour/semantics of a pixel.
            px = uv[:,1]*w+uv[:,0]
            z = np.full(w*h,np.inf,np.float32)
            np.minimum.at(z,px,v[ix,2])
            front = v[ix,2] <= z[px]+0.08
            ix,uv = ix[front],uv[front]
            mh,mw = mask.shape
            moving[ix] |= mask[uv[:,1]*mh//h,uv[:,0]*mw//w].astype(bool)
            if image_path is not None:
                with Image.open(image_path) as image:
                    rgb[ix] = np.asarray(image.convert("RGB"))[uv[:,1],uv[:,0]]
                coloured[ix] = True
        keep = valid & ~moving
        xyz = world[keep]
        cell, idx = np.unique(keys(xyz), return_index=True)
        positions.append(xyz[idx]); colours.append(rgb[keep][idx])
        ids.append(cell); has_colour.append(coloured[keep][idx]); scans.append(np.full(len(cell),i))
        if (i+1)%8 and i+1 != len(rows):
            continue
        _, inverse, count = np.unique(np.concatenate(ids),return_inverse=True,return_counts=True)
        visits = np.concatenate(scans)
        first,last = np.full(len(count),i),np.zeros(len(count),int)
        np.minimum.at(first,inverse,visits); np.maximum.at(last,inverse,visits)
        stable = (count>=3)&(last-first>=4)
        mean = np.column_stack([np.bincount(inverse,weights=a)/count for a in np.concatenate(positions).T])
        color_hits = np.concatenate(has_colour)
        ncolor = np.bincount(inverse,weights=color_hits)
        use = color_hits | (ncolor[inverse]==0)
        divisor = np.where(ncolor>0,ncolor,count)
        colors = np.column_stack([np.bincount(inverse,weights=a*use)/divisor for a in np.concatenate(colours).T])
        info = save_map(maps,encode_spz(mean[stable],colors[stable].round().astype(np.uint8),.09))
        snapshots.append(dict(info,kind="observed",seconds=(cutoff-t0)/1e9,scans=i+1,
                              points=int(stable.sum()),anchor=world_anchor(pose),cutoff_ns=str(cutoff)))
    tl = json.loads((dense/"timeline.json").read_bytes())
    final = save_map(maps,(dense/"static.spz").read_bytes())
    snapshots.append(dict(final,kind="fused",seconds=snapshots[-1]["seconds"],
                          scans=len(rows),points=tl["n_static"],anchor=world_anchor(rows[len(rows)//2][-1])))
    manifest = {"scene":"KITTI Raw 0009", "license":"KITTI CC BY-NC-SA 3.0", "versions":snapshots}
    data = (json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode()
    digest=hashlib.sha256(data).hexdigest()
    history = folder/"manifests"
    history.mkdir(exist_ok=True)
    write_atomic(history/(digest+".json"),data)
    shutil.copyfile(Path(__file__).with_name("static_archive.html"),folder/"index.html")
    write_atomic(folder/"index.json",data)
    print([(x["kind"],x["scans"],x["points"]) for x in snapshots],digest,flush=True)


def world_anchor(pose):
    x,y,z = pose[:3,3]
    return [float(x),float(z),-float(y)]


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("--diy",type=Path)
    args=ap.parse_args()
    build(args.root.resolve(),(args.diy or args.root/"diy").resolve())
