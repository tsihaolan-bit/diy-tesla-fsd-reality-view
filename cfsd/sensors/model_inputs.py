"""Prepare StreetNVS and AnyView-DVS inputs from the same sealed robot segment."""

import argparse
from bisect import bisect_left
import csv
import hashlib
import json
from pathlib import Path
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory
import warnings

import numpy as np
from PIL import Image

from .capture_sequence import _index_hash
from .common import depth_metres, intrinsics, pose, read_json, require, size_of, source_file, write_json


FIELDS = ("rgb_path", "depth_path", "support_path")
STREET_FRAMES, ANYVIEW_FRAMES = 49, 41
STREET_SIZE = (832, 480)
CSV_FIELDS = ("video", "prompt", "cond_video", "cond_video_mask", "cond_video_depth",
              "cond_reference_image", "scene_id", "camera_id", "start_frame", "end_frame")


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _index(root, manifest_name):
    index = root / "SHA256SUMS"
    entries = {}
    for row in index.read_text().splitlines():
        sha, name = row.split("  ", 1)
        require(name not in entries, f"Duplicate index entry: {name}")
        entries[name] = sha
    manifest = root / manifest_name
    require(_digest(manifest) == entries[manifest_name], f"Changed input manifest: {manifest_name}")
    return read_json(manifest), entries, _digest(index)


def _frame(row, entries, role):
    k = intrinsics(row["K"], "integer")
    c2w = pose(row["T_source_world_camera"], "camera-to-world")
    return {
        "frame_id": row["frame_id"], "partition": role, "timestamp_ns": row["timestamp_ns"],
        "depth_timestamp_ns": row["depth_timestamp_ns"], "K": k.tolist(), "cam2world": c2w.tolist(),
        "image_size": list(size_of(row)), "depth_unit": row["depth_unit"], "lidar": None,
        "support_polarity": row["support_polarity"], "support_count": row["valid_depth_pixels"],
        "assets": {key: {"path": row[key], "sha256": entries[row[key]]} for key in FIELDS},
    }


def _compare(observed, evaluation):
    source, source_entries, source_hash = _index(observed, "capture.json")
    targets, target_entries, target_hash = _index(evaluation, "reference.json")
    require(targets.get("purpose") == "evaluation_only" and
            all(source[k] == targets[k] for k in ("scene_id", "snapshot_id", "clock_domain", "map_frame")),
            "Evaluation partition belongs to a different source")
    require(source["source"] == "public_dataset" and source["capture_provenance"]["nature"] == "real",
            "Expected the real robot scene")
    metadata = source_file(observed, "source.json")
    require(_digest(metadata) == source_entries["source.json"], "Changed source provenance metadata")
    meta = read_json(metadata)
    input_rows = sorted(source["frames"], key=lambda row: int(row["timestamp_ns"]))
    target_rows = sorted(targets["frames"], key=lambda row: int(row["timestamp_ns"]))
    require(len(target_rows) == STREET_FRAMES, "StreetNVS requires the 49-target default robot window")
    require({f["frame_id"] for f in input_rows}.isdisjoint(f["frame_id"] for f in target_rows),
            "Held-out exposure appears in mapping")
    stamps = [int(f["timestamp_ns"]) for f in input_rows]
    pairs = []
    for i, target in enumerate(target_rows):
        target_ns = int(target["timestamp_ns"])
        previous = bisect_left(stamps, target_ns) - 1
        require(previous >= 0 and 0 < target_ns - stamps[previous] <= 300_000_000,
                f"No causal source within 300 ms for {target['frame_id']}")
        row = input_rows[previous]
        require(int(row["depth_timestamp_ns"]) < target_ns, "Depth is newer than its target")
        pairs.append({
            "index": i, "source": _frame(row, source_entries, "observed"),
            "target": _frame(target, target_entries, "evaluation"),
            "rgb_source_to_target_ns": str(target_ns - stamps[previous]),
            "anyview_prefix": i < ANYVIEW_FRAMES,
        })
    return {
        "schema_version": "1.0", "scene_id": source["scene_id"], "snapshot_id": source["snapshot_id"],
        "world_frame": source["map_frame"], "pose_axes": "RDF camera to FLU odom, translation in metres",
        "pixel_center": "integer", "source_clock_domain": source["clock_domain"],
        "source": meta, "indexes": {"mapping": source_hash, "evaluation": target_hash}, "pairs": pairs,
        "streetnvs": {"condition_frames": STREET_FRAMES, "native_3d_lidar_available": False,
                      "reference_physical_camera_count": 1, "target_rgb_present_in_model_input": False,
                      "depth_condition": "sparse reprojection from sampled measured RGB-D pixels",
                      "portable_clip_fps": 10, "input_image_size": list(STREET_SIZE)},
        "anyview": {"condition_frames": ANYVIEW_FRAMES, "native_3d_lidar_consumed": False,
                    "target_rgb_present_in_model_input": False,
                    "portable_nominal_fps": 12, "camera_translation_scale_for_smoke": 1.0},
        "restrictions": ["same physical camera with time-separated source and target",
                         "no synchronized novel-view target camera or ground-truth pose",
                         "model FPS is a transport-format convention only; consult timestamps",
                         "generated outputs are optional visual layers, no measurement or map rights"],
    }


