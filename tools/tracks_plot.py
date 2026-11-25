#!/usr/bin/env python3
"""Top-down check of tracks.json: vehicles placed at a few times (parked grey, moving coloured by track), ego path,
and each moving track's whole path. python tools/tracks_plot.py BUNDLE OUT.jpg"""
import json
import math
import os
import sys

import cv2
import numpy as np

b, out = sys.argv[1], sys.argv[2]
tl = json.load(open(os.path.join(b, "timeline.json")))
tr = json.load(open(os.path.join(b, "tracks.json")))
info = {t["id"]: t for t in tr["tracks"]}
ego = np.array([np.array(f["T_we"])[:2, 3] for f in tl["frames"]])
lo, hi = ego.min(0) - 30, ego.max(0) + 30
S = 900 / max(hi - lo)
P = lambda p: (int((p[0] - lo[0]) * S), int((hi[1] - p[1]) * S))
W, H = int((hi[0] - lo[0]) * S), int((hi[1] - lo[1]) * S)
tiles = []
for frac in (0.3, 0.5, 0.7):
    i = int(frac * (len(ego) - 1))
    im = np.full((H, W, 3), 30, np.uint8)
    for k in range(len(ego) - 1):
        cv2.line(im, P(ego[k]), P(ego[k + 1]), (90, 90, 90), 1)
    for e in tr["frames"][i]:
        t = info[e[0]]
        L, Wd, _ = tr["types"][t["type"]]
        L, Wd = L * t["scale"] * t["stretch"], Wd * t["scale"]
        c, s = math.cos(e[4]), math.sin(e[4])
        corners = [(e[1] + c * dx - s * dy, e[2] + s * dx + c * dy) for dx, dy in
                   ((L / 2, Wd / 2), (L / 2, -Wd / 2), (-L / 2, -Wd / 2), (-L / 2, Wd / 2))]
        col = (150, 150, 150) if t["static"] else tuple(int(v) for v in np.random.default_rng(e[0]).integers(80, 255, 3))
        cv2.polylines(im, [np.array([P(q) for q in corners], np.int32)], True, col, 2 if not t["static"] else 1)
    cv2.circle(im, P(ego[i]), 5, (255, 255, 255), -1)
    cv2.putText(im, f"t={tl['frames'][i]['t']:.1f}s  vehicles {len(tr['frames'][i])}", (10, 25), 0, 0.7, (255, 255, 255), 2)
    tiles.append(im)
cv2.imwrite(out, np.concatenate(tiles, 1))
mv = [t for t in tr["tracks"] if not t["static"]]
dur = [sum(1 for f in tr["frames"] if any(e[0] == t["id"] for e in f)) for t in mv]
print(f"{len(mv)} moving tracks, frames shown: median {int(np.median(dur))}, under 20 frames: {sum(d < 20 for d in dur)}")
