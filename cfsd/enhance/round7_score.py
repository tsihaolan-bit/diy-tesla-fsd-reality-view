"""Score CAM03 RGB edges, motion-compensated flicker and measured optical depth."""

import argparse
from pathlib import Path
from time import perf_counter

import av
import numpy as np
from cfsd.geometry.cloud import project
from PIL import Image

from .clip_quality import camera, world
from .d_export import digest
from .frames import read_json, write_json

ROIS = {
    "left": [80, 150, 400, 285],
    "center": [440, 140, 800, 290],
    "right": [850, 130, 1160, 285],
}


def lookup(target, z, other, other_z):
    """Return target/source pixels of surfaces observed at compatible optical depths."""
    xyz, v, u = world(target, z, 1)
    pose = np.asarray(other["T_source_world_camera"])
    optical = (xyz - pose[:3, 3]) @ pose[:3, :3]
    ids = np.flatnonzero(optical[:, 2] > 0)
    p = optical[ids]
    xy = np.floor((p @ np.asarray(other["K"]).T)[:, :2] / p[:, 2, None] + 0.5).astype(
        int
    )
    h, w = other_z.shape
    in_view = ((xy >= 0) & (xy < [w, h])).all(axis=1)
    x, y = xy[in_view].T
    ids = ids[in_view]
    d = other_z[y, x]
    tol = np.maximum(0.1, 0.02 * optical[ids, 2])
    same = (d > 0) & (np.abs(d - optical[ids, 2]) <= tol)
    return v[ids[same]], u[ids[same]], y[same], x[same]


def edges(rgb, truth, support):
    # Only compare gradients between adjacent, actually coloured pixels.
    gray = np.array(Image.fromarray(rgb).convert("L"), dtype=np.int16)
    ref = np.array(Image.fromarray(truth).convert("L"), dtype=np.int16)
    counts = np.zeros(4, dtype=np.int64)
    for y, x in ((1, 0), (0, 1)):
        a = np.s_[y:, x:]
        b = np.s_[: len(gray) - y, : gray.shape[1] - x]
        eligible = support[a] & support[b]
        pred = np.abs(gray[a] - gray[b]) >= 20
        target = np.abs(ref[a] - ref[b]) >= 20
        counts += [
            eligible.sum(),
            (eligible & pred & target).sum(),
            (eligible & pred & ~target).sum(),
            (eligible & ~pred & target).sum(),
        ]
    return counts.tolist()


def cloud(path):
    with path.open("rb") as stream:
        header = []
        while len(header) < 40:
            line = stream.readline().decode("ascii").strip()
            header.append(line)
            if line == "end_header":
                break
        if "format binary_little_endian 1.0" not in header or header[-7:] != [
            "property float x",
            "property float y",
            "property float z",
            "property uchar red",
            "property uchar green",
            "property uchar blue",
            "end_header",
        ]:
            raise ValueError("unexpected geometry PLY layout")
        n = int(
            next(line for line in header if line.startswith("element vertex ")).split()[
                -1
            ]
        )
        rows = np.fromfile(stream, dtype=[("xyz", "<f4", (3,)), ("rgb", "u1", (3,))])
        if len(rows) != n:
            raise ValueError("truncated geometry")
    return rows


