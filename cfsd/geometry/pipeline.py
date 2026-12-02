"""Causal snapshot builder; exporter/replay uses only the published bundle."""

from collections import defaultdict
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .handoff import calibration_context, originals, c_frame
from .sync import align, lidar_samples
from .visibility import apply_guard
from .cloud import empty_cloud, fused, observation, raster
from .inputs import check, load, ns, read, resource, write

EXPORTER = Path(__file__).resolve().parents[2] / "tools" / "export_web3d.py"


def write_ply(path, xyz, rgb):
    header = (
        "ply\nformat binary_little_endian 1.0\ncomment metres FLU, geometric point initialization\n"
        f"element vertex {len(xyz)}\nproperty float x\nproperty float y\nproperty float z\n"
        "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n"
    )
    data = np.empty(len(xyz), dtype=[("xyz", "<f4", (3,)), ("rgb", "u1", (3,))])
    data["xyz"], data["rgb"] = xyz, rgb
    with path.open("wb") as f:
        f.write(header.encode("ascii"))
        data.tofile(f)


def groups(scene, cutoff, max_skew):
    batches = defaultdict(list)
    for raw in scene["frames"]:
        stamp, epoch = ns(raw["timestamp_ns"]), ns(raw["epoch_ns"])
        if max(stamp, epoch) > cutoff:
            continue
        f = dict(raw)
        times = [stamp]
        for sensor in ("depth", "lidar", "dynamic", "valid"):
            if not f.get(sensor + "_path"):
                continue
            t = ns(f.get(sensor + "_timestamp_ns", stamp))
            # Geometry can be omitted independently. A mask belongs to the RGB exposure:
            # an unusable mask withdraws geometry, but the historical photograph survives.
            if t > cutoff or abs(t - stamp) > max_skew:
                f[sensor + "_path"] = None
                if sensor in ("dynamic", "valid"):
                    for channel in ("depth", "lidar", "dynamic", "valid"):
                        f[channel + "_path"] = None
                    times = [stamp]
                    break
            else:
                times.append(t)
        batches[epoch].append((f, min(times), max(times)))
    return batches


