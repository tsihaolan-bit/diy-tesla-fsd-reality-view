"""Track-conditioned KITTI object memory; keep only currently observed instances."""

import math
from types import SimpleNamespace

import numpy as np
import torch

from open_reality.stream_map import StreamingGaussianMap


class Boxes(SimpleNamespace):
    def __len__(self):
        return len(self.uuids)


class CurrentObjects:
    def __init__(self, tracks):
        self.track = tracks
        self.memory = StreamingGaussianMap(
            torch.device("cpu"), object_voxel_m=0.04, object_refresh_m=0.08
        )
        self.memory.objects.keep = 0.32
        self.memory.objects.keep_moving = 0.24
        self.previous = {}

    def apply(self, frame, t, pts, colors, scale):
        xyz, rgb, radius, poses = self.apply_with_poses(frame, t, pts, colors, scale)
        return xyz, rgb, radius, len(poses)

    def apply_with_poses(self, frame, t, pts, colors, scale):
        entries = self.track["frames"][frame]
        specs = {int(s["id"]): s for s in self.track["tracks"]}
        candidates = []
        hits = np.zeros(len(pts), np.int32)
        for tid, x, y, z, yaw in entries:
            spec = specs[tid]
            if spec["static"] or spec.get("seen", 0) < 6:
                continue
            dims = np.asarray(self.track["types"][spec["type"]]) * spec["scale"]
            dims[0] *= spec.get("stretch", 1.0)
            center = np.array([x, y, z + dims[2] / 2])
            c, s = math.cos(yaw), math.sin(yaw)
            rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
            local = (pts - center) @ rot
            inside = (np.abs(local) < dims / 2 + [0.08, 0.08, 0.03]).all(1)
            prev = self.previous.get(tid)
            count = int(inside.sum())
            dt = t - prev[0] if prev else 0.0
            continuous = (
                prev is not None
                and prev[4] == frame - 1
                and 0 < dt <= 0.2
                and count >= 12
                and np.linalg.norm(center - prev[1]) < 20 * dt + 0.15
                and abs(math.atan2(math.sin(yaw - prev[2]), math.cos(yaw - prev[2])))
                < 0.25
            )
            streak = prev[3] + 1 if continuous else 1
            if count >= 12:
                self.previous[tid] = (t, center, yaw, streak, frame)
            hits[inside] += 1
            if streak >= 3:
                candidates.append((tid, center, rot, (center - prev[1]) / dt, inside))
        current = np.ones(len(pts), bool)
        accepted = []
        for tid, center, rot, velocity, inside in candidates:
            use = inside & (hits == 1)
            if use.sum() >= 12 and use.sum() == inside.sum():
                accepted.append((tid, center, rot, velocity, use))
                current[use] = False
        if not accepted:
            return pts, colors, scale, []

        def tensor(a):
            return torch.as_tensor(np.asarray(a), dtype=torch.float32)

        ids = [str(a[0]) for a in accepted]
        box = Boxes(
            uuids=ids,
            c=tensor([a[1] for a in accepted]),
            R=tensor([a[2] for a in accepted]),
            v=tensor([a[3] for a in accepted]),
            t_ref=torch.full((len(ids),), t, dtype=torch.float64),
            deformable=torch.zeros(len(ids), dtype=torch.bool),
        )
        ix = np.concatenate([np.flatnonzero(a[4]) for a in accepted])
        bi = np.concatenate([np.full(a[4].sum(), i) for i, a in enumerate(accepted)])
        obs = (
            tensor(pts[ix]),
            tensor(colors[ix]),
            tensor(scale[ix]),
            torch.from_numpy(bi),
            torch.full((len(ix),), t, dtype=torch.float64),
        )
        self.memory.update_objects(box, obs, t)
        memory = self.memory.objects
        at = memory.gather(t)
        visible = torch.isin(memory.tid, torch.tensor([memory.ids[k] for k in ids]))
        return (
            np.concatenate((pts[current], at.xyz[visible].numpy())),
            np.concatenate((colors[current], at.rgb[visible].numpy())),
            np.concatenate((scale[current], at.radius[visible].numpy())),
            [row for row in entries if str(row[0]) in ids],
        )
