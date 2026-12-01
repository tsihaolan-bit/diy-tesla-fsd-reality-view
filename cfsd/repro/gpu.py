"""Preflight or run the DIY AV2 scene bundle stage on a local NVIDIA machine."""

import argparse
import importlib.metadata as metadata
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .__main__ import BASELINE, REPO, read_json, run_step, stage_viewer, write_json

CAMERAS = (
    "ring_front_center", "ring_front_right", "ring_side_right", "ring_rear_right",
    "ring_rear_left", "ring_side_left", "ring_front_left",
)
DEPTH_FILES = {
    "DepthPro2-L": ("config.json", "model.safetensors"),
    "DepthPro2-focal": ("model.safetensors",),
}
PACKAGES = (
    "numpy", "opencv-python-headless", "pillow", "av", "torch", "huggingface-hub",
    "safetensors", "depth-pro-2", "timm", "pandas", "pyarrow", "gsplat", "nvdiffrast", "ultralytics",
)


def nonempty(path):
    return path.is_file() and path.stat().st_size > 0


def av2_files(root, checks, errors):
    for name in ("calibration/intrinsics.feather", "calibration/egovehicle_SE3_sensor.feather",
                 "city_SE3_egovehicle.feather"):
        if not nonempty(root / name):
            errors.append(f"Missing AV2 data: {root / name}")
    for camera in CAMERAS:
        folder = root / "sensors" / "cameras" / camera
        count = sum(path.stem.isdecimal() and nonempty(path) for path in folder.glob("*.jpg"))
        checks[camera] = count
        if count < 2:
            errors.append(f"Missing AV2 data: {folder} has {count} timestamped JPEGs, expected at least 2")


def model_files(cache, yolo, checks, errors):
    for repo, filenames in DEPTH_FILES.items():
        root = cache / ("models--apple--" + repo)
        ref = root / "refs" / "main"
        revision = ref.read_text(encoding="utf-8").strip() if nonempty(ref) else ""
        if not re.fullmatch("[0-9a-f]{40}", revision):
            errors.append(f"Missing model revision for apple/{repo}: {ref}")
            continue
        checks[repo] = revision
        for name in filenames:
            path = root / "snapshots" / revision / name
            if not nonempty(path):
                errors.append(f"Missing model file: {path}")
    if yolo.suffix != ".pt" or not nonempty(yolo):
        errors.append(f"Missing local YOLO .pt weights: {yolo}")


def get_device(gpu, output, errors):
    smi = shutil.which("nvidia-smi")
    if not smi:
        errors.append("Missing device/driver: nvidia-smi is unavailable")
        return None
    if gpu is None:
        errors.append("Missing device selection: provide --gpu (index or GPU UUID)")
        return None
    fields = ("uuid", "name", "driver_version", "memory.total", "memory.free")
    result = subprocess.run([
        smi, "--id", gpu, "--query-gpu=" + ",".join(fields), "--format=csv,noheader,nounits",
    ], capture_output=True, text=True, timeout=10)
    output["nvidia_smi"] = {"command": result.args, "stdout": result.stdout, "stderr": result.stderr,
                            "returncode": result.returncode}
    values = [field.strip() for field in result.stdout.strip().split(",")]
    if result.returncode or len(values) != len(fields) or not re.fullmatch(r"GPU-[0-9a-fA-F-]+", values[0]):
        errors.append(f"Missing selected device {gpu}: {(result.stderr or result.stdout).strip()}")
        return None
    return dict(zip(fields, values))


