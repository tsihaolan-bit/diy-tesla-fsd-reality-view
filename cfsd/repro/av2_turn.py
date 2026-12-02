"""Run pinned Open Reality View on a native AV2 log and extract its original-speed clip."""

import argparse
import bisect
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

from .__main__ import REPO, write_json
from .offline import digest

UPSTREAM = "cc9fc1d8308c6a20b905f36d86b42f77a170573f"
CAMERAS = ("ring_front_center", "ring_front_left", "ring_front_right", "ring_side_left",
           "ring_side_right", "ring_rear_left", "ring_rear_right")
CREDITS = "Argoverse 2 Sensor, copyright 2018-2022 Argo AI, LLC, CC BY-NC-SA 4.0"


def timestamps(folder, suffix):
    return sorted(int(path.stem) for path in folder.glob(f"*.{suffix}") if path.stat().st_size)


def plan(root, start, duration, warmup):
    UUID(root.name)
    required = ("annotations.feather", "city_SE3_egovehicle.feather", "calibration/intrinsics.feather",
                "calibration/egovehicle_SE3_sensor.feather")
    missing = [name for name in required if not (root / name).is_file() or (root / name).stat().st_size == 0]
    scans = timestamps(root / "sensors/lidar", "feather")
    images = {cam: timestamps(root / "sensors/cameras" / cam, "jpg") for cam in CAMERAS}
    if missing or not scans or any(not times for times in images.values()):
        raise ValueError(f"Incomplete native AV2 log: missing metadata {missing}, LiDAR {len(scans)}, "
                         f"camera counts {dict((cam, len(times)) for cam, times in images.items())}")
    reference = images[CAMERAS[0]]
    origin = reference[0]
    lo = origin + round(start * 1e9)
    hi = lo + round(duration * 1e9)
    warm_start = max(0, start - warmup)
    warm = origin + int(warm_start * 1e9)
    first, end = bisect.bisect_left(reference, lo), bisect.bisect_left(reference, hi)
    base = bisect.bisect_left(reference, warm)
    if end >= len(reference) or end - first < 2:
        raise ValueError("Front camera timestamps do not cover the requested clip")
    visible = reference[first:end]
    if any(b-a > 100_000_000 for a, b in zip(visible, visible[1:])):
        raise ValueError("A front camera gap exceeds 100 ms in the requested clip")
    for stream, times, limit in [(cam, images[cam], 55_000_000) for cam in CAMERAS] + [("LiDAR", scans, 200_000_000)]:
        for tick in visible:
            idx = bisect.bisect_right(times, tick) - 1
            if idx < 0 or tick - times[idx] > limit:
                raise ValueError(f"Missing causal {stream} observation at source timestamp {tick}")
    return {"start_s": warm_start, "max_ticks": end - base, "trim_start_frame": first - base,
            "clip_frames": end-first, "source_first_ns": str(reference[first]),
            "source_end_exclusive_ns": str(reference[end]),
            "source_duration_s": (reference[end] - reference[first]) / 1e9}


def cpu_ffmpeg(directory, env):
    # Upstream detects compiled encoders via `-encoders`, even when no device can initialize them.
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is required")
    shim = directory / "ffmpeg"
    shim.write_text(f'''#!/bin/sh
encoder={shlex.quote(ffmpeg)}
if [ "$#" -eq 2 ] && [ "$1" = -hide_banner ] && [ "$2" = -encoders ]; then
    "$encoder" "$@" | sed '/h264_nvenc/d; /h264_videotoolbox/d'
else
    exec "$encoder" "$@"
fi
''')
    shim.chmod(0o755)
    env["PATH"] = str(directory) + os.pathsep + env["PATH"]


def count_video(path):
    result = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                                      "-show_entries", "stream=nb_read_frames,duration,width,height",
                                      "-of", "json", path], text=True)
    return json.loads(result)["streams"][0]


