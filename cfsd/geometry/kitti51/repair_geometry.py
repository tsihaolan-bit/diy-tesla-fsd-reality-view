"""Classify KITTI geometry against the recorded depth, object masks and timed LiDAR returns."""

import gzip
import json
import struct
from pathlib import Path

import torch
from open_reality.stream_map import StreamingGaussianMap

import cv2
import numpy as np
from scipy.spatial import cKDTree


class Splat:
    """Read the original exporter's degree-zero SPZ v2 without losing scale, rotation or opacity."""

    def __init__(self, path):
        raw = gzip.decompress(Path(path).read_bytes())
        self.header = list(struct.unpack_from("<IIIBBBB", raw))
        magic, version, count, degree, bits, _, _ = self.header
        if (magic, version, degree) != (0x5053474E, 2, 0) or len(
            raw
        ) != 16 + 19 * count:
            raise ValueError(f"Unsupported SPZ: {path}")
        self.fields = []
        offset = 16
        for width in (9, 1, 3, 3, 3):
            self.fields.append(
                np.frombuffer(raw, np.uint8, width * count, offset).reshape(
                    count, width
                )
            )
            offset += width * count
        pos = self.fields[0].reshape(-1, 3, 3).astype(np.int32)
        fixed = (
            pos[:, :, 0]
            | (pos[:, :, 1] << 8)
            | (pos[:, :, 2].astype(np.int8).astype(np.int32) << 16)
        )
        self.xyz = fixed.astype(np.float32) / (1 << bits)
        self.radius = np.exp(self.fields[3].astype(np.float32) / 16 - 10)
        self.rgb = np.clip(
            (self.fields[2] / 255 - 0.5) * (0.28209479177387814 / 0.15) + 0.5, 0, 1
        )

    def write(self, path, keep, radii=None):
        head = self.header.copy()
        head[2] = int(keep.sum())
        groups = self.fields.copy()
        if radii is not None:
            groups[3] = np.clip(
                np.rint((np.log(np.maximum(radii, 1e-6)) + 10) * 16), 0, 255
            ).astype(np.uint8)
        body = b"".join(g[keep].tobytes() for g in groups)
        Path(path).write_bytes(
            gzip.compress(
                struct.pack("<IIIBBBB", *head) + body, compresslevel=6, mtime=0
            )
        )


def transform(points, pose):
    return points @ pose[:3, :3].T + pose[:3, 3]