def history(snapshots, t, offline=False):
    limit = min(int(t[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
    cut, path, meta, points = max(
        (s for s in snapshots if offline or s[0] <= limit), key=lambda s: s[0]
    )
    cam = camera(t)
    cam["T_world_camera"] = np.linalg.solve(
        meta["T_source_world_local"], cam["T_world_camera"]
    )
    ids, y, x, d = project(points["xyz"], cam)
    z = np.zeros((t["image_height"], t["image_width"]), np.float32)
    rgb = np.zeros((*z.shape, 3), np.uint8)
    z[y, x] = d
    rgb[y, x] = points["rgb"][ids]
    return rgb, z, path.name, cut


def make_totals(rows):
    sums = {}
    for row in rows:
        for k, v in row["regions"].items():
            sums[k] = np.asarray(v, dtype=float) + sums.get(k, 0)
    out = {}
    for k, v in sums.items():
        valid, covered, delta, paired, tp, fp, fn, matches, flicker, nrgb, rgbdiff = v
        out[k] = {
            "measured": int(valid),
            "depth_covered_count": int(covered),
            "coverage": covered / valid if valid else None,
            "depth_mae_m": delta / covered if covered else None,
            "edge_pairs": int(paired),
            "tp": int(tp),
            "fp": int(fp),
            "fn": int(fn),
            "edge_f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "flicker_matches": int(matches),
            "flicker_mae_255": flicker / (3 * matches) if matches else None,
            "rgb_pixels": int(nrgb),
            "rgb_mae_255": rgbdiff / (3 * nrgb) if nrgb else None,
        }
    return out


def load_snapshots(map_dir, lock):
    snapshots = []
    if map_dir is not None:
        for path in sorted(map_dir.glob("s*/source.json")):
            meta = read_json(path)
            if meta["scene_id"] != lock["scene"] or any(
                int(f["frame_id"][-4:]) % 5 == 4 for f in meta["source_frames"]
            ):
                raise ValueError("wrong scene or temporal holdout in history")
            snapshots.append(
                (
                    int(meta["observation_cutoff_ns"]),
                    path.parent,
                    meta,
                    cloud(path.parent / "static.ply"),
                )
            )
    return snapshots


def score(
    work,
    truth,
    output,
    mode,
    map_dir=None,
    generated=None,
    roi_file=None,
    intersection=False,
    common_map=None,
    common_diy=False,
):
    start = perf_counter()
    lock = read_json(work / "window.json")
    gt = {r["target"]["frame_id"]: r for r in read_json(truth / "truth.json")["rows"]}
    regions = read_json(roi_file) if roi_file else ROIS
    snapshots = load_snapshots(map_dir, lock)
    shared_map = load_snapshots(common_map, lock)
    container = None
    if mode == "generated":
        layer = read_json(generated / "layer.json")
        if (
            layer["window_sha"] != digest(work / "window.json")
            or layer["camera"] != lock["target_camera"]
            or layer["target_ids"] != [r["target"] for r in lock["frames"]]
            or layer["video_sha"] != digest(generated / "pred.mp4")
            or read_json(generated / "selection.json").get("layer_sha")
            != digest(generated / "layer.json")
        ):
            raise ValueError("generated result differs from the selected camera window")
        container = av.open(str(generated / "pred.mp4"))
        frames = container.decode(video=0)
    rows = []
    previous = None
    try:
        for rec in lock["frames"]:
            name = rec["target"]
            generated_rgb = (
                next(frames).to_image().convert("RGB") if container else None
            )
            if rec.get("trajectory") == "planned":
                continue
            entry = gt[name]
            t = entry["target"]
            if (
                rec["target_ns"] != t["timestamp_ns"]
                or not np.allclose(
                    rec["target_c2w"], t["T_source_world_camera"], atol=1e-10, rtol=0
                )
                or rec["target_K"] != t["K"]
            ):
                raise ValueError("target camera differs from evaluation")
            if intersection:
                from .round7_queries import SHARED

                wanted = (
                    SHARED
                    if "pose_only" in lock["indexes"]
                    and "d_pose_only" not in lock["indexes"]
                    else range(4, 45, 5)
                )
                if t["source_index"] not in wanted:
                    continue
            if (
                digest(truth / (name + ".png")) != entry["rgb_sha"]
                or digest(truth / (name + ".npy")) != entry["depth_sha"]
            ):
                raise ValueError("target truth corrupted")
            ref = np.array(Image.open(truth / (name + ".png")).convert("RGB"))
            z = np.load(truth / (name + ".npy"), allow_pickle=False)
            base = work / "diy" / name
            if (
                digest(base.with_suffix(".npy")) != rec["diy_depth_sha"]
                or digest(base.with_suffix(".png")) != rec["diy_rgb_sha"]
            ):
                raise ValueError("DIY source changed")
            diy = np.load(base.with_suffix(".npy"), allow_pickle=False)
            origin = rec["source"]
            cut = int(rec["source_ready_ns"])
            if mode in ("history", "offline-map"):
                rgb, pred, origin, cut = history(snapshots, t, mode == "offline-map")
            elif generated_rgb is not None:
                rgb = np.asarray(
                    generated_rgb.resize(ref.shape[:2][::-1], Image.Resampling.BILINEAR)
                )
                pred = None
            else:
                rgb = np.asarray(Image.open(base.with_suffix(".png")))
                pred = diy
            colored = np.ones(z.shape, bool) if pred is None else pred > 0
            if common_diy:
                colored &= diy > 0
            if shared_map:
                colored &= history(shared_map, t, mode == "offline-map")[1] > 0
            depthmask = np.zeros(z.shape, bool) if pred is None else colored & (z > 0)
            delta = np.zeros(z.shape, np.float32) if pred is None else np.abs(pred - z)
            error = rgb.astype(np.int16) - ref
            flicker = np.zeros(z.shape, np.int32)
            matched = np.zeros(z.shape, bool)
            if previous is not None:
                pt, pz, perror, ps = previous
                v, u, y, x = lookup(t, z, pt, pz)
                keep = colored[v, u] & ps[y, x]
                v, u, y, x = (i[keep] for i in (v, u, y, x))
                matched[v, u] = True
                flicker[v, u] = np.abs(error[v, u] - perror[y, x]).sum(axis=1)
            metrics = {}
            for region, box in {
                "all": [0, 0, z.shape[1], z.shape[0]],
                **regions,
            }.items():
                x0, y0, x1, y1 = box
                roi = np.s_[y0:y1, x0:x1]
                support = colored[roi]
                observed = depthmask[roi]
                metrics[region] = [
                    int((z[roi] > 0).sum()),
                    int(observed.sum()),
                    float(delta[roi][observed].sum(dtype=float)),
                    *edges(rgb[roi], ref[roi], support),
                    int(matched[roi].sum()),
                    int(flicker[roi].sum()),
                    int(support.sum()),
                    int(np.abs(error[roi][support]).sum()),
                ]
            visibility = {}
            if "visibility_sha" in entry:
                f = truth / (name + "-visibility.png")
                if digest(f) != entry["visibility_sha"]:
                    raise ValueError("CAM03 visibility mask changed")
                labels = np.asarray(Image.open(f))
                for label, mask in (
                    ("left_and_right", labels == 1),
                    ("new_to_right", labels >= 2),
                ):
                    valid = mask & (z > 0)
                    hit = valid & depthmask
                    visible_rgb = valid & colored
                    visibility[label] = {
                        "measured": int(valid.sum()),
                        "depth_hits": int(hit.sum()) if pred is not None else None,
                        "depth_abs_sum": float(delta[hit].sum(dtype=float))
                        if pred is not None
                        else None,
                        "rgb_hits": int(visible_rgb.sum()),
                        "rgb_abs_sum": int(np.abs(error[visible_rgb]).sum()),
                    }
            rows.append(
                {
                    "visibility": visibility,
                    "target": name,
                    "target_ns": rec["target_ns"],
                    "time_holdout": entry["time_holdout"],
                    "origin": origin,
                    "geometry_source_ready_ns": str(cut),
                    "truth_sha": entry["rgb_sha"],
                    "regions": metrics,
                }
            )
            previous = t, z, error, colored
        if container and next(frames, None) is not None:
            raise ValueError("extra generated frames")
    finally:
        if container:
            container.close()
    summary = make_totals(rows)
    if mode == "generated":
        for item in summary.values():
            item.update(coverage=None, depth_mae_m=None, depth_covered_count=None)
    write_json(
        output,
        {
            "mode": mode,
            "camera": "CAM03",
            "window_sha": digest(work / "window.json"),
            "seconds": perf_counter() - start,
            "common_diy": common_diy,
            "common_map": common_map.name if common_map else None,
            "region_xyxy": regions,
            "summary": summary,
            "columns": [
                "measured",
                "depth_hits",
                "depth_abs_sum",
                "neighbor_pairs",
                "edge_tp",
                "edge_fp",
                "edge_fn",
                "temporal_matches",
                "temporal_rgb_abs_sum",
                "rgb_pixels",
                "rgb_abs_sum",
            ],
            "rows": rows,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("work", "truth", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("mode", choices=("diy", "history", "offline-map", "generated"))
    for k in ("map-dir", "generated", "roi-file", "common-map"):
        p.add_argument("--" + k, type=Path)
    p.add_argument("--intersection", action="store_true")
    p.add_argument("--common-diy", action="store_true")
    args = p.parse_args()
    if (args.mode in ("history", "offline-map") and not args.map_dir) or (
        args.mode == "generated" and not args.generated
    ):
        p.error("supply the directory for the requested history or generated result")
    score(**vars(args))
