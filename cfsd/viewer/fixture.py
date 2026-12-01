"""Generate a small upstream export and synthetic cutoff-format examples in a private directory."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
ANCHOR = 1_779_999_999_010_000_013
DOMAIN = "fixture_epoch_ns"


def write_json(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(*args):
    print("+", *args, flush=True)
    subprocess.run(args, cwd=ROOT, check=True)


def export(raw, out):
    run(sys.executable, "tools/export_web3d.py", str(raw), str(out), "--obj-fps", "12",
        "--obj-max", "7000", "--max-static", "60000", "--max-mb", "16")


def timing(index):
    observed = ANCHOR + index * 83_333_333
    return {
        "clock_domain": DOMAIN, "observed_until_ns": str(observed),
        "source_frames": [{"frame_id": f"front-{index:03}", "captured_at_ns": str(observed)}],
        "front_frame_id": f"front-{index:03}",
        "received_at_ns": str(observed + 90_000_007), "received_clock_domain": DOMAIN,
    }


def layer_assets(root):
    media = root / "layer-samples"
    media.mkdir(exist_ok=True)
    mask = Image.new("L", (320, 180), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(((0, 155), (85, 95), (220, 65), (310, 180), (0, 180)), fill=255)
    mask.save(media / "support.png")
    run("ffmpeg", "-v", "error", "-y", "-filter_threads", "1", "-loop", "1", "-framerate", "10",
        "-i", str(media / "support.png"), "-vf", "negate", "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-threads", "1", str(media / "support.mp4"))
    (media / "unsupported.dat").write_text("synthetic unsupported mask fixture\n")
    for name, color in (("repair", "#317d90"), ("completion", "#794b91")):
        sample = Image.new("RGB", (320, 180), color)
        draw = ImageDraw.Draw(sample)
        draw.rectangle((18, 18, 302, 162), outline="white", width=2)
        draw.polygon(((55, 153), (115, 105), (177, 119), (231, 66), (290, 153)), fill="#17252c")
        draw.text((28, 29), f"SYNTHETIC {name.upper()} PLACEHOLDER", fill="white")
        sample.save(media / f"{name}.png")


def layers(index):
    if index == 0:
        geometry_mask = {"path": "layer-samples/support.png", "polarity": "white_observed"}
    elif index == 1:
        geometry_mask = {"path": "layer-samples/support.mp4", "polarity": "white_unknown"}
    elif index == 2:
        geometry_mask = {"path": "layer-samples/unsupported.dat", "polarity": "white_unknown"}
    else:
        geometry_mask = None
    color = {"polarity": "white_observed", "path": "layer-samples/support.png"}
    return {
        "geometry": {"mask": geometry_mask},
        "ai_repair": {
            "media": {"path": "layer-samples/repair.png"}, "mask": color,
            "completed_at_ns": str(ANCHOR + 75_000_123 + index * 83_333_333),
            "completed_clock_domain": DOMAIN,
        },
        **({"ai_completion": {
            "media": {"path": "layer-samples/completion.png"},
            "completed_at_ns": str(ANCHOR + 100_000_123 + index * 83_333_333),
            "completed_at_clock_domain": DOMAIN,
        }} if index == 1 else {}),
    }


def cutoff_bundle(raw, folder, frame, timeline, index):
    stage = folder / f"raw-cutoff-{index:03}"
    stage.mkdir(exist_ok=True)
    data = np.load(raw / "static.npz")
    with data:
        x = data["xyz"][:, 0]
        end = frame["T_we"][3] + 22
        seen = (x >= -9) & (x <= end)
        np.savez(stage / "static.npz", xyz=data["xyz"][seen], rgb=data["rgb"][seen],
                 w=data["w"][seen], sigma=data["sigma"], voxel=data["voxel"])
    for name in (frame["front"], frame["objects"]):
        target = stage / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(raw / name, target)
    write_json(stage / "timeline.json", dict(timeline, frames=[frame]))
    destination = folder / f"cutoff-{index:03}"
    export(stage, destination)
    return destination.name


def generate(out, frames, scale):
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "raw"
    if raw.exists():
        raise ValueError("Use a new output directory for each generation")
    run(sys.executable, "tests/web3d_synth.py", str(raw), "--scale", str(scale), "--frames", str(frames))
    export(raw, out / "web")
    layer_assets(out)
    timeline = json.loads((raw / "timeline.json").read_text(encoding="utf-8"))
    clock = {"now_ns": str(ANCHOR + (frames - 1) * 83_333_333 + 2_000_000_000),
             "clock_domain": DOMAIN}
    common = {"source": "synthetic", "map_frame": "fixture_map", "clock_anchor": clock}
    playback = {
        **common, "scene_id": "street", "title": "合成街道", "scope": "offline_full_sequence",
        "snapshots": [{"snapshot_id": f"street-{i:03}", "bundle": "web", "frame_index": i,
                       "layers": layers(i), **timing(i)} for i in range(frames)],
    }
    cutoff = dict(common, scene_id="cutoff", title="独立截止快照示例", scope="cutoff", snapshots=[])
    for i in (0, frames // 2, frames - 1):
        bundle = cutoff_bundle(raw, out, timeline["frames"][i], timeline, i)
        cutoff["snapshots"].append({
            "snapshot_id": f"cutoff-{i:03}", "bundle": bundle, "frame_index": 0, **timing(i),
        })
    write_json(out / "library.json", {"schema_version": "0.1", "scenes": [playback, cutoff]})
    print(f"Wrote {out / 'library.json'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=18)
    parser.add_argument("--scale", type=float, default=.45)
    args = parser.parse_args()
    if args.frames < 3 or not 0 < args.scale <= 1 or args.frames > 120:
        parser.error("use 3–120 frames and 0 < scale <= 1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    generate(args.output.resolve(), args.frames, args.scale)


if __name__ == "__main__":
    main()