def _source_asset(observed, source, key):
    binding = source["assets"][key]
    path = source_file(observed, binding["path"])
    require(_digest(path) == binding["sha256"], f"Changed {key} for {source['frame_id']}")
    return path


def _anyview(observed, pairs, output):
    for folder in ("rgb/cam1", "lowdim/cam1", "lowdim/cam0"):
        (output / folder).mkdir(parents=True)
    for pair in pairs[:ANYVIEW_FRAMES]:
        name = f"{pair['index']:010d}"
        copyfile(_source_asset(observed, pair["source"], "rgb_path"), output / "rgb/cam1" / f"{name}.png")
        for camera, role in (("cam1", "source"), ("cam0", "target")):
            row = pair[role]
            np.savez(output / "lowdim" / camera / f"{name}.npz", camera=camera,
                     timestep=pair["index"], timestamp_ns=np.int64(row["timestamp_ns"]),
                     intrinsics=np.asarray(row["K"]), extrinsics=np.asarray(row["cam2world"]))
    write_json(output / "metadata.json", {
        "info": {"name": "CFSD IntRoLab AZIMUT-3", "storage": "frames"}, "cameras": ["cam1", "cam0"],
        "resolution": pairs[0]["target"]["image_size"][::-1], "num_frames": ANYVIEW_FRAMES, "framerate": 12,
        "rgb": {"extension": "png"}, "extrinsics": {"transform": "cam2world"},
        "specific": {"roles": {"input": "cam1", "target": "cam0"}, "scale_factor": 1.0,
                     "source": {"dataset": "rtabmap_az3_indoor"}},
    })
    return _index_hash(output)


def _condition(rgb, depth, source, target):
    # Sparse spatial sample from measured registered depth. Unseen target pixels stay blank.
    row, col = np.nonzero(depth[::4, ::4])
    row, col = row * 4, col * 4
    rays = np.column_stack([col, row, np.ones_like(row)]) @ np.linalg.inv(source["K"]).T
    xyz = rays * depth[row, col, None]
    camera_from_source = np.linalg.solve(target["cam2world"], source["cam2world"])
    xyz = xyz @ camera_from_source[:3, :3].T + camera_from_source[:3, 3]
    in_front = xyz[:, 2] > 0
    z = xyz[in_front, 2]
    projected = xyz[in_front] @ np.asarray(target["K"]).T
    uv = np.floor(projected[:, :2] / z[:, None] + .5)
    w, h = target["image_size"]
    inside = (uv >= 0).all(axis=1) & (uv < (w, h)).all(axis=1)
    xy = uv[inside].astype(np.intp)
    pixel = xy[:, 1] * w + xy[:, 0]
    z = z[inside]
    order = np.lexsort((z, pixel))
    _, first = np.unique(pixel[order], return_index=True)
    kept = order[first]
    out_rgb = np.zeros((h * w, 3), np.uint8)
    out_z = np.zeros(h * w, np.float32)
    out_z[pixel[kept]] = z[kept]
    out_rgb[pixel[kept]] = rgb[row, col][in_front][inside][kept]
    return out_rgb.reshape(h, w, 3), out_z.reshape(h, w)


def _write_video(path, arrays, size):
    w, h = size
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "rawvideo",
           "-pixel_format", "rgb24", "-video_size", f"{w}x{h}", "-framerate", "10", "-i", "pipe:0",
           "-an", "-threads", "1", "-c:v", "libx264rgb", "-crf", "0", str(path)]
    with TemporaryDirectory() as temp, (Path(temp) / "ffmpeg.log").open("w+b") as errors:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errors) as writer:
            try:
                with writer.stdin as stream:
                    for array in arrays:
                        stream.write(array.tobytes())
            except BrokenPipeError:
                warnings.warn(f"FFmpeg terminated while writing {path.name}", RuntimeWarning)
            if writer.wait():
                errors.seek(0)
                raise ValueError(errors.read().decode(errors="replace"))


