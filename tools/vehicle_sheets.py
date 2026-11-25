#!/usr/bin/env python3
"""Contact sheets for checking vehicle candidates by eye (or by a vision model): every track of tracks_raw.json is
projected into the original photos, the two best views (large, in frame, different moments) are cut out with the
candidate's outline in yellow and its id on top.

  python tools/vehicle_sheets.py BUNDLE --kind av2 --src LOG --out DIR
Writes DIR/sheet_NN.jpg (12 candidates each, two crops per candidate) and DIR/index.json."""
import argparse
import json
import math
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from rv.geom import inv_T  # noqa: E402
from rv.sources import load_av2, load_nuscenes, load_rig  # noqa: E402

EDGES = [(0, 1), (0, 2), (1, 3), (2, 3), (4, 5), (4, 6), (5, 7), (6, 7), (0, 4), (1, 5), (2, 6), (3, 7)]


def corners(x, y, z, yaw, L, W, H):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[x + c * dx - s * dy, y + s * dx + c * dy, z + dz]
                     for dx in (-L / 2, L / 2) for dy in (-W / 2, W / 2) for dz in (0.0, H)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle")
    ap.add_argument("--kind", required=True, choices=["av2", "nuscenes", "rig"])
    ap.add_argument("--src", required=True)
    ap.add_argument("--scene", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-sheet", type=int, default=12)
    ap.add_argument("--tracks", default="", help="tracks file to show (default: tracks_raw.json)")
    a = ap.parse_args()
    b = a.bundle
    src = a.tracks or (os.path.join(b, "tracks_raw.json") if os.path.exists(os.path.join(b, "tracks_raw.json"))
                       else os.path.join(b, "tracks.json"))
    tr = json.load(open(src))
    tl = json.load(open(os.path.join(b, "timeline.json")))
    sc = {"av2": lambda: load_av2(a.src), "nuscenes": lambda: load_nuscenes(a.src, a.scene),
          "rig": lambda: load_rig(a.src)}[a.kind]()
    info = {t["id"]: t for t in tr["tracks"]}
    n = min(len(sc.master), len(tl["frames"]))
    pos = np.array([np.array(f["T_we"])[:2, 3] for f in tl["frames"]])
    views = {tid: [] for tid in info}
    Tcw = {}
    for i in range(0, n, 2):
        for e in tr["frames"][i]:
            t = info[e[0]]
            L, W, H = (v * t["scale"] for v in tr["types"][t["type"]])
            L *= t["stretch"]
            d = float(np.linalg.norm(pos[i] - np.array(e[1:3])))
            if d < 4 or d > 28:
                continue
            C = corners(e[1], e[2], e[3], e[4], L, W, H)
            for cam in sc.cams:
                cf = sc.frames[cam][sc.master[i][1][cam]]
                key = (i, cam)
                if key not in Tcw:
                    Tcw[key] = inv_T(cf.T_world_ego @ cf.T_ego_cam)
                T = Tcw[key]
                pc = C @ T[:3, :3].T + T[:3, 3]
                if (pc[:, 2] < 1.0).any():
                    continue
                uv = (pc @ cf.K.T)[:, :2] / pc[:, 2:3]
                w0, h0 = sc.size if cam != sc.cams[0] or sc.size[0] > sc.size[1] else sc.size
                img_w = int(cf.K[0, 2] * 2)
                img_h = int(cf.K[1, 2] * 2)
                x0, y0 = uv.min(0)
                x1, y1 = uv.max(0)
                inside = (max(0, min(x1, img_w) - max(x0, 0)) * max(0, min(y1, img_h) - max(y0, 0))) / max((x1 - x0) * (y1 - y0), 1)
                area = (x1 - x0) * (y1 - y0) / (img_w * img_h)
                if inside < 0.8 or area < 0.01 or area > 0.5:
                    continue
                views[e[0]].append((area, i, cam, uv))
    chosen = {}
    for tid, vs in views.items():
        vs.sort(key=lambda v: -v[0])
        pick = []
        for v in vs:
            if all(abs(v[1] - p[1]) > 20 or v[2] != p[2] for p in pick):
                pick.append(v)
            if len(pick) == 2:
                break
        chosen[tid] = pick
    os.makedirs(a.out, exist_ok=True)
    ids = sorted(chosen)
    cw, ch = 340, 240
    index = {"sheets": [], "unseen": [tid for tid in ids if not chosen[tid]]}
    ids = [tid for tid in ids if chosen[tid]]
    for s in range(0, len(ids), a.per_sheet):
        part = ids[s:s + a.per_sheet]
        rows = []
        for tid in part:
            tiles = []
            for v in chosen[tid] + [None] * (2 - len(chosen[tid])):
                tile = np.full((ch, cw, 3), 40, np.uint8)
                if v is not None:
                    area, i, cam, uv = v
                    cf = sc.frames[cam][sc.master[i][1][cam]]
                    im = cv2.imread(cf.path)
                    x0, y0 = uv.min(0)
                    x1, y1 = uv.max(0)
                    pw, ph = (x1 - x0) * 0.45 + 20, (y1 - y0) * 0.45 + 20
                    X0, Y0 = int(max(0, x0 - pw)), int(max(0, y0 - ph))
                    X1, Y1 = int(min(im.shape[1], x1 + pw)), int(min(im.shape[0], y1 + ph))
                    crop = im[Y0:Y1, X0:X1].copy()
                    for p, q in EDGES:
                        cv2.line(crop, tuple(int(v) for v in uv[p] - (X0, Y0)), tuple(int(v) for v in uv[q] - (X0, Y0)),
                                 (0, 230, 255), max(1, int(crop.shape[1] / 300)))
                    sc_ = min(cw / crop.shape[1], ch / crop.shape[0])
                    crop = cv2.resize(crop, (int(crop.shape[1] * sc_), int(crop.shape[0] * sc_)), interpolation=cv2.INTER_AREA)
                    oy, ox = (ch - crop.shape[0]) // 2, (cw - crop.shape[1]) // 2
                    tile[oy:oy + crop.shape[0], ox:ox + crop.shape[1]] = crop
                tiles.append(tile)
            row = np.concatenate(tiles, 1)
            cap = np.full((30, row.shape[1], 3), 15, np.uint8)
            cv2.putText(cap, f"#{tid}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
            rows.append(np.concatenate([cap, row], 0))
        while len(rows) % 2:
            rows.append(np.zeros_like(rows[0]))
        grid = np.concatenate([np.concatenate([rows[k], np.full((rows[k].shape[0], 12, 3), 0, np.uint8), rows[k + 1]], 1)
                               for k in range(0, len(rows), 2)], 0)
        name = f"sheet_{s // a.per_sheet:02d}.jpg"
        cv2.imwrite(os.path.join(a.out, name), grid, [cv2.IMWRITE_JPEG_QUALITY, 90])
        index["sheets"].append({"file": name, "ids": part})
    index["candidates"] = {str(t["id"]): {"assigned_type": t["type"], "static": t["static"]} for t in tr["tracks"]}
    json.dump(index, open(os.path.join(a.out, "index.json"), "w"), indent=1)
    print(f"{len(ids)} candidates on {len(index['sheets'])} sheets, {len(index['unseen'])} never in a usable photo")


if __name__ == "__main__":
    main()
