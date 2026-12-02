"""Measure how often SR changes dark sky-border pixels in a registered full-RTX pair."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def measure(root):
    rows = json.loads((root / "frames.json").read_bytes())
    receipt = json.loads((root / "receipt.json").read_bytes())
    if receipt["pipeline"] != 2 or not {"native", "srq"} <= receipt["modes"].keys():
        raise ValueError("Expected a fully ray-traced off/on pair")
    totals = dict(pairs=0, native_dark_edge=0, became_bright=0)
    center = {}
    for i in range(16, 45):
        def brightness(mode):
            with Image.open(root / mode / f"f{i:03}_main.png") as im:
                crop = im.convert("RGB").crop((720, 20, 1160, 230))
                return np.asarray(crop).max(axis=2)
        native, sr = brightness("native"), brightness("srq")
        # Visible black background connected to the top of the crop; exclude enclosed dark tree texture.
        _, labels = cv2.connectedComponents((native <= 8).astype(np.uint8), connectivity=8)
        top = np.unique(labels[0])
        sky = np.isin(labels, top[top != 0])
        near_color = cv2.dilate((native > 32).astype(np.uint8),
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9))).astype(bool)
        edge = sky & near_color
        n = int(edge.sum())
        changed = int((edge & (sr > 32)).sum())
        totals["pairs"] += 1
        totals["native_dark_edge"] += n
        totals["became_bright"] += changed
        if rows[i]["time"] == 2.5:
            center = dict(native_dark_edge=n, became_bright=changed)
    return {"xyxy_exclusive":[720,20,1160,230], "max_channel_dark_le":8,
            "max_channel_bright_gt":32, "edge_radius_px":4, "all": totals, "at_2p5":center}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = measure(args.root)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf8")
    print(results)
