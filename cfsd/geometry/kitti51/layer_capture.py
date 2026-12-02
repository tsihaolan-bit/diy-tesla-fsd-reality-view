"""Use F's native renderer and fixed E trajectory to isolate the published 2.500 s view."""

import copy
import json
import os
import shutil
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from train_export import digest


def capture(native, exe, scene, out, label):
    trajectory = json.loads((native / "trajectory.json").read_bytes())
    row = next(
        r for r in trajectory if r["view"] == "side" and abs(r["time"] - 2.5) < 1e-6
    )
    template = json.loads((native / "handoff-side.vkgs").read_bytes())
    frame = json.loads((scene / "timeline.json").read_bytes())["frames"][
        row["exposure"]
    ]
    layers = {"static": scene / "static.spz"}
    if frame["objects"]:
        layers["current"] = scene / frame["objects"]
    if label == "before" and (
        "current" not in layers or digest(layers["current"]) != row["objects"]
    ):
        raise ValueError(
            "The 2.5 s current layer differs from the published trajectory"
        )
    assets = out / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for k, path in list(layers.items()):
        staged = assets / (digest(path) + ".spz")
        if not staged.exists():
            try:
                os.link(path, staged)
            except OSError:
                shutil.copyfile(path, staged)
        layers[k] = staged
    result = {
        "camera": row["camera"],
        "exposure": row["exposure"],
        "file_hashes": {k: digest(v) for k, v in layers.items()},
    }
    pictures = {}
    for mode in ("static", "current", "both"):
        selected = list(layers) if mode == "both" else [mode] if mode in layers else []
        if not selected:
            pictures[mode] = np.zeros((720, 1280, 3), np.uint8)
            continue
        folder = out / f"{label}-{mode}"
        folder.mkdir(parents=True, exist_ok=True)
        proj = copy.deepcopy(template)
        proj["camera"] = row["camera"]
        proj["cameras"] = [row["camera"]]
        sources = {s["name"]: s for s in proj["splats"]}
        proj["splatSets"] = [
            {"id": i, "path": os.path.relpath(layers[k], folder).replace(os.sep, "/")}
            for i, k in enumerate(selected)
        ]
        proj["splats"] = [
            dict(sources[k], splatSetId=i, show=True, name=k)
            for i, k in enumerate(selected)
        ]
        (folder / "shot.vkgs").write_text(json.dumps(proj), encoding="utf-8")
        (folder / "shot.cfg").write_text(
            'SEQUENCE "load"\n--inputProject "shot.vkgs"\n--sequenceframes 55\n'
            'SEQUENCE "warm"\n--activateCameraPreset 0\n--pipeline 3\n--dlssEnable 0\n--updateData\n--sequenceframes 24\n'
            'SEQUENCE "save"\n--saveImageBuffer 0\n--saveImage "shot.png"\n--sequenceframes 3\n'
        )
        with (folder / "renderer.log").open("wb") as log:
            subprocess.run(
                [
                    str(exe),
                    "--headless",
                    "1",
                    "--benchmark",
                    "1",
                    "--size",
                    "1280",
                    "720",
                    "--sequencefile",
                    "shot.cfg",
                ],
                cwd=folder,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=300,
            )
        path = next(folder.glob("shot*_main.png"))
        pictures[mode] = np.array(Image.open(path).convert("RGB"))
        result[mode + "_image_sha256"] = digest(path)
    # Source rectangle in the left/native panel of compare.png, after removing the 48 px title strip.
    crop = np.s_[0:265, 320:880]
    target = pictures["both"][crop]
    pale = (target.min(2) > 202) & (np.ptp(target, axis=2) < 42)
    result["pale_pixels"] = int(pale.sum())
    ref = np.asarray(
        Image.open(Path(__file__).with_name("reference-native-roi.png")).convert("RGB")
    )
    mask = (ref.min(2) > 202) & (np.ptp(ref, axis=2) < 42)
    result["reference_pale_pixels"] = int(mask.sum())
    err = np.abs(target.astype(np.int16) - ref)
    result["reference_rgb_mae"] = round(float(err.mean()), 3)
    result["reference_roi_match_fraction"] = round(float((err.max(2) < 18).mean()), 4)
    result["reference_pale_remaining"] = int((pale & mask).sum())
    for k in ("static", "current"):
        diff = np.abs(pictures[k][crop].astype(float) - target)
        result[k + "_pale_match"] = (
            round(float((diff.max(2)[pale] < 18).mean()), 4) if pale.any() else None
        )
    if label == "before":
        result["attribution"] = "unresolved"
        if result["reference_roi_match_fraction"] >= 0.85 and pale.any():
            for name, other in (("static", "current"), ("current", "static")):
                if (
                    result[name + "_pale_match"] >= 0.8
                    and result[other + "_pale_match"] <= 0.2
                ):
                    result["attribution"] = name
    Image.fromarray(
        np.hstack([pictures[k] for k in ("both", "static", "current")])
    ).save(out / f"{label}-layers.jpg", quality=93)
    (out / f"{label}-layers.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("native", "exe", "scene", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--label", choices=("before", "after"), required=True)
    args = parser.parse_args()
    if (args.out / f"{args.label}-both").exists():
        parser.error("Use a fresh evidence directory for another capture")
    print(
        json.dumps(
            capture(
                args.native.resolve(),
                args.exe.resolve(),
                args.scene.resolve(),
                args.out.resolve(),
                args.label,
            ),
            indent=2,
        )
    )
