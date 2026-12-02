"""Consume one self-contained RGB-D batch at a time. Linux CPU, single writer lock."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource as usage
import shutil
from tempfile import TemporaryDirectory
import time

import numpy as np
from PIL import Image

from .cloud import array, empty_cloud, fused, mask, transform
from .handoff import originals
from .inputs import K_edge, check, ns, pose, read, resource, write
from .pipeline import export, snapshot


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def identity(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def publish_link(target, link):
    temp = link.with_name("." + link.name + ".tmp")
    temp.unlink(missing_ok=True)
    temp.symlink_to(target)
    os.replace(temp, link)


def setup(out):
    (out / "versions").mkdir(exist_ok=True)
    for kind in ("build", "web"):
        folder = out / kind
        folder.mkdir(exist_ok=True)
        (folder / "raw").mkdir(exist_ok=True)
        for name in ("index.json", "trajectory.json"):
            if not (folder / name).is_symlink():
                (folder / name).symlink_to("../latest/" + name)


def measurements(packet, src, limits):
    header = packet["header"]
    cams = header["camera_directions"]
    frames = packet["frames"]
    check(0 < len(frames) <= len(cams) <= 8, "invalid batch camera count")
    check(len({f["camera_id"] for f in frames}) == len(frames), "duplicate camera")
    rows = []
    batch = []
    parts = []
    seen = set()
    total_raw = 0
    for data in frames:
        f = dict(data)
        cid = f["camera_id"]
        stamp = ns(f["timestamp_ns"])
        ds = ns(f["depth_timestamp_ns"])
        check(
            cid in cams and f["frame_id"] not in seen,
            "unknown camera or duplicate frame ID",
        )
        seen.add(f["frame_id"])
        check(
            f["depth_registration"] == "rgb_aligned_optical_z",
            "expected registered optical-Z depth",
        )
        check(
            abs(ds - stamp) <= int(header.get("max_skew_ns", 50_000_000)),
            "RGB/depth skew exceeds tolerance",
        )
        check(
            0 < f["image_width"] * f["image_height"] <= limits["pixels"],
            "pixel budget exceeded",
        )
        for kind in ("rgb", "depth"):
            asset = resource(src, f[kind + "_path"])
            check(
                asset.stat().st_size <= limits["pixels"] * 16 + 65536,
                "asset size exceeds pixel budget",
            )
            check(digest(asset) == f[kind + "_sha256"], "changed " + kind + " payload")
        # Validate dimensions before decoding or allocating image/depth buffers.
        with Image.open(resource(src, f["rgb_path"])) as im:
            check(
                im.size == (f["image_width"], f["image_height"]),
                "RGB/calibration size mismatch",
            )
        dp = resource(src, f["depth_path"])
        if dp.suffix == ".npy":
            depth = np.load(dp, mmap_mode="r", allow_pickle=False)
            check(
                depth.shape == (f["image_height"], f["image_width"]),
                "depth/calibration size mismatch",
            )
        else:
            with Image.open(dp) as im:
                check(
                    im.size == (f["image_width"], f["image_height"]),
                    "depth/calibration size mismatch",
                )
        f.update(
            T_we=pose(f["T_we"]),
            K=K_edge(f["K"], header["pixel_center"]),
            lidar_path=None,
            valid_path=None,
            dynamic_path=None,
        )
        f["T_world_camera"] = f["T_we"] @ pose(f["T_ego_camera"])
        raw_depth = array(src, f["depth_path"])
        check(
            raw_depth.dtype.kind in "iuf" and f["depth_unit"] in ("m", "mm"),
            "invalid metric depth",
        )
        valid = (
            np.isfinite(raw_depth)
            & (raw_depth > 0)
            & (raw_depth != f["depth_invalid_value"])
        )
        mask_time = (
            ns(data.get("valid_timestamp_ns", stamp))
            if data.get("valid_path")
            else stamp
        )
        if data.get("valid_path"):
            check(
                abs(mask_time - stamp) <= int(header.get("max_skew_ns", 50_000_000)),
                "invalid mask timestamp",
            )
            check(
                digest(resource(src, data["valid_path"])) == data["valid_sha256"],
                "changed validity mask",
            )
            valid &= mask(src, data["valid_path"], raw_depth.shape, True)
        ids = np.flatnonzero(valid)
        raw = len(ids)
        total_raw += raw
        if raw > limits["samples"]:
            ids = ids[
                np.arange(limits["samples"], dtype=np.int64) * raw // limits["samples"]
            ]
        v, u = np.unravel_index(ids, raw_depth.shape)
        rays = (
            np.column_stack((u + 0.5, v + 0.5, np.ones(len(u))))
            @ np.linalg.inv(f["K"]).T
        )
        z = raw_depth[v, u].astype(float) * (0.001 if f["depth_unit"] == "mm" else 1)
        x = transform(rays * z[:, None], f["T_world_camera"])
        with Image.open(resource(src, f["rgb_path"])) as picture:
            c = np.asarray(picture.convert("RGB"))[v, u]
        m = np.zeros(len(x), dtype=bool)
        if header.get("vehicle_layers") == "measured_current_v1" and data.get(
            "vehicle_mask"
        ):
            spec = data["vehicle_mask"]
            check(ns(spec["timestamp_ns"]) == stamp, "vehicle mask exposure mismatch")
            mp = resource(src, spec["path"])
            check(
                mp.suffix.lower() == ".png" and digest(mp) == spec["sha256"],
                "vehicle mask checksum mismatch",
            )
            with Image.open(mp) as im:
                check(
                    im.size == (f["image_width"], f["image_height"]) and im.mode == "L",
                    "vehicle mask must be single-channel and aligned",
                )
                labels = np.asarray(im)
            check(np.isin(labels, [0, 255]).all(), "vehicle mask must be binary")
            m = labels[v, u] == 255
        parts.append((x, c, m))
        batch.append((f, min(stamp, ds, mask_time), max(stamp, ds, mask_time)))
        rows.append(
            dict(
                frame_id=f["frame_id"],
                camera_id=cid,
                rgb_ns=str(stamp),
                first_ns=str(min(stamp, ds, mask_time)),
                last_ns=str(max(stamp, ds, mask_time)),
                points=len(x),
                valid_measurements=raw,
                depth_unit=f["depth_unit"],
                dynamic_mask_supplied=False,
                resources={
                    k: dict(
                        path=f[k + "_path"], sha256=f[k + "_sha256"], capture_ns=str(t)
                    )
                    for k, t in [("rgb", stamp), ("depth", ds)]
                },
            )
        )
        if header.get("vehicle_layers") == "measured_current_v1" and data.get(
            "vehicle_mask"
        ):
            rows[-1]["resources"]["vehicle_mask"] = dict(data["vehicle_mask"])
            rows[-1]["vehicle_points"] = int(m.sum())
        if data.get("valid_path"):
            rows[-1]["resources"]["valid"] = dict(
                path=data["valid_path"],
                capture_ns=str(mask_time),
                sha256=data["valid_sha256"],
            )
    return batch, rows, tuple(np.concatenate(v) for v in zip(*parts)), total_raw


def commit_view(out, dest):
    """Install immutable assets before changing the one visible generation pointer."""
    data = read(dest / "batch.json")
    ids_dir = out / "exposures"
    ids_dir.mkdir(exist_ok=True)
    for row in data["rows"]:
        (ids_dir / identity(row["frame_id"])).write_text(str(data["sequence"]))
    for kind in ("build", "web"):
        for photo in data["trajectory"]["originals"]:
            if photo["available"]:
                name = photo["path"]
                publish_link(
                    os.path.relpath(dest / name, (out / kind / name).parent),
                    out / kind / name,
                )
        if data["snapshot"]:
            key = data["snapshot"]["path"]
            publish_link(
                os.path.relpath(dest / kind / key, out / kind), out / kind / key
            )
    publish_link(os.path.relpath(dest, out), out / "latest")


def apply(
    out,
    path,
    *,
    voxel=0.12,
    samples=400000,
    points=150000,
    pixels=1048576,
    max_batches=1200,
    packed=False,
    exporter=None,
    available_at_ns=None,
    checkpoint_every=0,
):
    start = time.perf_counter()
    check(path.stat().st_size <= 1024 * 1024, "packet metadata exceeds 1 MiB")
    packet = read(path)
    check(packet["format"] == "diy-d-batch/1", "unsupported arrival")
    seq = packet["sequence"]
    if checkpoint_every and seq % checkpoint_every == 0:
        packet["keyframe"] = True
    if available_at_ns is not None:
        packet["available_at_ns"] = str(ns(available_at_ns))
    check(
        type(seq) is int and 0 <= seq < max_batches <= 10000,
        "session batch limit exceeded",
    )
    limits = dict(
        samples=samples, points=points, pixels=pixels, max_batches=max_batches
    )
    check(
        all(type(v) is int and v > 0 for v in limits.values())
        and np.isfinite(voxel)
        and voxel > 0,
        "invalid budget",
    )
    signature = identity([packet["header"], limits, voxel])
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise BlockingIOError(
                "session busy; retry the unacknowledged batch"
            ) from error
        for stale in out.glob(".incoming-*"):
            if stale.is_dir() and not stale.is_symlink():
                shutil.rmtree(stale)
        setup(out)
        latest = out / "latest"
        old = read(latest / "batch.json") if latest.exists() else None
        expect = old["sequence"] + 1 if old else 0
        check(
            not old or old["signature"] == signature, "session header or limits changed"
        )
        check(seq <= expect, f"retry after missing sequence {expect}")
        dest = out / "versions" / f"{seq:05d}"
        fingerprint = identity(
            {k: v for k, v in packet.items() if k != "received_unix_ns"}
        )
        if dest.exists():
            prior = read(dest / "batch.json")
            check(
                prior["fingerprint"] == fingerprint and prior["signature"] == signature,
                "conflicting replay",
            )
            for f in packet["frames"]:
                if packet["header"].get(
                    "vehicle_layers"
                ) == "measured_current_v1" and f.get("vehicle_mask"):
                    spec = f["vehicle_mask"]
                    check(
                        digest(resource(path.parent, spec["path"])) == spec["sha256"],
                        "changed replay vehicle mask",
                    )
                for k in ("rgb", "depth", "valid"):
                    if k == "valid" and not f.get("valid_path"):
                        continue
                    check(
                        digest(resource(path.parent, f[k + "_path"]))
                        == f[k + "_sha256"],
                        "changed replay payload",
                    )
            if seq == expect:
                commit_view(out, dest)
                if old:
                    (out / "versions" / f"{seq - 1:05d}" / "state.npz").unlink(
                        missing_ok=True
                    )
            return dict(
                status="duplicate" if seq < expect else "recovered", sequence=seq
            )
        decode_start = time.perf_counter()
        batch, rows, current, raw = measurements(packet, path.parent, limits)
        decode_ms = (time.perf_counter() - decode_start) * 1000
        ids_dir = out / "exposures"
        ids_dir.mkdir(exist_ok=True)
        for row in rows:
            mark = ids_dir / identity(row["frame_id"])
            check(
                not mark.exists() or int(mark.read_text()) == seq,
                "repeated exposure ID",
            )
        cut = max(b[2] for b in batch)
        if "available_at_ns" in packet:
            arrived = ns(packet["available_at_ns"])
            check(arrived >= cut, "release predates a measurement")
            cut = arrived
        check(
            not old or cut > int(old["cutoff_ns"]),
            "late batch crosses committed cutoff",
        )
        check(
            min(b[1] for b in batch) >= ns(packet["header"]["origin_ns"]),
            "observation precedes session origin",
        )
        header = packet["header"]
        check(
            header.get("projection_filter", "conservative")
            in ("conservative", "z_buffer"),
            "unknown projection filter",
        )
        tick = time.perf_counter()
        if old:
            with np.load(latest / "state.npz") as d:
                previous = tuple(d[k] for k in ("xyz", "rgb", "w"))
        else:
            previous = empty_cloud()
        x, colors, moving = current
        if moving.any():
            x, colors = x[~moving], colors[~moving]
        static = fused(previous, x, colors, voxel, packed=packed)
        excess = max(0, len(static[0]) - points)
        if excess:
            # Deterministically retain the closest occupied voxels to the arriving sensor.
            delta = static[0] - batch[0][0]["T_world_camera"][:3, 3]
            keep = np.argsort(np.einsum("ij,ij->i", delta, delta), kind="stable")[
                :points
            ]
            static = tuple(v[keep] for v in static)
        export_ms = snapshot_ms = spz_ms = index_ms = 0.0
        fuse_ms = 1000 * (time.perf_counter() - tick)
        key = f"s{seq:05d}"
        snap = None
        context = {
            k: header[k]
            for k in (
                "front_camera_id",
                "camera_directions",
                "T_source_world_local",
                "source_world_frame",
                "source_descriptor",
                "rig_translation_subtracted_m",
            )
        }
        wants_publish = (
            not old or packet.get("keyframe") or not old["has_snapshot"]
        ) and len(static[0]) > 0
        with TemporaryDirectory(dir=out, prefix=".incoming-") as temp:
            stage = Path(temp) / "batch"
            stage.mkdir()
            np.savez(stage / "state.npz", xyz=static[0], rgb=static[1], w=static[2])
            photos = originals(
                stage, path.parent, batch, context, prefix=f"raw/g{seq:05d}-c"
            )
            traj = dict(
                epoch_ns=str(batch[0][0]["timestamp_ns"]),
                observed_until_ns=str(cut),
                originals=photos,
                observations=[
                    dict(
                        frame_id=f["frame_id"],
                        camera_id=f["camera_id"],
                        timestamp_ns=f["timestamp_ns"],
                        T_we=f["T_we"].tolist(),
                        T_world_camera=f["T_world_camera"].tolist(),
                    )
                    for f, _, _ in batch
                ],
            )
            if wants_publish:
                history = [
                    read(out / "versions" / f"{i:05d}" / "batch.json")
                    for i in range(seq)
                ]
                ids = [v["frame_id"] for h in history for v in h["rows"]] + [
                    v["frame_id"] for v in rows
                ]
                check(len(ids) == len(set(ids)), "repeated exposure ID")
                views = []
                for v in header["views"]:
                    name = v["request_id"]
                    check(
                        name.isascii()
                        and name.replace("-", "").replace("_", "").isalnum(),
                        "unsafe view",
                    )
                    check(
                        0 < v["image_width"] * v["image_height"] <= pixels,
                        "view pixel budget exceeded",
                    )
                    views.append(
                        dict(
                            v,
                            K=K_edge(v["K"], header["pixel_center"]),
                            T_world_camera=pose(v["T_world_camera"]),
                        )
                    )
                scene = dict(header, views=views, input_profile="diy-d-batch/1")
                snap = dict(
                    path=key,
                    observation_cutoff_ns=str(cut),
                    snapshot_id=f"{header['snapshot_id']}@{cut}",
                )
                index = dict(
                    scene_id=header["scene_id"],
                    clock_domain=header["clock_domain"],
                    requested_cutoff_ns=str(cut),
                )
                export_start = time.perf_counter()
                meta = snapshot(
                    stage / "build" / key,
                    scene,
                    [v for h in history for v in h["rows"]] + rows,
                    batch,
                    static,
                    current,
                    voxel,
                    ns(batch[0][0]["timestamp_ns"]),
                    cut,
                    path.parent,
                    context,
                    seq,
                    header.get("projection_filter", "conservative") == "conservative",
                    fast_bundle=exporter is not None,
                )
                if header.get("depth_sampling") == "sparse_lidar_zbuffer":
                    measured = {}
                    for i, (frame, _, _) in enumerate(batch):
                        depth = array(path.parent, frame["depth_path"])
                        valid = (
                            np.isfinite(depth)
                            & (depth > 0)
                            & (depth != frame["depth_invalid_value"])
                        )
                        base = Path("measured") / f"camera-{i}"
                        folder = stage / "build" / key / base
                        folder.mkdir(parents=True)
                        np.save(folder / "optical-z.npy", np.where(valid, depth, 0))
                        Image.fromarray(valid.astype("uint8") * 255).save(
                            folder / "support.png"
                        )
                        measured[frame["camera_id"]] = dict(
                            depth=str(base / "optical-z.npy"),
                            unit=frame["depth_unit"],
                            support=str(base / "support.png"),
                            observed_pixels=int(valid.sum()),
                            pixels=int(valid.size),
                            pixel_center="half_integer",
                            K=frame["K"].tolist(),
                            T_world_camera=frame["T_world_camera"].tolist(),
                        )
                    meta["registered_measurements"] = measured
                    write(stage / "build" / key / "source.json", meta)
                write(stage / "build/index.json", dict(index, snapshots=[snap]))
                snapshot_ms = (time.perf_counter() - export_start) * 1000
                spz_start = time.perf_counter()
                if exporter is None:
                    export(stage / "build", stage / "web")
                else:
                    export(stage / "build", stage / "web", exporter=exporter)
                spz_ms = (time.perf_counter() - spz_start) * 1000
                index_start = time.perf_counter()
                export_ms = (time.perf_counter() - export_start) * 1000
                if "registered_measurements" in meta:
                    shutil.copytree(
                        stage / "build" / key / "measured",
                        stage / "web" / key / "measured",
                    )
                write(
                    stage / "index.json",
                    dict(
                        index,
                        snapshots=[h["snapshot"] for h in history if h["snapshot"]]
                        + [snap],
                    ),
                )
                write(
                    stage / "trajectory.json",
                    dict(context, groups=[h["trajectory"] for h in history] + [traj]),
                )
                index_ms = (time.perf_counter() - index_start) * 1000
            elif old:
                for name in ("index.json", "trajectory.json"):
                    if (latest / name).exists():
                        os.link(latest / name, stage / name)
            result = dict(
                sequence=seq,
                cutoff_ns=str(cut),
                snapshot=snap,
                has_snapshot=bool(snap or old and old["has_snapshot"]),
                sampled=len(current[0]),
                valid_measurements=raw,
                discarded_samples=raw - len(current[0]),
                evicted_voxels=excess,
                static_points=len(static[0]),
                fusion_ms=fuse_ms,
                decode_backproject_ms=decode_ms,
                build_export_ms=export_ms,
                snapshot_ms=snapshot_ms,
                spz_web_ms=spz_ms,
                index_ms=index_ms,
                packed_voxel_keys=packed,
                peak_rss_kib=usage.getrusage(usage.RUSAGE_SELF).ru_maxrss,
                coverage={k: v["coverage"] for k, v in meta["views"].items()}
                if snap
                else None,
            )
            write(
                stage / "batch.json",
                dict(
                    result,
                    signature=signature,
                    fingerprint=fingerprint,
                    rows=rows,
                    trajectory=traj,
                ),
            )
            write(
                stage / "event.json",
                dict(
                    result,
                    event=(
                        "first_chunk_ready"
                        if (not old or not old["has_snapshot"])
                        else "snapshot_ready"
                    )
                    if snap
                    else "batch_applied",
                    elapsed_to_staged_ms=1000 * (time.perf_counter() - start),
                    received_unix_ns=packet.get("received_unix_ns"),
                ),
            )
            stage.rename(dest)
        commit_view(out, dest)
        if old:
            (out / "versions" / f"{seq - 1:05d}" / "state.npz").unlink(missing_ok=True)
        return dict(
            result,
            wall_ms=1000 * (time.perf_counter() - start),
            ready_unix_ns=str(time.time_ns()),
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("session", type=Path)
    p.add_argument("packet", type=Path)
    p.add_argument("--voxel", type=float, default=0.12)
    p.add_argument("--samples", type=int, default=400000)
    p.add_argument("--packed", action="store_true")
    p.add_argument("--points", type=int, default=150000)
    a = p.parse_args()
    print(
        json.dumps(
            apply(
                a.session,
                a.packet,
                voxel=a.voxel,
                samples=a.samples,
                points=a.points,
                packed=a.packed,
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
