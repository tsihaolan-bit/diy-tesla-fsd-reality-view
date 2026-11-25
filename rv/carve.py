"""Our own car drove through it, so it is empty: drop static splats inside the volume the ego car swept (path +-1 m,
0.25-2.2 m above the road). Removes floaters above the lane, e.g. where the car ahead always hid the road.
Also everything hanging over the road along the drive (path +-3 m, more than 3 m up): traffic lights, signs and wires
without their poles / masts; from the chase camera above and behind the car they read as blobs lying on the street."""
import numpy as np


def ego_corridor_keep(xyz, frames, half_width=1.0, z0=0.25, z1=2.2, over_width=3.0, over_h=3.0):
    """xyz (N,3) world points, frames: timeline frames (T_we, ground) -> bool keep mask (N,)."""
    path = np.array([np.array(f["T_we"])[:3, 3] for f in frames])
    g = np.array([f.get("ground", p[2]) for f, p in zip(frames, path)])
    seg = np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1)
    pts, gr = [path[0, :2]], [g[0]]                     # resample the path every 0.25 m
    for k, L in enumerate(seg):
        n = max(1, int(L / 0.25))
        for j in range(1, n + 1):
            s = j / n
            pts.append(path[k, :2] * (1 - s) + path[k + 1, :2] * s)
            gr.append(g[k] * (1 - s) + g[k + 1] * s)
    pts, gr = np.array(pts, np.float32), np.array(gr, np.float32)
    keep = np.ones(len(xyz), bool)
    r = max(half_width, over_width)
    lo, hi = pts.min(0) - r, pts.max(0) + r
    cand = np.nonzero((xyz[:, 0] > lo[0]) & (xyz[:, 0] < hi[0]) & (xyz[:, 1] > lo[1]) & (xyz[:, 1] < hi[1]))[0]
    for k in range(0, len(cand), 200_000):
        idx = cand[k:k + 200_000]
        d2 = ((xyz[idx, None, :2] - pts[None]) ** 2).sum(-1)
        j = d2.argmin(1)
        dd = d2[np.arange(len(idx)), j]
        h = xyz[idx, 2] - gr[j]
        keep[idx[(dd < half_width ** 2) & (h > z0) & (h < z1)]] = False
        if over_width > 0:
            keep[idx[(dd < over_width ** 2) & (h > over_h)]] = False
    return keep


def traffic_swept_keep(xyz, tracks, shrink=0.85, z0=0.3, step=2):
    """A moving vehicle drove through it, so it is empty too: drop static splats inside the boxes of the moving tracks
    (tracks.json: types, tracks, frames [id, x, y, z, yaw]) at every `step`-th frame, the box shrunk to `shrink` of the
    car's length / width / height and from z0 above its wheels. Clears the smeared trail a passing car leaves in the
    map (it stands up in front of the car model and cuts notches into it). -> bool keep mask (N,)."""
    import math
    info = {t["id"]: t for t in tracks["tracks"]}
    keep = np.ones(len(xyz), bool)
    G = 4.0                                              # 4 m buckets: the splats near one car pose, without scipy
    cell = np.floor(xyz[:, :2] / G).astype(np.int64)
    key = cell[:, 0] * 1_000_003 + cell[:, 1]
    order = np.argsort(key, kind="stable")
    ks = key[order]

    def near(x, y, r):
        out = []
        for cx in range(int(math.floor((x - r) / G)), int(math.floor((x + r) / G)) + 1):
            for cy in range(int(math.floor((y - r) / G)), int(math.floor((y + r) / G)) + 1):
                k = cx * 1_000_003 + cy
                a, b = np.searchsorted(ks, k), np.searchsorted(ks, k, side="right")
                if b > a:
                    out.append(order[a:b])
        return np.concatenate(out) if out else np.zeros(0, np.int64)
    for F in tracks["frames"][::step]:
        for e in F:
            t = info[e[0]]
            if t["static"]:
                continue
            L, W, H = (v * t["scale"] * shrink for v in tracks["types"][t["type"]])
            L *= t.get("stretch", 1.0)
            idx = near(e[1], e[2], math.hypot(L, W) / 2)
            if not len(idx):
                continue
            c, s_ = math.cos(e[4]), math.sin(e[4])
            dx, dy = xyz[idx, 0] - e[1], xyz[idx, 1] - e[2]
            u, v = c * dx + s_ * dy, -s_ * dx + c * dy
            h = xyz[idx, 2] - e[3]
            keep[idx[(np.abs(u) < L / 2) & (np.abs(v) < W / 2) & (h > z0) & (h < H)]] = False
    return keep
