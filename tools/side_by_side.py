#!/usr/bin/env python3
"""Two videos side by side (each scaled to half width), with a label on each half.
  python tools/side_by_side.py A.mp4 B.mp4 OUT.mp4 --labels "base Difix" "fine-tuned Difix"
"""
import argparse
import os
import sys

import av
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rv.render import FFmpegWriter, draw_hud  # noqa: E402


def frames(p):
    with av.open(p) as c:
        for f in c.decode(video=0):
            yield f.to_ndarray(format="rgb24")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("out")
    ap.add_argument("--labels", nargs=2, default=["A", "B"])
    a = ap.parse_args()
    with av.open(a.a) as c:
        s = c.streams.video[0]
        fps, W, H = float(s.average_rate), s.codec_context.width, s.codec_context.height
    w2, h2 = W // 2, (H // 2) // 2 * 2
    out = FFmpegWriter(a.out, W, H, fps)
    for fa, fb in zip(frames(a.a), frames(a.b)):
        canvas = np.zeros((H, W, 3), np.uint8)
        y0 = (H - h2) // 2
        canvas[y0:y0 + h2, :w2] = draw_hud(cv2.resize(fa, (w2, h2), interpolation=cv2.INTER_AREA), [a.labels[0]])
        canvas[y0:y0 + h2, w2:2 * w2] = draw_hud(cv2.resize(fb, (w2, h2), interpolation=cv2.INTER_AREA), [a.labels[1]])
        out.write(canvas)
    out.close()


if __name__ == "__main__":
    main()
