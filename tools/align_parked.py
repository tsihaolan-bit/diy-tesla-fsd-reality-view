#!/usr/bin/env python3
"""Line up the parked cars of tracks.json the way parked cars stand: along the street, in rows.

Each parked car's box comes from its own partial point cloud (the side we saw): its heading (PCA of one side or of an
L-shaped corner) can be 20-45 deg off, a row of touching cars is cut into equal car-length pieces, and the photo check
(verify_tracks.py) slides some up to 2 m. Checked on Argoverse 2 log 04994d08 against its labelled cuboids and LiDAR:
the depth is good (Depth Pro 2 vs LiDAR on vehicles: median 3 %, 0.25 m at 5-10 m), the boxes were not (along the row
median 1.0 m, max 2.8 m; across max 1.9 m; 6 of 23 turned > 10 deg) while the real cars stand within 2 deg of the street.
After this: along median 0.35 m, across median 0.18 m (max 1.05), every heading within 3.6 deg.

For each parked car within --street m of our path:
  1. heading: the street's direction (our path's tangent next to it), the car's front kept on the side it was; a car
     more than 60 deg off the street stays crosswise (a driveway or a bay), turned to exactly 90 deg.
  2. across: the median offset of its row (same side, within 20 m along and 2.5 m across, at least 3 cars).
  3. along: the cars of a row slide (<= 2.5 m) to where they cover the most vehicle points seen from the side (from
     there a depth error moves a point across the row, not along it), without overlapping (gap >= 0.3 m): a dynamic
     programme over the row.
Cars farther out (cross streets, lots) only get their heading snapped to the street or crosswise when within 35 deg;
where our path turns a corner, cars keep their place and only a heading within 20 deg of the street is snapped.
Of two parked cars on one spot the one nearer our path stays; a moving vehicle that now overlaps a parked car in
some frame is dropped in that frame.

  python tools/align_parked.py BUNDLE [--out FILE]   (BUNDLE/tracks.json rewritten; its input kept as tracks_unaligned.json)
verify_tracks.py runs it itself at the end; run it before tools/clean_rest.py (which cuts points inside the boxes).
"""
import argparse
import json
import math
import os
import shutil

import numpy as np

STEP = 0.1          # along-row search step (m)
REACH = 2.5         # max slide along the row (m)
GAP = 0.3           # min gap between two cars of a row (m)


def path_axes(frames):
    """Our path every >= 0.5 m of travel -> (samples (K,2), arc length, unit tangent, left normal, frame index)."""
    P = np.array([np.array(f["T_we"], float).reshape(4, 4)[:2, 3] for f in frames])
    keep = [0]
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[keep[-1]]) >= 0.5:
            keep.append(i)
    Q = P[keep]
    if len(Q) < 3:
        return None
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
    t = np.zeros_like(Q)
    for k in range(len(Q)):
        a = min(int(np.searchsorted(s, s[k] - 3.0)), k)
        b = max(min(len(Q) - 1, int(np.searchsorted(s, s[k] + 3.0))), k)
        if a == b:
            a, b = max(0, k - 1), min(len(Q) - 1, k + 1)
        v = Q[b] - Q[a]
        t[k] = v / max(np.linalg.norm(v), 1e-6)
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    return Q, s, t, n, np.array(keep)


