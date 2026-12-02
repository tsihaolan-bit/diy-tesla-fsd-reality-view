"""Produce an auditable same-camera KITTI baseline from a fixed D exchange."""

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .__main__ import REPO, read_json, write_json
from .offline import digest, safe_path

WIDTH, HEIGHT = 1242, 375
CLOCKS = ("timestamp_ns", "depth_timestamp_ns", "lidar_timestamp_ns", "pose_timestamp_ns")
CROPS = (
    ("approaching-car", 50, (450, 175, 552, 246)),
    ("wall", 0, (44, 121, 309, 303)),
    ("road-edge", 50, (620, 214, 943, 346)),
)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def ledger(root):
    return dict((name, sha) for sha, name in
                (line.split("  ", 1) for line in (root / "SHA256SUMS").read_text().splitlines()))


def recorded_frames(capture):
    frames, indexes = [], {}
    for subset, name in (("observed", "capture.json"), ("evaluation", "reference.json")):
        root = capture / subset
        checksums = ledger(root)
        index = root / name
        if digest(index) != checksums[name]:
            raise ValueError(f"Invalid B manifest checksum: {index}")
        indexes[subset] = digest(root / "SHA256SUMS")
        doc = read_json(index)
        if doc["scene_id"] != "kitti-raw-0009" or doc["pixel_center"] != "integer":
            raise ValueError("Expected the recorded KITTI Raw 0009 integer pixel-center archive")
        for row in doc["frames"]:
            asset = safe_path(root, row["rgb_path"])
            if digest(asset) != checksums[row["rgb_path"]]:
                raise ValueError(f"Invalid B RGB checksum: {asset}")
            if (row["image_width"], row["image_height"]) != (WIDTH, HEIGHT):
                raise ValueError("Unexpected CAM02 dimensions")
            frames.append((row, asset, subset))
    frames.sort(key=lambda frame: int(frame[0]["timestamp_ns"]))
    if [item[0]["source_index"] for item in frames] != list(range(51)):
        raise ValueError("Expected all 51 distinct CAM02 source slots")
    return frames, indexes


def snapshots(geometry, mapping_ids):
    index = geometry / "web/index.json"
    scenes = []
    for row in read_json(index)["snapshots"]:
        snapshot = safe_path(geometry, f"build/{row['path']}/source.json")
        data = read_json(snapshot)
        if data["scene_id"] != "kitti-raw-0009" or any(
                entry["frame_id"] not in mapping_ids for entry in data["source_frames"]):
            raise ValueError("Geometry contains source frames outside the sealed B mapping set")
        bundle = snapshot.parent / "bundle/static.npz"
        spz = safe_path(geometry, f"web/{row['path']}/static.spz")
        with np.load(bundle, allow_pickle=False) as points:
            xyz, rgb = points["xyz"], points["rgb"]
        if len(xyz) != data["static_points"] or len(rgb) != len(xyz):
            raise ValueError("Geometry point inventory differs from the source receipt")
        scenes.append({**row, "local_from_source": np.linalg.inv(data["T_source_world_local"]),
                       "xyz": xyz, "rgb": rgb, "npz_sha256": digest(bundle), "spz_sha256": digest(spz),
                       "source_sha256": digest(snapshot), "points": len(xyz)})
    if not scenes or any(int(a["observation_cutoff_ns"]) >= int(b["observation_cutoff_ns"])
                         for a, b in zip(scenes, scenes[1:])):
        raise ValueError("D publication cutoffs must increase")
    return scenes, digest(index)


def project(points, colors, camera_to_local, intrinsics):
    camera = (points - camera_to_local[:3, 3]) @ camera_to_local[:3, :3]
    valid = camera[:, 2] > .10
    camera, colors = camera[valid], colors[valid]
    pixels = np.floor((camera @ intrinsics.T)[:, :2] / camera[:, 2, None] + .5).astype(np.int32)
    inside = np.all((pixels >= 0) & (pixels < [WIDTH, HEIGHT]), axis=1)
    pixels, depths, colors = pixels[inside], camera[inside, 2], colors[inside]
    flat = pixels[:, 1] * WIDTH + pixels[:, 0]
    order = np.lexsort((depths, flat))
    _, nearest = np.unique(flat[order], return_index=True)
    selected = order[nearest]
    image = np.zeros((HEIGHT * WIDTH, 3), np.uint8)
    mask = np.zeros(HEIGHT * WIDTH, np.uint8)
    image[flat[selected]], mask[flat[selected]] = colors[selected], 255
    return image.reshape(HEIGHT, WIDTH, 3), mask.reshape(HEIGHT, WIDTH)


def encode(frames, output):
    times = [int(frame["rgb_ns"]) for frame in frames]
    offsets = [(b - a) / 1e9 for a, b in zip(times, times[1:])]
    duration = float(np.median(offsets))
    cues = []
    for i, delta in enumerate((*offsets, duration)):
        cues.extend((f"file 'frames/{i:04d}.png'", f"duration {delta:.9f}"))
    cues.append(f"file 'frames/{len(frames)-1:04d}.png'")
    script = output / "timeline.ffconcat"
    script.write_text("ffconcat version 1.0\n" + "\n".join(cues) + "\n")
    target = output / "same-view-baseline.mp4"
    with (output / "ffmpeg.log").open("wb") as log:
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-f", "concat", "-safe", "1",
                        "-i", str(script), "-vf", "fps=24", "-threads", "1", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=90)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", str(target),
                    "-f", "null", "-"], check=True, timeout=45)
    return digest(target)


