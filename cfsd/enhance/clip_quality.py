"""Causal DIY replay and RGB-D holdout comparison on fixed per-camera exposure ledgers."""

import argparse
import itertools
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

from .d_export import digest
from .frames import asset, read_json, write_json
from .heldout import boundary, quantiles


def paired(capture, reference, camera, count=49):
    a, b = read_json(capture), read_json(reference)
    if (
        capture.parent.resolve() == reference.parent.resolve()
        or b.get("reconstruction_input") is True
        or (
            b.get("reconstruction_input") is not False
            and b.get("purpose") != "evaluation_only"
        )
        or any(a[k] != b[k] for k in ("clock_domain", "scene_id", "snapshot_id"))
    ):
        raise ValueError(
            "separate evaluation manifest in the same scene and clock required"
        )
    src = [r for r in a["frames"] if r["camera_id"] == camera]
    targets = b["frames"]
    if {r["frame_id"] for r in a["frames"]} & {r["frame_id"] for r in targets}:
        raise ValueError("target exposure also present in mapping")
    for rows in (src, targets):
        times = [int(r["timestamp_ns"]) for r in rows]
        if not times or any(x >= y for x, y in itertools.pairwise(times)):
            raise ValueError("missing or unordered exposures")
    pairs = []
    for t in targets:
        eligible = [
            r
            for r in src
            if max(int(r[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
            <= min(int(t[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
        ]
        if eligible and (
            not pairs or eligible[-1]["frame_id"] != pairs[-1][0]["frame_id"]
        ):
            pairs.append((eligible[-1], t))
        if len(pairs) == count:
            break
    if not pairs:
        raise ValueError("no causal pairs")
    return pairs


def pixels(root, row):
    rgb = np.array(Image.open(asset(root, row["rgb_path"])).convert("RGB"))
    path = asset(root, row["depth_path"])
    z = (
        np.load(path, allow_pickle=False)
        if path.suffix == ".npy"
        else np.array(Image.open(path))
    )
    z = z.astype(np.float32) * {"m": 1.0, "mm": 0.001}[row["depth_unit"]]
    if (
        z.shape != (row["image_height"], row["image_width"])
        or rgb.shape[:2] != z.shape
        or not np.isfinite(z).all()
        or z.min() < 0
    ):
        raise ValueError("invalid aligned RGB-D")
    return rgb, z


def world(row, z, step):
    from cfsd.geometry.inputs import pose

    v, u = np.nonzero(z[::step, ::step] > 0)
    v, u = v * step, u * step
    rays = np.column_stack((u, v, np.ones(len(u)))) @ np.linalg.inv(row["K"]).T
    T = pose(row["T_source_world_camera"])
    return (rays * z[v, u, None]) @ T[:3, :3].T + T[:3, 3], v, u


def camera(row):
    from cfsd.geometry.inputs import K_edge, pose

    return {
        "image_width": row["image_width"],
        "image_height": row["image_height"],
        "K": K_edge(row["K"], "integer"),
        "T_world_camera": pose(row["T_source_world_camera"]),
    }


def render(sources, target, step):
    from cfsd.geometry.cloud import project

    points, colors = [], []
    for r, rgb, z in sources:
        xyz, v, u = world(r, z, step)
        points.append(xyz)
        colors.append(rgb[v, u])
    ids, v, u, z = project(np.concatenate(points), camera(target))
    pred = np.zeros((target["image_height"], target["image_width"]), np.float32)
    color = np.zeros((*pred.shape, 3), np.uint8)
    pred[v, u], color[v, u] = z, np.concatenate(colors)[ids]
    return pred, color


def revealed(target, truth, source, depth):
    # Backproject each held-out measured surface; check for a nearer observed source surface.
    xyz, v, u = world(target, truth, 1)
    T = np.array(source["T_source_world_camera"])
    p = (xyz - T[:3, 3]) @ T[:3, :3]
    idx = np.flatnonzero(p[:, 2] > 0)
    xy = np.floor((p[idx] @ camera(source)["K"].T)[:, :2] / p[idx, 2, None]).astype(int)
    inside = ((xy >= 0) & (xy < [depth.shape[1], depth.shape[0]])).all(axis=1)
    x, y = xy[inside].T
    idx = idx[inside]
    blocked = (depth[y, x] > 0) & (p[idx, 2] > depth[y, x] + 0.05)
    mask = np.zeros_like(truth, bool)
    mask[v[idx[blocked]], u[idx[blocked]]] = True
    return mask


def summary(pred, color, rgb, z, disclose):
    valid, supported = z > 0, pred > 0
    common = valid & supported
    diff = pred - z
    edge = boundary(valid.astype("uint8"), z) & common
    return {
        "pixels": z.size,
        "supported": int(supported.sum()),
        "measured": int(valid.sum()),
        "common": int(common.sum()),
        "unknown_measured": int((valid & ~supported).sum()),
        "foreground_conflict": int((common & (diff < -0.05)).sum()),
        "behind_surface": int((common & (diff > 0.05)).sum()),
        "revealed": int(disclose.sum()),
        "revealed_missing": int((disclose & ~supported).sum()),
        "depth": quantiles(abs(diff[common])),
        "edge_common": int(edge.sum()),
        "edge_ghost_proxy": int(
            (
                (abs(diff[edge]) > 0.05)
                & (np.abs(color[edge].astype(float) - rgb[edge]).mean(axis=1) > 18)
            ).sum()
        ),
        "edge_depth": quantiles(abs(diff[edge])),
        "rgb_mae": float(np.abs(color[common].astype(float) - rgb[common]).mean())
        if common.any()
        else None,
    }


def run(capture, reference, output, camera_id, side=None, count=49):
    pairs = paired(capture, reference, camera_id, count)
    output.mkdir(parents=True, exist_ok=False)
    side_rows = [r for r in read_json(capture)["frames"] if r["camera_id"] == side]
    if side and not side_rows:
        raise ValueError(f"missing side camera {side}")
    frames, panels, costs, predictions = [], [], [], []
    previous = None
    for s, t in pairs:
        sources = [(s, *pixels(capture.parent, s))]
        if side:
            eligible = [
                r
                for r in side_rows
                if max(int(r[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
                <= min(int(t[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
            ]
            if not eligible:
                raise ValueError("no side observation before target")
            sources.append((eligible[-1], *pixels(capture.parent, eligible[-1])))
        rasters, timings = {}, {}
        for layout in range(1, len(sources) + 1):
            for step in (1, 2):
                arm = f"{layout}cam-s{step}"
                begin = perf_counter()
                rasters[arm] = render(sources[:layout], t, step)
                timings[arm] = perf_counter() - begin
        predictions.append(Image.fromarray(rasters["1cam-s1"][1]))
        # Only the evaluator reads target pixels.
        rgb, z = pixels(reference.parent, t)
        dis = revealed(t, z, s, sources[0][2])
        arms = {k: summary(*r, rgb, z, dis) for k, r in rasters.items()}
        dense = rasters["1cam-s1"][0]
        limited = rasters["1cam-s2"][0]
        lost = (dense > 0) & (limited == 0)
        mask = Image.fromarray((lost * 255).astype("uint8"))
        mask.save(output / (t["frame_id"] + "-lost.png"))
        cross = {}
        for name, (other, color) in rasters.items():
            shared = (dense > 0) & (other > 0) & (z > 0)
            cross[name] = {
                "common": int(shared.sum()),
                "front_dense": quantiles(abs(dense[shared] - z[shared])),
                "other": quantiles(abs(other[shared] - z[shared])),
                "rgb_mae": {
                    a: float(abs(c[shared].astype(float) - rgb[shared]).mean())
                    if shared.any()
                    else None
                    for a, c in (
                        ("front_dense", rasters["1cam-s1"][1]),
                        ("other", color),
                    )
                },
            }
        T = np.array(t["T_source_world_camera"])
        change = {}
        if previous:
            prev, ts = previous
            displacement = float(np.linalg.norm(T[:3, 3] - prev[:3, 3]))
            rotation = float(
                np.degrees(
                    np.arccos(
                        np.clip((np.trace(prev[:3, :3].T @ T[:3, :3]) - 1) / 2, -1, 1)
                    )
                )
            )
            dt = (int(t["timestamp_ns"]) - ts) * 1e-9
            change = {
                "dt_s": dt,
                "metres": displacement,
                "degrees": rotation,
                "jump": displacement / dt > 10 or rotation / dt > 180,
            }
        previous = T, int(t["timestamp_ns"])
        frames.append(
            {
                "target": t["frame_id"],
                "time": t["timestamp_ns"],
                "source": [r["frame_id"] for r, _, _ in sources],
                "source_times": [r["timestamp_ns"] for r, _, _ in sources],
                "cutoff_ns": str(
                    max(
                        max(int(r[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
                        for r, _, _ in sources
                    )
                ),
                "target_rgb": digest(asset(reference.parent, t["rgb_path"])),
                "target_depth": digest(asset(reference.parent, t["depth_path"])),
                "source_rgb": [
                    digest(asset(capture.parent, r["rgb_path"])) for r, _, _ in sources
                ],
                "source_depth": [
                    digest(asset(capture.parent, r["depth_path"]))
                    for r, _, _ in sources
                ],
                "lost_sha256": digest(output / (t["frame_id"] + "-lost.png")),
                "lost": int(lost.sum()),
                "cross": cross,
                "motion": change,
                "arms": arms,
            }
        )
        costs.append(timings)
        panel = Image.new("RGB", (480, 145))
        for i, (title, a) in enumerate(
            (
                ("Source RGB", sources[0][1]),
                ("DIY projected", rasters["1cam-s1"][1]),
                ("Held-out RGB", rgb),
            )
        ):
            thumb = Image.fromarray(a)
            thumb.thumbnail((160, 120))
            panel.paste(thumb, (160 * i, 25))
            ImageDraw.Draw(panel).text((160 * i + 2, 5), title, fill="white")
        panels.append(panel)
    durations = [
        max(10, round((int(b["time"]) - int(a["time"])) / 1e6))
        for a, b in itertools.pairwise(frames)
    ]
    durations.append(durations[-1] if durations else 100)
    predictions[0].save(
        output / "diy.gif",
        save_all=True,
        append_images=predictions[1:],
        duration=durations,
        loop=0,
    )
    panels[0].save(
        output / "replay.gif",
        save_all=True,
        append_images=panels[1:],
        duration=220,
        loop=0,
    )
    write_json(
        output / "quality.json",
        {
            "mapping": digest(capture),
            "evaluation": digest(reference),
            "diy_sha256": digest(output / "diy.gif"),
            "frames": frames,
        },
    )
    write_json(output / "timings.json", costs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "reference", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--camera-id", required=True)
    p.add_argument("--side")
    p.add_argument("--count", type=int, default=49)
    run(**vars(p.parse_args()))
