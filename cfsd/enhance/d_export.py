"""Read-only D build → indexed C view package. No model or GPU dependencies."""
import argparse
import hashlib
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter_ns

import numpy as np
from PIL import Image

from .exchange import export
from .frames import asset, load_frame, mask_image, read_json, write_json
from .imaging import mock
from .worker import Enhancer, raw


def ns(value):
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        raise ValueError("D nanoseconds must be nonnegative decimal strings")
    return int(value)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_source(index, row, source):
    for key, expected in (("snapshot_id", row["snapshot_id"]), ("scene_id", index["scene_id"]),
                          ("clock_domain", index["clock_domain"]), ("units", "m"),
                          ("pixel_center", "half_integer"), ("axes", "FLU"),
                          ("depth", "optical Z metres; 0 unknown")):
        if source[key] != expected:
            raise ValueError(f"D convention or index mismatch: {key}")
    cutoff = ns(row["observation_cutoff_ns"])
    if ns(source["observation_cutoff_ns"]) != cutoff or ns(source["observed_until_ns"]) > cutoff:
        raise ValueError("inconsistent cutoff")
    frames = source["source_frames"]
    ids = [f["frame_id"] for f in frames]
    if not frames or len(set(ids)) != len(ids) or not set(source["current_frames"]) <= set(ids):
        raise ValueError("invalid source frame ledger")
    for f in frames:
        first, last = ns(f["first_ns"]), ns(f["last_ns"])
        stamps = [ns(f["rgb_ns"]), *(ns(r["capture_ns"]) for r in f["resources"].values())]
        if not all(first <= stamp <= last <= cutoff for stamp in stamps):
            raise ValueError("source exposure beyond declared range")
    if max(ns(f["last_ns"]) for f in frames) != ns(source["observed_until_ns"]):
        raise ValueError("latest observation disagrees with source frames")
    return ids


def adapt(folder, source, kind, sequence, temp):
    view = source["views"][kind]
    if kind not in ("follow", "side", "bev") or view["view_type"] != kind:
        raise ValueError("unsupported D view")
    paths = {k: asset(folder, view[k]) for k in ("rgb", "depth", "support", "confirmed_at_snapshot")}
    if view.get("dynamic"):
        paths["dynamic"] = asset(folder, view["dynamic"])
    reliable = "dynamic" in paths and all(f.get("dynamic_mask_supplied") is True for f in source["source_frames"])
    support = mask_image(paths["support"])
    confirmed = mask_image(paths["confirmed_at_snapshot"])
    if list(support.shape[::-1]) != view["size"] or confirmed.shape != support.shape or np.any(confirmed > support):
        raise ValueError("invalid dimensions or confirmation outside support")
    depth = np.load(paths["depth"], allow_pickle=False)
    if depth.shape != support.shape or not np.isfinite(depth).all() or not np.array_equal(depth > 0, support > 0) or (depth < 0).any():
        raise ValueError("D axial depth and support disagree")
    for key, target in (("rgb", "rgb.png"), ("depth", "depth.npy"), ("support", "support.png"),
                        ("dynamic", "dynamic.png"), ("confirmed_at_snapshot", "confirmed.png")):
        if key in paths:
            shutil.copyfile(paths[key], temp / target)
    if "dynamic" not in paths:
        Image.fromarray(np.full_like(support, 255)).save(temp/"dynamic.png")
    K = np.array(view["K"], dtype=float)
    # Convert homogeneous half-integer pixels to integer-centred pixels before unprojection.
    shift = np.array([[1, 0, -.5], [0, 1, -.5], [0, 0, 1]])
    pose = np.linalg.inv(np.asarray(view["T_world_camera"], dtype=float))
    t = read_json(folder/"bundle/timeline.json")["frames"][-1]["t"]
    data = dict(scene_id=source["scene_id"], snapshot_id=source["snapshot_id"],
                frame_id=f"{kind}-{sequence}", source_frame_ids=[f["frame_id"] for f in source["source_frames"]],
                clock_domain=source["clock_domain"], source=source["source"], f_enhancer="off",
                sequence=sequence, t=t, observed_until_ns=source["observed_until_ns"],
                observation_cutoff_ns=source["observation_cutoff_ns"], confirmation="historical",
                K=(shift @ K).tolist(), T_cw=pose.tolist(), depth_units="m", rgb_kind="geometry_reconstruction",
                rgb_path="rgb.png", depth_path="depth.npy", dynamic_path="dynamic.png", support_path="support.png",
                confirmed_at_snapshot_path="confirmed.png", view_type=kind,
                dynamic_information="provided" if reliable else "incomplete_raw_only",
                time_mapping=dict(clock_domain=source["clock_domain"], t_origin_s=0,
                                  at_origin_ns=source["origin_ns"], ns_per_second="1000000000"))
    write_json(temp/"frame.json", data)
    return load_frame(temp/"frame.json"), paths, reliable


