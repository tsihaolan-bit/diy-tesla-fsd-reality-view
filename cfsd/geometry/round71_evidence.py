"""Compare physical vehicle returns with a standalone SPZ and its separate current layer."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
from tools.export_web3d import decode_spz
from .cloud import project
from .round7_rig import digest, put
from .vehicle_track import kitti04_vehicle, raw09_vehicle


def nearest(query, tree, threshold=0.18):
    if not len(query) or tree is None:
        return 0
    return int((tree.query(query, k=1)[0] <= threshold).sum())


def side_image(xyz, rgb, timeline):
    # Same right-side camera offset and 60-degree vertical FOV as the viewer probe.
    W, H = 950, 400
    ego = np.asarray(timeline["frames"][0]["T_we"]).reshape(4, 4)
    yaw = np.arctan2(ego[1, 0], ego[0, 0])
    R = np.array(
        [[np.cos(yaw), -np.sin(yaw), 0], [np.sin(yaw), np.cos(yaw), 0], [0, 0, 1]]
    )
    origin = np.r_[ego[:2, 3], timeline["frames"][0]["ground"]]
    eye = origin + R @ np.array([1, -54, 12])
    target = origin + R @ np.array([1, 0, 0])
    forward = target - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    pose = np.eye(4)
    pose[:3, :3] = np.column_stack([right, down, forward])
    pose[:3, 3] = eye
    f = 0.5 * H / np.tan(np.pi / 6)
    idx, v, u, _ = project(
        xyz,
        dict(
            T_world_camera=pose,
            K=np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]]),
            image_width=W,
            image_height=H,
        ),
    )
    im = np.zeros((H, W, 3), np.uint8)
    im[v, u] = rgb[idx]
    return Image.fromarray(im), len(idx)


def audit(before, after, out, kind, observed=None):
    out.mkdir(parents=True, exist_ok=False)
    keys = [
        p["path"]
        for p in json.loads((after / "web/index.json").read_text())["snapshots"]
    ]
    chosen = {keys[0], keys[len(keys) // 2], keys[-1]}
    tracks, result = [], []
    panels = []
    for key in keys:
        av = after / "web" / key
        src = json.loads((after / "build" / key / "source.json").read_text())
        prior = json.loads((before / "build" / key / "source.json").read_text())
        assert (
            src["epoch_ns"] == prior["epoch_ns"]
            and src["observation_cutoff_ns"] == prior["observation_cutoff_ns"]
        )
        f = src["source_frames"][-1]
        assert f["resources"]["rgb"] == prior["source_frames"][-1]["resources"]["rgb"]
        if kind == "04":
            m = src["registered_measurements"]["front"]
            z = np.load(after / "build" / key / m["depth"])
            K, T = np.array(m["K"]), np.array(m["T_world_camera"])
            mask = kitti04_vehicle(z)
        else:
            ids = {
                r["frame_id"]: r
                for r in json.loads((observed / "capture.json").read_text())["frames"]
            }
            r = ids[f["frame_id"]]
            z = np.load(observed / r["depth_path"])
            K = np.array(r["K"])
            K[:2, 2] += 0.5
            T = np.array(r["T_source_world_camera"])
            mask = raw09_vehicle(z, r["source_index"])
        y, x = np.nonzero(z > 0)
        p = (
            np.column_stack([x + 0.5, y + 0.5, np.ones(len(y))]) @ np.linalg.inv(K).T
        ) * z[y, x, None]
        p = p @ T[:3, :3].T + T[:3, 3]
        current = p[mask[y, x]]
        # For raw 0009 the track starts after the middle checkpoint. Include all actual exposed
        # surfaces up to this cutoff, independent of the map's sample and eviction budgets.
        if kind == "09" and len(current):
            tracks = []
            for rr in ids.values():
                if int(rr["timestamp_ns"]) >= int(f["rgb_ns"]):
                    break
                zz = np.load(observed / rr["depth_path"])
                yy, xx = np.nonzero(raw09_vehicle(zz, rr["source_index"]))
                if len(xx):
                    tt = np.array(rr["T_source_world_camera"])
                    pp = (
                        np.column_stack([xx + 0.5, yy + 0.5, np.ones(len(xx))])
                        @ np.linalg.inv(K).T
                    ) * zz[yy, xx, None]
                    tracks.append(pp @ tt[:3, :3].T + tt[:3, 3])
        old = [
            prev
            for prev in tracks
            if len(current)
            and np.linalg.norm(np.median(prev, 0) - np.median(current, 0)) > 5.0
        ]
        if len(current):
            tracks.append(current)
        if key not in chosen:
            continue
        historical = np.vstack(old) if old else np.empty((0, 3))
        new = av / "static.spz"
        original = before / "web" / key / "static.spz"
        xx, cc, _, _ = decode_spz(original.read_bytes())
        nx, nc, _, _ = decode_spz(new.read_bytes())
        op = av / "objects/f00000.spz"
        ox, oc, _, _ = decode_spz(op.read_bytes())
        trees = [cKDTree(xx), cKDTree(nx), cKDTree(ox) if len(ox) else None]
        # Control: current observed returns at least 1 m from any labelled historical surface.
        bg = p[~mask[y, x]]
        if tracks:
            bg = bg[cKDTree(np.vstack(tracks)).query(bg)[0] > 1.0]
        stats = dict(
            snapshot=key,
            source=f["frame_id"],
            rgb_sha256=f["resources"]["rgb"]["sha256"],
            observation_cutoff_ns=src["observation_cutoff_ns"],
            original_spz_sha256=digest(original),
            fixed_static_sha256=digest(new),
            current_spz_sha256=digest(op),
            before_points=len(xx),
            after_static_points=len(nx),
            current_layer_points=len(ox),
            current_roi_returns=len(current),
            current_roi_matches=[nearest(current, t) for t in trees],
            old_roi_returns=len(historical),
            old_roi_matches=[nearest(historical, t) for t in trees],
            bg_returns=len(bg),
            bg_matches=[nearest(bg, t) for t in trees[:2]],
            current_median_xyz=np.median(current, 0).tolist() if len(current) else None,
        )
        tl = json.loads((av / "timeline.json").read_text())
        old_im, coverage0 = side_image(xx, cc, tl)
        new_im, coverage1 = side_image(np.vstack([nx, ox]), np.vstack([nc, oc]), tl)
        stats.update(
            side_supported_pixels=[coverage0, coverage1],
            before_bytes=original.stat().st_size,
            after_static_bytes=new.stat().st_size,
            object_bytes=op.stat().st_size,
        )
        result.append(stats)
        if key == keys[-1]:
            panels = [old_im, new_im]
    timings = {}
    for label, folder in [("before", before), ("after", after)]:
        rows = [
            json.loads(p.read_text())
            for p in sorted((folder / "versions").glob("*/batch.json"))
        ]
        timings[label] = dict(
            batches=len(rows),
            fusion_ms=sum(r["fusion_ms"] for r in rows),
            decode_backproject_ms=sum(r["decode_backproject_ms"] for r in rows),
            build_export_ms=sum(r["build_export_ms"] for r in rows),
        )
    put(
        out / "audit.json",
        dict(
            scene=kind,
            dist_threshold_m=0.18,
            history_min_separation_m=5,
            source_coordinate="local FLU metres",
            snapshots=result,
            timing=timings,
        ),
    )
    canvas = Image.new("RGB", (950, 2 * 210), "white")
    for j, (im, text) in enumerate(
        zip(panels, ["Original static SPZ", "Filtered static + current vehicle SPZ"])
    ):
        canvas.paste(im.crop((0, 100, 950, 285)), (0, j * 210 + 24))
        ImageDraw.Draw(canvas).text((8, j * 210 + 4), text, fill="black")
    canvas.save(out / "side-projection.png")
    with ZipFile(out / "fixed-web.zip", "w") as zip_out:
        for key in sorted(chosen):
            for f in sorted((after / "web" / key).rglob("*")):
                if f.is_file() and (
                    f.name in ("source.json", "static.spz", "timeline.json")
                    or f.suffix in (".spz", ".jpg", ".png", ".npy")
                ):
                    zip_out.writestr(
                        ZipInfo(key + "/" + str(f.relative_to(after / "web" / key))),
                        f.read_bytes(),
                        compress_type=ZIP_DEFLATED,
                    )
        notice = (
            Path(__file__).resolve().parents[2]
            / "reports/DIY-D/round7/KITTI-NOTICE.txt"
        )
        zip_out.writestr(ZipInfo("KITTI-NOTICE.txt"), notice.read_bytes())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("kind", choices=["04", "09"])
    p.add_argument("--observed", type=Path)
    audit(**vars(p.parse_args()))
