"""CPU readback of D's indexed build/web pair. Usage: python verify_scene.py --help."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np
from plyfile import PlyData

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))
from export_web3d import morton_order

WASM = "238f0a666478d64f2610246e01d2d0bab80f74e74c2a41e037be207440a06872"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_bytes((json.dumps(data, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def child(root, name):
    path = (root / name).resolve()
    require(path.is_relative_to(root.resolve()), f"path outside product: {name}")
    return path


def ns(value):
    require(isinstance(value, str) and value.isdecimal(), "expected decimal ns string")
    return int(value)


def check_clock(meta, entry, frame, index):
    require(meta["axes"] == "FLU" and meta["units"] == "m" and
            meta["pixel_center"] == "half_integer", "unsupported axes/units/pixel centers")
    require(meta["scene_id"] == index["scene_id"] and meta["snapshot_id"] == entry["snapshot_id"]
            and meta["clock_domain"] == index["clock_domain"], "snapshot/clock identity mismatch")
    cutoff = ns(meta["observation_cutoff_ns"])
    require(cutoff == ns(entry["observation_cutoff_ns"]) <= ns(index["requested_cutoff_ns"]), "cutoff mismatch")
    history = {row["frame_id"]: row for row in meta["source_frames"]}
    require(len(history) == len(meta["source_frames"]) and meta["current_frames"], "source membership missing/ambiguous")
    last = max(ns(row["last_ns"]) for row in history.values())
    require(last == ns(meta["observed_until_ns"]) <= cutoff and ns(meta["epoch_ns"]) <= cutoff,
            "observation outside cutoff")
    for row in history.values():
        start, end = ns(row["first_ns"]), ns(row["last_ns"])
        stamps = [ns(row["rgb_ns"])] + [ns(r["capture_ns"]) for r in row["resources"].values()]
        require(start <= min(stamps) <= max(stamps) <= end, "resource outside source interval")
    stamps = [ns(history[key]["rgb_ns"]) for key in meta["current_frames"]]
    require(min(abs(float(frame["t"]) - (t - ns(meta["origin_ns"])) / 1e9) for t in stamps) <= .00005001,
            "dynamic frame time mismatch")


def niantic(path, wasm):
    args = ["node", str(HERE.parent / "read_spz.mjs"), str(wasm), str(path)]
    output = subprocess.check_output(args, text=True, encoding="utf-8")
    return json.loads(output.strip().splitlines()[-1])


def decode(path, wasm, xyz, rgb, sigma):
    raw = gzip.decompress(path.read_bytes())
    magic, version, n, degree, bits, flags, reserved = struct.unpack_from("<IIIBBBB", raw)
    require((magic, version, degree, flags, reserved) == (0x5053474E, 2, 0, 0, 0)
            and 1 <= bits <= 23 and len(raw) == 16 + 19*n, "unsupported SPZ header/layout")
    require(xyz.shape == rgb.shape == (n, 3), "source/encoded point count mismatch")
    require(np.isfinite(sigma) and sigma > 0, "invalid source scale")
    cloud = niantic(path, wasm)
    def array(key, width):
        a = np.asarray(cloud[key], dtype=float).reshape(n, width)
        require(np.isfinite(a).all(), f"nonfinite {key}")
        return a
    pos = array("positions", 3)
    color = np.rint(np.clip(.5 + .28209479177387814 * array("colors", 3), 0, 1)*255).astype("i2")
    scales = array("scales", 3)
    alpha = 1/(1 + np.exp(-array("alphas", 1)))
    rotations = array("rotations", 4)
    require(not cloud["sh"], "unexpected directional SH")
    order = morton_order(xyz) if n > 1 else np.arange(n)
    errors = abs(pos - xyz[order])
    coord = float(errors.max(initial=0))
    chroma = int(abs(color - rgb[order]).max(initial=0))
    require(coord <= 0.5/(2**bits) + 1e-6 and chroma <= 1, "coordinate/colour mismatch")
    require(np.allclose(scales, round((np.log(sigma)+10)*16)/16-10, atol=1e-6)
            and np.allclose(alpha, round(.9*255)/255, atol=1e-6)
            and np.all(abs(rotations[:, :3]) <= .0041) and np.all(rotations[:, 3] > .9999),
            "scale/alpha/rotation mismatch for untrained point initialization")
    point, axis = np.unravel_index(errors.argmax(), errors.shape) if n else (0, 0)
    return dict(sha256=sha(path), count=n, bits=bits, max_axis_m=coord, max_rgb8=chroma,
                worst_source_index=int(order[point]) if n else None, worst_axis="XYZ"[axis] if n else None,
                bbox_m=[pos.min(0).tolist(), pos.max(0).tolist()] if n else None,
                sigma_m=float(np.exp(scales[0, 0])) if n else None, opacity=float(alpha[0, 0]) if n else None)


def verify_one(build, web, entry, index, wasm):
    folder, dst = child(build, entry["path"]), child(web, entry["path"])
    meta = read(folder / "source.json")
    other = read(dst / "source.json")
    require(all(meta.get(k) == other.get(k) for k in ("snapshot_id","scene_id","axes","units","epoch_ns",
                "origin_ns","clock_domain","source_frames","current_frames","observed_until_ns","observation_cutoff_ns")),
            "build/web provenance differs")
    tl = read(dst / "timeline.json")
    frame, = tl["frames"]
    bundle = folder / "bundle"
    original, = read(bundle / "timeline.json")["frames"]
    check_clock(meta, entry, frame, index)
    pose = np.array(frame["T_we"]).reshape(4,4)
    require(abs(frame["t"]-original["t"]) <= .00005001 and
            np.allclose(pose, np.reshape(original["T_we"], (4,4)), atol=.0000051, rtol=0), "timeline pose/time mismatch")
    with np.load(bundle / "static.npz") as data:
        xyz, rgb = data["xyz"], data["rgb"]
        require(len(xyz) == meta["static_points"] == tl["n_static"], "static count mismatch")
        plypath = folder / "static.ply"
        ply = PlyData.read(plypath)["vertex"]
        require(all(k in ply.data.dtype.names for k in ("x","y","z","red","green","blue")), "PLY missing XYZ/RGB")
        require(not {"rot_0","opacity","scale_0","f_dc_0"}.intersection(ply.data.dtype.names),
                "Gaussian PLY unsupported by XYZ/RGB exchange profile")
        for names, expected in [(("x","y","z"),xyz), (("red","green","blue"),rgb)]:
            require(np.array_equal(np.column_stack([ply[k] for k in names]), expected), "PLY axes/colour differ")
        static = decode(child(dst, tl["static"]), wasm, xyz, rgb, float(data["sigma"]))
    with np.load(child(bundle, original["objects"])) as data:
        require(len(data["xyz"]) == meta["dynamic_points"], "dynamic source count mismatch")
        dynamic = decode(child(dst, frame["objects"]), wasm, data["xyz"], data["rgb"], tl["obj_sigma"])
    return dict(snapshot_id=meta["snapshot_id"], cutoff_ns=meta["observation_cutoff_ns"],
                current_frames=meta["current_frames"], t=frame["t"], scene_id=meta["scene_id"],
                static=static, dynamic=dynamic, ply=dict(sha256=sha(plypath), profile="XYZ/RGB point cloud"),
                source_sha256=sha(folder/"source.json"), timeline_sha256=sha(dst/"timeline.json"), status="PASS")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["build","web","wasm","output"]:
        p.add_argument(key, type=Path)
    a = p.parse_args()
    require(sha(a.wasm) == WASM, "unexpected Niantic decoder hash")
    index = read(a.build/"index.json")
    require(index == read(a.web/"index.json"), "build/web index mismatch")
    entries = index["snapshots"]
    cuts = [ns(e["observation_cutoff_ns"]) for e in entries]
    require(entries and cuts == sorted(set(cuts)), "empty or unordered cutoff timeline")
    results = []
    for entry in entries:
        try:
            results.append(verify_one(a.build, a.web, entry, index, a.wasm))
        except (ValueError, KeyError, OSError, struct.error, subprocess.CalledProcessError) as e:
            results.append(dict(snapshot_id=entry["snapshot_id"], status="FAIL", reason=str(e)))
    write(a.output, dict(format="diy-f-readback/2", index_sha256=sha(a.build/"index.json"), snapshots=results))
    print(f"{sum(r['status']=='PASS' for r in results)}/{len(entries)} snapshots PASS")
    return int(any(r["status"] != "PASS" for r in results))


if __name__ == "__main__":
    sys.exit(main())
