"""Publish complete, CPU-renderable checkpoints from a single registered front RGB-D stream."""

import argparse
import json
from pathlib import Path
import resource as usage
import shutil
from tempfile import TemporaryDirectory
import time

import numpy as np

from tools.export_web3d import decode_spz
from rv.geom import inv_T, look_at

from .cloud import empty_cloud, fused, observation
from .inputs import check, ns, pose, read, resource, rig_sidecar, write
from .pipeline import export, snapshot
from .handoff import originals


def atomic_json(path, data):
    temp = path.with_name(path.name + ".tmp")
    write(temp, data)
    temp.replace(path)


def memory():
    return dict(
        process_peak_rss_kib=usage.getrusage(usage.RUSAGE_SELF).ru_maxrss,
        exporter_peak_rss_kib=usage.getrusage(usage.RUSAGE_CHILDREN).ru_maxrss,
    )


def default_views(cal, ego):
    """Virtual cameras come from the first accepted pose and declared source calibration."""
    result = []
    for name, eye, aim, up in [
        ("follow", [-2, 0, 2.5], [5, 0, 0.6], [0, 0, 1]),
        ("side", [3, -4, 2], [4, 0, 0.6], [0, 0, 1]),
        ("bev", [4, 0, 7], [4, 0, 0], [1, 0, 0]),
    ]:
        result.append(
            dict(
                request_id=name,
                view_type=name,
                K=cal["K"],
                image_width=cal["size"][0],
                image_height=cal["size"][1],
                T_world_camera=(ego @ inv_T(look_at(eye, aim, up))).tolist(),
            )
        )
    return result


def publish_chunk(
    out,
    scene,
    context,
    root,
    history,
    current,
    static,
    frame,
    seq,
    cut,
    entries,
    trajectory,
    voxel,
    guard,
):
    name = f"s{seq:05d}"
    batch = [
        (frame, min(ns(frame["timestamp_ns"]), ns(frame["depth_timestamp_ns"])), cut)
    ]
    row = dict(
        path=name,
        snapshot_id=f"{scene['snapshot_id']}@{cut}",
        observation_cutoff_ns=str(cut),
    )
    index = dict(
        scene_id=scene["scene_id"],
        clock_domain=scene["clock_domain"],
        requested_cutoff_ns=str(cut),
    )
    start = time.perf_counter_ns()
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        b = stage / "build"
        w = stage / "web"
        meta = snapshot(
            b / name,
            scene,
            history,
            batch,
            static,
            current,
            voxel,
            ns(frame["timestamp_ns"]),
            cut,
            root,
            context,
            seq,
            guard,
        )
        write(b / "index.json", dict(index, snapshots=[row]))
        tick = time.perf_counter_ns()
        export(b, w)
        timeline = read(w / name / "timeline.json")
        xyz, *_ = decode_spz((w / name / timeline["static"]).read_bytes())
        check(len(xyz) == meta["static_points"] > 0, "static SPZ did not round-trip")
        check(
            (w / name / timeline["frames"][0]["front"]).is_file(),
            "front photograph missing",
        )
        for kind in ("build", "web"):
            dest = out / kind
            dest.mkdir(exist_ok=True)
            (stage / kind / name).rename(dest / name)
            atomic_json(dest / "trajectory.json", dict(groups=trajectory, **context))
            atomic_json(dest / "index.json", dict(index, snapshots=entries + [row]))
    entries.append(row)
    return dict(
        **row,
        static_points=meta["static_points"],
        dynamic_points=meta["dynamic_points"],
        coverage={k: v["coverage"] for k, v in meta["views"].items()},
        bundle_ms=(tick - start) / 1e6,
        export_verify_publish_ms=(time.perf_counter_ns() - tick) / 1e6,
    )


