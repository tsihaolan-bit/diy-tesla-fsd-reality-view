"""Build a single measured KITTI snapshot using B's pinned sparse CAM2 projection."""

import argparse
from pathlib import Path
import shutil
from urllib.request import urlopen
import numpy as np
from cfsd.geometry.inputs import FLU_FROM_OPTICAL, check, read, write
from cfsd.geometry.session import apply, digest
from cfsd.geometry.session_export import seal


def run(work):
    from cfsd.sensors.road_probe import DEMO, HASHES, probe, _projection

    work.mkdir(parents=True)
    raw = work / "raw"
    raw.mkdir()
    for name, expected in HASHES.items():
        with urlopen(f"{DEMO}/{name}", timeout=30) as response:
            data = response.read(1500001)
        p = raw / name
        p.write_bytes(data)
        check(digest(p) == expected, "unexpected KITTI asset")
    diagnostic = probe(work / "calibrated", raw)
    src = work / "packet"
    src.mkdir()
    shutil.copyfile(raw / "000008.png", src / "rgb.png")
    shutil.copyfile(work / "calibrated/depth_sparse_m.npy", src / "depth.npy")
    P, C = _projection(raw / "000008.pkl")
    A = P @ np.linalg.inv(C)
    K = A[:3, :3]
    rect = C.copy()
    rect[:3, 3] += np.linalg.solve(K, A[:3, 3])
    # Optical centre offset implicit in CAM2's fourth projection column.
    np.testing.assert_allclose(K @ rect[:3], P[:3], atol=1e-8)
    to_lidar = np.linalg.inv(rect) @ np.linalg.inv(FLU_FROM_OPTICAL)
    w, h = diagnostic["size"]
    optical = FLU_FROM_OPTICAL.tolist()
    header = dict(
        scene_id="kitti-object-000008",
        projection_filter="z_buffer",
        depth_sampling="sparse_lidar_zbuffer",
        snapshot_id="kitti-local-scan",
        origin_ns="0",
        clock_domain="single_frame_display_ordinal",
        world_origin_m=[0, 0, 0],
        rig_translation_subtracted_m=[0, 0, 0],
        T_source_world_local=to_lidar.tolist(),
        source_world_frame="velodyne_of_frame_000008",
        source="public_dataset",
        source_descriptor=dict(
            nature="real", acquisition="dataset", container="directory_sequence"
        ),
        front_camera_id="CAM2",
        camera_directions={"CAM2": "front"},
        pixel_center="integer",
        views=[
            dict(
                request_id="front",
                view_type="front",
                K=K.tolist(),
                T_world_camera=optical,
                image_width=w,
                image_height=h,
            )
        ],
    )
    frame = dict(
        frame_id="kitti-000008",
        camera_id="CAM2",
        timestamp_ns="0",
        depth_timestamp_ns="0",
        K=K.tolist(),
        T_we=np.eye(4).tolist(),
        T_ego_camera=optical,
        image_width=w,
        image_height=h,
        depth_registration="rgb_aligned_optical_z",
        depth_unit="m",
        depth_invalid_value=0,
        rgb_path="rgb.png",
        depth_path="depth.npy",
        rgb_sha256=digest(src / "rgb.png"),
        depth_sha256=digest(src / "depth.npy"),
    )
    packet = src / "packet.json"
    write(
        packet,
        dict(
            format="diy-d-batch/1",
            sequence=0,
            keyframe=True,
            header=header,
            frames=[frame],
        ),
    )
    ack = apply(work / "live", packet, voxel=0.12)
    seal(work / "live", work / "scene")
    # Check the raw Velodyne point closest to the projected pixel centre among nearest returns.
    xyz = (
        np.fromfile(raw / "000008.bin", dtype="<f4").reshape(-1, 4)[:, :3].astype(float)
    )
    saved = np.load(work / "scene/web/s00000/measured/camera-0/optical-z.npy")
    np.testing.assert_array_equal(saved, np.load(src / "depth.npy"))
    projected = xyz @ P[:3, :3].T + P[:3, 3]
    z = projected[:, 2]
    valid = np.flatnonzero(z > 0)
    uv = projected[valid, :2] / z[valid, None]
    ij = np.floor(uv + 0.5).astype(int)
    ok = ((ij >= 0) & (ij < [w, h])).all(1)
    indices = valid[ok]
    uv = uv[ok]
    ij = ij[ok]
    depth = np.load(src / "depth.npy")
    match = np.flatnonzero(abs(depth[ij[:, 1], ij[:, 0]] - z[indices]) < 1e-5)
    j = match[np.argmin(np.linalg.norm(uv[match] - ij[match], axis=1))]
    u, v = ij[j]
    i = indices[j]
    point = (
        to_lidar
        @ FLU_FROM_OPTICAL
        @ np.r_[np.linalg.solve(K, [u, v, 1]) * depth[v, u], 1]
    )
    err = float(np.linalg.norm(point[:3] - xyz[i]))
    assert err < 0.01 and int(np.count_nonzero(depth)) == ack["valid_measurements"]
    write(
        work / "result.json",
        dict(
            input_hashes=HASHES,
            probe=diagnostic,
            packet_sha256=digest(packet),
            ack=ack,
            world_pose=None,
            capture_time=None,
            geometry_frame="single local Velodyne frame",
            known_pixel=[int(u), int(v)],
            source_point=xyz[i].tolist(),
            restored_point=point[:3].tolist(),
            pixel_quantization_error_m=err,
            spz_sha256=digest(work / "scene/web/s00000/static.spz"),
            ply_sha256=digest(work / "scene/build/s00000/static.ply"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    run(p.parse_args().output)
