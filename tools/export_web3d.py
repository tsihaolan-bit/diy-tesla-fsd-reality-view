#!/usr/bin/env python3
"""Turn a scene bundle (run.py --bundle DIR) into a web-ready folder for viewer/viewer3d.html.

  python tools/export_web3d.py BUNDLE OUT [--max-static 4000000] [--obj-fps 10] [--obj-max 60000] [--max-mb 130]

Writes OUT/static.spz (the static map as Gaussians), OUT/objects/fNNNNN.spz (moving cars/people, subsampled in time),
OUT/front/*.jpg (front camera photos) and OUT/timeline.json. Open it with  viewer3d.html?d=<OUT folder name>.

.spz = Niantic's compressed splat format, written as the gzip "legacy" layout (version 2; every Spark release reads it):
  gzip( 16-byte header 'NGSP', version, numPoints, shDegree, fractionalBits, flags, reserved
        + planar arrays: positions (3 x int24 fixed point), alphas u8, colours u8x3, log-scales u8x3, rotations i8x3 )
All splats are isotropic with the bundle's sigma, so rotation is the identity and the alpha/scale/rotation streams are
constant (they gzip to nothing). Points are Morton-sorted first: neighbours end up next to each other, which makes the
fixed-point positions compress ~2x better and gives the GPU sorter coherent memory.
"""
import argparse
import gzip
import json
import math
import os
import shutil
import struct
import sys
import time

import numpy as np

SH_C0 = 0.28209479177387814      # SH degree-0 constant: colour = 0.5 + SH_C0 * f_dc
SPZ_COLOR_SCALE = 0.15           # spz stores colour byte = (f_dc * 0.15 + 0.5) * 255
NGSP_MAGIC = 0x5053474E          # "NGSP"


def _spread3(v):
    """Spread the low 21 bits of v so there are two zero bits between each (for a 3D Morton code)."""
    v = v.astype(np.uint64) & np.uint64(0x1FFFFF)
    v = (v | (v << np.uint64(32))) & np.uint64(0x1F00000000FFFF)
    v = (v | (v << np.uint64(16))) & np.uint64(0x1F0000FF0000FF)
    v = (v | (v << np.uint64(8))) & np.uint64(0x100F00F00F00F00F)
    v = (v | (v << np.uint64(4))) & np.uint64(0x10C30C30C30C30C3)
    v = (v | (v << np.uint64(2))) & np.uint64(0x1249249249249249)
    return v


def morton_order(xyz):
    lo = xyz.min(0)
    span = max(float((xyz.max(0) - lo).max()), 1e-6)
    q = ((xyz - lo) / span * 2097151.0).astype(np.uint64)
    key = _spread3(q[:, 0]) | (_spread3(q[:, 1]) << np.uint64(1)) | (_spread3(q[:, 2]) << np.uint64(2))
    return np.argsort(key, kind="stable")