def _streetnvs(observed, pairs, output):
    import cv2

    output.mkdir()
    images, projected, depths = [], [], []
    native_size = pairs[0]["source"]["image_size"]
    size = STREET_SIZE
    sx, sy = np.asarray(size) / native_size
    stretch = np.array([[sx, 0, (sx - 1) / 2], [0, sy, (sy - 1) / 2], [0, 0, 1]])
    cameras = {}
    for cid, role in (("cam1", "source"), ("cam0", "target")):
        rows = [pair[role] for pair in pairs]
        require(all(row["K"] == rows[0]["K"] and row["image_size"] == native_size for row in rows),
                "StreetNVS clip requires per-view fixed intrinsics and image size")
        cameras[cid] = {"intrinsics": (stretch @ rows[0]["K"]).tolist(),
                        "image_width": size[0], "image_height": size[1],
                        "c2w_per_frame": [row["cam2world"] for row in rows]}
    for pair in pairs:
        source, target = pair["source"], pair["target"]
        with Image.open(_source_asset(observed, source, "rgb_path")) as image:
            rgb = np.asarray(image.convert("RGB"))
        depth = depth_metres(_source_asset(observed, source, "depth_path"), tuple(native_size), source["depth_unit"], 0)
        with Image.open(_source_asset(observed, source, "support_path")) as image:
            require(np.array_equal(np.asarray(image) == 255, depth > 0), "RGB-D observed support disagrees with depth")
        model_target = {**target, "K": cameras["cam0"]["intrinsics"], "image_size": size}
        projected_rgb, projected_depth = _condition(rgb, depth, source, model_target)
        require(projected_depth.any(), f"No geometric support for {target['frame_id']}")
        images.append(np.asarray(Image.fromarray(rgb).resize(size, Image.Resampling.BILINEAR)))
        projected.append(projected_rgb)
        depths.append(projected_depth)
    ranges = [(float(z[z > 0].min()), float(z.max())) for z in depths]
    depth_min, depth_max = min(a for a, _ in ranges), max(b for _, b in ranges)
    scale = max(depth_max - depth_min, 1e-8)

    def encoded():
        for depth in depths:
            measured = depth > 0
            bins = np.clip((depth - depth_min) / scale * 255, 0, 255).astype(np.uint8)
            colors = cv2.applyColorMap(bins, cv2.COLORMAP_JET)
            colors[~measured] = 0
            yield colors[..., ::-1]

    _write_video(output / "reference.mp4", images, size)
    _write_video(output / "condition.mp4", projected, size)
    _write_video(output / "unknown.mp4", (np.repeat((depth == 0)[..., None], 3, axis=2).astype(np.uint8) * 255
                                          for depth in depths), size)
    _write_video(output / "optical-z-jet.mp4", encoded(), size)
    Image.fromarray(images[0]).save(output / "reference.png")
    write_json(output / "camera_data.json", {"0": cameras})
    counts = [int(np.count_nonzero(z)) for z in depths]
    write_json(output / "condition_source.json", {
        "native_lidar": False, "source": "measured OpenNI optical Z from earlier RGB-D exposures",
        "hole_value": 0, "unknown_mask": "white_unknown", "source_raster_stride_px": 4,
        "depth_min_m": depth_min, "depth_max_m": depth_max, "supports_by_target": counts,
    })
    with (output / "metadata_cond.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        bounds = {"scene_id": "0", "start_frame": 0, "end_frame": len(pairs)}
        writer.writerow({**bounds, "camera_id": "cam1", "video": "reference.mp4"})
        writer.writerow({**bounds, "camera_id": "cam0", "prompt": "An indoor robot camera traverses a corridor.",
                         "cond_reference_image": "reference.png", "cond_video": "condition.mp4",
                         "cond_video_mask": "unknown.mp4", "cond_video_depth": "optical-z-jet.mp4"})
    return _index_hash(output)


def prepare(observed, evaluation, output):
    observed, evaluation, output = (Path(path).resolve() for path in (observed, evaluation, output))
    paths = (observed, evaluation, output)
    require(not output.exists() and all(not a.is_relative_to(b) for a in paths for b in paths if a != b)
            and len(set(paths)) == 3, "Choose three disjoint source, evaluation and output directories")
    manifest = _compare(observed, evaluation)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".model-conditions-", dir=output.parent) as temp:
        staged = Path(temp) / "models"
        staged.mkdir()
        write_json(staged / "scene.json", manifest)
        pairs = manifest["pairs"]
        result = {
            "scene_manifest_sha256": _digest(staged / "scene.json"), "input_indexes": manifest["indexes"],
            "paired_targets": len(pairs), "anyview_frames": ANYVIEW_FRAMES, "streetnvs_frames": STREET_FRAMES,
            "anyview_index_sha256": _anyview(observed, pairs, staged / "anyview"),
            "streetnvs_index_sha256": _streetnvs(observed, pairs, staged / "streetnvs"),
        }
        write_json(staged / "summary.json", result)
        staged.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", required=True, type=Path)
    parser.add_argument("--evaluation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(**vars(args))))
