"""Render supported LiDAR returns on a common held-out AV2 road camera grid."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .d_export import digest
from .frames import read_json, write_json


def preview(scores, dest):
    dest.mkdir(parents=True, exist_ok=False)
    data = read_json(scores / "score.json")
    images = []
    for name, mask, time in (
        ("prediction-intensity", "support", data["mapping_ns"]),
        ("holdout-intensity", "valid_reference", data["heldout_ns"]),
    ):
        values = np.asarray(Image.open(scores / (name + ".png")))
        valid = np.asarray(Image.open(scores / (mask + ".png"))) > 0
        # Max pool for display only. Scores retain native single-pixel support.
        h, w = (n // 4 * 4 for n in values.shape)
        tile = np.where(valid, 64 + values.astype(float) * 0.75, 0)[:h, :w]
        small = tile.reshape(h // 4, 4, w // 4, 4).max(axis=(1, 3))
        im = Image.new("RGB", (w // 4, h // 4 + 44))
        im.paste(Image.fromarray(small.astype("uint8")).convert("RGB"), (0, 44))
        draw = ImageDraw.Draw(im)
        draw.text((6, 4), f"AV2 Pittsburgh | {name} | {time} ns", fill="white")
        draw.text(
            (6, 23),
            f"{int(valid.sum())} measured pixels | 4x4 display pooling",
            fill="white",
        )
        images.append(im)
    images[0].save(
        dest / "road.gif", save_all=True, append_images=images[1:], duration=850, loop=0
    )
    write_json(
        dest / "metrics.json", dict(data, preview_sha256=digest(dest / "road.gif"))
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scores", type=Path)
    p.add_argument("dest", type=Path)
    preview(**vars(p.parse_args()))
