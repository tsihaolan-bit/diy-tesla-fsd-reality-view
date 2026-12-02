"""KITTI 04 measured-surface ablation and independent camera/laser controls."""

import argparse
import gzip
import hashlib
import itertools
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageSequence
from scipy.spatial import cKDTree

from .d_export import digest
from .frames import read_json, write_json

FLU = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]])
SHAPE = (370, 1226)
# Fixed maximum voxel association radius for D's 10 cm fused voxels.
RADIUS = 0.15


def xyz_blocks(blob):
    raw = gzip.decompress(blob)
    magic, version, n, sh, fb, flags, res = struct.unpack("<IIIBBBB", raw[:16])
    if (magic, version, sh, flags, res) != (0x5053474E, 2, 0, 0, 0) or len(
        raw
    ) != 16 + 19 * n:
        raise ValueError("expected R5 degree-zero legacy SPZ")
    blocks = []
    offset = 16
    for width in (9, 1, 3, 3, 3):
        blocks.append(np.frombuffer(raw, np.uint8, n * width, offset).reshape(n, width))
        offset += n * width
    b = blocks[0].astype(np.int32).reshape(n, 3, 3)
    fixed = b[:, :, 0] + (b[:, :, 1] << 8) + (b[:, :, 2] << 16)
    xyz = ((fixed ^ 0x800000) - 0x800000) / 2**fb
    return raw[:16], blocks, xyz


def subtract(blob, keep):
    if keep.all():
        return blob
    header, blocks, _ = xyz_blocks(blob)
    header = header[:8] + struct.pack("<I", int(keep.sum())) + header[12:]
    return gzip.compress(header + b"".join(b[keep].tobytes() for b in blocks), mtime=0)


def pixel_slice(box):
    x, y, X, Y = box
    return np.s_[y:Y, x:X]


def project(points, K, pose):
    optical = (points - pose[:3, 3]) @ pose[:3, :3]
    ids = np.flatnonzero(optical[:, 2] > 0.1)
    p = optical[ids]
    uv = np.floor((p @ K.T)[:, :2] / p[:, 2, None] + 0.5).astype(int)
    ok = ((uv >= 0) & (uv < SHAPE[::-1])).all(axis=1)
    return ids[ok], uv[ok, 1], uv[ok, 0], p[ok, 2]


def raster(points, K, pose):
    _, v, u, z = project(points, K, pose)
    grid = np.full(SHAPE, np.inf)
    np.minimum.at(grid, (v, u), z)
    grid[~np.isfinite(grid)] = 0
    return grid


def exposures(raw, seen, lock, hashes):
    seq = raw / "sequences/04"
    calib = {
        k: np.fromstring(v, sep=" ").reshape(3, 4)
        for k, v in (
            s.split(":", 1) for s in (seq / "calib.txt").read_text().splitlines() if s
        )
    }
    poses = np.loadtxt(raw / "poses/04.txt").reshape(-1, 3, 4)
    K = calib["P2"][:, :3]
    shift = np.linalg.solve(K, calib["P2"][:, 3])
    rows = {}
    for i in seen:
        path = seq / "velodyne" / f"{i:06}.bin"
        photo = seq / "image_2" / f"{i:06}.png"
        if any(digest(p) != hashes[str(p.relative_to(raw))] for p in (path, photo)):
            raise ValueError("source hashes changed")
        rawxyz = np.fromfile(path, dtype="<f4").reshape(-1, 4)[:, :3]
        optical = rawxyz @ calib["Tr"][:, :3].T + calib["Tr"][:, 3] + shift
        z = raster(optical, K, np.eye(4))
        pose = np.eye(4)
        pose[:3] = FLU @ poses[i]
        pose[:3, 3] -= pose[:3, :3] @ shift
        seed = z[pixel_slice(lock["van_seed_xyxy"])]
        if np.count_nonzero(seed) < 5:
            raise ValueError("van has insufficient seed returns")
        median = np.median(seed[seed > 0])
        extent = np.zeros(SHAPE, bool)
        extent[pixel_slice(lock["van_extent_xyxy"])] = True
        v, u = np.nonzero(extent & (abs(z - median) < lock["surface_tolerance_m"]))
        rays = np.column_stack((u, v, np.ones(len(v)))) @ np.linalg.inv(K).T
        world = (rays * z[v, u, None]) @ pose[:3, :3].T + pose[:3, 3]
        rows[i] = (pose, z, world, photo)
    return K, rows


