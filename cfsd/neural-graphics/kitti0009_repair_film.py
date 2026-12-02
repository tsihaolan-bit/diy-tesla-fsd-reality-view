"""Encode real Vulkan frames at their measured source clock; package a same-pose comparison."""
import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
from kitti0009_srq import sha


def encode(before, after, out, ffmpeg, matching_window=None, slug=None, tree_crop=False):
    previous = json.loads((before / "frames.json").read_bytes())
    rows = json.loads((after / "frames.json").read_bytes())
    original = json.loads((matching_window or before / "summary.json").read_bytes())
    first, end = original["first"], original["first"] + original["frames"]
    receipt = json.loads((after / "receipt.json").read_bytes())
    log = (after / "srq/renderer.log").read_bytes().decode("utf-8", "replace")
    if log.count("Start loading file ") != 1 + receipt["object_layers"] or "evaluation succeeded" not in log:
        raise RuntimeError("Incomplete Vulkan loading or NGX dispatch")
    out.mkdir(parents=True, exist_ok=True)
    slug = slug or ("KITTI-0009-sky-sr-toggle" if matching_window else "KITTI-0009-sky-repair")
    pipeline = receipt.get("pipeline", 3)
    if matching_window:
        off = json.loads((before / "receipt.json").read_bytes())
        if off["map"] != receipt["map"] or off.get("pipeline",3) != pipeline or "native" not in off["modes"]:
            raise ValueError("The off/on comparison requires the same static map")
        if any(a["objects"] != b["objects"] for a, b in zip(previous, rows)):
            raise ValueError("Dynamic layers differ")
    video = out / (slug + "-1x.mp4")
    w, h, title = 1280, 720, 48
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
    cmd = [str(ffmpeg), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{2*w}x{h+title}", "-r", "30", "-i", "-", "-an", "-c:v", "libx264",
           "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(first, end):
            row = rows[i]
            if any(row[key] != previous[i][key] for key in ("time", "camera", "exposure")):
                raise ValueError(f"Pose/exposure differs at {i}")
            if abs(row["time"] - rows[first]["time"] - (i-first)/30) > 1e-6:
                raise ValueError("Nonuniform source clock")
            board = Image.new("RGB", (2*w, h+title), (29,31,34))
            draw = ImageDraw.Draw(board)
            panels = ((before, "native", "Native 1280x720"), (after, "srq", "DLSS Quality")) if matching_window else (
                (before, "srq", "Original  |  DLSS Quality"), (after, "srq", "Sky-filtered map  |  DLSS Quality"))
            for j, (folder, mode, label) in enumerate(panels):
                if pipeline == 2:
                    label = "3DGRT  |  " + label
                frame = folder / mode / f"f{i:03}_main.png"
                with Image.open(frame) as shot:
                    board.paste(shot.convert("RGB"), (w*j, title))
                draw.text((w*j+15, 9), f"{label}  |  1x", font=font, fill="white")
                draw.text((w*(j+1)-150, 9), f't = {row["time"]:.3f} s', font=font, fill="white")
            if abs(row["time"] - 2.5) < 1e-6:
                board.save(out / (slug + "-2p5.jpg"), quality=94)
                if tree_crop:
                    # Fixed output pixels, identical in both panels. Nearest-neighbour enlargement only.
                    box = (720,20,1160,230)
                    zoom = Image.new("RGB", (1760,468), (29,31,34))
                    zd = ImageDraw.Draw(zoom)
                    for j, label in enumerate(("3DGRT | native", "3DGRT | DLSS Quality")):
                        x,y,x1,y1 = box
                        region = board.crop((j*w+x,title+y,j*w+x1,title+y1))
                        zoom.paste(region.resize((880,420), Image.Resampling.NEAREST), (j*880,48))
                        zd.text((j*880+15,9), label + "  |  2.500 s  |  2x crop", font=font, fill="white")
                    zoom.save(out / (slug + "-trees.png"))
            encoder.stdin.write(board.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("ffmpeg encoding failed")
    print(video, sha(video), end-first, "frames at 30 fps")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "out", "ffmpeg"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--matching-window", type=Path, help="Old summary.json for a same-map native/SR film")
    parser.add_argument("--slug", help="Output filename stem")
    parser.add_argument("--tree-crop", action="store_true")
    args = parser.parse_args()
    encode(args.before, args.after, args.out, args.ffmpeg, args.matching_window, args.slug, args.tree_crop)
