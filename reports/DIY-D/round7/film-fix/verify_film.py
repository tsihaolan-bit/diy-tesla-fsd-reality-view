"""Check F's published still pair against the original DLSS panel and decode the paired film."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_pale(image):
    region = image[:265, 320:880]
    return int(((region.min(2) > 202) & (np.ptp(region, axis=2) < 42)).sum())


def run(original, corrected, movie):
    expected = [
        "5c66c5e113d637b34b03c1afea45631483a8e84457aa8a971895591511f84a51",
        "2e638b3890880bfa5d4f2fde49a2a4cbc6a52fb4e224189197c96c196a8ac331",
        "404d9c6149d48c52ef540b7105ad92c899a5fedb4fa578ee655bb15da6181283",
    ]
    if [digest(p) for p in (original, corrected, movie)] != expected:
        raise ValueError("Expected the fixed F original and repaired media")
    old = np.asarray(Image.open(original).convert("RGB"))[48:, 2560:]
    pair = np.asarray(Image.open(corrected).convert("RGB"))[48:]
    before, after = np.hsplit(pair, 2)
    near_road = np.s_[590:680, 140:550]
    diff = np.abs(before.astype(int) - after)
    red = []
    for im in (before, after):
        r, g, b = im[180:290, 900:1090].astype(float).transpose(2, 0, 1)
        red.append(int(((r > 95) & (r > 1.45 * g) & (r > 1.4 * b)).sum()))
    stream = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,width,height,r_frame_rate,nb_frames,duration",
                "-of",
                "json",
                str(movie),
            ]
        )
    )["streams"][0]
    shape = (768, 2560, 3)
    records = []
    with subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(movie),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        stdout=subprocess.PIPE,
    ) as proc:
        while True:
            raw = proc.stdout.read(int(np.prod(shape)))
            if not raw:
                break
            x, y = np.hsplit(np.frombuffer(raw, np.uint8).reshape(shape)[48:], 2)
            records.append([count_pale(x), count_pale(y)])
        if proc.wait():
            raise ValueError("decode failed")
    if len(records) != int(stream["nb_frames"]):
        raise ValueError("Incomplete frame count")
    return dict(
        original_still_sha256=expected[0],
        comparison_still_sha256=expected[1],
        movie_sha256=expected[2],
        stream=stream,
        source_time_s=2.5,
        comparison="original DLSS Quality and sky-filtered DLSS Quality",
        original_panel_rgb_mae=float(np.abs(old.astype(int) - before).mean()),
        pale_roi_xyxy=[320, 0, 880, 265],
        pale_before_after=[count_pale(before), count_pale(after)],
        red_vehicle_roi_xyxy=[900, 180, 1090, 290],
        red_pixels_before_after=red,
        road_roi_xyxy=[140, 590, 550, 680],
        road_pixels_change_at_most_8_rgb=float((diff[near_road].max(2) <= 8).mean()),
        per_frame_pale_before_after=records,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "corrected", "movie"):
        ap.add_argument(name, type=Path)
    print(json.dumps(run(**vars(ap.parse_args())), indent=2))