def compare(pred, after, ref, roi):
    p, a, r = (v[roi] for v in (pred, after, ref))

    def one(z):
        hit = (z > 0) & (r > 0)
        return {
            "supported": int((z > 0).sum()),
            "paired": int(hit.sum()),
            "within_025m": int((np.abs(z[hit] - r[hit]) <= 0.25).sum()),
            "mae_m": float(np.abs(z[hit] - r[hit]).mean()) if hit.any() else None,
        }

    shared = (r > 0) & (p > 0) & (a > 0)
    return {
        "measured": int((r > 0).sum()),
        "common_pairs": int(shared.sum()),
        "common_mae_m": [
            float(np.abs(z[shared] - r[shared]).mean()) if shared.any() else None
            for z in (p, a)
        ],
        "before": one(p),
        "after": one(a),
        "changed_depth_pixels": int((p != a).sum()),
    }


def independent_old_sites(xyz, rows, cur, lock):
    """Measure occupancy independently of the 15 cm source association used for filtering."""
    mask = np.zeros(len(xyz), bool)
    center = np.median(rows[cur][2], axis=0)
    for j in range(4, cur, 5):
        track = rows[j][2]
        mid = np.median(track, axis=0)
        if np.linalg.norm(mid - center) < 6:
            continue
        # Half a vehicle length on either side of each independent rear-surface intercept.
        low, high = np.percentile(track, [5, 95], axis=0)
        low[0], high[0] = mid[0] - 2.2, mid[0] + 2.2
        mask |= ((xyz >= low) & (xyz <= high)).all(axis=1)
    # Independently observed envelope projected to the fixed virtual camera.
    eye = np.array(lock["eye_world_flu"])
    forward = np.array(lock["target_world_flu"]) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    width, height = lock["canvas"]
    focal = height / (2 * np.tan(np.deg2rad(30)))
    v = xyz - eye
    d = v @ forward
    front = np.flatnonzero(d > 0.1)
    u = np.floor(width / 2 + focal * (v[front] @ right) / d[front]).astype(int)
    y = np.floor(height / 2 - focal * (v[front] @ up) / d[front]).astype(int)
    good = (u >= 0) & (u < width) & (y >= 0) & (y < height)
    ids = front[good]
    idx = y[good] * width + u[good]
    order = np.lexsort((d[ids], idx))
    first = np.unique(idx[order], return_index=True)[1]
    visible = ids[order[first]]
    return {
        "splats": int(mask.sum()),
        "nearest_center_pixels": int(mask[visible].sum()),
    }


def witness(xyz, rows, K, indices):
    seen = np.zeros(len(xyz), bool)
    for j in indices:
        pose, grid, _, _ = rows[j]
        ids, v, u, z = project(xyz, K, pose)
        seen[ids[grid[v, u] > z + 1.0]] = True
    return int(seen.sum())


