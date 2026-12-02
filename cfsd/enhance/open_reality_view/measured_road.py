"""Feed measured KITTI road samples to the upstream causal GroundMosaic."""

import numpy as np
import torch


def road_plane(scan, world_from_velodyne):
    # Keep the driven lane. Adjacent sidewalks, parked cars and the ego body cannot set the plane.
    x, y, z = scan.T
    lane = (x > 3) & (x < 50) & (abs(y) < 2.2) & (z > -2.5) & (z < -1.15)
    ground = scan[lane] @ world_from_velodyne[:3, :3].T + world_from_velodyne[:3, 3]
    if len(ground) < 150:
        return None
    design = np.column_stack((ground[:, :2], np.ones(len(ground))))
    keep = np.ones(len(ground), bool)
    for tol in (0.20, 0.12, 0.09):
        fit, _, _, _ = np.linalg.lstsq(design[keep], ground[keep, 2], rcond=None)
        keep = np.abs(ground[:, 2] - design @ fit) < tol
        if keep.sum() < 150:
            return None
    if np.max(x[lane][keep]) < 25 or np.linalg.norm(fit[:2]) > 0.22:
        return None
    # Flatten the measured road into z=0 without moving any x/y cell in the temporal mosaic.
    flatten = np.eye(4)
    flatten[2, [0, 1, 3]] = -fit
    return flatten


def enable_measured_road(root, data, poses, body_from_imu, ticks):
    from rv.compose import ground_mosaic
    from rv.runtime import run_dir

    cameras = ("image_02", "image_03")
    rows = data["frames"]
    ts = np.array([int(r["cameras"]["image_02"]["timestamp_ns"]) for r in rows])
    cache = root / "cache/v3_kitti-0009-multisensor_S_768"
    depth = [np.load(cache / f"{cam}.depth.npy", mmap_mode="r") for cam in cameras]
    rgb = [np.load(cache / f"{cam}.rgb.npy", mmap_mode="r") for cam in cameras]
    native_k = np.array([data["calibration"][cam]["K"] for cam in cameras])
    # Sample native pixels 2, 6, 10 ... at upstream grid centres.
    stride = 4
    grid_k = native_k.copy()
    grid_k[:, :2] /= stride
    cloud_to_ego = np.array(data["T_ego_velodyne"])
    original_config = run_dir.load_config

    def road_config(path, overrides=None):
        config = original_config(path, overrides)
        config["ground_mosaic"] = True
        return config

    class MeasuredRoad(ground_mosaic.GroundMosaic):
        def __init__(self, device, **kwargs):
            # Interpolate no further than two neighbouring 12.5 cm cells in either axis.
            super().__init__(device, cell=0.125, half=60.0, ground_tol=0.12, fill_cells=2)
            self.flatten = None

        def update(self, views, ground_z, ego_xyz):
            if views is None:
                return
            exposure_ns = round(float(views["t_cam"][0]) * 1e9)
            i = int(np.abs(ts - exposure_ns).argmin())
            if abs(ts[i] - exposure_ns) > 1000:
                raise ValueError("Ground mosaic did not receive the current CAM02 exposure")
            row = rows[i]
            cloud = np.fromfile(root / row["velodyne_path"], dtype="<f4").reshape(-1, 4)[:, :3]
            cutoff = int(ticks[i])
            world_from_lidar = poses.interp(int(row["velodyne_timestamp_ns"]), cutoff) @ body_from_imu @ cloud_to_ego
            self.flatten = road_plane(cloud, world_from_lidar)
            if self.flatten is None:
                return
            to_flat = np.array([self.flatten @ poses.interp(int(row["cameras"][c]["timestamp_ns"]), cutoff)
                                @ body_from_imu @ data["calibration"][c]["T_ego_cam"] for c in cameras])
            h, w = views["mov"].shape[1:]
            grid = (i, slice(stride // 2, stride * h, stride), slice(stride // 2, stride * w, stride))
            z = torch.tensor(np.array([d[grid] for d in depth]), device=self.dev)
            colors = torch.tensor(np.array([a[grid] for a in rgb]), device=self.dev).float() / 255
            # Only the calibrated, measured depth cache can support a road cell. Use upstream mover exclusions.
            measured = dict(D=z, rgb=colors, K=torch.tensor(grid_k, dtype=torch.float32, device=self.dev),
                            T_cw=torch.tensor(np.linalg.inv(to_flat), dtype=torch.float64, device=self.dev),
                            mov=views["mov"])
            super().update(measured, 0.0, ego_xyz)

        def render(self, K, T_wc, H, W, ground_z, max_d=60.0):
            if self.flatten is None:
                z = torch.zeros((H, W), device=self.dev)
                return torch.zeros((H, W, 3), device=self.dev), z.bool(), z
            return super().render(K, self.flatten @ T_wc, H, W, 0.0, max_d)

    run_dir.load_config = road_config
    ground_mosaic.GroundMosaic = MeasuredRoad