def project(xyz, camera, K, shape):
    p = (xyz - camera[:3, 3]) @ camera[:3, :3]
    h, w = shape
    ix = np.flatnonzero((p[:, 2] > 0.1) & (p[:, 2] <= 36))
    uv = np.rint((p[ix] @ K.T)[:, :2] / p[ix, 2:3]).astype(np.int32)
    good = (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    return ix[good], uv[good, 1], uv[good, 0], p[ix[good], 2]


class Observations:
    def __init__(self, archive, cache_root=None):
        self.rig = archive / "rig"
        self.meta = json.loads((self.rig / "capture.json").read_bytes())
        self.rows = self.meta["frames"]
        if len(self.rows) != 51 or tuple(self.meta["color_cameras"]) != (
            "image_02",
            "image_03",
        ):
            raise ValueError("Expected F's 51 front stereo exposures")
        self.cache = {}
        for cam in self.meta["color_cameras"]:
            folder = (cache_root or archive / "cache") / "v3_kitti-0009-multisensor_S_768"
            self.cache[cam] = [
                np.load(folder / f"{cam}.{k}.npy", mmap_mode="r")
                for k in ("depth", "mask")
            ]
        self.times = np.array([int(r["oxts_timestamp_ns"]) for r in self.rows])
        self.poses = np.array([r["T_world_ego_at_oxts"] for r in self.rows])
        self.origin = np.array(self.rows[0]["cameras"]["image_02"]["T_world_ego"])[
            :3, 3
        ]

    def scan(self, i):
        row = self.rows[i]
        stamp = int(row["velodyne_timestamp_ns"])
        j = np.searchsorted(self.times, stamp)
        if j == 0 or j == len(self.times):
            pose = self.poses[0 if j == 0 else -1]
        else:
            frac = (stamp - self.times[j - 1]) / (self.times[j] - self.times[j - 1])
            pose = (1 - frac) * self.poses[j - 1] + frac * self.poses[j]
            u, _, vh = np.linalg.svd(pose[:3, :3])
            pose[:3, :3] = u @ vh
        xyz = np.fromfile(self.rig / row["velodyne_path"], "<f4").reshape(-1, 4)[:, :3]
        return transform(xyz, pose @ self.meta["T_ego_velodyne"]) - self.origin

    def evidence(self, xyz, indices):
        # Votes are independent exposure groups. Both cameras together count at most once per group.
        n = len(xyz)
        counts = np.zeros((6, n), np.uint8)
        for i in indices:
            row = self.rows[i]
            scan = self.scan(i)
            votes = np.zeros((6, n), bool)
            for cam, (depth, masks) in self.cache.items():
                d = np.asarray(depth[i], np.float32)
                mask = masks[i]
                if mask.shape != d.shape:
                    raise ValueError("Cached mask and geometry resolution differ")
                k = np.array(self.meta["calibration"][cam]["K"], np.float32)
                camera = np.array(row["cameras"][cam]["T_world_camera"], np.float32)
                camera[:3, 3] -= self.origin
                _, y, x, z = project(scan, camera, k, d.shape)
                laser = np.full(d.shape, np.inf, np.float32)
                np.minimum.at(laser, (y, x), z)
                kernel = np.ones((3, 3), np.uint8)
                near = cv2.erode(laser, kernel)
                far = cv2.dilate(np.where(np.isfinite(laser), laser, 0), kernel)
                # Nielsen's positive 3x3 depth ratio, ignoring unknown depth at holes.
                lo = cv2.erode(np.where(d > 0, d, np.inf), kernel)
                hi = cv2.dilate(d, kernel)
                edge = hi / 1.10 > lo
                ix, y, x, z = project(xyz, camera, k, d.shape)
                tol = 0.12 + 0.012 * z
                delta = np.abs(d[y, x] - z)
                stable = (delta < tol) & (d[y, x] > 0)
                # Near a discontinuity, two endpoints cannot certify an intermediate point.
                measured = (
                    (np.abs(near[y, x] - z) < tol)
                    | (np.abs(far[y, x] - z) < tol)
                    | (np.abs(laser[y, x] - z) < tol)
                )
                free = (
                    (far[y, x] > 0)
                    & (near[y, x] > z + 2 * tol)
                    & np.isfinite(near[y, x])
                    & (far[y, x] < near[y, x] + 2 * tol)
                )
                dyn = mask[y, x].astype(bool)
                for dest, cond in zip(
                    votes,
                    (
                        measured,
                        free,
                        stable & ~dyn & ~edge[y, x],
                        stable & dyn,
                        stable & edge[y, x],
                        measured & ~dyn,
                    ),
                ):
                    dest[ix[cond]] = True
            counts += votes
        return counts


def clean(layer, votes, static):
    measured, free, background, dynamic, edge, static_laser = votes
    n = len(layer.xyz)
    if not n:
        return np.ones(0, bool), layer.radius, {}
    # Count local support only inside a small physical neighbourhood. A measured thin pole is protected.
    tree = cKDTree(layer.xyz)
    d, _ = tree.query(layer.xyz, k=min(6, n), workers=2)
    reach = d[:, -1] if n > 1 else np.full(n, np.inf)
    support = StreamingGaussianMap(
        torch.device("cpu"), min_neighbors=5, neighbor_cell_m=0.12
    )
    coords = torch.from_numpy(layer.xyz)
    dense = support._dense(coords, torch.ones(n, dtype=torch.bool)).numpy()
    isolated = ~dense
    wrong = (measured == 0) & (background == 0) & (free >= 2) & ((edge > 0) | isolated)
    if not static:
        wrong = (measured == 0) & (free > 0) & isolated & (edge > 0)
    duplicate = (
        (dynamic >= 2) & (background == 0) & (static_laser == 0)
        if static
        else np.zeros(n, bool)
    )
    # Only reduce a discordant unmeasured footprint if its major axis overwhelms local spacing.
    cap = np.maximum(0.04, 2 * reach)
    shrink = (
        (measured == 0) & (edge > 0) & (free > 0) & (layer.radius.max(axis=1) > cap)
    )
    radii = layer.radius.copy()
    radii[shrink] *= (cap[shrink] / radii[shrink].max(axis=1))[:, None]
    keep = ~(wrong | duplicate)
    return (
        keep,
        radii,
        dict(
            input=n,
            kept=int(keep.sum()),
            free_space_rejected=int(wrong.sum()),
            dynamic_static_overlap=int(duplicate.sum()),
            rescaled=int((shrink & keep).sum()),
            measured_static_supported=int((static_laser > 0).sum()),
            measured_static_kept=int(((static_laser > 0) & keep).sum()),
            measured_supported=int((measured > 0).sum()),
            measured_kept=int(((measured > 0) & keep).sum()),
        ),
    )


def sky_exclusions(original, filtered, target, votes):
    """Transfer an existing sky-filtered subset of the fixed F map into the export."""

    # Fixed-point coordinates convert to float exactly within KITTI's working volume.
    def keys(xyz):
        return np.ascontiguousarray(xyz).view(np.dtype((np.void, 12))).reshape(-1)

    raw, good = keys(original.xyz), keys(filtered.xyz)
    if not len(good) or len(good) >= len(raw) or not np.isin(good, raw).all():
        raise ValueError(
            "The sky reference must be a nonempty spatial subset of F's original untrained static map"
        )
    missing = ~np.isin(raw, good)
    if not missing.any():
        raise ValueError("Sky reference has no excluded source coordinates")
    if target is original:
        return missing & (votes[5] == 0)
    # Optimisation moves centres. Transfer the rejection only near a removed seed
    # and away from retained surfaces or independently range-supported geometry.
    dist_bad = cKDTree(original.xyz[missing]).query(target.xyz, workers=2)[0]
    dist_good = cKDTree(filtered.xyz).query(target.xyz, workers=2)[0]
    return (dist_bad <= 0.12) & (dist_good > 2 * dist_bad + 0.035) & (votes[0] == 0)