def regions(frame, result):
    moving = frame.dynamic != 0
    padded = np.pad(moving, 1, mode="edge")
    boundary = np.zeros_like(moving)
    h, w = moving.shape
    for dy, dx in ((1, 0), (1, 2), (0, 1), (2, 1)):
        boundary |= padded[dy:dy+h, dx:dx+w] != moving
    support = frame.support != 0
    return {name: {"pixels": int(region.sum()), "repair": int((region & result.repair).sum()),
                   "completion": int((region & result.completion).sum())}
            for name, region in (("occlusion_edge", boundary), ("static", support & ~moving & ~boundary),
                                 ("unknown", ~support))}


def convert(build, output, *, mode="mock", views=("follow", "side", "bev"), limit=None):
    build, output = Path(build).resolve(), Path(output).resolve()
    if mode not in ("off", "mock", "timeout") or output.is_relative_to(build) or output.exists():
        raise ValueError("choose a supported mode and a new output outside D input")
    index = read_json(build/"index.json")
    rows = index["snapshots"]
    if not rows or len({r["snapshot_id"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate D snapshot index")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    cutoffs = [ns(r["observation_cutoff_ns"]) for r in rows]
    if cutoffs != sorted(cutoffs):
        raise ValueError("out-of-order D snapshots")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)/"package"
        stage.mkdir()
        entries = []
        files = {"index.json": digest(build/"index.json")}
        for i, row in enumerate(rows[:limit]):
            folder = asset(build, row["path"])
            src = read_json(folder/"source.json")
            validate_source(index, row, src)
            for path in (folder/"source.json", folder/"bundle/timeline.json"):
                files[path.relative_to(build).as_posix()] = digest(path)
            for kind in views:
                rel = f"s{i:05}/{kind}"
                dest = stage / rel
                with TemporaryDirectory(dir=temp) as work:
                    work = Path(work)
                    frame, paths, reliable = adapt(folder, src, kind, i, work)
                    gate = Event()
                    def backend(f):
                        if mode == "timeout":
                            gate.wait()
                        return mock(f)
                    with Enhancer(frame.scope, backend, enabled=mode != "off") as worker:
                        job = None
                        if reliable:
                            job = worker.submit(frame)
                            if mode != "timeout":
                                job.wait()
                        start = perf_counter_ns()
                        if not reliable:
                            result = raw(frame, "dynamic_unavailable")
                        elif mode == "timeout":
                            # First display has a zero wait budget. Disconnect invalidates the running generation.
                            result = worker.view(frame)
                            result.reason = "deadline_expired"
                            worker.reset(frame.scope, enabled=False)
                        else:
                            result = worker.view(frame)
                        display = (perf_counter_ns()-start)/1e6
                        gate.set()
                        timing = job.wait() if job else {"status": "not_requested"}
                    export(dest, work/"frame.json", frame, result, "off" if mode == "off" else "mock")
                    shutil.copyfile(work/"confirmed.png", dest/"confirmed.png")
                difference = np.abs(result.rgb.astype(np.int16) - frame.rgb).astype(np.uint8)
                Image.fromarray(difference).save(dest/"difference.png")
                for name, target in (("rgb", "geometry.png"), ("depth", "depth.npy"), ("support", "support.png"),
                                     ("dynamic", "dynamic.png"), ("confirmed_at_snapshot", "confirmed.png")):
                    if name in paths:
                        path = paths[name]
                        value = digest(path)
                        files[path.relative_to(build).as_posix()] = value
                        if digest(dest/target) != value:
                            raise ValueError(f"modified D asset: {name}")
                entries.append(dict(scene_id=frame.scene, snapshot_id=frame.snapshot, view_type=kind,
                                    source_path=row["path"], view=f"{rel}/view.json", difference=f"{rel}/difference.png",
                                    confirmed_at_snapshot=f"{rel}/confirmed.png", reason=result.reason,
                                    job=timing, display_ms=display, reproject_ms=None, regions=regions(frame, result)))
        manifest = dict(schema_version="diy-c-index/2", mode=mode, scene_id=index["scene_id"], views=entries,
                        input_files_sha256=files, build_sha256=hashlib.sha256(
                            "".join(f"{k}\t{v}\n" for k,v in sorted(files.items())).encode()).hexdigest())
        write_json(stage/"index.json", manifest)
        stage.rename(output)
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--mode", choices=("off", "mock", "timeout"), default="mock")
    p.add_argument("--views", nargs="+", choices=("follow", "side", "bev"), default=["follow", "side", "bev"])
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    convert(a.build, a.output, mode=a.mode, views=a.views, limit=a.limit)
