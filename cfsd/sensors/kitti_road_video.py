"""Render a sealed KITTI Raw window at its recorded rate using Open Reality View.

Adapted from Agent C's fixed 010c61e KITTI adapter. The upstream checkout
supplies geometry and rendering.
"""
import argparse
from contextlib import nullcontext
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
COLOR = {"ring_front_center": "image_02", "ring_front_right": "image_03"}
CREDITS = "KITTI: A. Geiger, P. Lenz, C. Stiller, R. Urtasun. CC BY-NC-SA 3.0."


def transform(points, pose):
    return points @ pose[:3, :3].T + pose[:3, 3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("mp4", type=Path)
    parser.add_argument("--baseline", type=Path, help="Published original-cadence film; enables two-panel delayed rendering")
    parser.add_argument("--delay-s", type=float, default=1.0)
    args = parser.parse_args()
    if not np.isfinite(args.delay_s) or args.delay_s < 0:
        parser.error("--delay-s must be finite and non-negative")
    upstream = args.upstream.resolve()
    root = args.capture.resolve()
    if subprocess.check_output(["git", "-C", upstream, "rev-parse", "HEAD"], text=True).strip() != UPSTREAM:
        raise ValueError("Unexpected Open Reality View commit")
    subprocess.run(["git", "-C", upstream, "diff", "--quiet", "HEAD", "--"], check=True)
    if args.mp4.exists():
        raise FileExistsError(args.mp4)
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=root, check=True)
    data = json.loads((root / "capture.json").read_text())
    rows = data["frames"]
    rig = json.loads((root / "rig.json").read_text())
    cache = data["depth_cache_cli"]
    if list(rig["cams"]) != list(COLOR.values()) or len(rows) < 2:
        raise ValueError("Expected a multisensor KITTI window with both native color cameras")
    sys.path.insert(0, str(upstream))
    from rv.data import harness
    from rv.data.av2_log import AV2Log, CameraCalib
    from rv.geometry.se3 import PoseTrack
    from rv.viz import live_view

    # Release a synchronized KITTI group only when its last physical sensor has arrived.
    ticks = np.array([max(int(r["velodyne_timestamp_ns"]), int(r["oxts_timestamp_ns"]),
                          *(int(c["timestamp_ns"]) for c in r["cameras"].values())) for r in rows])
    if (np.diff(ticks) <= 0).any():
        raise ValueError("Sensor groups are not ordered by physical availability")
    delayed = None
    if args.baseline:
        from .kitti_delay import DelayComparison
        delayed = DelayComparison(ticks, rows, args.baseline, args.delay_s)
    caches = root / cache["cache"] / f"v3_{rig['name']}_{cache['model']}_{cache['depth_w']}"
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
                if self.depth[cam].shape != (len(rows), cal["size"][1], cal["size"][0]):
                    raise ValueError(f"Registered depth shape differs from the capture: {source}")
            self.lidar_ts = ticks
            self.ego_poses = PoseTrack([int(r["oxts_timestamp_ns"]) for r in rows], rotations, poses[:, :3, 3])

        def read_image(self, cam, ts_ns, scale):
            i = self.cam_ts[cam].searchsorted(ts_ns)
            if i == len(rows) or self.cam_ts[cam][i] != ts_ns:
                raise ValueError(f"Image timestamp is missing: {cam} {ts_ns}")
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
            self._ticks = ticks[:delayed.count] if delayed else ticks
            self.tick_rate_hz = 1e9 / np.median(np.diff(ticks))

        def display_time(self, idx):
            return delayed.display_time(idx)

        def display_pose(self, idx):
            now = self.display_time(idx)
            return self._log.ego_poses.interp(now, horizon_ns=now)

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
        container.metadata["title"] = f"KITTI Raw {data['dataset']} | sensor reconstruction"
        container.metadata["copyright"] = CREDITS
        container.metadata["comment"] = "Source-timed capture. Open Reality View, Copyright (c) 2026 Nicolai Nielsen."
        rate = Fraction(1e9 / float(np.median(np.diff(ticks)))).limit_denominator(10000)
        stream = container.add_stream("libx264", rate=rate)
        stream.width, stream.height = (1920, 588) if delayed else (960, 540)
        stream.pix_fmt = "yuv420p"
        stream.time_base = stream.codec_context.time_base = tb
        stream.options = {"crf": "18", "preset": "medium", "bf": "0"}
        recorded = []

        def encode(picture, tick):
            frame = av.VideoFrame.from_ndarray(picture, format="bgr24")
            frame.pts = int(round((int(tick) - int(ticks[0])) / 1000))
            frame.time_base = tb
            for packet in stream.encode(frame):
                container.mux(packet)
            recorded.append(tick)

        if delayed:
            for idx in range(delayed.first):
                encode(delayed.panel(idx), ticks[idx])

        def compose(fs, main_bgr, hud, layout):
            idx = fs.tick_idx + (delayed.first if delayed else 0)
            assert main_bgr.shape == (540, 960, 3) and idx == len(recorded)
            picture = main_bgr.copy()
            line = f"{data['dataset']} | {CREDITS}"
            cv2.putText(picture, line, (16, 523), cv2.FONT_HERSHEY_SIMPLEX, .42, (12, 12, 12), 3, cv2.LINE_AA)
            cv2.putText(picture, line, (16, 523), cv2.FONT_HERSHEY_SIMPLEX, .42, (240, 240, 240), 1, cv2.LINE_AA)
            encode(delayed.panel(idx, picture) if delayed else picture, ticks[idx])
            return original_compose(fs, main_bgr, hud, layout)

        live_view.compose = compose
        duration = (ticks[-1] - ticks[0]) / 1e9
        sys.argv = ["run_live.py", "--config", str(upstream / "configs/reality_view_av2_light.yaml"),
                    "--log_path", str(root), "--headless", "--no_record", "--name", data["dataset"],
                    "--sway_deg", "18", "--sway_period", str(4 * duration)]
        entry = delayed.render_entry(upstream) if delayed else nullcontext(upstream / "scripts/run_live.py")
        with entry as script:
            runpy.run_path(str(script), run_name="__main__")
        if delayed:
            if next(delayed.frames, None) is not None:
                raise ValueError("Reference contains extra display frames")
            delayed.baseline.close()
        if not np.array_equal(recorded, ticks):
            raise RuntimeError("Recorded timestamps differ from the KITTI group timestamps")
        for packet in stream.encode():
            container.mux(packet)
    part.replace(args.mp4)
    print(json.dumps({"mp4": str(args.mp4), "sequence": data["dataset"], "frames": len(recorded),
                      "source_span_seconds": duration, "render_seconds": time.perf_counter() - start,
                      "input_index_sha256": hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
