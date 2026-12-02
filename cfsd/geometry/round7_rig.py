"""Prepare the frozen CAM02-only offline 3DGS input. Run from repo root with -m."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from rv.geom import inv_T
from rv.sources import load_rig

OBSERVED = "d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba"
SEEDS = {
    48000: "104b9c90b1e26f6777a0ba663c830152975e4cde15ef6b1c36fbe58bc357a45a",
    120000: "ac53fcff8e7bc85b007e2d601793c07c9c01cd7cbf6383e69391e49c93fbd2af",
}
CLEAN_SEEDS = {
    48000: SEEDS[48000],
    120000: "a1317ddfed5dc7df39c04a711976ed1e5491d36791830070c3ba50d748e23cba",
}
ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def checked(root, index, name):
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or digest(path) != index[name]:
        raise ValueError(f"unexpected input {name}")
    return path


def prepare(observed, snapshot, out, current_vehicle=False):
    index_path = observed / "SHA256SUMS"
    if digest(index_path) != OBSERVED:
        raise ValueError("expected B round 6 KITTI 0009 observed-only index")
    index = dict(
        line.split("  ", 1)[::-1] for line in index_path.read_text().splitlines()
    )
    capture = json.loads(checked(observed, index, "capture.json").read_text())
    calibration = json.loads(checked(observed, index, "calibration.json").read_text())
    frames = capture["frames"]
    ids = [r["source_index"] for r in frames]
    if ids != [i for i in range(51) if i % 5 != 4]:
        raise ValueError("unexpected temporal split")
    with np.load(snapshot / "bundle/static.npz", allow_pickle=False) as seed:
        arrays = {k: seed[k] for k in ("xyz", "rgb", "w", "sigma")}
    points = len(arrays["xyz"])
    seed_hash = hashlib.sha256(
        b"".join(v.tobytes() for v in arrays.values())
    ).hexdigest()
    if seed_hash != (CLEAN_SEEDS if current_vehicle else SEEDS).get(points):
        raise ValueError("R6 map initializer differs from fixed point budget")
    out.mkdir(parents=True, exist_ok=False)
    rig, bundle = out / "rig", out / "bundle"
    (rig / "rgb").mkdir(parents=True)
    (bundle / "front").mkdir(parents=True)
    (bundle / "objects").mkdir()
    cam = calibration["cameras"]["front"]
    K = np.array(frames[0]["K"])
    # gsplat samples at pixel centres (u+.5, v+.5). KITTI defines integer centres.
    K_edge = K.copy()
    K_edge[:2, 2] += 0.5
    rig_frames, timeline, source_rows = [], [], []
    t0 = int(frames[0]["timestamp_ns"])
    imu_lidar = np.array(calibration["lidars"]["velodyne"]["T_ego_sensor"])
    for f in frames:
        rgb = checked(observed, index, f["rgb_path"])
        dst = rig / f["rgb_path"]
        shutil.copyfile(rgb, dst)
        t = (int(f["timestamp_ns"]) - t0) / 1e9
        pose = np.array(f["T_world_ego"])
        if not np.array_equal(f["K"], K):
            raise ValueError("per-frame K differs")
        rig_frames.append([t, f["rgb_path"], pose.tolist()])
        # Estimate local road height for the original exporter's swept-ego carve.
        # Low percentile of measured returns near the vehicle, transformed to world.
        scan = np.load(checked(observed, index, f["lidar_path"]))[:, :3]
        ego = scan @ imu_lidar[:3, :3].T + imu_lidar[:3, 3]
        near = ego[(ego[:, 0] > 2) & (ego[:, 0] < 8) & (abs(ego[:, 1]) < 1.8)]
        ground = float(np.percentile(near @ pose[2, :3] + pose[2, 3], 10))
        timeline.append(dict(t=t, T_we=pose.tolist(), ground=ground))
        source_rows.append(
            dict(
                id=f["frame_id"],
                exposure_ns=f["timestamp_ns"],
                rgb_sha256=index[f["rgb_path"]],
            )
        )
    camera = dict(
        K=K_edge.tolist(),
        size=[frames[0]["image_width"], frames[0]["image_height"]],
        T_ego_cam=cam["T_ego_cam"],
    )
    put(
        rig / "rig.json",
        dict(
            name="offline-full-kitti-0009-cam02",
            cams={"CAM02": camera},
            frames={"CAM02": rig_frames},
        ),
    )
    scene = load_rig(str(rig))
    max_pose, max_pixel, max_depth, samples = 0.0, 0.0, 0.0, 0
    for f, cf in zip(frames, scene.frames["CAM02"], strict=True):
        ref = np.array(f["T_source_world_camera"])
        pose = cf.T_world_ego @ cf.T_ego_cam
        max_pose = max(max_pose, float(abs(ref - pose).max()))
        depth = np.load(checked(observed, index, f["depth_path"]))
        y, x = np.nonzero(depth)
        y, x = y[::83], x[::83]
        z = depth[y, x]
        optical = (np.column_stack((x, y, np.ones(len(x)))) @ np.linalg.inv(K).T) * z[
            :, None
        ]
        world = optical @ ref[:3, :3].T + ref[:3, 3]
        cw = inv_T(
            pose
        )  # exact upstream training transform, including its transpose convention
        pc = world @ cw[:3, :3].T + cw[:3, 3]
        uv = (pc @ cf.K.T)[:, :2] / pc[:, 2:3]
        max_pixel = max(max_pixel, float(abs(uv - np.column_stack((x, y)) - 0.5).max()))
        max_depth = max(max_depth, float(abs(pc[:, 2] - z).max()))
        samples += len(x)
    if max_pose > 1e-6 or max_pixel > 0.002 or max_depth > 0.001:
        raise ValueError(
            f"CAM02 alignment failed: {max_pose}, {max_pixel}, {max_depth}"
        )
    np.savez(bundle / "static.npz", **arrays, voxel=np.float32(0.075))
    put(
        bundle / "timeline.json",
        dict(
            title=f"offline-full-CAM02-{points}",
            frames=timeline,
            car=dict(length=4.65, width=1.9, height=1.47, rear_overhang=1.0),
        ),
    )
    geometry = out / "geometry-web"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/export_web3d.py"),
            str(bundle),
            str(geometry),
            "--max-static",
            str(points),
        ],
        check=True,
    )
    receipt = dict(
        observed_index_sha256=OBSERVED,
        budget=points,
        seed_arrays_sha256=seed_hash,
        input_npz_sha256=digest(bundle / "static.npz"),
        rig_sha256=digest(rig / "rig.json"),
        timeline_sha256=digest(bundle / "timeline.json"),
        geometry_spz_sha256=digest(geometry / "static.spz"),
        geometry_spz_bytes=(geometry / "static.spz").stat().st_size,
        checked_depth_samples=samples,
        max_pose_element_error=max_pose,
        max_pixel_error=max_pixel,
        max_z_error_m=max_depth,
        frames=source_rows,
    )
    if current_vehicle:
        from .vehicle_track import RAW09

        source = json.loads((snapshot / "source.json").read_text())
        if not source["snapshot_id"].endswith("-current-vehicle@1317042510149705771"):
            raise ValueError("expected the vehicle-separated final snapshot")
        receipt["loss_exclusions"] = {
            f"kitti-0009-{i:04d}": list(box) for i, box in RAW09.items()
        }
        receipt["vehicle_policy"] = "measured_current_v1"
    put(out / "input.json", receipt)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("observed", "snapshot", "out"):
        p.add_argument(key, type=Path)
    p.add_argument("--current-vehicle", action="store_true")
    prepare(**vars(p.parse_args()))
