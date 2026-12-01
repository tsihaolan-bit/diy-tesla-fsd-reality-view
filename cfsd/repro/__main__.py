"""Build and verify an unmodified DIY Reality View synthetic demo."""

import argparse
import gzip
import hashlib
import importlib.metadata as installed
import json
import math
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

BASELINE = "f85a15bfb09632c1699358f60fde584cc8795bbe"
REPO = Path(__file__).resolve().parents[2]
PROFILES = {"small": (0.3, 12), "original": (1.0, 60)}


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def asset(root, name):
    relative = Path(name)
    path = (root / relative).resolve()
    if relative.is_absolute() or ".." in relative.parts or not path.is_relative_to(root):
        raise ValueError(f"Asset must be relative to the bundle: {name}")
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Missing or empty asset: {path}")
    return path


def count_spz(path):
    with gzip.open(path, "rb") as stream:
        header = stream.read(16)
        if len(header) != 16:
            raise ValueError(f"Short SPZ header: {path}")
        magic, version, points, sh, fraction, _, _ = struct.unpack("<4sIIBBBB", header)
        if (magic, version, sh) != (b"NGSP", 2, 0) or points == 0 or not 1 <= fraction <= 9:
            raise ValueError(f"Invalid or empty synthetic SPZ: {path}")
        remaining = points * 19  # XYZ, opacity, RGB, scale and rotation in legacy degree-0 SPZ.
        while remaining:
            block = stream.read(min(1 << 20, remaining))
            if not block:
                raise ValueError(f"Truncated SPZ point payload: {path}")
            remaining -= len(block)
        if stream.read(1):
            raise ValueError(f"Unexpected trailing SPZ payload: {path}")
    return points


def inspect_bundle(bundle, web, expected):
    import numpy as np
    from PIL import Image

    source = read_json(asset(bundle, "timeline.json"))
    timeline = read_json(asset(web, "timeline.json"))
    if len(source["frames"]) != expected or len(timeline["frames"]) != expected or timeline["fps"] != 12:
        raise ValueError("Expected matching source and export frame counts at 12 fps")
    static_path = asset(web, timeline["static"])
    static = count_spz(static_path)
    if static != timeline["n_static"]:
        raise ValueError("Static SPZ point count disagrees with timeline")
    objects, images, x_positions = {}, set(), []
    frames = []
    for i, (raw, exported) in enumerate(zip(source["frames"], timeline["frames"])):
        seconds = i / 12
        if not math.isclose(raw["t"], seconds, abs_tol=1e-9) or not math.isclose(exported["t"], seconds, abs_tol=5.1e-5):
            raise ValueError(f"Frame {i}: unexpected relative time")
        pose = np.asarray(exported["T_we"]).reshape(4, 4)
        rotation = pose[:3, :3]
        if (
            not np.isfinite(pose).all()
            or not np.allclose(pose[3], [0, 0, 0, 1], rtol=0, atol=1e-7)
            or not np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=2e-5)
            or not math.isclose(np.linalg.det(rotation), 1, abs_tol=2e-5)
            or not np.allclose(pose.ravel(), raw["T_we"], rtol=0, atol=5.1e-6)
        ):
            raise ValueError(f"Frame {i}: invalid or changed ego-to-world pose")
        x_positions.append(float(pose[0, 3]))
        if not math.isclose(x_positions[-1], 2 + 9 * seconds, abs_tol=5.1e-6):
            raise ValueError(f"Frame {i}: pose differs from the synthetic drive")
        image = asset(web, exported["front"])
        with Image.open(image) as decoded:
            if decoded.format != "JPEG" or decoded.size != (640, 360):
                raise ValueError(f"Unexpected front image format: {image}")
            decoded.load()
        if exported["front"] != raw["front"] or image.read_bytes() != asset(bundle, raw["front"]).read_bytes():
            raise ValueError(f"Frame {i}: front frame changed during export")
        images.add(exported["front"])
        object_name = exported["objects"]
        if object_name not in objects:
            objects[object_name] = count_spz(asset(web, object_name))
        if objects[object_name] > timeline["obj_cap"]:
            raise ValueError(f"Object count exceeds obj_cap: {object_name}")
        ns = (i * 1_000_000_000 + 6) // 12
        frames.append({
            "source_frame_id": f"f{i:05d}", "timeline_index": i, "timestamp_ns": str(ns),
            "front_url": exported["front"], "objects_url": object_name,
            "object_source_frame_id": Path(object_name).stem,
        })
    if len(images) != expected or max(objects.values()) != timeline["obj_cap"]:
        raise ValueError("Front images or dynamic SPZ count disagree with timeline")
    files = [p for p in web.rglob("*") if p.is_file()]
    return {
        "frames": expected, "fps": 12, "static_points": static, "static_bytes": static_path.stat().st_size,
        "dynamic_files": len(objects), "max_dynamic_points": max(objects.values()), "front_images": len(images),
        "export_bytes": sum(p.stat().st_size for p in files),
        "first_last_x_m": [x_positions[0], x_positions[-1]],
    }, frames


