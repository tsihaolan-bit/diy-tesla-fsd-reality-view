"""Author a tiny E test clip for B's real result normalizer."""

import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image

from cfsd.viewer.catalog import read_json


def generate(b_snapshot, root):
    snap = read_json(b_snapshot)
    query = next(item for item in snap["view_requests"] if item["view_type"] == "side")
    size = query["image_width"], query["image_height"]
    root.mkdir()
    for i in range(4):
        frame = Image.new("RGB", size, (20 + 30 * i, 40 + 20 * i, 130))
        mask = Image.new("L", size)
        mask.paste(255, (0 if i % 2 == 0 else size[0] // 2, 0,
                         size[0] // 2 if i % 2 == 0 else size[0], size[1]))
        frame.save(root / f"rgb-{i}.png")
        mask.save(root / f"mask-{i}.png")
    for name in ("rgb", "mask"):
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-framerate", "4", "-i", str(root / f"{name}-%d.png"),
                        "-frames:v", "4", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-threads", "1",
                        str(root / f"{name}.mp4")], check=True)
    record = {
        "schema_version": "0.1", "scene_id": snap["scene_id"], "snapshot_id": snap["snapshot_id"],
        "source": "synthetic", "request_id": query["request_id"], "view_type": query["view_type"],
        "backend": "geometry", "generated": False, "status": "ready", "video_path": "rgb.mp4",
        "observed_mask_path": "mask.mp4", "observed_until_ns": snap["observed_until_ns"],
        "clock_domain": snap["observation_clock_domain"],
        "source_frames": [frame["frame_id"] for frame in snap["frames"]],
        "error": None, "timings_ms": None,
    }
    (root / "view_result.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    generate(args.snapshot, args.output)
