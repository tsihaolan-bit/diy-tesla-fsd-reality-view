"""Pack a portable RGB review with a bound CAM03 timeline and independent DIY fallback."""

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import av

from .d_export import digest
from .frames import read_json, write_json
from .model_readback import PINS


def export(work, run, out):
    if (
        out.exists()
        or out.resolve().is_relative_to(work.resolve())
        or out.resolve().is_relative_to(run.resolve())
    ):
        raise ValueError("use a fresh independent destination")
    info = read_json(run / "selection.json")
    window = read_json(work / "window.json")
    if (
        info["window_sha"] != digest(work / "window.json")
        or info["upstream"] != PINS[window["method"]]
        or digest(work / "diy/diy.mp4") != info["fallback_sha"]
        or info["fallback_sha"] != window["fallback_sha"]
    ):
        raise ValueError("input window, model or fallback identity differs")
    optional = info["selection"] == "optional_generated_rgb"
    if not optional and info["selection"] != "DIY":
        raise ValueError("unknown selection")
    portable = {
        "scene": window["scene"],
        "camera": window["target_camera"],
        "mode": info["selection"],
        "window_sha": info["window_sha"],
        "diy": "diy.mp4",
        "diy_sha": info["fallback_sha"],
        "optional_rgb": None,
        "metric_depth": None,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        pack = Path(tmp) / "review"
        pack.mkdir()
        shutil.copyfile(work / "window.json", pack / "window.json")
        shutil.copyfile(work / "diy/diy.mp4", pack / "diy.mp4")
        shutil.copyfile(run / "selection.json", pack / "selection.json")
        if optional:
            layer = read_json(run / "layer.json")
            if (
                digest(run / "layer.json") != info["layer_sha"]
                or layer["video"] != "pred.mp4"
                or layer["kind"] != "offline_generated_rgb"
                or layer["camera"] != window["target_camera"]
                or layer["metric_depth"] is not None
                or layer["window_sha"] != info["window_sha"]
                or layer["weights"] != info["weight_sha256"]
                or not layer["weights"]
                or layer["upstream"] != info["upstream"]
                or layer["target_ids"] != [r["target"] for r in window["frames"]]
                or layer["target_ns"] != [r["target_ns"] for r in window["frames"]]
                or digest(run / "pred.mp4") != layer["video_sha"]
            ):
                raise ValueError("optional layer identity mismatch")
            with av.open(str(run / "pred.mp4")) as stream:
                if [(f.width, f.height) for f in stream.decode(video=0)] != [
                    tuple(layer["render_wh"])
                ] * len(window["frames"]):
                    raise ValueError("generated video size or length differs")
            for name in ("pred.mp4", "layer.json"):
                shutil.copyfile(run / name, pack / name)
            portable.update(optional_rgb="pred.mp4", optional_sha=layer["video_sha"])
        write_json(pack / "review.json", portable)
        pack.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("work", "run", "out"):
        parser.add_argument(k, type=Path)
    export(**vars(parser.parse_args()))