def to_sl(xy, ax):
    """world xy (N,2) -> (along, across (left +), nearest sample index)"""
    Q, s, t, n, _ = ax
    k = np.empty(len(xy), np.int64)
    Qf = Q.astype(np.float32)
    for c in range(0, len(xy), 20000):
        p = xy[c:c + 20000].astype(np.float32)
        k[c:c + 20000] = np.argmin(((p[:, None, :] - Qf[None]) ** 2).sum(-1), 1)
    q = xy - Q[k]
    return s[k] + (q * t[k]).sum(1), (q * n[k]).sum(1), k


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def align(tr, frames, bundle, street=9.0, report=False):
    """Rewrite the parked cars' poses in tr (tracks.json dict) in place -> summary dict."""
    ax = path_axes(frames)
    out = dict(turned=0, across=0, along=0, moving_dropped=0)
    if ax is None:
        return out
    Q, s, t, n, keep = ax
    info = {x["id"]: x for x in tr["tracks"]}

    def dims(tid):
        L, W, _ = tr["types"][info[tid]["type"]]
        return L * info[tid]["scale"] * info[tid].get("stretch", 1.0), W * info[tid]["scale"]

    pose = {}
    for ents in tr["frames"]:
        for e in ents:
            if info[e[0]]["static"] and e[0] not in pose:
                pose[e[0]] = list(e)
    if not pose:
        return out
    tids = sorted(pose)
    xy = np.array([pose[k][1:3] for k in tids], float)
    al, la, kk = to_sl(xy, ax)
    cars = {}
    for j, tid in enumerate(tids):
        L, W = dims(tid)
        ry = math.atan2(t[kk[j], 1], t[kk[j], 0])
        cars[tid] = dict(a=al[j], l=la[j], k=kk[j], ry=ry, yaw=pose[tid][4], L=L, W=W)

    # 1. heading. Where our path turns (a corner: its direction 8 m before and after differs by > 20 deg) the street
    # next to a car is not known: the car keeps its place and only a heading within 20 deg of ours is snapped.
    def corner(k):
        a = int(np.searchsorted(s, s[k] - 8.0))
        b = min(len(s) - 1, int(np.searchsorted(s, s[k] + 8.0)))
        return abs(wrap(math.atan2(t[b, 1], t[b, 0]) - math.atan2(t[a, 1], t[a, 0]))) > math.radians(20)

    for tid, c in cars.items():
        d = wrap(c["yaw"] - c["ry"])
        off = abs((d + math.pi / 2) % math.pi - math.pi / 2)              # angle to the street's axis, 0..90 deg
        near = abs(c["l"]) <= street
        if corner(c["k"]):
            c["row"] = False
            c["new_yaw"] = c["ry"] + (0.0 if math.cos(d) >= 0 else math.pi) if off <= math.radians(20) else c["yaw"]
            out["turned"] += abs(wrap(c["new_yaw"] - c["yaw"])) > math.radians(3)
            continue
        c["row"] = False
        if off <= math.radians(60 if near else 35):
            c["new_yaw"] = c["ry"] + (0.0 if math.cos(d) >= 0 else math.pi)
            c["row"] = near
        elif near or off >= math.radians(55):
            c["new_yaw"] = c["ry"] + (math.pi / 2 if math.sin(d) >= 0 else -math.pi / 2)
        else:
            c["new_yaw"] = c["yaw"]
        if abs(wrap(c["new_yaw"] - c["yaw"])) > math.radians(3):
            out["turned"] += 1

    # vehicle points seen from the side, pooled over the drive (from there a depth error moves a point across the
    # row, not along it)
    gr = np.array([f["ground"] for f in frames], float)
    PA, PL = [], []
    for i in range(0, len(frames), 2):
        f = frames[i]
        src = os.path.join(bundle, f["objects"]) if f.get("objects") else ""
        if not src.endswith(".npz") or not os.path.exists(src):
            continue
        p = np.load(src)["xyz"][::3]
        if not len(p):
            continue
        a_, l_, k_ = to_sl(p[:, :2], ax)
        h = p[:, 2] - gr[keep[k_]]
        ego = np.array(frames[i]["T_we"], float).reshape(4, 4)[:2, 3]
        v = p[:, :2] - ego
        r = np.linalg.norm(v, axis=1)
        side_on = np.abs((v * t[k_]).sum(1)) < 0.64 * np.maximum(r, 1e-3)    # seen > 50 deg off the street
        m = (h > 0.3) & (h < 1.7) & side_on & (r < 25.0) & (np.abs(l_) <= street + 2)
        PA.append(a_[m])
        PL.append(l_[m])
    PA = np.concatenate(PA) if PA else np.zeros(0)
    PL = np.concatenate(PL) if PL else np.zeros(0)
    # 2. across: the median offset of its row (same side, within 20 m along and 2.5 m across, at least 3 cars). (The
    # seen face of each car + half a car's width was tried too: on the labelled log it put the cars 0.3-0.5 m too far out.)
    for tid, c in cars.items():
        c["new_l"] = c["l"]
        if not c["row"]:
            continue
        nb = [o["l"] for o in cars.values() if o["row"] and np.sign(o["l"]) == np.sign(c["l"])
              and abs(o["a"] - c["a"]) <= 20.0 and abs(o["l"] - c["l"]) <= 2.5]
        if len(nb) >= 3:
            c["new_l"] = float(np.median(nb))
        if abs(c["new_l"] - c["l"]) > 0.2:
            out["across"] += 1

    # 3. along: slide the cars of a row to where they cover the most of those points, without overlapping
    offs = np.arange(-REACH, REACH + 1e-6, STEP)
    for side in (1, -1):
        row = sorted((tid for tid, c in cars.items() if c["row"] and np.sign(c["l"]) == side), key=lambda k_: cars[k_]["a"])
        if not row:
            continue
        sc = []
        for tid in row:
            c = cars[tid]
            pa = np.sort(PA[np.abs(PL - c["new_l"]) < min(0.8, c["W"] / 2)])
            cand = c["a"] + offs
            mass = (np.searchsorted(pa, cand + c["L"] / 2 - 0.25) - np.searchsorted(pa, cand - c["L"] / 2 + 0.25)).astype(float)
            mass = mass / mass.max() if mass.max() > 0 else mass
            sc.append(mass - 0.04 * np.abs(offs))
        # dynamic programme: best[j] for car i at offset j, given the cars before it; overlap costs 2 per metre
        best, back = sc[0].copy(), []
        for i in range(1, len(row)):
            a0, a1 = cars[row[i - 1]]["a"] + offs, cars[row[i]]["a"] + offs
            need = (cars[row[i - 1]]["L"] + cars[row[i]]["L"]) / 2 + GAP
            viol = np.maximum(0.0, need - (a1[:, None] - a0[None, :]))         # [j_i, j_prev]
            tot = best[None, :] - 2.0 * viol
            back.append(np.argmax(tot, 1))
            best = sc[i] + tot.max(1)
        j = int(np.argmax(best))
        pick = [j]
        for b in reversed(back):
            j = int(b[j])
            pick.append(j)
        pick.reverse()
        for tid, j in zip(row, pick):
            cars[tid]["new_a"] = cars[tid]["a"] + offs[j]
            if abs(offs[j]) > 0.2:
                out["along"] += 1
    for tid, c in cars.items():
        da = c.get("new_a", c["a"]) - c["a"]
        dl = c["new_l"] - c["l"]
        k = c["k"]
        nx, ny = pose[tid][1] + t[k, 0] * da + n[k, 0] * dl, pose[tid][2] + t[k, 1] * da + n[k, 1] * dl
        c["new"] = (round(float(nx), 3), round(float(ny), 3), round(float(wrap(c["new_yaw"])), 4))
        if report:
            print(f"  parked {tid:3d} along {c['a']:6.1f} across {c['l']:+5.2f}: slid {da:+5.2f} along, {dl:+5.2f} across, "
                  f"turned {math.degrees(wrap(c['new_yaw'] - c['yaw'])):+6.1f} deg{'' if c['row'] else ' (not in a row)'}")
    for ents in tr["frames"]:
        for e in ents:
            if e[0] in cars:
                e[1], e[2], e[4] = cars[e[0]]["new"]

    # two parked cars on one spot (outside the rows, or a duplicate): the one nearer our path stays
    def clash(e, k_):
        Le, We = dims(e[0])
        Lk, Wk = dims(k_[0])
        c_, s_ = math.cos(k_[4]), math.sin(k_[4])
        dx, dy = e[1] - k_[1], e[2] - k_[2]
        return abs(c_ * dx + s_ * dy) < 0.75 * (Lk + Le) / 2 and abs(-s_ * dx + c_ * dy) < 0.75 * (Wk + We) / 2

    kept, dup = [], set()
    for tid in sorted(cars, key=lambda k_: abs(cars[k_]["new_l"])):
        e = [tid, *cars[tid]["new"][:2], 0.0, cars[tid]["new"][2]]
        if any(clash(e, k_) for k_ in kept):
            dup.add(tid)
        else:
            kept.append(e)
    out["parked_dropped"] = len(dup)
    if dup:
        tr["frames"] = [[e for e in ents if e[0] not in dup] for ents in tr["frames"]]

    # moving vehicles that now sit on a parked car: dropped in that frame
    for i, ents in enumerate(tr["frames"]):
        parked = [e for e in ents if info[e[0]]["static"]]
        kept = []
        for e in ents:
            if not info[e[0]]["static"] and any(clash(e, k_) for k_ in parked):
                out["moving_dropped"] += 1
                continue
            kept.append(e)
        tr["frames"][i] = kept
    out["parked"] = len(cars)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle")
    ap.add_argument("--out", default="", help="write here instead of BUNDLE/tracks.json")
    ap.add_argument("--street", type=float, default=9.0, help="cars this close to our path (m, across) form rows")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    tp = os.path.join(a.bundle, "tracks.json")
    src = os.path.join(a.bundle, "tracks_unaligned.json")
    if not os.path.exists(src):
        shutil.copy(tp, src)                      # re-running starts from the same input
    tr = json.load(open(src))
    frames = json.load(open(os.path.join(a.bundle, "timeline.json")))["frames"]
    r = align(tr, frames, a.bundle, street=a.street, report=a.report)
    json.dump(tr, open(a.out or tp, "w"))
    print(f"{os.path.basename(os.path.normpath(a.bundle))}: {r.get('parked', 0)} parked cars: {r['turned']} turned to the "
          f"street, {r['across']} moved onto their row, {r['along']} slid along it, {r.get('parked_dropped', 0)} on another "
          f"one's spot dropped; {r['moving_dropped']} moving-vehicle placements on a parked car dropped")


if __name__ == "__main__":
    main()