def encode_spz(xyz, rgb, sigma, opacity=0.9, frac_bits=9, level=6, sort=True, scales=None, quats=None, alphas=None):
    """xyz (N,3) float, rgb (N,3) uint8 -> bytes of a (gzip, version 2) .spz file. Isotropic gaussians of size sigma,
    unless per-splat scales (N,3, linear), quats (N,4, w x y z) and alphas (N,) are given (trained maps)."""
    xyz = np.asarray(xyz, np.float32)
    rgb = np.asarray(rgb, np.uint8)
    n = len(xyz)
    if sort and n > 1:
        o = morton_order(xyz)
        xyz, rgb = xyz[o], rgb[o]
        scales, quats, alphas = (None if v is None else np.asarray(v)[o] for v in (scales, quats, alphas))
    if n:
        # 24-bit signed fixed point: |x| * 2^bits must stay below 2^23
        fb = min(frac_bits, int(math.floor(math.log2(8388607.0 / max(float(np.abs(xyz).max()), 1e-3)))))
    else:
        fb = frac_bits
    fb = max(fb, 1)
    fixed = np.rint(xyz.astype(np.float64) * float(1 << fb)).astype(np.int32)
    pos = fixed.astype("<i4").view(np.uint8).reshape(n, 3, 4)[:, :, :3].reshape(-1)      # int24 little endian
    if alphas is not None:
        alpha = np.clip(np.rint(np.asarray(alphas, np.float32) * 255), 0, 255).astype(np.uint8)
    else:
        alpha = np.full(n, int(round(float(np.clip(opacity, 0, 1)) * 255)), np.uint8)
    f_dc = (rgb.astype(np.float32) / 255.0 - 0.5) / SH_C0                                 # 3DGS SH DC coefficient
    col = np.clip(np.rint((f_dc * SPZ_COLOR_SCALE + 0.5) * 255.0), 0, 255).astype(np.uint8).reshape(-1)
    if scales is not None:
        scales = np.clip(np.rint((np.log(np.maximum(np.asarray(scales, np.float32), 1e-5)) + 10.0) * 16.0), 0, 255
                         ).astype(np.uint8).reshape(-1)
    else:
        sc = int(np.clip(round((math.log(max(float(sigma), 1e-5)) + 10.0) * 16.0), 0, 255))
        scales = np.full(n * 3, sc, np.uint8)
    if quats is not None:                       # spz keeps x y z of the unit quaternion with w >= 0
        q = np.asarray(quats, np.float32)
        q = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-8)
        q = q * np.where(q[:, :1] < 0, -1.0, 1.0)
        rot = np.clip(np.rint(q[:, 1:] * 127.5 + 127.5), 0, 255).astype(np.uint8).reshape(-1)
    else:
        rot = np.full(n * 3, 128, np.uint8)                                                # xyz ~ 0 -> identity (w implied)
    header = struct.pack("<IIIBBBB", NGSP_MAGIC, 2, n, 0, fb, 0, 0)
    raw = b"".join([header, pos.tobytes(), alpha.tobytes(), col.tobytes(), scales.tobytes(), rot.tobytes()])
    return gzip.compress(raw, compresslevel=level, mtime=0)


def decode_spz(blob):
    """Inverse of encode_spz (for tests): -> xyz float32 (N,3), rgb uint8, opacity (N,), sigma (N,)."""
    raw = gzip.decompress(blob)
    magic, version, n, _sh, fb, _fl, _r = struct.unpack("<IIIBBBB", raw[:16])
    assert magic == NGSP_MAGIC and version == 2, (hex(magic), version)
    o = 16
    p = np.frombuffer(raw, np.uint8, n * 9, o).reshape(n, 3, 3).astype(np.int32)
    o += n * 9
    v = p[:, :, 0] | (p[:, :, 1] << 8) | (p[:, :, 2] << 16)
    v = np.where(v & 0x800000, v | -16777216, v)
    xyz = (v.astype(np.float32) / float(1 << fb))
    alpha = np.frombuffer(raw, np.uint8, n, o) / 255.0
    o += n
    c = np.frombuffer(raw, np.uint8, n * 3, o).reshape(n, 3).astype(np.float32)
    o += n * 3
    rgb = np.clip(((c / 255.0 - 0.5) / SPZ_COLOR_SCALE) * SH_C0 + 0.5, 0, 1) * 255
    sig = np.exp(np.frombuffer(raw, np.uint8, n * 3, o).reshape(n, 3)[:, 0] / 16.0 - 10.0)
    return xyz, np.rint(rgb).astype(np.uint8), alpha.astype(np.float32), sig.astype(np.float32)


