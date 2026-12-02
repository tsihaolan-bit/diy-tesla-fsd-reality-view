"""Reconstruct the first 51 synchronized exposures in KITTI odometry sequence 04."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import numpy as np
from PIL import Image
from .cloud import project
from .demo import render
from .inputs import K_edge, read, write
from .session import apply, digest
from .session_export import seal

MIRROR = "https://raw.githubusercontent.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/ODOMETRY/"
SEQ = "sequences/04/"
OPT_TO_FLU = np.array([[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])


def acquire(root):
    files = ["poses/04.txt", SEQ + "calib.txt", SEQ + "times.txt"] + [
        SEQ + f"{kind}/{i:06d}.{ext}"
        for i in range(51)
        for kind, ext in [("image_2", "png"), ("velodyne", "bin")]
    ]

    def get(name):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            with urlopen(MIRROR + name, timeout=45) as src:
                data = src.read(2_100_001)
            if len(data) > 2_100_000:
                raise ValueError("unexpected source size")
            p.write_bytes(data)
        return name, digest(p)

    with ThreadPoolExecutor(5) as pool:
        return dict(pool.map(get, files))


def package(out):
    """Bundle the actual road checkpoints for consumers who do not need the raw scans."""
    index = read(out / "scene/build/index.json")["snapshots"]
    with ZipFile(out / "checkpoints.zip", "w") as archive:

        def include(name, data):
            archive.writestr(
                ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=6
            )

        include(
            "NOTICE.txt",
            b"KITTI Vision Benchmark Suite, Andreas Geiger, Philip Lenz, Christoph Stiller, Raquel Urtasun et al. https://www.cvlibs.net/datasets/kitti/ . KITTI-derived camera images, coloured geometry, sparse registered depth and masks: CC BY-NC-SA 3.0 https://creativecommons.org/licenses/by-nc-sa/3.0/ . Changes: frame selection, calibration, projection, fusion and export. Source mirror: "
            + MIRROR.encode(),
        )
        for r in (index[0], index[len(index) // 2], index[-1]):
            key = r["path"]
            base = out / "scene/build" / key
            for name in (
                "source.json",
                "static.ply",
                "originals/c00.png",
                "measured/camera-0/optical-z.npy",
                "measured/camera-0/support.png",
            ):
                include(key + "/" + name, (base / name).read_bytes())
            include(
                key + "/static.spz",
                (out / "scene/web" / key / "static.spz").read_bytes(),
            )
            if read(base / "source.json")["dynamic_points"]:
                for name in (
                    "timeline.json",
                    "objects/f00000.spz",
                    "front/current.jpg",
                ):
                    include(
                        key + "/" + name, (out / "scene/web" / key / name).read_bytes()
                    )
            include(
                key + "/packet.json", (out / "bindings" / (key + ".json")).read_bytes()
            )


def build(raw, out, split_lead_vehicle=False):
    hashes = acquire(raw)
    out.mkdir(parents=True)
    (out / "bindings").mkdir()
    write(out / "raw-hashes.json", hashes)
    calib = {
        k: np.fromstring(v, sep=" ").reshape(3, 4)
        for k, v in (
            line.split(":", 1)
            for line in (raw / SEQ / "calib.txt").read_text().splitlines()
            if line.strip()
        )
    }
    K = calib["P2"][:, :3]
    shift = np.linalg.solve(K, calib["P2"][:, 3])
    cam0_from_color = np.eye(4)
    cam0_from_color[:3, 3] = -shift
    poses = np.loadtxt(raw / "poses/04.txt").reshape(-1, 3, 4)
    times = [
        str(int(Decimal(v) * 10**9))
        for v in (raw / SEQ / "times.txt").read_text().split()
    ]
    edge_k = K_edge(K.tolist(), "integer")

    def exposure(i):
        photo = raw / SEQ / f"image_2/{i:06d}.png"
        scan = raw / SEQ / f"velodyne/{i:06d}.bin"
        with Image.open(photo) as im:
            w, h = im.size
        lidar = np.fromfile(scan, dtype="<f4").reshape(-1, 4)[:, :3]
        optical = lidar @ calib["Tr"][:, :3].T + calib["Tr"][:, 3] + shift
        _, v, u, z = project(
            optical,
            dict(T_world_camera=np.eye(4), K=edge_k, image_width=w, image_height=h),
        )
        depth = np.zeros((h, w), np.float32)
        depth[v, u] = z
        return photo, depth, np.vstack((poses[i], [0, 0, 0, 1]))

    used = [i for i in range(51) if i % 5 != 4]
    with TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        for seq, i in enumerate(used):
            photo, depth, pose0 = exposure(i)
            h, w = depth.shape
            name = f"kitti04-{i:06d}"
            key = f"s{seq:05d}"
            photopath = tmp / "rgb.png"
            photopath.write_bytes(photo.read_bytes())
            dp = tmp / "depth.npy"
            np.save(dp, depth)
            header = dict(
                scene_id="kitti-odometry-04",
                snapshot_id="kitti04-first51",
                origin_ns=times[0],
                clock_domain="kitti_odometry_sequence_relative_ns",
                world_origin_m=[0, 0, 0],
                rig_translation_subtracted_m=[0, 0, 0],
                T_source_world_local=OPT_TO_FLU.T.tolist(),
                source_world_frame="sequence04_first_camera0_RDF",
                source="public_dataset",
                source_descriptor=dict(
                    acquisition="public_dataset",
                    container="directory_sequence",
                    nature="real",
                ),
                front_camera_id="front",
                camera_directions={"front": "front"},
                pixel_center="integer",
                views=[
                    dict(
                        request_id="start",
                        view_type="follow",
                        K=K.tolist(),
                        T_world_camera=(OPT_TO_FLU @ cam0_from_color).tolist(),
                        image_width=w,
                        image_height=h,
                    )
                ],
                depth_sampling="sparse_lidar_zbuffer",
                projection_filter="z_buffer",
            )
            frame = dict(
                frame_id=name,
                camera_id="front",
                K=K.tolist(),
                image_width=w,
                image_height=h,
                T_we=(OPT_TO_FLU @ pose0 @ OPT_TO_FLU.T).tolist(),
                T_ego_camera=(OPT_TO_FLU @ cam0_from_color).tolist(),
                timestamp_ns=times[i],
                depth_timestamp_ns=times[i],
                depth_unit="m",
                depth_registration="rgb_aligned_optical_z",
                depth_invalid_value=0,
                rgb_path=photopath.name,
                rgb_sha256=digest(photopath),
                depth_path=dp.name,
                depth_sha256=digest(dp),
            )
            if split_lead_vehicle:
                from .vehicle_track import kitti04_vehicle

                header["vehicle_layers"] = "measured_current_v1"
                header["snapshot_id"] += "-current-vehicle"
                mask = tmp / "current-vehicle.png"
                Image.fromarray(kitti04_vehicle(depth).astype("u1") * 255).save(mask)
                frame["vehicle_mask"] = dict(
                    path=mask.name, sha256=digest(mask), timestamp_ns=times[i]
                )
            packet = dict(
                format="diy-d-batch/1",
                sequence=seq,
                header=header,
                keyframe=seq % 5 == 0,
                frames=[frame],
            )
            path = tmp / "packet.json"
            write(path, packet)
            ack = apply(
                out / "live",
                path,
                voxel=0.10,
                samples=40000,
                points=120000,
                packed=True,
            )
            if ack["snapshot"]:
                write(out / "bindings" / (key + ".json"), packet)
    seal(out / "live", out / "scene")
    render(out / "scene", out / "demo", out / "bindings")
    package(out)
    val = []
    snapshots = read(out / "scene/web/index.json")["snapshots"]
    for i in range(4, 51, 5):
        _, measured, pose0 = exposure(i)
        twcam = OPT_TO_FLU @ pose0 @ cam0_from_color
        snap = next(
            r
            for r in reversed(snapshots)
            if int(r["observation_cutoff_ns"]) < int(times[i])
        )
        with np.load(out / "scene/build" / snap["path"] / "bundle/static.npz") as cloud:
            _, v, u, z = project(
                cloud["xyz"],
                dict(K=edge_k, T_world_camera=twcam, image_width=w, image_height=h),
            )
        ref = measured[v, u]
        errors = abs(z[ref > 0] - ref[ref > 0])
        val.append(
            dict(
                frame=i,
                timestamp_ns=times[i],
                snapshot=snap["path"],
                cutoff_ns=snap["observation_cutoff_ns"],
                measured=int((measured > 0).sum()),
                map_supported=len(z),
                unknown=w * h - len(z),
                paired=len(errors),
                mae_m=float(errors.mean()) if len(errors) else None,
                p95_m=float(np.percentile(errors, 95)) if len(errors) else None,
            )
        )
    write(
        out / "evaluation.json",
        dict(
            holdout=val,
            K=K.tolist(),
            size=[w, h],
            sensor_span_ns=str(int(times[50]) - int(times[0])),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--split-lead-vehicle", action="store_true")
    build(**vars(p.parse_args()))