def snapshot(
    folder,
    scene,
    history,
    batch,
    static,
    current,
    voxel,
    epoch,
    cutoff,
    root,
    context,
    seq,
    conservative=False,
    fast_bundle=False,
):
    xyz, rgb, w = static
    latest, colors, dyn = current
    bundle = folder / "bundle"
    bundle.mkdir(parents=True)
    # The upstream exporter requires at least one static point (percentile bounds).
    check(len(xyz) > 0, "snapshot has no static geometry for the upstream exporter")
    save_bundle = np.savez if fast_bundle else np.savez_compressed
    save_bundle(
        bundle / "static.npz",
        xyz=xyz.astype("f4"),
        rgb=rgb,
        w=w.astype("f4"),
        sigma=voxel / 2,
    )
    write_ply(folder / "static.ply", xyz, rgb)
    (bundle / "objects").mkdir()
    np.savez_compressed(
        bundle / "objects/current.npz", xyz=latest[dyn].astype("f4"), rgb=colors[dyn]
    )
    (bundle / "front").mkdir()
    images = originals(folder, root, batch, context)
    front = next(
        (f for f, _, _ in batch if f["camera_id"] == context["front_camera_id"]), None
    )
    primary = batch[0][0] if front is None else front
    if front is not None:
        with Image.open(resource(root, front["rgb_path"])) as src:
            src.convert("RGB").save(bundle / "front/current.jpg", quality=92)
    frame = dict(
        t=(ns(primary["timestamp_ns"]) - ns(scene["origin_ns"])) * 1e-9,
        T_we=primary["T_we"].tolist(),
        front="front/current.jpg" if front is not None else None,
        objects="objects/current.npz",
    )
    snapshot_id = f"{scene['snapshot_id']}@{cutoff}"
    write(
        bundle / "timeline.json",
        dict(title=snapshot_id, frames=[frame], obj_sigma=voxel / 2),
    )
    views = {}
    for cam in scene["views"]:
        name = cam["request_id"]
        dest = folder / "views" / name
        dest.mkdir(parents=True)
        image, z, mask, dynamic, confirmed = raster(
            static, latest, colors, dyn, cam, voxel
        )
        if conservative:
            reason = apply_guard(image, z, mask, dynamic, confirmed)
            Image.fromarray(reason).save(dest / "rejection.png")
        undetermined = (
            mask & ~dynamic
            if any(not f["dynamic_mask_supplied"] for f in history)
            else np.zeros_like(mask)
        )
        Image.fromarray(image).save(dest / "rgb.png")
        for filename, data in [
            ("support", mask),
            ("dynamic", dynamic),
            ("current", confirmed),
            ("undetermined", undetermined),
        ]:
            Image.fromarray(data.astype("u1") * 255).save(dest / (filename + ".png"))
        np.save(dest / "depth.npy", z)
        views[name] = dict(
            view_type=cam.get("view_type", name),
            K=cam["K"].tolist(),
            T_world_camera=cam["T_world_camera"].tolist(),
            size=[cam["image_width"], cam["image_height"]],
            coverage=float(mask.mean()),
            rejection=f"views/{name}/rejection.png" if conservative else None,
            dynamic_pixels=int(dynamic.sum()),
            rgb=f"views/{name}/rgb.png",
            depth=f"views/{name}/depth.npy",
            support=f"views/{name}/support.png",
            dynamic=f"views/{name}/dynamic.png",
            dynamic_undetermined=f"views/{name}/undetermined.png",
            c_frame=f"views/{name}/frame.json",
            confirmed_at_snapshot=f"views/{name}/current.png",
        )
    meta = dict(
        scene_id=scene["scene_id"],
        input_snapshot_id=scene["snapshot_id"],
        snapshot_id=snapshot_id,
        clock_domain=scene["clock_domain"],
        origin_ns=str(scene["origin_ns"]),
        observation_cutoff_ns=str(cutoff),
        observed_until_ns=str(max(ns(f["last_ns"]) for f in history)),
        epoch_ns=str(epoch),
        world_origin_m=scene["world_origin_m"],
        axes="FLU",
        units="m",
        T_we="row-major ego-to-local-world",
        pixel_center="half_integer",
        depth="optical Z metres; 0 unknown",
        source=scene["source"],
        source_frames=history,
        current_frames=[f["frame_id"] for f, _, _ in batch],
        profile=scene["input_profile"],
        layers={
            "front": "raw_observation (JPEG re-encoding)",
            "static": "geometric_reconstruction",
            "objects": "geometric_reconstruction",
            "views": "geometric_reconstruction",
            "ai_repair": False,
            "ai_completion": False,
        },
        observation_state="historical_snapshot",
        initialization="isotropic point initialization; untrained",
        static_points=len(xyz),
        dynamic_points=int(dyn.sum()),
        views=views,
        originals=images,
        **context,
    )
    for cam in scene["views"]:
        c_frame(folder / "views" / cam["request_id"], cam, meta, seq, frame["t"])
    write(folder / "source.json", meta)
    return meta


