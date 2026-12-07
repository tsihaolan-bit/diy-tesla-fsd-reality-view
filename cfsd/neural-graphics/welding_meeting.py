"""Export online-only and sequential same-camera meeting films from the welding run."""
import argparse
from bisect import bisect_right
import json
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch

from factory_map import load_poses
from welding_compare import encoder, digest
from welding_mvsplat import follow, rasterizer, render, RoverMarker, static_data


FPS = 30
CREDIT = "CMU AirLab · TartanGround / CarWelding · CC BY 4.0"


def framed(image, title, subtitle, font, small):
    card = Image.new("RGB", (640, 752), "#162027")
    card.paste(image, (0, 80))
    draw = ImageDraw.Draw(card)
    draw.text((15, 6), title, font=font, fill="white")
    draw.text((16, 48), subtitle, font=small, fill="#c9dadb")
    draw.text((16, 724), CREDIT, font=small, fill="#c9dadb")
    return card


def verify(path, originals, indices, cropped):
    cap = cv2.VideoCapture(str(path))
    assert cap.isOpened() and cap.get(cv2.CAP_PROP_FPS) == FPS
    worst = 100.
    for idx in indices:
        ok, frame = cap.read()
        assert ok
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if cropped:
            rgb = rgb[80:720]
        ref = np.asarray(originals[idx])
        assert rgb.shape == ref.shape
        worst = min(worst, cv2.PSNR(rgb, ref))
    assert not cap.read()[0] and worst > 30, worst
    cap.release()
    return round(worst, 2)


@torch.inference_mode()
def export(private, dest):
    dest.mkdir(parents=True, exist_ok=True)
    workspace = private / "welding"
    folder = workspace / "temporal/test01/depth"
    tr = json.loads((folder / "trace.json").read_bytes())
    rows = tr["rows"]
    assert tr["kind"] == "depth" and tr["view"] == "follow" and all(r["verified"] for r in rows)
    stamps = [r["seen"] - rows[0]["seen"] for r in rows]
    assert all(a < b for a, b in zip(stamps, stamps[1:]))
    # Hold the previous real frame until the next desktop confirmation. Keep the final pose.
    slots = [bisect_right(stamps, j / FPS) - 1 for j in range(math.ceil(stamps[-1] * FPS) + 1)]
    assert set(slots) == set(range(len(rows)))
    live = []
    for j in range(len(rows)):
        with Image.open(folder / f"{j:03}.png") as src:
            live.append(src.convert("RGB"))
    exe = private / "kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    clean = dest / "welding-live-follow.mp4"
    with encoder(exe, clean, 640, 640, FPS) as stream:
        for idx in slots:
            stream.write(live[idx].tobytes())
    # Keep the projection frame unobstructed; credit survives when the MP4 is shared alone.
    tagged = clean.with_suffix(".tagged.mp4")
    subprocess.run([str(exe), "-y", "-loglevel", "error", "-i", str(clean), "-c", "copy",
                    "-metadata", "title=焊装厂近实时跟车 | 六向 RGB-D + STTN",
                    "-metadata", "comment=Local simulated sensor replay; RTX 5070 Ti Laptop. " + CREDIT,
                    "-movflags", "+faststart", str(tagged)], check=True)
    tagged.replace(clean)

    poses = load_poses(workspace / "raw")["lcam_front"]
    poses[:, :3, 3] -= json.loads((workspace / "full/map.json").read_bytes())["origin"]
    raster = rasterizer(private)
    marker = RoverMarker()
    font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 27)
    small = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
    film = dest / "welding-live-then-refined.mp4"
    ref_frames = []
    times = []
    with encoder(exe, film, 640, 752, FPS) as stream:
        for steps in (0, 12000, 30000):
            if steps:
                training = workspace / f"full/train{steps}"
                record = "milestone.json" if steps == 12000 else "resources.json"
                seconds = json.loads((training / record).read_bytes())["seconds"]
                times.append(seconds)
                minutes, seconds_int = divmod(round(seconds), 60)
                title = f"静态地图回看   ·   训练 {minutes} 分 {seconds_int:02} 秒"
                subtitle = f"取得整段观测后离线优化   /   {steps:,} 步   /   同一跟车机位"
                static = static_data(training / "static.npz")
                images = []
                for row in rows:
                    front = poses[row["pose"]]
                    target = np.array(row["target"])
                    assert np.allclose(follow(front), target, rtol=0, atol=1e-8)
                    rgb = render(raster, target, static=static)
                    images.append(Image.fromarray(marker.draw(raster, rgb, front, target)))
            else:
                images = live
                title = "探索中   ·   近实时跟车"
                subtitle = "六向 RGB-D + STTN   /   新观测至显示中位 187 毫秒   /   本机仿真回放"
            prev = None
            for idx in slots:
                if idx != prev:
                    payload = framed(images[idx], title, subtitle, font, small).tobytes()
                    prev = idx
                stream.write(payload)
            ref_frames.extend(images)
    film_slots = [phase * len(rows) + idx for phase in range(3) for idx in slots]
    summary = dict(source_frames=len(rows), encoded_frames_per_pass=len(slots), fps=FPS,
                   seconds_per_pass=len(slots)/FPS, desktop_interval_s=stamps[-1],
                   offline_train_seconds=times, trace_sha256=digest(folder / "trace.json"),
                   clean_min_psnr_db=verify(clean, live, slots, False),
                   presentation_min_psnr_db=verify(film, ref_frames, film_slots, True),
                   sha256={p.name:digest(p) for p in (clean,film)})
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    export(args.private.resolve(), args.dest.resolve())
