"""G only. Launch the original rig trainer on a local RTX 4090."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import time

import numpy as np

from .round7_rig import ROOT, SEEDS, CLEAN_SEEDS, digest, put


def train(package, output):
    import torch

    receipt = json.loads((package / "input.json").read_text())
    budget = receipt["budget"]
    clean = receipt.get("vehicle_policy") == "measured_current_v1"
    seeds = CLEAN_SEEDS if clean else SEEDS
    if budget not in seeds or receipt["seed_arrays_sha256"] != seeds[budget]:
        raise ValueError("unknown point initializer")
    tier = {48000: "fixed", 120000: "high"}[budget]
    report = ROOT / "reports/DIY-D/round7"
    if clean:
        report = report / "side"
    frozen = json.loads((report / f"input-{tier}.json").read_text())
    if receipt.get("loss_exclusions") != frozen.get("loss_exclusions"):
        raise ValueError("changed reviewed training regions")
    for key in (
        "observed_index_sha256",
        "seed_arrays_sha256",
        "frames",
        "rig_sha256",
        "input_npz_sha256",
        "timeline_sha256",
    ):
        if receipt[key] != frozen[key]:
            raise ValueError(f"training package differs from frozen {key}")
    for filename, key in (
        ("rig/rig.json", "rig_sha256"),
        ("bundle/static.npz", "input_npz_sha256"),
        ("bundle/timeline.json", "timeline_sha256"),
    ):
        if digest(package / filename) != receipt[key]:
            raise ValueError(f"changed training input {filename}")
    for row in receipt["frames"]:
        if digest(package / "rig/rgb" / (row["id"] + ".png")) != row["rgb_sha256"]:
            raise ValueError(f"changed training photo {row['id']}")
    if not torch.cuda.is_available() or "4090" not in torch.cuda.get_device_name():
        raise RuntimeError("requires G's designated RTX 4090")
    from huggingface_hub import snapshot_download

    model = snapshot_download(
        "nvidia/segformer-b3-finetuned-ade-512-512", local_files_only=True
    )
    output.mkdir(parents=True, exist_ok=False)
    trained = output / "trained"
    args = [
        "--kind",
        "rig",
        "--src",
        str(package / "rig"),
        "--bundle",
        str(package / "bundle"),
        "--out",
        str(trained),
        "--init",
        str(budget),
        "--cap",
        str(budget),
        "--steps",
        "1500",
        "--rounds",
        "0",
        "--scale",
        "0.5",
        "--test-every",
        "10",
    ]
    record = dict(
        command=args,
        input_sha256=digest(package / "input.json"),
        seed=0,
        device=torch.cuda.get_device_name(),
        cuda=torch.version.cuda,
        python=platform.python_version(),
        model_cache_revision=Path(model).name,
        dependencies={
            n: importlib.metadata.version(n)
            for n in ("torch", "gsplat", "transformers", "numpy", "huggingface-hub")
        },
    )
    put(output / "launch.json", record)
    np.random.seed(0)  # upstream sets torch seed; also fix training-view selection
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    try:
        path = str(ROOT / "tools/train_gs.py")
        sys.argv = [path, *args]
        if clean:
            from tools import train_gs
            from .vehicle_track import mask_loss
            from unittest.mock import patch

            boxes = receipt["loss_exclusions"]
            original = train_gs.Seg

            class ReviewedSeg(original):
                def __init__(self):
                    super().__init__()
                    self.ids = iter(row["id"] for row in receipt["frames"])

                def __call__(self, image):
                    return mask_loss(
                        super().__call__(image), boxes.get(next(self.ids)), (1242, 375)
                    )

            # Original plain trainer visits one CAM02 image per rig row, once, in order.
            with patch.object(train_gs, "Seg", ReviewedSeg):
                train_gs.main()
        else:
            runpy.run_path(path, run_name="__main__")
        torch.cuda.synchronize()
    finally:
        put(
            output / "training-resources.json",
            dict(
                wall_s=time.monotonic() - start,
                peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                peak_reserved_bytes=torch.cuda.max_memory_reserved(),
            ),
        )
    web = output / "trained-web"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/export_web3d.py"),
            str(trained),
            str(web),
            "--max-static",
            str(budget),
            "--max-scale",
            ".6",
            "--crop",
            "36",
        ],
        check=True,
    )
    put(
        output / "delivery.json",
        {
            name: dict(
                bytes=(output / name).stat().st_size, sha256=digest(output / name)
            )
            for name in (
                "trained/static.npz",
                "trained/train_gs.json",
                "trained-web/static.spz",
                "trained-web/timeline.json",
            )
        },
    )


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("output", type=Path)
    train(**vars(p.parse_args()))
