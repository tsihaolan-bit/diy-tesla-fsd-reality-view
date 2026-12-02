"""Validate D's native StreetNVS condition mask against metric support and fix a private copy."""

import argparse
import csv
from pathlib import Path
from shutil import copytree

import av
import numpy as np

from .d_export import digest
from .frames import asset, read_json, write_json
from .model_windows import video


def gate(source, output, report):
    from streetnvs.data import load_sample

    if output.exists() or output.resolve().is_relative_to(source.resolve()):
        raise ValueError(
            "use a fresh private destination outside the original conditions"
        )
    meta = read_json(source / "condition.json")
    with (source / "metadata_cond.csv").open() as f:
        row = next(r for r in csv.DictReader(f) if r["cond_video_mask"])
    mask = asset(source, row["cond_video_mask"])
    with np.load(source / "metric.npz", allow_pickle=False) as f:
        support = f["support"]
        np.testing.assert_array_equal(support, f["depth_m"] > 0)
    expected = np.uint8(~support) * 255
    opts = {
        "scene": row["scene_id"],
        "camera": row["camera_id"],
        "refs": [r["loader_id"] for r in meta["references"]],
        "start": int(row["start_frame"]),
        "num_frames": len(expected),
        "width": expected.shape[2],
        "height": expected.shape[1],
    }

    def decoded(root):
        sample, _ = load_sample(root, **opts)
        return np.stack([np.asarray(f)[:, :, 0] for f in sample["cond_video_mask"]])

    before = decoded(source)
    if before.shape != expected.shape:
        raise ValueError("unaligned condition support")
    mismatches = int((before != expected).sum())
    if mismatches and not np.array_equal(before, 255 - expected):
        raise ValueError("mask mismatch is not a uniform polarity inversion")
    before_hash = digest(mask)
    copytree(source, output)
    if mismatches:
        with av.open(str(mask)) as stream:
            fps = stream.streams.video[0].average_rate
        video(
            output / row["cond_video_mask"],
            (np.repeat(m[:, :, None], 3, 2) for m in expected),
            fps,
        )
    meta["mask"] = (
        "StreetNVS conditioning video: black observed, white unknown. metric.npz support: true observed."
    )
    write_json(output / "condition.json", meta)
    np.testing.assert_array_equal(decoded(output), expected)
    assert digest(mask) == before_hash and digest(output / "metric.npz") == digest(
        source / "metric.npz"
    )
    write_json(
        report,
        {
            "frames": len(expected),
            "pixels": expected.size,
            "official_input_mismatches": mismatches,
            "corrected_mismatches": 0,
            "source_mask_sha256": before_hash,
            "private_mask_sha256": digest(output / row["cond_video_mask"]),
            "metric_sha256": digest(source / "metric.npz"),
            "official_loader": "streetnvs.data.load_sample",
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("source", "output", "report"):
        p.add_argument(k, type=Path)
    gate(**vars(p.parse_args()))
