"""Producer-side bridge from B's archived rig to individually deliverable RGB-D batches."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import numpy as np
from rv.geom import inv_T
from .inputs import read, write, resource, ns, pose, check
from .session import digest
from .stream import default_views


def packets(rig, out, cameras=None, seconds=None):
    doc = read(rig / "observations.json")
    cal = read(resource(rig, doc["rig_path"]))
    snap = read(rig / "snapshot.json")
    depths = {v["frame_id"]: v for v in read(rig / "depth.json")["frames"]}
    primary = doc.get("primary_camera_id") or next(iter(cal["cams"]))
    selected = cameras or [primary]
    axes = pose(snap["T_flu_source_world"])
    origin = np.array(doc["world_origin_m"])
    shift = np.eye(4)
    shift[:3, 3] = origin + np.asarray(snap["translation_origin_m"])
    restore = inv_T(axes) @ shift
    sourceposes = {s["frame_id"]: s["T_source_world_ego"] for s in snap["frames"]}
    views = doc.get("views") or default_views(
        cal["cams"][primary], pose(cal["frames"][primary][0][2])
    )
    local_views = []
    for view in views:
        transform = pose(view["T_world_camera"]).copy()
        transform[:3, 3] -= origin
        local_views.append(dict(view, T_world_camera=transform.tolist()))
    header = dict(
        scene_id=doc["scene_id"],
        snapshot_id=doc["snapshot_id"],
        origin_ns=doc["origin_ns"],
        clock_domain=doc["clock_domain"],
        world_origin_m=origin.tolist(),
        rig_translation_subtracted_m=origin.tolist(),
        T_source_world_local=restore.tolist(),
        source_world_frame=snap["source_world_frame"],
        source=doc["source"],
        source_descriptor=doc.get("source_descriptor", {}),
        front_camera_id=primary,
        camera_directions={
            c: doc.get("camera_identity", {}).get(c, {}).get("orientation", c)
            for c in selected
        },
        pixel_center=doc["pixel_center"],
        views=local_views,
    )
    cutoff = ns(doc["observation_cutoff_ns"])
    if seconds is not None:
        check(np.isfinite(seconds) and seconds > 0, "invalid duration")
        cutoff = min(cutoff, ns(doc["origin_ns"]) + round(seconds * 1e9) - 1)
    rows = {
        r["frame_id"]: r
        for r in doc["observations"]
        if r["camera_id"] in selected
        and all(
            ns(r.get(k, r["timestamp_ns"])) <= cutoff
            for k in ("timestamp_ns", "depth_timestamp_ns", "valid_timestamp_ns")
        )
    }
    groups = []
    used = set()
    if len(selected) > 1 and (rig / "sync_groups.json").exists():
        for g in read(rig / "sync_groups.json")["groups"]:
            keys = [
                m["frame_id"] for m in g["members"].values() if m["frame_id"] in rows
            ]
            if keys:
                groups.append(keys)
                used.update(keys)
    groups.extend([[k] for k in rows if k not in used])
    groups.sort(key=lambda group: max(ns(rows[k]["timestamp_ns"]) for k in group))
    start = ns(doc["origin_ns"])
    out.mkdir(parents=True, exist_ok=True)
    for seq, group in enumerate(groups):
        with TemporaryDirectory(dir=out) as tmp:
            stage = Path(tmp) / "packet"
            stage.mkdir()
            frames = []
            for i, key in enumerate(group):
                r = rows[key]
                c = r["camera_id"]
                calib = cal["cams"][c]
                t, pic, ego = cal["frames"][c][r["rig_index"]]
                ego = pose(ego).copy()
                ego[:3, 3] -= origin
                check(
                    np.allclose(
                        restore @ ego, pose(sourceposes[key]), rtol=0, atol=1e-6
                    ),
                    "source pose mismatch",
                )
                d = depths[key]
                check(
                    d["path"] == r["depth_path"]
                    and d["unit"] == r["depth_unit"]
                    and d["timestamp_ns"] == r["depth_timestamp_ns"],
                    "depth binding mismatch",
                )
                f = dict(
                    frame_id=key,
                    camera_id=c,
                    K=calib["K"],
                    image_width=calib["size"][0],
                    image_height=calib["size"][1],
                    T_we=ego.tolist(),
                    T_ego_camera=calib["T_ego_cam"],
                    timestamp_ns=r["timestamp_ns"],
                    depth_timestamp_ns=r["depth_timestamp_ns"],
                    depth_unit=r["depth_unit"],
                    depth_registration=d["registration"],
                    depth_invalid_value=r["depth_invalid_value"],
                )
                for k, path in [("rgb", pic), ("depth", r["depth_path"])]:
                    src = resource(rig, path)
                    name = f"{i}-{k}{src.suffix}"
                    shutil.copyfile(src, stage / name)
                    f[k + "_path"] = name
                    f[k + "_sha256"] = digest(stage / name)
                if r.get("valid_path"):
                    src = resource(rig, r["valid_path"])
                    name = f"{i}-valid{src.suffix}"
                    shutil.copyfile(src, stage / name)
                    f.update(
                        valid_path=name,
                        valid_sha256=digest(stage / name),
                        valid_timestamp_ns=r.get(
                            "valid_timestamp_ns", r["timestamp_ns"]
                        ),
                    )
                frames.append(f)
            dt = (ns(frames[0]["timestamp_ns"]) - start) / 1e9
            keep = (
                seq == 0
                or seq == len(groups) - 1
                or any(abs(dt - t) < 0.02 for t in (4.9, 12.4, 13.6, 17.9, 18.2))
            )
            write(
                stage / "packet.json",
                dict(
                    format="diy-d-batch/1",
                    sequence=seq,
                    header=header,
                    keyframe=keep,
                    frames=frames,
                ),
            )
            final = out / f"{seq:05d}"
            stage.rename(final)
        yield final / "packet.json"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--cameras", nargs="+")
    p.add_argument("--seconds", type=float)
    a = p.parse_args()
    for packet in packets(a.rig, a.output, a.cameras, a.seconds):
        print(packet, flush=True)