def run_step(name, command, root, timeout, report, env=None):
    path = root / f"{name}.log"
    step = {"command": list(map(str, command)), "log": path.name, "returncode": None}
    report["stages"][name] = step
    started = time.monotonic()
    try:
        with path.open("w", encoding="utf-8") as log:
            child = subprocess.run(
                step["command"], cwd=REPO, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, env=env,
            )
        step["returncode"] = child.returncode
        if child.returncode:
            raise ValueError(f"{name} exited {child.returncode}; see {path.name}")
    finally:
        step["elapsed_ms"] = round((time.monotonic() - started) * 1000, 3)


def metadata(spec, frames, web, mode):
    snapshot = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    write_json(web / "scene_metadata.json", {
        "schema_version": "0.1", "scene_id": "diy-procedural-street", "snapshot_id": snapshot,
        "source": "synthetic", "source_version": BASELINE, "parameters": spec,
        "capture_clock_domain": "synthetic_scene_elapsed",
        "observed_until_ns": frames[-1]["timestamp_ns"],
        "clock_mapping": {
            "timeline_t_unit": "seconds", "timeline_origin_ns": "0", "source_tick_hz": 12,
            "conversion": "timestamp_ns = floor((timeline_index * 1000000000 + 6) / 12)",
            "utc_anchor_ns": None,
        },
        "completed_at_ns": str(time.time_ns()), "completion_clock_domain": "unix_utc",
        "observation_status": {"mode": "historical_replay", "current_confirmed": False},
        "provenance": {
            "raw_sensor_observations": [],
            "procedural_geometry": ["static.spz", "objects/"],
            "synthetic_front": "front/",
            "reconstructed_from_sensor_geometry": [],
            "ai_restoration": [], "ai_completion": [],
            "ego_visualization": mode,
        },
        "assets": {"timeline_url": "timeline.json", "static_url": "static.spz",
                   "source_bundle_path_from_run_root": "bundle"},
        "source_frames": frames,
    })


def stage_viewer(web_root, mode="placeholder"):
    shutil.copyfile(REPO / "viewer/viewer3d.html", web_root / "viewer3d.html")
    for name in ("LICENSE", "NOTICE"):
        shutil.copyfile(REPO / name, web_root / name)
    if mode == "original-private":
        assets = web_root / "assets"
        assets.mkdir()
        for name in ("car.glb", "car.json"):
            shutil.copyfile(REPO / "assets" / name, assets / name)
    return hashlib.sha256((web_root / "viewer3d.html").read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new private run directory outside the checkout")
    parser.add_argument("--profile", choices=PROFILES, default="original")
    parser.add_argument("--asset", choices=("placeholder", "original-private"), default="placeholder")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(REPO):
        parser.error("--out must be outside the checkout")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(str(exc))

    scale, frames = PROFILES[args.profile]
    spec = {"profile": args.profile, "scale": scale, "frames": frames, "rng_seed": 1, "baseline": BASELINE}
    bundle, web_root = out / "bundle", out / "web"
    web = web_root / "synth"
    query = "d=synth&play=0&dpr=1" + ("&car=0" if args.asset == "placeholder" else "")
    report = {
        "status": "failed", "error": None, "parameters": spec, "asset_mode": args.asset,
        "paths": {"bundle": bundle.name, "web_root": web_root.name, "scene": "web/synth",
                  "viewer_url": f"viewer3d.html?{query}"},
        "python": sys.version.split()[0], "stages": {},
    }
    try:
        report["packages"] = {name: installed.version(name) for name in ("numpy", "opencv-python-headless", "pillow")}
        run_step("generate", [sys.executable, "tests/web3d_synth.py", bundle, "--scale", scale, "--frames", frames], out, 240, report)
        run_step("export", [sys.executable, "tools/export_web3d.py", bundle, web], out, 240, report)
        started = time.monotonic()
        report["bundle"], source_frames = inspect_bundle(bundle, web, frames)
        report["stages"]["validation"] = {"elapsed_ms": round((time.monotonic() - started) * 1000, 3)}
        report["viewer_sha256"] = stage_viewer(web_root, args.asset)
        metadata(spec, source_frames, web, args.asset)
        report["status"] = "ready"
    except (OSError, ValueError, KeyError, TypeError, OverflowError, EOFError, ImportError, subprocess.TimeoutExpired) as exc:
        report["error"] = str(exc)
        print(str(exc), file=sys.stderr)
    write_json(out / "build_result.json", report)
    print(out / "build_result.json")
    return int(report["status"] != "ready")


if __name__ == "__main__":
    raise SystemExit(main())
