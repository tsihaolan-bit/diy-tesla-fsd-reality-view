"""Fixed synthetic evaluation. Ground truth is opened only after enhancement."""
import argparse
from dataclasses import replace
import hashlib
from pathlib import Path
import platform
import resource

import numpy as np
import PIL
from PIL import Image, ImageDraw

from .fixture import generate
from .frames import load_frame, read_json, write_json
from .imaging import mock
from .run import run


def load_rgb(path):
    with Image.open(path) as im:
        return np.array(im)


def deviation(a, b):
    return np.abs(a.astype(np.int16) - b.astype(np.int16))


def assess(frames, truth, rgb):
    # Frame zero is the common warm-up. The fixed plane shifts left exactly one pixel per frame.
    errors, unknown_errors, changes, flicker = [], [], [], []
    for i in range(1, len(rgb)):
        cur, prev = frames[i], frames[i-1]
        supported = cur.support != 0
        err = deviation(rgb[i], truth[i])
        errors.append(err[supported])
        unknown_errors.append(err[~supported])
        changes.append(deviation(rgb[i], cur.rgb))
        static = supported[:, :-1] & (cur.dynamic[:, :-1] == 0)
        static &= (prev.support[:, 1:] != 0) & (prev.dynamic[:, 1:] == 0)
        flicker.append(deviation(rgb[i][:, :-1], rgb[i-1][:, 1:])[static])
    return {name: float(np.concatenate(samples).mean()) for name, samples in
            (("supported_mae", errors), ("unknown_mae", unknown_errors),
             ("change_from_raw_mae", changes), ("tracked_static_flicker_mae", flicker))}


def cpu_evidence(root):
    root.mkdir(parents=True, exist_ok=False)
    sequence = root / "input/sequence.json"
    generate(sequence.parent)
    paths = [sequence.parent / s for s in read_json(sequence)["frames"]]
    frames = list(map(load_frame, paths))
    modes = {"raw": [f.rgb for f in frames]}
    results = {}
    digest = hashlib.sha256()
    for path in sorted(sequence.parent.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(sequence.parent)).encode())
            digest.update(path.read_bytes())
    for name, mode, step, age in (("off", "off", 3, .25), ("mock", "mock", 3, .25),
                                  ("expired", "mock", 100, .01)):
        folder = root / name
        log = run(sequence, folder, mode=mode, key_every=step, max_age=age, wait=True)
        output = []
        for i, entry in enumerate(log["frames"]):
            meta = folder / entry["view"]
            view = read_json(meta)
            # Check the delivered file bytes, including the PNG encoding.
            for asset in ("geometry.png", "depth.npy", "support.png", "dynamic.png"):
                if (meta.parent / asset).read_bytes() != (paths[i].parent / asset).read_bytes():
                    raise AssertionError(f"geometry asset changed: {asset}")
            output.append(load_rgb(meta.parent / (view["enhanced_rgb"] or "geometry.png")))
        modes[name] = output
        results[name] = dict(jobs=log["jobs"], frames=log["frames"])
    truth = [load_rgb(p.parent / "truth.png") for p in paths]
    metrics = {mode: assess(frames, truth, seq) for mode, seq in modes.items()}
    base = frames[0]
    feedback = base.rgb
    first = mock(base)
    static = (base.support != 0) & (base.dynamic == 0)
    drift = []
    for n in range(1, 33):
        feedback = mock(replace(base, rgb=feedback))
        if n in (1, 8, 32):
            drift.append(dict(passes=n, recursive_vs_first_mae=float(deviation(feedback, first)[static].mean()),
                              independent_vs_first_mae=float(deviation(mock(base), first)[static].mean()),
                              recursive_truth_mae=float(deviation(feedback, truth[0])[static].mean())))
    # Pixel provenance in the displayed example is explicit even at thumbnail size.
    i = 3
    meta = root / "mock" / f"{i:04}"
    labels = ["raw", "mock", "AI repair", "AI completion", "support", "dynamic"]
    images = [modes["raw"][i], modes["mock"][i], load_rgb(meta/"ai_repair.png"),
              load_rgb(meta/"ai_completion.png"), frames[i].support, frames[i].dynamic]
    sheet = Image.new("RGB", (6*144, 120), "white")
    pen = ImageDraw.Draw(sheet)
    for j, (label, image) in enumerate(zip(labels, images)):
        pen.text((144*j+2, 3), label, fill="black")
        sheet.paste(Image.fromarray(image).resize((144, 96), Image.Resampling.NEAREST), (144*j, 21))
    sheet.save(root/"comparison.png")
    stats = dict(input_sha256=digest.hexdigest(), python=platform.python_version(), numpy=np.__version__,
                 pillow=PIL.__version__, width=48, height=32, frames=9, seed=4217,
                 metric_window="frames 1..8; flicker includes transition from frame 0",
                 metrics_rgb_levels=metrics, feedback_static=drift, trace=results,
                 cpu_process_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                 gpu_peak_bytes=None, real_weight_quality=None)
    write_json(root/"metrics.json", stats)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    data = cpu_evidence(parser.parse_args().output)
    print(data["input_sha256"], data["metrics_rgb_levels"], data["feedback_static"])
