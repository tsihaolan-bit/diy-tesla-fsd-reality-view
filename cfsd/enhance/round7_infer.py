"""Run the pinned upstream entry on G's selected GPU and export a separate optional RGB layer."""

import argparse
import hashlib
import os
import runpy
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import av

from .d_export import digest
from .frames import read_json, write_json
from .model_readback import PINS, WEIGHTS


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def generate(work, repo, out, readback):
    work, repo, out = map(Path.resolve, (work, repo, out))
    lock = read_json(work / "window.json")
    checked = read_json(readback)
    method = lock["method"]
    expected = PINS[method]
    if (
        digest(work / "window.json") != checked["window_sha"]
        or checked["upstream"] != expected
        or subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        != expected
        or subprocess.run(
            ["git", "-C", repo, "diff", "--quiet", "HEAD", "--"], check=False
        ).returncode
    ):
        raise ValueError(
            "window or tracked upstream source differs from the verified version"
        )
    actual = {
        str(p.relative_to(work)): file_hash(p)
        for p in sorted((work / "input").rglob("*"))
        if p.is_file()
    }
    if lock["files"] != actual or lock["fallback_sha"] != file_hash(
        work / "diy/diy.mp4"
    ):
        raise ValueError("model conditions or fallback changed")
    if out == work or out.is_relative_to(work):
        raise ValueError("choose a separate new output directory")
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "method": method,
        "upstream": expected,
        "window_sha": checked["window_sha"],
        "selection": "DIY",
        "fallback_sha": lock["fallback_sha"],
        "fallback_path": str(work / "diy/diy.mp4"),
        "peak_torch_allocated_bytes": None,
        "peak_torch_reserved_bytes": None,
        "inference_s": None,
    }
    write_json(out / "selection.json", report)
    cuda = None
    start = None
    try:
        missing = [k for k in WEIGHTS[method] if not (repo / k).is_file()]
        if missing:
            raise FileNotFoundError("missing model files: " + ", ".join(missing))
        import torch

        if (
            not os.environ.get("CUDA_VISIBLE_DEVICES")
            or torch.cuda.device_count() != 1
            or not torch.cuda.is_bf16_supported()
        ):
            raise RuntimeError("select G's one allocated BF16 CUDA device")
        cuda = torch.cuda
        report["device"] = cuda.get_device_name(0)
        report["visible_device"] = os.environ["CUDA_VISIBLE_DEVICES"]
        report["weight_sha256"] = {k: file_hash(repo / k) for k in WEIGHTS[method]}
        inp = work / "input"
        n = len(lock["frames"])
        pred = out / "pred.mp4"
        if method == "anyview":
            argv = [
                str(repo / "scripts/infer.py"),
                "--episode",
                str(inp),
                "--input-cam",
                "cam1",
                "--target-cam",
                "cam0",
                "--ckpt",
                str(repo / WEIGHTS[method][0]),
                "--tokenizer",
                str(repo / WEIGHTS[method][1]),
                "--num-frames",
                str(n),
                "--num-steps",
                "35",
                "--seed",
                "0",
                "--scale-factor",
                "0.0625",
                "--fps",
                str(max(1, round(lock["fps"]))),
                "--out",
                str(out),
            ]
        else:
            argv = [
                "streetnvs.infer",
                "--models",
                str(repo / "models/Wan2.2-TI2V-5B"),
                "--checkpoint",
                str(repo / WEIGHTS[method][0]),
                "--data",
                str(inp),
                "--scene",
                "0",
                "--camera",
                "target",
                "--reference-cameras",
                "source",
                "--num-frames",
                str(n),
                "--steps",
                "20",
                "--seed",
                "42",
                "--output",
                str(pred),
            ]
        sys.path.insert(0, str(repo))
        sys.argv = argv
        report["argv"] = argv
        cuda.reset_peak_memory_stats()
        start = perf_counter()
        if method == "anyview":
            runpy.run_path(argv[0], run_name="__main__")
        else:
            runpy.run_module("streetnvs.infer", run_name="__main__")
        cuda.synchronize()
        report["inference_s"] = perf_counter() - start
        with av.open(str(pred)) as container:
            shapes = [(f.width, f.height) for f in container.decode(video=0)]
        wh = (
            checked["reader"]["sizes"]["target"]["render"][::-1]
            if method == "anyview"
            else [832, 480]
        )
        if shapes != [tuple(wh)] * n:
            raise ValueError("unexpected output geometry or frame count")
        layer = {
            "kind": "offline_generated_rgb",
            "window_sha": checked["window_sha"],
            "camera": "CAM03",
            "target_ids": [r["target"] for r in lock["frames"]],
            "target_ns": [r["target_ns"] for r in lock["frames"]],
            "native_wh": lock["native_wh"],
            "render_wh": wh,
            "video": pred.name,
            "video_sha": file_hash(pred),
            "upstream": expected,
            "weights": report["weight_sha256"],
            "metric_depth": None,
        }
        write_json(out / "layer.json", layer)
        report.update(
            selection="optional_generated_rgb", layer_sha=digest(out / "layer.json")
        )
    except (Exception, SystemExit) as err:
        report["error"] = f"{type(err).__name__}: {err}"
        raise
    finally:
        if start is not None:
            report["entry_wall_s"] = perf_counter() - start
        if cuda is not None:
            report["peak_torch_allocated_bytes"] = cuda.max_memory_allocated()
            report["peak_torch_reserved_bytes"] = cuda.max_memory_reserved()
        write_json(out / "selection.json", report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("work", "repo", "out", "readback"):
        p.add_argument(k, type=Path)
    generate(**vars(p.parse_args()))
