"""Registered measurements, z-buffer and one-vote-per-frame voxel fusion."""

import numpy as np
from PIL import Image

from rv.geom import inv_T
from .inputs import check, resource


def transform(points, t):
    return points @ t[:3, :3].T + t[:3, 3]


def project(points, cam):
    """Return nearest point indices, row, column and optical Z in row-major order."""
    p = transform(points, inv_T(cam["T_world_camera"]))
    idx = np.flatnonzero(np.isfinite(p).all(axis=1) & (p[:, 2] > 0))
    uv = (p[idx] @ cam["K"].T)[:, :2] / p[idx, 2, None]
    w, h = cam["image_width"], cam["image_height"]
    inside = ((uv >= 0) & (uv < [w, h])).all(axis=1)
    idx = idx[inside]
    u, v = np.floor(uv[inside]).astype(int).T
    pixel = v * w + u
    order = np.lexsort((p[idx, 2], pixel))
    _, first = np.unique(pixel[order], return_index=True)
    win = order[first]
    return idx[win], v[win], u[win], p[idx[win], 2]


def array(root, name):
    path = resource(root, name)
    if path.suffix == ".npy":
        return np.load(path, allow_pickle=False)
    with Image.open(path) as image:
        return np.array(image)


def mask(root, name, shape, default):
    if not name:
        return np.full(shape, default, dtype=bool)
    a = array(root, name)
    check(
        a.shape == shape and np.isin(a, [0, 255]).all(),
        "expected 0/255 aligned observation mask",
    )
    return a != 0


def observation(root, f):
    with Image.open(resource(root, f["rgb_path"])) as im:
        rgb = np.array(im.convert("RGB"))
    shape = (f["image_height"], f["image_width"])
    check(rgb.shape[:2] == shape, "RGB dimensions differ from rig")
    valid = mask(root, f.get("valid_path"), shape, True)
    moving = mask(root, f.get("dynamic_path"), shape, False)
    points, colors, dynamics = [], [], []
    depth = np.zeros(shape, dtype=float)
    if f.get("depth_path"):
        raw = array(root, f["depth_path"])
        check(raw.shape == shape and raw.dtype.kind in "iuf", "unaligned depth")
        unit = f["depth_unit"]
        check(unit in ("mm", "m"), "unknown depth unit")
        ok = valid & np.isfinite(raw) & (raw > 0) & (raw != f["depth_invalid_value"])
        v, u = np.nonzero(ok)
        z = raw[ok].astype(float) * (0.001 if unit == "mm" else 1)
        depth[ok] = z
        rays = (
            np.column_stack((u + 0.5, v + 0.5, np.ones(len(u))))
            @ np.linalg.inv(f["K"]).T
        )
        points.append(transform(rays * z[:, None], f["T_world_camera"]))
        colors.append(rgb[ok])
        dynamics.append(moving[ok])
    if f.get("lidar_path"):
        raw = array(root, f["lidar_path"])
        fields = f["lidar_fields"]
        check(
            raw.ndim == 2
            and raw.shape[1] == len(fields)
            and len(set(fields)) == len(fields)
            and set("xyz") <= set(fields),
            "invalid lidar fields",
        )
        xyz = transform(raw[:, [fields.index(c) for c in "xyz"]], f["T_world_lidar"])
        idx, v, u, z = project(xyz, f)
        keep = valid[v, u] & ((depth[v, u] == 0) | (z <= depth[v, u] + 0.05))
        points.append(xyz[idx[keep]])
        colors.append(rgb[v[keep], u[keep]])
        dynamics.append(moving[v[keep], u[keep]])
    check(points, "no measured geometry")
    return np.concatenate(points), np.concatenate(colors), np.concatenate(dynamics)


def reduce_voxels(xyz, rgb, weights, voxel, packed=False):
    """NumPy equivalent of rv.memory.PointMemory._reduce; safe signed voxel tuples."""
    cells = np.floor(xyz / voxel).astype(np.int64)
    keys = cells
    if packed and len(cells):
        lower = cells.min(axis=0)
        # Python integers keep the span check exact even for a very wide scene.
        nx, ny, nz = [int(hi) - int(lo) + 1 for lo, hi in zip(lower, cells.max(axis=0))]
        if nx * ny * nz <= np.iinfo(np.int64).max:
            x, y, z = (cells - lower).T
            keys = (x * ny + y) * nz + z
    _, inv = np.unique(keys, axis=0 if keys.ndim == 2 else None, return_inverse=True)
    w = np.bincount(inv, weights=weights)

    def mean(values):
        return np.column_stack(
            [np.bincount(inv, weights=v * weights) / w for v in values.T]
        )

    return mean(xyz), np.rint(mean(rgb)).astype(np.uint8), w


def fused(previous, xyz, rgb, voxel, packed=False):
    if not len(xyz):
        return previous
    x, c, w = reduce_voxels(xyz, rgb, np.ones(len(xyz)), voxel, packed)
    px, pc, pw = previous
    return reduce_voxels(
        np.vstack((px, x)),
        np.vstack((pc, c)),
        np.r_[np.minimum(pw, 8), np.ones(len(w))],
        voxel,
        packed,
    )


def empty_cloud():
    return np.empty((0, 3)), np.empty((0, 3), np.uint8), np.empty(0)


def raster(static, latest_xyz, latest_rgb, moving, cam, voxel):
    xyz, rgb, _ = static
    n = len(xyz)
    pts = np.vstack((xyz, latest_xyz[moving]))
    color = np.vstack((rgb, latest_rgb[moving]))
    idx, v, u, z = project(pts, cam)
    shape = cam["image_height"], cam["image_width"]
    image = np.zeros((*shape, 3), np.uint8)
    depth = np.zeros(shape, np.float32)
    dynamic = np.zeros(shape, bool)
    current = np.zeros(shape, bool)
    image[v, u], depth[v, u], dynamic[v, u] = color[idx], z, idx >= n
    _, v, u, z = project(latest_xyz, cam)
    current[v, u] = (depth[v, u] > 0) & (np.abs(depth[v, u] - z) <= np.sqrt(3) * voxel)
    return image, depth, depth > 0, dynamic, current