def mb(b):
    return f"{b / 1e6:.2f} MB"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("bundle", help="bundle folder written by run.py --bundle")
    ap.add_argument("out", help="output folder for viewer3d.html (?d=<name>)")
    ap.add_argument("--max-static", type=int, default=4_000_000, help="keep at most this many static splats (highest fusion weight)")
    ap.add_argument("--obj-fps", type=float, default=10.0, help="moving objects are exported at this rate (nearest frames)")
    ap.add_argument("--obj-max", type=int, default=60_000, help="max splats per object frame (stratified subsample)")
    ap.add_argument("--max-mb", type=float, default=130.0,
                    help="size budget of the whole export folder: if exceeded, static gets <= 55%% (fewer points) and the "
                         "per-frame object cap is lowered until it fits")
    ap.add_argument("--opacity", type=float, default=0.9, help="splat opacity (the offline renders use 0.92)")
    ap.add_argument("--obj-opacity", type=float, default=0.9)
    ap.add_argument("--sigma-grow", type=float, default=0.5,
                    help="when points are dropped, grow sigma by (total/kept)^(0.5*this), capped at 1.8x (0 = off)")
    ap.add_argument("--frac-bits", type=int, default=9, help="spz fixed-point fractional bits (9 = 2 mm; lowered if the scene is huge)")
    ap.add_argument("--level", type=int, default=6, help="gzip level")
    ap.add_argument("--no-front", action="store_true", help="do not copy the front camera photos")
    ap.add_argument("--no-tracks", action="store_true", help="ignore tracks.json (keep vehicles as points)")
    ap.add_argument("--max-scale", type=float, default=0.6, help="trained maps: drop splats larger than this (m)")
    ap.add_argument("--crop", type=float, default=36.0, help="trained maps: drop splats further than this from the drive")
    a = ap.parse_args()

    t0 = time.time()
    budget = a.max_mb * 1e6
    os.makedirs(os.path.join(a.out, "objects"), exist_ok=True)
    tl = json.load(open(os.path.join(a.bundle, "timeline.json")))
    sd = np.load(os.path.join(a.bundle, "static.npz"))
    xyz0, rgb0, w0 = sd["xyz"], sd["rgb"], sd["w"]
    sigma0 = float(sd["sigma"])
    n0 = len(xyz0)
    trained = "scales" in sd.files             # tools/train_gs.py: anisotropic splats with their own opacity
    ext0 = (sd["scales"], sd["quats"], sd["opacity"]) if trained else None
    if trained:
        ok = ext0[0].max(1) <= a.max_scale     # long thin 'spikes' far from the cameras: drop
        xyz0, rgb0, w0, ext0 = xyz0[ok], rgb0[ok], w0[ok], tuple(v[ok] for v in ext0)
        print(f"trained splat map: {len(xyz0):,} anisotropic splats ({int((~ok).sum()):,} over {a.max_scale} m dropped)")
        if a.crop > 0:                         # far from every camera position: floaters (the map used depth <= 35 m)
            path = np.array([np.array(f["T_we"])[:2, 3] for f in tl["frames"]], np.float32)[::4]
            near = np.zeros(len(xyz0), bool)
            for k in range(0, len(xyz0), 500_000):
                d2 = ((xyz0[k:k + 500_000, None, :2] - path[None]) ** 2).sum(-1).min(1)
                near[k:k + 500_000] = d2 < a.crop ** 2
            xyz0, rgb0, w0, ext0 = xyz0[near], rgb0[near], w0[near], tuple(v[near] for v in ext0)
            print(f"  {int((~near).sum()):,} splats further than {a.crop:g} m from the drive dropped")
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from rv.carve import ego_corridor_keep            # nothing can float where our own car drove
        keep = ego_corridor_keep(xyz0, tl["frames"])
        xyz0, rgb0, w0, ext0 = xyz0[keep], rgb0[keep], w0[keep], tuple(v[keep] for v in ext0)
        print(f"  {int((~keep).sum()):,} splats in our own car's swept volume dropped")
        tp = os.path.join(a.bundle, "tracks.json")
        if os.path.exists(tp) and not a.no_tracks:      # and where the moving cars drove (their smeared trail)
            from rv.carve import traffic_swept_keep
            keep = traffic_swept_keep(xyz0, json.load(open(tp)))
            xyz0, rgb0, w0, ext0 = xyz0[keep], rgb0[keep], w0[keep], tuple(v[keep] for v in ext0)
            print(f"  {int((~keep).sum()):,} splats in the moving cars' swept volumes dropped")
        n0 = len(xyz0)

    def build_static(n_keep):
        keep = np.argpartition(-w0, n_keep - 1)[:n_keep] if n0 > n_keep else slice(None)
        x, c = xyz0[keep], rgb0[keep]
        grow = min(1.8, (n0 / n_keep) ** (0.5 * a.sigma_grow)) if (n0 > n_keep and a.sigma_grow > 0) else 1.0
        if trained:
            b = encode_spz(x, c, sigma0, frac_bits=a.frac_bits, level=a.level, scales=ext0[0][keep] * grow,
                           quats=ext0[1][keep], alphas=ext0[2][keep])
        else:
            b = encode_spz(x, c, sigma0 * grow, a.opacity, a.frac_bits, a.level)
        return x, b, sigma0 * grow, grow

    n_keep = min(a.max_static, n0)
    xyz, blob, sigma, grow = build_static(n_keep)
    while len(blob) > 0.55 * budget and n_keep > 200_000:     # static must leave room for photos + objects
        n_keep = int(n_keep * 0.55 * budget / len(blob) * 0.95)
        print(f"static too big for --max-mb {a.max_mb:g}: retrying with {n_keep:,} splats")
        xyz, blob, sigma, grow = build_static(n_keep)
    with open(os.path.join(a.out, "static.spz"), "wb") as f:
        f.write(blob)
    lo, hi = np.percentile(xyz, 1, axis=0), np.percentile(xyz, 99, axis=0)
    n_static = len(xyz)
    print(f"static.spz: {n_static:,} of {n0:,} splats (highest w), sigma={sigma:.4f} (x{grow:.2f}) -> {mb(len(blob))} "
          f"({len(blob) / max(n_static, 1):.1f} B/splat)")
    del xyz, xyz0, rgb0, w0, sd

    frames = tl["frames"]
    ts = np.array([fr["t"] for fr in frames], np.float64)
    tracks = None
    if os.path.exists(os.path.join(a.bundle, "tracks.json")) and not a.no_tracks:   # tools/track_objects.py
        tracks = json.load(open(os.path.join(a.bundle, "tracks.json")))
        with open(os.path.join(a.out, "tracks.json"), "w") as f:
            json.dump(tracks, f, separators=(",", ":"))
        print(f"tracks: {len(tracks['tracks'])} vehicles as template models")

    # front photos (counted against the budget)
    front_of, front_bytes = {}, 0
    for i, fr in enumerate(frames):
        front = fr.get("front")
        if front and not a.no_front and os.path.exists(os.path.join(a.bundle, front)):
            os.makedirs(os.path.join(a.out, "front"), exist_ok=True)
            shutil.copyfile(os.path.join(a.bundle, front), os.path.join(a.out, front))
            front_of[i] = front
            front_bytes += os.path.getsize(os.path.join(a.out, front))
    print(f"front: {len(front_of)} photos, {mb(front_bytes)}")

    # moving objects at obj-fps
    step = 1.0 / a.obj_fps
    kept = []                                    # indices of frames whose objects get exported
    for i, t in enumerate(ts):
        if not kept or t >= ts[kept[-1]] + step - 1e-6:
            kept.append(i)
    kept = np.array(kept)
    obj_sigma = float(tl.get("obj_sigma", 0.03))

    def encode_obj(i, cap):
        src = frames[i]["objects"]
        if tracks is not None:                     # vehicles became template models: only the rest stays as points
            src = os.path.join("objects_rest", os.path.basename(src))
        d = np.load(os.path.join(a.bundle, src))
        oxyz, orgb = d["xyz"], d["rgb"]
        n_in, s = len(oxyz), obj_sigma
        if n_in > cap:                           # stratified subsample: every k-th point after a spatial sort
            o = morton_order(oxyz)
            pick = o[np.unique(np.linspace(0, len(o) - 1, cap).astype(np.int64))]
            s *= min(2.5, math.sqrt(n_in / cap))  # fewer points -> bigger splats, same coverage
            oxyz, orgb = oxyz[pick], orgb[pick]
        return encode_spz(oxyz, orgb, s, a.obj_opacity, a.frac_bits, a.level), len(oxyz), n_in

    res = {}                                     # frame index -> (bytes, n_out, n_in) for frames that have objects
    cap = a.obj_max
    for i in kept:
        if frames[i].get("objects"):
            res[i] = encode_obj(i, cap)
    room = budget - len(blob) - front_bytes - 0.2e6
    for _ in range(4):
        total = sum(len(r[0]) for r in res.values())
        if total <= room or not res:
            break
        bps = total / max(sum(r[1] for r in res.values()), 1)
        lo_c, hi_c = 1500, cap                   # largest cap whose projected total fits (80% safety)
        while lo_c < hi_c:
            mid = (lo_c + hi_c + 1) // 2
            if sum(min(r[2], mid) for r in res.values()) * bps * 0.8 <= room:
                lo_c = mid
            else:
                hi_c = mid - 1
        print(f"objects {mb(total)} exceed the {mb(room)} left in --max-mb {a.max_mb:g}: cap {cap:,} -> {lo_c:,} splats/frame")
        cap = lo_c
        for i in list(res):
            if res[i][1] > cap:
                res[i] = encode_obj(i, cap)
    obj_files, obj_cap, obj_bytes = {}, 0, 0
    for i in kept:
        if i in res:
            name = f"objects/f{i:05d}.spz"
            with open(os.path.join(a.out, name), "wb") as f:
                f.write(res[i][0])
            obj_files[i] = name
            obj_cap = max(obj_cap, res[i][1])
            obj_bytes += len(res[i][0])
        else:
            obj_files[i] = None
    print(f"objects: {len(res)} files of {len(kept)} kept frames (obj-fps {a.obj_fps:g}), total {mb(obj_bytes)}, max {obj_cap:,} splats/frame")

    out_frames = []
    for i, fr in enumerate(frames):
        j = kept[np.argmin(np.abs(ts[kept] - ts[i]))]
        out_frames.append({"t": round(float(fr["t"]), 4), "T_we": [round(float(x), 5) for x in np.array(fr["T_we"]).reshape(-1)],
                           "ground": round(float(fr.get("ground", 0.0)), 4), "objects": obj_files[j], "front": front_of.get(i)})
    meta = {"title": tl.get("title", "scene"), "fps": tl.get("fps", 12), "obj_fps": a.obj_fps, "sigma": sigma, "obj_sigma": obj_sigma,
            "car": tl.get("car", {"length": 4.65, "width": 1.9, "height": 1.47, "rear_overhang": 1.0}),
            "static": "static.spz", "n_static": int(n_static), "obj_cap": int(obj_cap),
            "tracks": "tracks.json" if tracks is not None else None,
            "bounds": [[round(float(x), 2) for x in lo], [round(float(x), 2) for x in hi]], "frames": out_frames}
    with open(os.path.join(a.out, "timeline.json"), "w") as f:
        json.dump(meta, f, separators=(",", ":"))
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(a.out) for f in fs)
    print(f"timeline.json: {len(out_frames)} frames; export total {mb(total)} ({time.time() - t0:.1f} s) -> {a.out}")
    if total > budget * 1.02:
        print(f"WARNING: export is {mb(total)}, over --max-mb {a.max_mb:g}; lower --max-static / --obj-max / --obj-fps", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