def build(
    path,
    output,
    cutoff=None,
    voxel=0.045,
    max_skew=50_000_000,
    front_camera=None,
    key_every=1,
    conservative=False,
    sync_rig=False,
    require_sync=False,
):
    check(voxel > 0 and np.isfinite(voxel) and max_skew >= 0, "invalid voxel/skew")
    scene = load(path, cutoff)
    limit = ns(scene["observation_cutoff_ns"])
    if cutoff is not None:
        limit = min(limit, ns(cutoff))
    context = calibration_context(scene, path.parent, front_camera)
    if (path.parent / "snapshot.json").is_file() and (
        path.parent / "lidar.json"
    ).is_file():
        lidar_samples(scene, path.parent)
    sync = (
        align(scene, path.parent, context["front_camera_id"], require_sync, limit)
        if sync_rig or require_sync or scene.get("sync_index_path")
        else None
    )
    check(type(key_every) is int and key_every >= 1, "invalid keyframe interval")
    eligible = groups(scene, limit, max_skew)
    check(eligible, "no eligible measured observations at cutoff")
    history, entries, static = [], [], empty_cloud()
    last_time = None
    trajectory = []
    previous_cameras = None
    for seq, (epoch, batch) in enumerate(sorted(eligible.items())):
        # Freeze exact membership using each epoch's acquired resources. Reject overlapping
        # batches: a later group must not retroactively provide an earlier "current" object.
        first = min(v for _, v, _ in batch)
        cutoff = max(epoch, max(v for _, _, v in batch))
        check(
            last_time is None or first > last_time,
            "overlapping rig epochs; explicit grouping required",
        )
        last_time = cutoff
        current = []
        for f, start, end in batch:
            if f.get("depth_path") or f.get("lidar_path"):
                x, c, d = observation(path.parent, f)
            else:
                x, c, _ = empty_cloud()
                d = np.empty(0, bool)
            current.append((x, c, d))
            history.append(
                dict(
                    frame_id=f["frame_id"],
                    camera_id=f["camera_id"],
                    rgb_ns=str(f["timestamp_ns"]),
                    first_ns=str(start),
                    last_ns=str(end),
                    lidar_frame=f.get("lidar_frame") if f.get("lidar_path") else None,
                    resources={
                        key: {
                            "path": f[key + "_path"],
                            "capture_ns": str(
                                f.get(key + "_timestamp_ns", f["timestamp_ns"])
                            ),
                        }
                        for key in ("rgb", "depth", "lidar", "valid", "dynamic")
                        if f.get(key + "_path")
                    },
                    depth_unit=f.get("depth_unit"),
                    dynamic_mask_supplied=bool(f.get("dynamic_path")),
                    points=len(x),
                )
            )
        x, c, d = (np.concatenate(parts) for parts in zip(*current))
        static = fused(static, x[~d], c[~d], voxel)
        cameras = [f["camera_id"] for f, _, _ in batch]
        keep = (
            seq % key_every == 0
            or seq == len(eligible) - 1
            or set(cameras) != previous_cameras
        )
        previous_cameras = set(cameras)
        source_images = originals(
            output, path.parent, batch, context, prefix=f"raw/g{seq:05d}-c"
        )
        trajectory.append(
            dict(
                originals=source_images,
                epoch_ns=str(epoch),
                observed_until_ns=str(cutoff),
                retained=keep,
                observations=[
                    dict(
                        frame_id=f["frame_id"],
                        camera_id=f["camera_id"],
                        timestamp_ns=str(f["timestamp_ns"]),
                        T_we=f["T_we"].tolist(),
                        T_world_camera=f["T_world_camera"].tolist(),
                    )
                    for f, _, _ in batch
                ],
            )
        )
        if len(static[0]) == 0:
            trajectory[-1]["retained"] = False
            continue
        if not keep:
            continue
        name = f"s{seq:05d}"
        folder = output / name
        meta = snapshot(
            folder,
            scene,
            history,
            batch,
            static,
            (x, c, d),
            voxel,
            epoch,
            cutoff,
            path.parent,
            context,
            seq,
            conservative,
        )
        entries.append(
            dict(
                snapshot_id=meta["snapshot_id"],
                observation_cutoff_ns=str(cutoff),
                path=name,
            )
        )
    if scene.get("sync_index_path"):
        write(
            output / "capture.json",
            {
                key: scene[key]
                for key in (
                    "scene_id",
                    "snapshot_id",
                    "input_sha256",
                    "primary_camera_id",
                    "camera_identity",
                    "source_descriptor",
                    "capture_world_mapping",
                    "clock_domain",
                )
            },
        )
    write(output / "trajectory.json", dict(**context, sync=sync, groups=trajectory))
    write(
        output / "index.json",
        dict(
            scene_id=scene["scene_id"],
            clock_domain=scene["clock_domain"],
            requested_cutoff_ns=str(limit),
            snapshots=entries,
        ),
    )


def export(build_dir, output, *, exporter=None):
    index = read(build_dir / "index.json")
    for entry in index["snapshots"]:
        name = entry["path"]
        check(
            Path(name).name == name and name not in ("", ".", ".."),
            "invalid snapshot path",
        )
        src = build_dir / name
        dst = output / name
        if exporter is not None:
            exporter(src / "bundle", dst)
        else:
            subprocess.run(
                [
                    sys.executable,
                    str(EXPORTER),
                    str(src / "bundle"),
                    str(dst),
                    "--no-tracks",
                ],
                check=True,
            )
        meta = read(src / "source.json")
        if (src / "originals").is_dir():
            shutil.copytree(src / "originals", dst / "originals")
        # Point exchange and image products stay with the build. Link by snapshot ID, not by host paths.
        write(dst / "source.json", {k: v for k, v in meta.items() if k != "views"})
    if (build_dir / "capture.json").is_file():
        shutil.copyfile(build_dir / "capture.json", output / "capture.json")
    if (build_dir / "raw").is_dir():
        shutil.copytree(build_dir / "raw", output / "raw")
    if (build_dir / "trajectory.json").is_file():
        shutil.copyfile(build_dir / "trajectory.json", output / "trajectory.json")
    write(output / "index.json", index)


def publish(function, output, *args, **kwargs):
    check(not output.exists(), f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        function(*args, output=stage, **kwargs)
        stage.rename(output)
