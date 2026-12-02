"""Make a camera-calibrated, pure DIY comparison from B originals and D snapshots."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from cfsd.geometry.cloud import project
from cfsd.geometry.inputs import K_edge
from cfsd.viewer.catalog import relative
from cfsd.viewer.enhancement import digest


def read(path):
    return json.loads(path.read_text())


def replay(d_export, b_capture, output):
    cameras = read(b_capture / "rig.json")
    b = read(b_capture / "snapshot.json")
    by_frame = {frame["frame_id"]: frame for frame in b["frames"]}
    index = read(d_export / "web/index.json")
    if index["scene_id"] != b["scene_id"] or index["clock_domain"] != b["observation_clock_domain"]:
        raise ValueError("B and D recording identity differs")
    output.mkdir()
    results = []
    for item in index["snapshots"]:
        folder = relative(d_export, f"build/{item['path']}")
        source = read(folder / "source.json")
        photo = next(row for row in source["originals"] if row["available"] and row["camera_id"] == b["primary_camera_id"])
        got = by_frame[photo["frame_id"]]
        if (photo["camera_id"] != got["camera_id"] or photo["timestamp_ns"] != got["timestamp_ns"] or
                int(got["timestamp_ns"]) > int(item["observation_cutoff_ns"])):
            raise ValueError("D original differs from B's exposure")
        cam = cameras["cams"][got["camera_id"]]
        raw_path = relative(b_capture, cameras["frames"][got["camera_id"]][got["rig_index"]][1])
        with Image.open(raw_path) as raw:
            rgb = raw.convert("RGB")
        with Image.open(relative(folder, photo["path"])) as original:
            if original.convert("RGB").tobytes() != rgb.tobytes():
                raise ValueError("D original pixels differ from the B camera raster")
        width, height = cam["size"]
        if rgb.size != (width, height):
            raise ValueError("Original size disagrees with camera calibration")
        view = {"K": K_edge(cam["K"], b["pixel_center"]), "T_world_camera": np.asarray(photo["T_world_camera"]),
                "image_width": width, "image_height": height}
        with np.load(folder / "bundle/static.npz", allow_pickle=False) as cloud:
            ids, v, u, _ = project(cloud["xyz"], view)
            raster = np.full((height, width, 3), 18, dtype=np.uint8)
            raster[v, u] = cloud["rgb"][ids]
        mask = np.zeros((height, width), dtype=np.uint8)
        mask[v, u] = 255
        tag = item["path"]
        projected = output / f"{tag}-geometry.png"
        valid = output / f"{tag}-support.png"
        Image.fromarray(raster).save(projected)
        Image.fromarray(mask).save(valid)
        combined = Image.new("RGB", (width * 2, height + 25), (18, 18, 18))
        combined.paste(rgb, (0, 0))
        combined.paste(Image.fromarray(raster), (width, 0))
        title = ImageDraw.Draw(combined)
        title.text((8, height + 4), f"Original | {photo['camera_id']} {photo['frame_id']}", fill="white")
        title.text((width + 8, height + 4), f"Pure DIY | {item['snapshot_id']} | geometry support {len(ids)}", fill="white")
        combined.save(output / f"{tag}-pair.png")
        results.append({
            "snapshot_id": item["snapshot_id"], "cutoff_ns": item["observation_cutoff_ns"],
            "original_frame_id": got["frame_id"], "camera_id": got["camera_id"], "exposure_ns": got["timestamp_ns"],
            "clock_domain": index["clock_domain"], "shape": [width, height], "source_sha256": digest(raw_path),
            "projection_sha256": digest(projected), "support_sha256": digest(valid), "supported_pixels": len(ids),
            "K_edge": view["K"].tolist(), "T_d_world_camera": view["T_world_camera"].tolist(),
        })
    info = {"scene_id": index["scene_id"], "input_sha256": b["input_sha256"],
            "comparison": "same recorded camera and time; observed-frame reprojection, no held-out quality claim",
            "snapshots": results}
    (output / "pairs.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("d_export", "b_capture", "output"):
        parser.add_argument(name, type=Path)
    replay(**vars(parser.parse_args()))
