"""Compare a published D snapshot with a separate B held-out registered RGB-D observation."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import asset, read_json, write_json
from .observed_view import evaluate


def score(snapshot, reference, output, frame_id=None):
    from cfsd.geometry.cloud import project
    from cfsd.geometry.inputs import pose

    s, ref = read_json(snapshot / "source.json"), read_json(reference)
    if frame_id is not None:
        if (
            ref.get("reconstruction_input") is not False
            or ref["clock_domain"] != s["clock_domain"]
        ):
            raise ValueError(
                "expected isolated B evaluation stream in the same clock domain"
            )
        matches = [f for f in ref["frames"] if f["frame_id"] == frame_id]
        if len(matches) != 1 or matches[0]["camera_id"] in {
            r["camera_id"] for r in s["source_frames"]
        }:
            raise ValueError("missing or non-independent evaluation camera")
        f = matches[0]
        ref = dict(
            purpose="evaluation_only",
            mapping_snapshot_id=ref["snapshot_id"],
            frame=dict(f, T_world_camera=f["T_source_world_camera"]),
        )
    f = ref["frame"]
    ledger = s["source_frames"]
    if (
        ref["purpose"] != "evaluation_only"
        or s["input_snapshot_id"] != ref["mapping_snapshot_id"]
        or f["frame_id"] in {r["frame_id"] for r in ledger}
        or f["depth_registration"] != "rgb_aligned_optical_z"
        or f["depth_unit"] not in ("mm", "m")
        or f["timestamp_ns"] != f["depth_timestamp_ns"]
        or f["depth_invalid_value"] != 0
    ):
        raise ValueError(
            "unmatched split, overlapping exposure or unsupported RGB-D convention"
        )
    if output.exists() or any(
        output.resolve().is_relative_to(p.resolve())
        for p in (reference.parent, snapshot)
    ):
        raise ValueError("use a new output outside the inputs")
    camera = np.linalg.inv(pose(s["T_source_world_local"])) @ pose(f["T_world_camera"])
    K = np.asarray(f["K"], float)
    K_edge = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]]) @ K
    shape = f["image_height"], f["image_width"]
    cam = dict(
        T_world_camera=camera, K=K_edge, image_height=shape[0], image_width=shape[1]
    )
    bundle = snapshot / "bundle/static.npz"
    with np.load(bundle, allow_pickle=False) as cloud:
        xyz, rgb = cloud["xyz"], cloud["rgb"]
    ids, y, x, z = project(xyz, cam)
    pred, colors = np.zeros(shape, np.float32), np.zeros((*shape, 3), np.uint8)
    pred[y, x], colors[y, x] = z, rgb[ids]
    original_path = asset(reference.parent, f["rgb_path"])
    depth_path = asset(reference.parent, f["depth_path"])
    with Image.open(original_path) as im:
        original = np.array(im.convert("RGB"))
    if depth_path.suffix == ".npy":
        observed = np.load(depth_path, allow_pickle=False).astype(float)
    else:
        with Image.open(depth_path) as im:
            observed = np.array(im, dtype=float)
    if f["depth_unit"] == "mm":
        observed *= 0.001
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        metrics = evaluate(pred, colors, observed, original, stage)
        photo = next(p for p in s["originals"] if p["available"])
        with Image.open(asset(snapshot, photo["path"])) as im:
            im.convert("RGB").save(stage / "mapping.png")
        write_json(
            stage / "score.json",
            dict(
                snapshot=s["snapshot_id"],
                mapping_ids=[r["frame_id"] for r in ledger],
                cutoff_ns=s["observation_cutoff_ns"],
                source=s["source"],
                reference_id=f["frame_id"],
                reference_time_ns=f["timestamp_ns"],
                K=K.tolist(),
                T_local_camera=camera.tolist(),
                hash={
                    k: digest(p)
                    for k, p in dict(
                        cloud=bundle,
                        source=snapshot / "source.json",
                        reference=reference,
                        rgb=original_path,
                        depth=depth_path,
                    ).items()
                },
                points=len(xyz),
                **metrics,
            ),
        )
        stage.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot", "reference", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--frame-id")
    score(**vars(p.parse_args()))