def measure(raw, export, lockfile, out):
    lock = read_json(lockfile)
    hashes = read_json(export / "raw-hashes.json")
    for rel in ("poses/04.txt", "sequences/04/calib.txt", "sequences/04/times.txt"):
        if digest(raw / rel) != hashes[rel]:
            raise ValueError("changed calibration/odometry")
    frames = read_json(export / "demo/frames.json")["snapshots"]
    movie = export / "demo/preview.gif"
    with Image.open(movie) as im:
        rendered = [
            {
                "rgba_sha": hashlib.sha256(f.convert("RGBA").tobytes()).hexdigest(),
                "duration_ms": f.info["duration"],
            }
            for f in ImageSequence.Iterator(im)
        ]
    if len(rendered) != len(frames) or len({f["rgba_sha"] for f in rendered}) != len(
        frames
    ):
        raise ValueError("duplicate or missing frame in the packaged road preview")
    cutoffs = [int(f["cutoff_ns"]) for f in frames]
    if not all(b > a for a, b in itertools.pairwise(cutoffs)) or len(
        {f["source_sha256"] for f in frames}
    ) != len(frames):
        raise ValueError("duplicate source epoch or source photo")
    K, rows = exposures(raw, range(51), lock, hashes)
    out.mkdir(parents=True, exist_ok=False)
    report = []
    for (snap, expected), (cur, test) in zip(
        lock["snapshots"].items(), lock["heldout_pairs"], strict=True
    ):
        path = export / "scene/web" / snap / "static.spz"
        source = read_json(export / "scene/build" / snap / "source.json")
        used = [int(f["frame_id"][-6:]) for f in source["source_frames"]]
        if digest(path) != expected or used[-1] != cur or any(i % 5 == 4 for i in used):
            raise ValueError("wrong cutoff or temporal holdout in map")
        blob = path.read_bytes()
        _, _, xyz = xyz_blocks(blob)
        car = rows[cur][2]
        close = cKDTree(car).query(xyz)[0]
        current = close <= RADIUS
        old = np.zeros(len(xyz), bool)
        if len(used) > 1:
            history = np.concatenate([rows[i][2] for i in used[:-1]])
            old = (cKDTree(history).query(xyz)[0] <= RADIUS) & (
                close > lock["protect_current_m"]
            )
        keep = ~old
        result = out / (snap + ".spz")
        result.write_bytes(subtract(blob, keep))
        _, packed, newxyz = xyz_blocks(result.read_bytes())
        _, orig, _ = xyz_blocks(blob)
        for a, b in zip(orig, packed, strict=True):
            np.testing.assert_array_equal(a[keep], b)
        measurements = {}
        for role, i in (("current", cur), ("independent", test)):
            pose, z, _, photo = rows[i]
            pre, post = (raster(v, K, pose) for v in (xyz, newxyz))
            rois = {
                "all": [0, 0, SHAPE[1], SHAPE[0]],
                "van": lock["van_extent_xyxy"],
                **lock["control_rois"],
            }
            if i != 0:
                del rois["forecourt_cars_frame0_only"]
            measurements[role] = {
                "frame": i,
                "photo_sha": digest(photo),
                "regions": {
                    name: compare(pre, post, z, pixel_slice(box))
                    for name, box in rois.items()
                },
            }
            if role == "current":
                image = Image.open(photo).convert("RGB")
                draw = ImageDraw.Draw(image)
                for name, box in rois.items():
                    if name != "all":
                        draw.rectangle(tuple(box), outline="yellow", width=2)
                        draw.text(
                            tuple(box[:2]),
                            name,
                            fill="yellow",
                            stroke_width=1,
                            stroke_fill="black",
                        )
                image.resize((920, 278)).save(out / (snap + "-source.jpg"), quality=90)
        report.append(
            {
                "snapshot": snap,
                "current": cur,
                "cutoff_ns": source["observation_cutoff_ns"],
                "before_sha": expected,
                "after_sha": digest(result),
                "points": len(xyz),
                "kept": int(keep.sum()),
                "source_associated_old_splats_before": int(old.sum()),
                "old_splats_after": int((old & keep).sum()),
                "current_body_splats_before": int(current.sum()),
                "current_body_splats_after": int((current & keep).sum()),
                "independent_vacated_envelopes_before": independent_old_sites(
                    xyz, rows, cur, lock
                ),
                "independent_vacated_envelopes_after": independent_old_sites(
                    newxyz, rows, cur, lock
                ),
                "source_epochs": used,
                "source_track_world_centers_m": [
                    np.median(rows[i][2], axis=0).tolist() for i in used
                ],
                "old_splats_with_later_measured_free_ray": witness(
                    xyz[old], rows, K, [cur]
                ),
                "old_splats_with_independent_free_ray": witness(
                    xyz[old], rows, K, [i for i in range(4, cur + 1, 5)]
                ),
                "measurements": measurements,
            }
        )
    write_json(
        out / "fix.json",
        {
            "scene": lock["scene"],
            "lock_sha": digest(lockfile),
            "raw_manifest": digest(export / "raw-hashes.json"),
            "demo_manifest": digest(export / "demo/frames.json"),
            "recorded_unique_epochs": len(cutoffs),
            "gif_sha": digest(movie),
            "decoded_gif": rendered,
            "source_association_m": RADIUS,
            "rows": report,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "export", "lockfile", "out"):
        p.add_argument(name, type=Path)
    measure(**vars(p.parse_args()))
