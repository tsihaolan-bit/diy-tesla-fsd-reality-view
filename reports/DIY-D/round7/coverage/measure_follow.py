"""Decode matched F follow-rear clips and measure loss of formerly visible road pixels."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image, ImageDraw


def measure(base, trained, out):
    expected = (
        "918d13ced7aca301bb91922ff95a3a8940860eefbadbc933802fade07a2a480f",
        "227bf422464e21026980361e7149de7bc2449c5410e2b93984997ae58007246f",
    )
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (base, trained)]
    if tuple(hashes) != expected:
        raise ValueError("Requires the fixed c35dbff follow clips")

    def decode(p):
        return subprocess.Popen(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(p),
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-",
            ],
            stdout=subprocess.PIPE,
        )

    rows = []
    with decode(base) as a, decode(trained) as b:
        for index in range(151):
            pair = [
                np.frombuffer(v.stdout.read(720 * 1280 * 3), np.uint8).reshape(
                    720, 1280, 3
                )
                for v in (a, b)
            ]
            # Fixed lower central road patch, coordinates in original 1280x720 frame.
            roi = [v[495:630, 630:840] for v in pair]
            available = roi[0].max(2) > 32
            holes = available & (roi[1].max(2) <= 8)
            rows.append([int(available.sum()), int(holes.sum())])
            if index == 75:
                panels = []
                for pic, label in zip(
                    pair, ["Sky-fix fusion, 2.500 s", "Checkpoint export, 2.500 s"]
                ):
                    im = Image.fromarray(pic).resize((640, 360))
                    draw = ImageDraw.Draw(im)
                    draw.rectangle((315, 247, 420, 315), outline="orange", width=2)
                    draw.text(
                        (12, 12),
                        label,
                        fill="white",
                        stroke_width=1,
                        stroke_fill="black",
                    )
                    panels.append(im)
                sheet = Image.new("RGB", (1280, 360))
                sheet.paste(panels[0], (0, 0))
                sheet.paste(panels[1], (640, 0))
                sheet.save(out / "follow-2p5.jpg", quality=92)
        if any(p.stdout.read(1) for p in (a, b)) or a.wait() or b.wait():
            raise ValueError("unexpected stream length")
    return {
        "sha256": hashes,
        "fps": 30,
        "roi_xyxy": [630, 495, 840, 630],
        "at_2p5": rows[75],
        "whole_segment": np.sum(rows, axis=0).tolist(),
        "counts_visible_then_black": rows,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "trained", "out"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "follow.json").write_text(
        json.dumps(measure(**vars(args)), indent=2) + "\n"
    )