def stream(
    path,
    out,
    camera=None,
    voxel=0.12,
    seconds=(5, 12.5, 18, 30),
    first_only=False,
    guard=True,
    duration_s=None,
):
    start = time.perf_counter_ns()
    check(
        np.isfinite(voxel)
        and voxel > 0
        and all(np.isfinite(s) and s > 0 for s in seconds),
        "invalid scale/time",
    )
    root = path.resolve().parent
    doc = read(path)
    check(doc.get("format") == "diy-d-rig/1", "expected B normalized observations.json")
    rig = read(resource(root, doc["rig_path"]))
    camera = camera or doc.get("primary_camera_id") or "front"
    check(camera in rig["cams"], "front camera absent from rig")
    camera_info = doc.get("camera_identity", {}).get(camera, {})
    forward = pose(rig["cams"][camera]["T_ego_cam"])[:3, 2]
    check(
        camera_info.get("orientation", "front") == "front"
        and camera_info.get("usage", "mapping") == "mapping"
        and forward[0] > 0
        and np.argmax(abs(forward)) == 0,
        "selected camera is not front-facing",
    )
    limit = ns(doc["observation_cutoff_ns"])
    rows = sorted(
        (
            r
            for r in doc["observations"]
            if r["camera_id"] == camera and ns(r["timestamp_ns"]) <= limit
        ),
        key=lambda r: ns(r["timestamp_ns"]),
    )
    check(rows, "no front exposures at cutoff")
    check(
        len({r["frame_id"] for r in rows}) == len(rows)
        and len({ns(r["timestamp_ns"]) for r in rows}) == len(rows),
        "duplicate source frame or timestamp",
    )
    origin = ns(rows[0]["timestamp_ns"])
    if duration_s is not None:
        check(np.isfinite(duration_s) and duration_s > 0, "invalid duration")
        limit = min(limit, origin + round(duration_s * 1e9) - 1)
        rows = [r for r in rows if ns(r["timestamp_ns"]) <= limit]
    views = doc.get("views") or []
    ids = [v["request_id"] for v in views]
    check(
        all(
            isinstance(k, str)
            and k.isascii()
            and k.replace("-", "").replace("_", "").isalnum()
            for k in ids
        )
        and len(ids) == len(set(ids)),
        "unsafe or duplicate view request",
    )
    boundaries = {s: origin + round(s * 1e9) for s in seconds}
    slot_times = np.array(
        [ns(r["timestamp_ns"]) - origin for r in rows], dtype=np.int64
    )
    keys = {}
    for s, boundary in boundaries.items():
        i = int(np.searchsorted(slot_times, boundary - origin, side="left")) - 1
        if i >= 0 and boundary - origin <= slot_times[-1] + (
            np.median(np.diff(slot_times)) if len(rows) > 1 else 0
        ):
            keys.setdefault(i, []).append(f"end_{s:g}s")
    if (root / "depth.json").is_file():
        d = read(root / "depth.json")
        check(
            (doc["scene_id"], doc["snapshot_id"]) == (d["scene_id"], d["snapshot_id"]),
            "mixed depth sidecar",
        )
        depth_rows = {r["frame_id"]: r for r in d["frames"] if r["camera_id"] == camera}
    else:
        raise ValueError("missing depth.json declaring registered optical-Z depth")
    bmeta = read(root / "snapshot.json") if (root / "snapshot.json").is_file() else {}
    if bmeta:
        check(
            (bmeta["scene_id"], bmeta["snapshot_id"], bmeta["observation_clock_domain"])
            == (doc["scene_id"], doc["snapshot_id"], doc["clock_domain"]),
            "mixed snapshot identity or clock",
        )
    max_skew = min(50_000_000, ns(bmeta.get("max_skew_ns", 50_000_000)))
    check(max_skew >= 0, "negative sensor skew tolerance")
    source_poses = {
        r["frame_id"]: r.get("T_source_world_ego")
        for r in bmeta.get("frames", [])
        if r["camera_id"] == camera
    }
    shift = np.eye(4)
    shift[:3, 3] = doc["world_origin_m"]
    translation = np.eye(4)
    translation[:3, 3] = bmeta.get("translation_origin_m", [0, 0, 0])
    restore = (
        inv_T(pose(bmeta.get("T_flu_source_world", np.eye(4)))) @ translation @ shift
    )
    context = dict(
        front_camera_id=camera,
        camera_directions={camera: "front"},
        rig_translation_subtracted_m=doc["world_origin_m"],
        T_source_world_local=restore.tolist(),
        source_world_frame=bmeta.get("source_world_frame"),
    )
    if doc.get("source_descriptor"):
        context["source_descriptor"] = doc["source_descriptor"]
    if doc.get("capture_world_mapping"):
        check(
            all(
                doc["capture_world_mapping"][k] == bmeta.get(k)
                for k in (
                    "source_world_frame",
                    "T_flu_source_world",
                    "translation_origin_m",
                )
            ),
            "conflicting source-world mapping",
        )
    check(not out.exists(), "output exists; choose a fresh run directory")
    out.mkdir(parents=True)
    write(
        out / "recording.json",
        dict(
            scene_id=doc["scene_id"],
            snapshot_id=doc["snapshot_id"],
            input_sha256=doc.get("input_sha256"),
            capture_provenance=doc.get("capture_provenance"),
            clock_domain=doc["clock_domain"],
            primary_camera_id=camera,
        ),
    )
    history, entries, trajectory, diagnostics = [], [], [], []
    static = empty_cloud()
    load_ms = fuse_ms = 0.0
    last_good = None
    last_yaw = None
    last_cut = None

    def emit(event):
        event.update(
            elapsed_ms=(time.perf_counter_ns() - start) / 1e6,
            ready_at_unix_ns=str(time.time_ns()),
            clock="host_monotonic_elapsed_and_unix_utc",
            **memory(),
        )
        line = json.dumps(event, allow_nan=False)
        with (out / "events.jsonl").open("a") as file:
            file.write(line + "\n")
        print(line, flush=True)

    def checkpoint(args, reasons):
        scene, frame, current, seq, cut = args
        record = publish_chunk(
            out,
            scene,
            context,
            root,
            history,
            current,
            static,
            frame,
            seq,
            cut,
            entries,
            trajectory,
            voxel,
            guard,
        )
        emit(
            dict(
                event="first_chunk_ready" if len(entries) == 1 else "snapshot_ready",
                reason=reasons,
                frame_id=frame["frame_id"],
                valid_frames=len(history),
                load_backproject_ms=load_ms,
                fusion_ms=fuse_ms,
                **record,
            )
        )

    for seq, row in enumerate(rows):
        tick = time.perf_counter_ns()
        fid = row["frame_id"]
        try:
            # Only registered RGB-D and poses enter this path, even if other sensors exist.
            stamp = ns(row["timestamp_ns"])
            ds = ns(row.get("depth_timestamp_ns", stamp))
            check(row.get("depth_path"), "missing registered depth")
            check(
                ds <= limit and abs(ds - stamp) <= max_skew,
                "depth outside cutoff or sync tolerance",
            )
            cut = max(stamp, ds)
            first_time = min(stamp, ds)
            d = depth_rows[fid]
            check(
                d["registration"] == "rgb_aligned_optical_z"
                and d["unit"] == row["depth_unit"]
                and d["path"] == row["depth_path"]
                and ns(d["timestamp_ns"]) == ds,
                "inconsistent depth metadata",
            )
            f = dict(
                row,
                lidar_path=None,
                valid_path=None,
                dynamic_path=None,
                depth_timestamp_ns=str(ds),
            )
            if row.get("valid_path"):
                vs = ns(row.get("valid_timestamp_ns", stamp))
                check(vs <= limit and abs(vs - stamp) <= max_skew, "invalid mask time")
                f["valid_path"] = row["valid_path"]
                cut = max(cut, vs)
                first_time = min(first_time, vs)
            check(
                last_cut is None or cut > last_cut,
                "non-increasing accepted observation time",
            )
            scene = rig_sidecar(dict(doc, observations=[f], views=views), root, rig)
            f = scene["frames"][0]
            if bmeta:
                check(
                    np.allclose(
                        restore @ f["T_we"], pose(source_poses[fid]), atol=1e-6, rtol=0
                    ),
                    "source vs rig pose mismatch",
                )
            x, c, m = observation(root, f)
            check(len(x) > 0, "no valid positive depth samples")
        except (KeyError, ValueError, TypeError, IndexError, OSError) as exc:
            diagnostics.append(
                dict(
                    frame_id=fid,
                    timestamp_ns=str(row["timestamp_ns"]),
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            if (
                seq in keys
                and last_good
                and entries[-1]["observation_cutoff_ns"] != str(last_good[-1])
            ):
                checkpoint(last_good, keys[seq] + ["last_valid_before_boundary"])
            continue
        load_ms += (time.perf_counter_ns() - tick) / 1e6
        tick = time.perf_counter_ns()
        static = fused(static, x, c, voxel)
        fuse_ms += (time.perf_counter_ns() - tick) / 1e6
        if not views:
            views = default_views(rig["cams"][camera], shift @ f["T_we"])
            scene = rig_sidecar(dict(doc, observations=[f], views=views), root, rig)
        history.append(
            dict(
                frame_id=fid,
                camera_id=camera,
                rgb_ns=str(stamp),
                first_ns=str(first_time),
                last_ns=str(cut),
                depth_unit=f["depth_unit"],
                dynamic_mask_supplied=False,
                points=len(x),
                resources={
                    k: dict(
                        path=f[k + "_path"],
                        capture_ns=str(f.get(k + "_timestamp_ns", stamp)),
                    )
                    for k in ("rgb", "depth", "valid")
                    if f.get(k + "_path")
                },
            )
        )
        (out / "web").mkdir(exist_ok=True)
        original = originals(
            out / "web",
            root,
            [(f, first_time, cut)],
            context,
            prefix=f"raw/g{seq:05d}-c",
        )
        photo = Path(original[0]["path"])
        (out / "build" / photo.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out / "web" / photo, out / "build" / photo)
        trajectory.append(
            dict(
                originals=original,
                epoch_ns=str(stamp),
                observed_until_ns=str(cut),
                observations=[
                    dict(
                        camera_id=camera,
                        frame_id=fid,
                        timestamp_ns=str(stamp),
                        T_we=f["T_we"].tolist(),
                        T_world_camera=f["T_world_camera"].tolist(),
                        source_rgb=f["rgb_path"],
                    )
                ],
            )
        )
        last_cut = cut
        last_good = (scene, f, (x, c, m), seq, cut)
        reasons = list(keys.get(seq, []))
        yaw = np.arctan2(f["T_we"][1, 0], f["T_we"][0, 0])
        if last_yaw is None:
            reasons.append("first_valid_rgbd")
            last_yaw = yaw
        elif abs(
            np.arctan2(np.sin(yaw - last_yaw), np.cos(yaw - last_yaw))
        ) >= np.deg2rad(25):
            reasons.append("turn_25deg")
            last_yaw = yaw
        if seq == len(rows) - 1:
            reasons.append("last")
        if reasons:
            checkpoint(last_good, reasons)
            if first_only:
                break
    if last_good and entries[-1]["observation_cutoff_ns"] != str(last_good[-1]):
        checkpoint(last_good, ["last_valid"])
    write(out / "diagnostics.json", diagnostics)
    emit(
        dict(
            event="complete" if entries else "unavailable",
            eligible_front_exposures=len(rows),
            attempted=len(history) + len(diagnostics),
            valid_frames=len(history),
            rejected=len(diagnostics),
            snapshots=len(entries),
            load_backproject_ms=load_ms,
            fusion_ms=fuse_ms,
        )
    )
    check(entries, "no publishable front RGB-D observation; see diagnostics.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("observations", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--camera")
    p.add_argument("--voxel", type=float, default=0.12)
    p.add_argument("--at-seconds", type=float, nargs="+", default=[5, 12.5, 18, 30])
    p.add_argument(
        "--duration-s",
        type=float,
        help="exclusive observation window from the first RGB timestamp",
    )
    p.add_argument("--first-only", action="store_true")
    p.add_argument("--unguarded", action="store_true")
    a = p.parse_args()
    stream(
        a.observations,
        a.output,
        a.camera,
        a.voxel,
        a.at_seconds,
        a.first_only,
        not a.unguarded,
        a.duration_s,
    )


if __name__ == "__main__":
    main()