def run(args, planned):
    import yaml

    git = ["git", "-C", str(args.upstream)]
    if subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip() != UPSTREAM:
        raise ValueError(f"Expected the Open Reality View checkout at {UPSTREAM}")
    if subprocess.check_output([*git, "status", "--porcelain"], text=True).strip():
        raise ValueError("Use a clean, independent Open Reality View checkout")
    cfg = yaml.safe_load((args.upstream / "configs/reality_view_av2_light.yaml").read_text())
    cfg.update(start_s=planned["start_s"], max_ticks=planned["max_ticks"], speed=1.0, realtime=False,
               log_path=str(args.log))
    if args.weights:
        if not args.weights.is_dir():
            raise ValueError("The existing Depth Anything V2 Small model directory is missing")
        cfg["depth_fusion"] = str(args.weights)
    config = args.out / "window.yaml"
    config.write_text(yaml.safe_dump(cfg, sort_keys=False))
    env = dict(os.environ, RV_DEVICE=args.device, PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1")
    if args.device == "cpu":
        cpu_ffmpeg(args.out, env)
    name = f"av2-turn-{args.out.name}-{time.monotonic_ns()}"
    command = [sys.executable, "-B", "scripts/run_live.py", "--config", str(config), "--headless", "--name", name]
    started = time.monotonic()
    with (args.out / "render.log").open("wb") as log:
        subprocess.run(command, cwd=args.upstream, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    rendered = time.monotonic()
    source, = (args.upstream / "runs").glob(f"*_{name}/demo.mp4")
    measured = count_video(source)
    if int(measured["nb_read_frames"]) != planned["max_ticks"]:
        raise ValueError(f"Native render did not produce one picture per selected exposure: {measured}")
    start = planned["trim_start_frame"]
    video = args.out / f"av2-{args.log.name}.mp4"
    filters = f"trim=start_frame={start}:end_frame={planned['max_ticks']},setpts=PTS-STARTPTS,scale=960:540"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", source, "-map", "0:v:0", "-vf", filters,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-metadata",
                    f"copyright={CREDITS}", "-metadata", f"comment=AV2 {args.log.name}; Open Reality View {UPSTREAM}",
                    video], check=True)
    encoded = count_video(video)
    if ((encoded["width"], encoded["height"]) != (960, 540) or
            int(encoded["nb_read_frames"]) != planned["clip_frames"] or
            abs(float(encoded["duration"]) - planned["source_duration_s"]) > .075):
        raise ValueError(f"Encoded MP4 diverges from the original sensor cadence: {encoded}")
    write_json(args.out / "receipt.json", {"seq_id": args.log.name, "upstream": UPSTREAM, "device": args.device,
        "render_wall_seconds": round(rendered - started, 3), "generation_wall_seconds": round(time.monotonic() - started, 3),
        "source": planned, "video": video.name, "output": encoded, "sha256": digest(video), "credits": CREDITS})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for item in ("log", "upstream", "out", "weights"):
        ap.add_argument("--" + item, type=lambda value: Path(value).resolve(), required=item != "weights")
    ap.add_argument("--start", type=float, required=True, help="seconds from the first front exposure")
    ap.add_argument("--duration", type=float, default=7.5)
    ap.add_argument("--warmup", type=float, default=2)
    ap.add_argument("--device", choices=("cpu", "cuda", "mps"), default="cpu")
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()
    if not 5 <= args.duration <= 10 or args.start < 0 or args.warmup < 0:
        ap.error("Use a nonnegative clip start and warmup and a duration of 5–10 seconds")
    if args.out.is_relative_to(REPO) or args.out.is_relative_to(args.upstream):
        ap.error("Use a new private output directory outside both checkouts")
    try:
        planned = plan(args.log, args.start, args.duration, args.warmup)
        if args.check_only:
            print(json.dumps(planned, indent=2))
            return
        args.out.mkdir(parents=True)
        run(args, planned)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        ap.exit(1, f"AV2 clip failed: {error}\n")


if __name__ == "__main__":
    main()
