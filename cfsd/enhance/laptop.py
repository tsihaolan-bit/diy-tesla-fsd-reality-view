"""Future authorized single-GPU experiment. All model assets must already be local."""
import argparse
from pathlib import Path

from .frames import write_json
from .run import run


def main(*, preflight_default=False):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sequence", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--mode", choices=("nf", "difix"), required=True)
    p.add_argument("--weights", type=Path, required=True)
    p.add_argument("--model", type=Path, help="local difix_ref base snapshot")
    p.add_argument("--difix-src", type=Path)
    p.add_argument("--size", choices=("384x216", "512x288", "768x432"), default="384x216")
    if preflight_default:
        p.add_argument("--execute", action="store_true", help="explicitly run the preflighted GPU configuration")
    a = p.parse_args()
    if preflight_default:
        import shutil
        import sys
        required = [a.sequence, a.weights]
        if a.mode == "difix":
            required.extend([a.model / "model_index.json" if a.model else None,
                             a.difix_src / "pipeline_difix.py" if a.difix_src else None])
        missing = [str(path) for path in required if path is None or not path.is_file()]
        parent = a.output.parent.resolve()
        while not parent.exists():
            parent = parent.parent
        report = dict(phase="local_preflight", mode=a.mode, size=a.size, dtype="float16",
                      status="failed" if missing or a.output.exists() else "ready",
                      missing=missing, output_exists=a.output.exists(), disk_free_bytes=shutil.disk_usage(parent).free,
                      peak_allocated_bytes=None, peak_reserved_bytes=None, real_weight_quality=None,
                      downgrade="nf" if a.mode == "difix" else "off")
        import json
        print(json.dumps(report))
        if report["status"] != "ready":
            sys.exit(2)
        if not a.execute:
            return
    if not a.weights.is_file():
        p.error("local trusted research checkpoint required")
    if a.mode == "difix" and (not a.model or not a.model.is_dir() or not a.difix_src
                               or not (a.difix_src / "pipeline_difix.py").is_file()):
        p.error("Difix requires a local base snapshot and local pipeline source")
    a.output.mkdir(parents=True, exist_ok=False)
    from time import perf_counter_ns
    stats = dict(mode=a.mode, size=a.size, dtype="float16", f_enhancer="off",
                 peak_allocated_bytes=None, peak_reserved_bytes=None, status="failed", phase="device_preflight",
                 downgrade=("nf" if a.mode == "difix" else "off"))
    try:
        import torch
        if torch.cuda.device_count() != 1:
            raise RuntimeError("expose precisely one authorized device via CUDA_VISIBLE_DEVICES")
        torch.cuda.reset_peak_memory_stats()
        stats["device"] = torch.cuda.get_device_name()
        stats["free_bytes_before"], stats["total_bytes"] = torch.cuda.mem_get_info()
        size = tuple(map(int, a.size.split("x")))
        stats["phase"] = "load"
        start = perf_counter_ns()
        if a.mode == "nf":
            from rv.nf import NeuralFixer
            net = NeuralFixer(str(a.weights), None, size=size, feedback=False, taa=1)
        else:
            from rv.difix import Difix
            net = Difix(str(a.model), size=size, difix_src=str(a.difix_src), lora=str(a.weights),
                        compile=False, stabilize=0)
        torch.cuda.synchronize()
        stats["load_ms"] = (perf_counter_ns()-start)/1e6

        @torch.inference_mode()
        def predict(frame):
            net.reset()  # No stale prev/implicit recursive feedback. Geometry gates run outside the model.
            rgb = torch.from_numpy(frame.rgb.copy()).cuda().float().div_(255)
            if a.mode == "nf":
                depth = torch.from_numpy(frame.depth.copy()).cuda().float()
                pose = torch.from_numpy(frame.T_cw.copy()).cuda().float()
                result = net(rgb, depth, pose)
            else:
                result = net(rgb, seed=0)  # Geometry-only input; no reference photo in the CPU fixture.
            return result.mul(255).round().clamp_(0, 255).byte().cpu().numpy()

        stats["phase"] = "infer"
        result = run(a.sequence, a.output / "frames", mode=a.mode, backend=predict,
                     key_every=1 if a.mode == "nf" else 3, wait=True, stop_on_error=True)
        errors = [j for j in result["jobs"] if j["status"] != "ready"]
        if errors:
            stats["failed_job"] = errors[0]
            raise RuntimeError(str(errors[0]))
        stats["status"] = "ready"
    except Exception as exc:
        stats["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        if "torch" in locals() and torch.cuda.is_initialized():
            stats["peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
            stats["peak_reserved_bytes"] = torch.cuda.max_memory_reserved()
        write_json(a.output / "bench.json", stats)


if __name__ == "__main__":
    main()
