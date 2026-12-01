"""Fit D's voxel point cloud to RGB-D 0..3 and independently score observation 00004."""

import argparse
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image

from .frames import write_json
from .observed_view import evaluate

SHA = "4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b"


def run(archive, output, voxel=0.025):
    from cfsd.geometry.cloud import empty_cloud, fused, project

    if output.exists() or not np.isfinite(voxel) or voxel <= 0:
        raise ValueError("choose a new output directory and a positive voxel size")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError("unrecognized Redwood archive")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp, ZipFile(archive) as z:
        stage = Path(tmp) / "result"
        stage.mkdir()

        def read_image(name):
            with Image.open(io.BytesIO(z.read(name))) as im:
                return np.array(im)

        pairs = [s.split() for s in z.read("rgbd.match").decode().splitlines()]
        calibration = json.loads(z.read("camera_primesense.json"))
        K = np.asarray(calibration["intrinsic_matrix"]).reshape(3, 3).T
        lines = z.read("odometry.log").decode().splitlines()
        shape = (calibration["height"], calibration["width"])

        def camera(i):
            if (
                pairs[i] != [f"depth/{i:05}.png", f"color/{i:05}.jpg"]
                or int(lines[5 * i].split()[0]) != i
            ):
                raise ValueError("unpaired colour, depth or pose")
            return np.loadtxt(lines[5 * i + 1 : 5 * i + 5])

        def frame(i):
            depth, rgb = (read_image(name) for name in pairs[i])
            if depth.shape != shape or rgb.shape != (*shape, 3):
                raise ValueError("registered image size mismatch")
            return depth.astype(float) * 0.001, rgb

        cloud = empty_cloud()
        for i in range(4):
            pose = camera(i)
            depth, rgb = frame(i)
            v, u = np.nonzero(depth)
            rays = np.column_stack((u, v, np.ones_like(u))) @ np.linalg.inv(K).T
            world = (rays * depth[v, u, None]) @ pose[:3, :3].T + pose[:3, 3]
            cloud = fused(cloud, world, rgb[v, u], voxel)
        Image.fromarray(rgb).save(stage / "mapping-00003.png")
        # Pose 4 is used solely to render and score the frozen geometry.
        pose = camera(4)
        K_edge = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]]) @ K
        cam = dict(
            T_world_camera=pose, K=K_edge, image_width=shape[1], image_height=shape[0]
        )
        ids, v, u, depth = project(cloud[0], cam)
        pred = np.zeros(shape, np.float32)
        colors = np.zeros((*shape, 3), np.uint8)
        pred[v, u], colors[v, u] = depth, cloud[1][ids]
        observed, original = frame(4)
        stats = evaluate(pred, colors, observed, original, stage)
        data = dict(
            dataset="Open3D SampleRedwoodRGBDImages",
            source="public_rendered_indoor_rgbd_augmented_icl_nuim_livingroom1",
            archive_sha256=SHA,
            mapping=[0, 1, 2, 3],
            heldout=4,
            voxel_m=voxel,
            points=len(cloud[0]),
            T_world_camera=pose.tolist(),
            integer_center_K=K.tolist(),
            axial_unit="m",
            pose_translation_3_to_4_m=float(
                np.linalg.norm(pose[:3, 3] - camera(3)[:3, 3])
            ),
            read_members_sha256={
                n: hashlib.sha256(z.read(n)).hexdigest()
                for n in [
                    "odometry.log",
                    "rgbd.match",
                    "camera_primesense.json",
                    *sum(pairs[:5], []),
                ]
            },
            **stats,
        )
        write_json(stage / "score.json", data)
        stage.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--voxel", type=float, default=0.025)
    run(**vars(p.parse_args()))