def make_reference(capture, geometry, output):
    frames, source_indexes = recorded_frames(capture)
    scenes, geometry_index = snapshots(geometry, {row["frame_id"] for row, _, part in frames if part == "observed"})
    native = output / "native"
    for directory in (native, output / "frames", output / "crops"):
        directory.mkdir()
    font = ImageFont.truetype(FONT, 16)
    started = time.monotonic_ns()
    records = []
    crop_records = []
    origin = int(frames[0][0]["timestamp_ns"])
    for i, (row, asset, subset) in enumerate(frames):
        rgb_ns = int(row["timestamp_ns"])
        cutoff = max(int(row[k]) for k in CLOCKS if row.get(k) is not None) if subset == "observed" else rgb_ns
        eligible = [item for item in scenes if int(item["observation_cutoff_ns"]) <= cutoff]
        if not eligible:
            raise ValueError("No causal geometric checkpoint exists for a selected exposure")
        chosen = eligible[-1]
        camera_to_local = chosen["local_from_source"] @ np.asarray(row["T_source_world_camera"])
        pixels, support = project(chosen["xyz"], chosen["rgb"], camera_to_local, np.asarray(row["K"]))
        original, image, mask = Image.open(asset).convert("RGB"), Image.fromarray(pixels), Image.fromarray(support)
        image.save(native / f"{i:04d}.png")
        mask.save(native / f"{i:04d}-support.png")
        labels = []
        for name, slot, box in CROPS:
            if slot != i:
                continue
            files = {}
            for name_part, panel in (("original", original), ("points", image), ("support", mask)):
                target = output / "crops" / f"{name}-{name_part}.png"
                panel.crop(box).save(target)
                files[name_part] = digest(target)
            labels.append((name, box))
            crop_records.append({"label": name, "source_index": i, "frame_id": row["frame_id"],
                                 "box_xyxy_exclusive": box, "sha256": files})
        frame = Image.new("RGB", (2 * WIDTH, HEIGHT + 49), "#172536")
        frame.paste(original, (0, 49))
        frame.paste(image, (WIDTH, 49))
        draw = ImageDraw.Draw(frame)
        draw.text((14, 7), f"Original CAM02   {row['frame_id']}   +{(rgb_ns-origin)/1e9:.3f}s   1242x375",
                  font=font, fill="#f4f8ff")
        draw.text((WIDTH+14, 7), f"R6 DIY geometry | CPU point reference | {chosen['points']:,} points",
                  font=font, fill="#f4f8ff")
        draw.text((WIDTH+14, 29), f"Cutoff {chosen['observation_cutoff_ns']} ns | black: no point support",
                  font=font, fill="#c2d3e5")
        for label, (x0, y0, x1, y1) in labels:
            for shift in (0, WIDTH):
                draw.rectangle((shift+x0, y0+49, shift+x1-1, y1+48), outline="#ffd476", width=2)
                draw.text((shift+x0+4, max(y0+29, 50)), label, font=font, fill="#ffd476",
                          stroke_width=2, stroke_fill="#151d27")
        frame.save(output / "frames" / f"{i:04d}.png")
        records.append({"frame_id": row["frame_id"], "source_index": i, "rgb_ns": str(rgb_ns), "subset": subset,
                        "ready_ns": str(cutoff), "original_sha256": digest(asset),
                        "snapshot_id": chosen["snapshot_id"], "cutoff_ns": chosen["observation_cutoff_ns"],
                        "checkpoint": chosen["path"], "points": chosen["points"],
                        "K": row["K"], "T_local_camera": camera_to_local.tolist(),
                        "supported_pixels": int(np.count_nonzero(support))})
    render_s = (time.monotonic_ns() - started) / 1e9
    video = encode(records, output)
    result = {"status": "passed", "engine": "CPU nearest-depth RGB point raster; separate from Spark",
              "original_resolution": [WIDTH, HEIGHT], "pixel_center": "integer", "source_indexes": source_indexes,
              "geometry_index_sha256": geometry_index, "video_sha256": video, "video_fps": 24,
              "frame_preparation_wall_seconds": render_s,
              "checkpoints": [{k: item[k] for k in ("path", "snapshot_id", "points", "source_sha256",
                                                     "npz_sha256", "spz_sha256")} for item in scenes],
              "frames": records, "crops": crop_records}
    write_json(output / "baseline.json", result)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "geometry", "out"):
        cli.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    args = cli.parse_args()
    if any(args.out.is_relative_to(root) for root in (REPO, args.capture, args.geometry)):
        cli.error("Choose a new private output outside the checkout and inputs")
    args.out.mkdir(parents=True)
    try:
        result = make_reference(args.capture, args.geometry, args.out)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        cli.exit(1, f"Road reference failed: {error}\n")
    print(json.dumps({k: result[k] for k in ("status", "geometry_index_sha256", "video_sha256")}))


if __name__ == "__main__":
    main()