def official_commands(args, result_root):
    run = [
        sys.executable, "run.py", "av2", "--log", args.log, "--frames", args.frames,
        "--model", "L", "--depth-w", "1024", "--max-depth", "35", "--device", "cuda:0",
        "--fuse-device", "cuda:0", "--static", "gs", "--memory", "fuse", "--segment", "1",
        "--seg-model", args.yolo, "--live", "objects", "--voxel", "0.08", "--views", "none",
        "--cache", result_root / "depth-cache", "--bundle", result_root / "bundle",
        "--out", result_root / "render",
    ]
    export = [sys.executable, "tools/export_web3d.py", result_root / "bundle", result_root / "web/av2",
              "--max-static", "4000000", "--max-mb", "120"]
    return run, export


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "run"))
    for name in ("log", "hf-cache", "yolo", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--gpu", help="Physical NVIDIA GPU index or UUID")
    parser.add_argument("--frames", type=int, default=32, help="cap synchronized AV2 source frames")
    parser.add_argument("--cpu-only", action="store_true", help="skip NVIDIA driver discovery in Phase 0")
    args = parser.parse_args()
    for name in ("log", "hf_cache", "yolo", "out"):
        setattr(args, name, getattr(args, name).resolve())
    if args.out.is_relative_to(REPO) or any(args.out.is_relative_to(p) for p in (args.log, args.hf_cache)):
        parser.error("--out must be outside the checkout, AV2 log and model cache")
    if args.gpu is not None and not re.fullmatch(r"(?:\d+|GPU-[0-9a-fA-F-]+)", args.gpu):
        parser.error("--gpu must select a single device")
    if args.frames < 2 or (args.mode == "run" and args.cpu_only):
        parser.error("Require >=2 frames and GPU device discovery for run")
    args.out.mkdir(parents=True, exist_ok=False)

    run, export = official_commands(args, args.out)
    result = {
        "status": "unavailable", "error": None, "mode": args.mode, "source_version": BASELINE,
        "device": None, "packages": {}, "av2_images": {}, "model_revisions": {}, "errors": [],
        "official_commands": [list(map(str, command)) for command in (run, export)],
        "stages": {}, "started_gpu_pipeline": False,
    }
    errors = result["errors"]
    try:
        if args.cpu_only:
            errors.append("No device qualified: --cpu-only skipped GPU discovery (Phase 0)")
            result["nvidia_smi_available"] = bool(shutil.which("nvidia-smi"))
        else:
            result["device"] = get_device(args.gpu, result, errors)
        for package in PACKAGES:
            try:
                result["packages"][package] = metadata.version(package)
            except metadata.PackageNotFoundError:
                errors.append(f"Missing dependency: {package}")
        av2_files(args.log, result["av2_images"], errors)
        model_files(args.hf_cache, args.yolo, result["model_revisions"], errors)
        if not errors and args.mode == "preflight":
            result["status"] = "preflight_ok"
        elif not errors:
            env = os.environ.copy()
            env.update({
                "CUDA_VISIBLE_DEVICES": result["device"]["uuid"],
                "HF_HUB_CACHE": str(args.hf_cache), "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "HF_HOME": str(args.out / "hf-home"), "YOLO_CONFIG_DIR": str(args.out / "yolo-config"),
                "XDG_CACHE_HOME": str(args.out / "xdg-cache"), "TORCH_HOME": str(args.out / "torch-cache"),
                "TORCH_EXTENSIONS_DIR": str(args.out / "torch-extensions"),
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result["started_gpu_pipeline"] = True
            run_step("gpu_bundle", run, args.out, 14400, result, env=env)
            run_step("export", export, args.out, 1200, result, env=env)
            web = args.out / "web"
            timeline = read_json(web / "av2/timeline.json")
            if len(timeline["frames"]) < 2 or not nonempty(web / "av2/static.spz"):
                raise ValueError("GPU path produced an incomplete bundle")
            result["viewer_sha256"] = stage_viewer(web)
            result["status"] = "ready"
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        errors.append(str(exc))
        result["status"] = "failed"

    if errors:
        result["error"] = "\n".join(errors)
        print(result["error"], file=sys.stderr)
    write_json(args.out / "gpu_result.json", result)
    print(args.out / "gpu_result.json")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
