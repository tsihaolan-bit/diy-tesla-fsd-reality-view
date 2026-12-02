"""Record the exported map along F's exact published 151-camera path on F's Windows host."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from filelock import FileLock
from PIL import Image

from train_export import digest, read, write


def render(private, output, scripts):
    work = private / "kitti-v77"
    reference = work / "sky-fix/follow-all"
    exe = private / "kitti-v75/sr-work/_bin/Release/vk_gaussian_splatting.exe"
    binder = work / "E/cfsd/viewer/native/bind.py"
    runner = scripts / "kitti0009_srq.py"
    # The pinned version accepts a reference camera list without applying the rear rotation a second time.
    if (
        digest_text(runner)
        != "4b5322f67a1cbb5cb82f5528ae447fb5e71f87f0ff0b38c858099f9f3900b9c9"
    ):
        raise ValueError(f"Expected F's c35dbff kitti0009_srq.py at {runner}")
    encoder = shutil.which("ffmpeg") or next(
        iter(sorted((work / "encoding").rglob("ffmpeg*.exe"))), None
    )
    if not encoder:
        raise FileNotFoundError("ffmpeg unavailable in PATH and kitti-v77/encoding")
    final = output / "film"
    with FileLock(str(final) + ".lock"):
        if final.exists():
            receipt = read(final / "result.json")
            if digest(final / "coverage-follow-1x.mp4") != receipt["video_sha256"]:
                raise ValueError("Existing film changed")
            return final / "coverage-follow-1x.mp4"
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            tmp = Path(tmp)
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(binder),
                    str(output / "scene"),
                    str(tmp / "native"),
                    "--stage",
                    "trained",
                ],
                check=True,
            )
            capture = tmp / "capture"
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(runner),
                    str(tmp / "native"),
                    str(capture),
                    str(exe),
                    "--start",
                    "0",
                    "--count",
                    "151",
                    "--view",
                    "tesla",
                    "--reference",
                    str(reference / "frames.json"),
                    "--pipeline",
                    "3",
                    "--mode",
                    "srq",
                ],
                check=True,
            )
            actual = read(capture / "frames.json")
            fixed = read(reference / "frames.json")
            if len(actual) != 151 or any(
                any(a[k] != b[k] for k in ("time", "view", "camera", "exposure"))
                for a, b in zip(actual, fixed)
            ):
                raise ValueError("Follow trajectory or exposure changed")
            stage = tmp / "media"
            stage.mkdir()
            name = "coverage-follow-1x.mp4"
            subprocess.run(
                [
                    str(encoder),
                    "-v",
                    "error",
                    "-framerate",
                    "30",
                    "-start_number",
                    "0",
                    "-i",
                    str(capture / "srq/f%03d_main.png"),
                    "-frames:v",
                    "151",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "17",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(stage / name),
                ],
                check=True,
            )
            holes = []
            for i, row in enumerate(actual):
                frame = f"f{i:03d}_main.png"
                path = capture / "srq" / frame
                if i in (0, 75, 150):
                    shutil.copyfile(path, stage / frame)
                sky = reference / "srq" / frame
                if sky.is_file():
                    with Image.open(sky) as a, Image.open(path) as b:
                        before = (
                            np.asarray(a.convert("RGB"))[495:630, 630:840].max(2) > 32
                        )
                        black = (
                            np.asarray(b.convert("RGB"))[495:630, 630:840].max(2) <= 8
                        )
                    holes.append([i, int(before.sum()), int((before & black).sum())])
            receipt = read(capture / "receipt.json")
            if receipt["map"] != digest(output / "scene/static.spz"):
                raise ValueError("Renderer used a different map")
            write(
                stage / "result.json",
                {
                    "frames": 151,
                    "fps": 30,
                    "video_sha256": digest(stage / name),
                    "map": receipt["map"],
                    "reference_cameras_sha256": digest(reference / "frames.json"),
                    "gpu_p50_ms": receipt["modes"]["srq"]["p50_ms"],
                    "road_roi_xyxy": [630, 495, 840, 630],
                    "frame_visible_then_black": holes,
                },
            )
            shutil.copyfile(capture / "receipt.json", stage / "native-receipt.json")
            shutil.copyfile(capture / "srq/renderer.log", stage / "renderer.log")
            stage.rename(final)
    return final / "coverage-follow-1x.mp4"


def digest_text(path):
    import hashlib

    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
