"""Read Agent B's calibrated KITTI 0009 cache for the upstream Open Reality View live loop."""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

import av
import cv2
import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation


UPSTREAM = "cc9fc1d8308c6a20b905f36d86b42f77a170573f"
INPUT_INDICES = {
    "19555731159bc1bfe646b410f1bb9a021361cf759c8fd9bdcce5a6c0b5a0b7a0",
    "6e45c2da42b861a165d672db9d5e826a0a487eede53c5f8f3f0b4a03f7677666",
}
COLOR = {"ring_front_center": "image_02", "ring_front_right": "image_03"}


def transform(points, pose):
    return points @ pose[:3, :3].T + pose[:3, 3]


def observed_boxes(path, data, poses, ticks):
    tracks = json.loads(path.read_text())
    if tracks["dataset"] != data["dataset"] or tracks["coordinates"] != "world_FLU":
        raise ValueError("Track source sequence or coordinate convention differs from the capture")
    annotations = []
    for box in tracks["observations"]:
        i = box["frame"]
        if not 0 <= i < len(ticks):
            raise ValueError("Track frame is outside the capture")
        ts_camera = int(data["frames"][i]["cameras"]["image_02"]["timestamp_ns"])
        tick = int(ticks[i])
        if int(box["timestamp_ns"]) != ts_camera or ts_camera > tick:
            raise ValueError("Vehicle observation and CAM02 exposure differ")
        # The upstream oracle expects cuboid centres relative to the body at the release tick.
        body_from_world = np.linalg.inv(poses.interp(tick, tick))
        cx, cy, cz = transform(np.array(box["center_m"]), body_from_world)
        rot = Rotation.from_matrix(body_from_world[:3, :3]) * Rotation.from_euler("z", box["yaw"])
        qx, qy, qz, qw = rot.as_quat()
        length, width, height = box["size_m"]
        annotations.append(dict(timestamp_ns=tick, track_uuid=f"cam02-{box['track_id']}-{box.get('segment', 0)}",
                                category=box["category"], length_m=length, width_m=width, height_m=height,
                                tx_m=cx, ty_m=cy, tz_m=cz, qw=qw, qx=qx, qy=qy, qz=qz))
    if not annotations:
        return None
    table = pd.DataFrame.from_records(annotations)
    if table.duplicated(["timestamp_ns", "track_uuid"]).any():
        raise ValueError("Duplicate vehicle observation at one release tick")
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("mp4", type=Path)
    parser.add_argument("--tracks", type=Path, help="Observed world-space CAM02 vehicle boxes")
    parser.add_argument("--measured-road", action="store_true", help="Mosaic road holes from registered KITTI depth and RGB")
    args = parser.parse_args()
    upstream = args.upstream.resolve()
    root = args.capture.resolve()
    if subprocess.check_output(["git", "-C", upstream, "rev-parse", "HEAD"], text=True).strip() != UPSTREAM:
        raise ValueError("Unexpected Open Reality View commit")
    subprocess.run(["git", "-C", upstream, "diff", "--quiet", "HEAD", "--"], check=True)
    if hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest() not in INPUT_INDICES:
        raise ValueError("Unexpected B cache index")
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=root, check=True)
    data = json.loads((root / "capture.json").read_text())
    rows = data["frames"]
    sys.path.insert(0, str(upstream))
    from rv.data import harness
    from rv.data.av2_log import AV2Log, CameraCalib
    from rv.geometry.se3 import PoseTrack
    from rv.viz import live_view

    # Release a synchronized KITTI group only when its last physical sensor has arrived.
    ticks = np.array([max(int(r["velodyne_timestamp_ns"]), int(r["oxts_timestamp_ns"]),
                          *(int(c["timestamp_ns"]) for c in r["cameras"].values())) for r in rows])
    caches = root / "cache/v3_kitti-0009-multisensor_S_768"
    # KITTI's OXTS origin is the IMU; Open Reality View places the virtual car at road height.
    imu_from_body = np.eye(4)
    imu_from_body[2, 3] = -0.93
    body_from_imu = np.linalg.inv(imu_from_body)
    poses = np.array([r["T_world_ego_at_oxts"] for r in rows]) @ imu_from_body
    rotations = Rotation.from_matrix(poses[:, :3, :3]).as_quat()[:, [3, 0, 1, 2]]

    class KittiLog(AV2Log):
        def __init__(self, path, cameras):
            self.log_id = data["dataset"]
            self.cameras = tuple(COLOR)
            self.annotations = None
            self.cam_ts = {}
            self.calib = {}
            self.depth = {}
            for cam, source in COLOR.items():
                cal = data["calibration"][source]
                self.cam_ts[cam] = np.array([int(r["cameras"][source]["timestamp_ns"]) for r in rows])
                self.calib[cam] = CameraCalib(np.array(cal["K"]), np.zeros(3), *cal["size"],
                                              body_from_imu @ cal["T_ego_cam"])
                self.depth[cam] = np.load(caches / f"{source}.depth.npy", mmap_mode="r")
            self.lidar_ts = ticks
            self.ego_poses = PoseTrack([int(r["oxts_timestamp_ns"]) for r in rows], rotations, poses[:, :3, 3])
            if args.tracks:
                self.annotations = observed_boxes(args.tracks, data, self.ego_poses, ticks)

        def read_image(self, cam, ts_ns, scale):
            i = self.cam_ts[cam].searchsorted(ts_ns)
            image = cv2.imread(str(root / rows[i]["cameras"][COLOR[cam]]["image"]))
            if scale != 1 or image is None:
                raise ValueError("Expected a native rectified image")
            return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        def read_lidar(self, ts_ns):
            i = ticks.searchsorted(ts_ns)
            row = rows[i]
            body_from_world = np.linalg.inv(self.ego_poses.interp(ts_ns, ts_ns))
            lidar_at = int(row["velodyne_timestamp_ns"])
            lidar_pose = self.ego_poses.interp(lidar_at, ts_ns) @ body_from_imu @ data["T_ego_velodyne"]
            xyz = np.fromfile(root / row["velodyne_path"], dtype="<f4").reshape(-1, 4)[:, :3]
            points = [transform(xyz, body_from_world @ lidar_pose)]
            for cam, source in COLOR.items():
                # B registers gray stereo at each color camera, with real Velodyne depth taking precedence.
                # Sample the registered measurements on the upstream light configuration's 4 px grid.
                depth = self.depth[cam][i, ::4, ::4]
                y, x = np.nonzero(depth > 0)
                k = self.calib[cam].K
                rays = np.column_stack(((4 * x - k[0, 2]) / k[0, 0],
                                        (4 * y - k[1, 2]) / k[1, 1], np.ones(len(x))))
                optical = rays * depth[y, x, None]
                world_cam = row["cameras"][source]["T_world_camera"]
                points.append(transform(optical, body_from_world @ world_cam))
            return pd.DataFrame(np.concatenate(points).astype(np.float32), columns=["x", "y", "z"])

    class KittiReplay(harness.ReplayHarness):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._ticks = ticks
            self.tick_rate_hz = 1e9 / np.median(np.diff(ticks))

    if args.measured_road:
        from measured_road import enable_measured_road
        body_poses = PoseTrack([int(r["oxts_timestamp_ns"]) for r in rows], rotations, poses[:, :3, 3])
        enable_measured_road(root, data, body_poses, body_from_imu, ticks)

    harness.AV2Log = KittiLog
    harness.ReplayHarness = KittiReplay
    # Capture the completed native-size chase render before the dashboard scales it to 1440x810.
    original_compose = live_view.compose
    tb = Fraction(1, 1_000_000)
    os.environ.setdefault("RV_DEVICE", "cpu")
    cv2.setNumThreads(1)
    if not cv2.currentUIFramework():
        cv2.destroyAllWindows = lambda: None  # the upstream headless loop also calls GUI teardown
    args.mp4.parent.mkdir(parents=True, exist_ok=True)
    part = args.mp4.with_suffix(".partial.mp4")
    start = time.perf_counter()
    with av.open(str(part), "w", options={"movflags": "+faststart"}) as container:
        rate = Fraction(1e9 / float(np.median(np.diff(ticks)))).limit_denominator(10000)
        stream = container.add_stream("libx264", rate=rate)
        stream.width, stream.height, stream.pix_fmt = 960, 540, "yuv420p"
        stream.time_base = stream.codec_context.time_base = tb
        stream.options = {"crf": "18", "preset": "medium", "bf": "0"}
        recorded = []

        def compose(fs, main_bgr, hud, layout):
            assert main_bgr.shape == (540, 960, 3) and fs.tick_idx == len(recorded)
            frame = av.VideoFrame.from_ndarray(main_bgr, format="bgr24")
            frame.pts = int(round((fs.tick_ts_ns - int(ticks[0])) / 1000))
            frame.time_base = tb
            for packet in stream.encode(frame):
                container.mux(packet)
            recorded.append(fs.tick_ts_ns)
            return original_compose(fs, main_bgr, hud, layout)

        live_view.compose = compose
        duration = (ticks[-1] - ticks[0]) / 1e9
        sys.argv = ["run_live.py", "--config", str(upstream / "configs/reality_view_av2_light.yaml"),
                    "--log_path", str(root), "--headless", "--no_record", "--name", "kitti0009",
                    "--sway_deg", "18", "--sway_period", str(4 * duration)]
        runpy.run_path(str(upstream / "scripts/run_live.py"), run_name="__main__")
        if not np.array_equal(recorded, ticks):
            raise RuntimeError("Recorded timestamps differ from the KITTI group timestamps")
        for packet in stream.encode():
            container.mux(packet)
    part.replace(args.mp4)
    print(f"Generated {args.mp4} in {time.perf_counter() - start:.3f} s ({len(recorded)} frames)")


if __name__ == "__main__":
    main()
