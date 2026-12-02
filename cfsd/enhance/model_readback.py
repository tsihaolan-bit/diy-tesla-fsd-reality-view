"""Run pinned upstream readers on CPU and compare camera outputs to independent geometry."""

import argparse
import hashlib
import importlib.util
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import asset, read_json, write_json

PINS = {
    "anyview": "11b7189e81087017265a72777a409896ea9f4098",
    "street": "fd002eafa62589bd84d44f87e4fc8461fcec3354",
}
WEIGHTS = {
    "anyview": [
        "checkpoints/anyview_dvs_2b.pt",
        "checkpoints/tokenizer.pth",
        "checkpoints/default_text_emb.pt",
    ],
    "street": [
        "models/StreetNVS/streetnvs.safetensors",
        "models/Wan2.2-TI2V-5B/models_t5_umt5-xxl-enc-bf16.pth",
        "models/Wan2.2-TI2V-5B/Wan2.2_VAE.pth",
        *[
            "models/Wan2.2-TI2V-5B/google/umt5-xxl/" + f
            for f in (
                "special_tokens_map.json",
                "spiece.model",
                "tokenizer.json",
                "tokenizer_config.json",
            )
        ],
    ],
}


def anyview(repo, data, src, rows):
    import torch
    from anyview.cameras import plucker_video, resolve_scale_factor, scale_intrinsics
    from anyview.unified import UnifiedScene

    spec = importlib.util.spec_from_file_location(
        "pinned_anyview_infer", repo / "scripts/infer.py"
    )
    infer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(infer)
    n = len(rows)
    scene = UnifiedScene(str(data))
    if scene.has_rgb("cam0"):
        raise ValueError("held-out target pixels exposed to AnyView")
    images, cams, target_hw = infer.load_episode(str(data), n)
    w2c = infer.reanchor_world2cam(cams["world2cam"])
    scale = resolve_scale_factor(cams)
    hashes = {}
    sizes = {}
    errors = []
    for view, role in ((0, "target"), (1, "source")):
        native = target_hw if view == 0 else images.shape[1:3]
        hw = infer.snap_shape(*native)
        sizes[role] = {"native": list(native), "render": list(hw)}
        K = scale_intrinsics(cams["intrinsics"][view], native, hw)
        Kref = (
            np.diag([hw[1] / native[1], hw[0] / native[0], 1.0])
            @ cams["intrinsics"][view].numpy()
        )
        np.testing.assert_allclose(K.numpy(), Kref, atol=1e-4)
        track = hashlib.sha256()
        for i, r in enumerate(rows):
            origin_pose = np.array(rows[0]["target_c2w"])
            pose = (
                r["target_c2w"]
                if view == 0
                else src[r["source"]]["T_source_world_camera"]
            )
            T = np.linalg.inv(origin_pose) @ pose
            np.testing.assert_allclose(
                np.linalg.inv(T), w2c[view][i].numpy(), atol=2e-5, rtol=1e-5
            )
            rays = plucker_video(K, w2c[view][i : i + 1], hw, scale_factor=scale)
            assert (
                rays.device.type == "cpu"
                and rays.shape == (6, 1, *hw)
                and rays.dtype == torch.bfloat16
            )
            image = rays[:, 0].float().numpy()
            for x, y in ((0, 0), (hw[1] // 2, hw[0] // 2), (hw[1] - 1, hw[0] - 1)):
                vector = T[:3, :3] @ np.linalg.solve(Kref, [x, y, 1])
                vector /= np.linalg.norm(vector)
                expected = np.clip(
                    np.r_[vector, np.cross(T[:3, 3], vector) * scale], -1, 1
                )
                errors.append(float(np.max(abs(image[:, y, x] - expected))))
            track.update(rays.contiguous().view(torch.int16).numpy().tobytes())
        hashes[role] = track.hexdigest()
    for image, r in zip(images, rows):
        np.testing.assert_array_equal(
            image, np.array(Image.open(src[r["source"]]["path"]).convert("RGB"))
        )
    for cam, key in (("cam0", "target_ns"), ("cam1", "source_ns")):
        _, _, ts = scene.load_lowdim(cam)
        assert ts.tolist() == [int(r[key]) for r in rows]
    if max(errors) > 0.0021:
        raise ValueError("ray axes, translation scale or BF16 witness failed")
    # Explicit negative through the same official entry.
    try:
        infer.load_episode(str(data), n + 1)
    except ValueError as exc:
        rejected = str(exc).replace(str(data), "<episode>")
    else:
        raise ValueError("invalid clip length accepted")
    return {
        "entry": "scripts.infer.load_episode + reanchor_world2cam + anyview.cameras.plucker_video",
        "source_decode_lossless": True,
        "scale": scale,
        "sizes": sizes,
        "rays_bf16_sha256": hashes,
        "max_witness_error": max(errors),
        "witnesses": len(errors),
        "invalid_length_error": rejected,
    }


def street(data, rows):
    from streetnvs.data import load_sample

    sample, record = load_sample(
        data, scene="0", camera="target", refs=("source",), num_frames=len(rows)
    )
    if (
        record["video"]
        or len(sample["cond_video"]) != len(rows)
        or len(sample["camref_images"]) != 1
    ):
        raise ValueError("target leakage or bad reference coverage")
    camera = read_json(data / "camera_data.json")["0"]
    target = np.array(camera["target"]["c2w_per_frame"])
    target[:, :3, 3] *= 0.1
    w2cs = np.linalg.inv(np.linalg.inv(target[:1]) @ target)
    np.testing.assert_allclose(sample["camera_w2cs"].numpy(), w2cs, atol=2e-5)
    source = np.array(camera["source"]["c2w_per_frame"][0])
    source[:3, 3] *= 0.1
    np.testing.assert_allclose(
        sample["camref_images_w2cs"][0].numpy(),
        np.linalg.inv(np.linalg.inv(target[0]) @ source),
        atol=2e-5,
    )
    for c, loaded in (
        ("target", sample["camera_Ks"][0]),
        ("source", sample["camref_images_Ks"][0]),
    ):
        info = camera[c]
        K = np.diag([1 / info["image_width"], 1 / info["image_height"], 1]) @ np.array(
            info["intrinsics"]
        )
        np.testing.assert_allclose(loaded.numpy()[:3, :3], K, atol=1e-6)
    assert sample["cond_video"][0].size == (832, 480)
    np.testing.assert_array_equal(
        sample["input_image"],
        Image.open(data / "first.png").convert("RGB").resize((832, 480)),
    )
    try:
        load_sample(data, num_frames=41)
    except ValueError as exc:
        rejected = str(exc)
    else:
        raise ValueError("illegal Street window accepted")
    return {
        "entry": "streetnvs.data.load_sample",
        "frames": len(rows),
        "render_wh": [832, 480],
        "reference_count": 1,
        "target_rgb_absent": True,
        "translation_scale": 0.1,
        "normalized_K_checked": True,
        "invalid_length_error": rejected,
        "condition_hashes": {
            f.name: digest(f) for f in sorted(data.iterdir()) if f.is_file()
        },
    }


def check(method, repo, inputs, capture, diy, report):
    import sys

    import av
    import imageio
    import torch

    # Repo is supplied by the caller and pinned before importing either implementation.
    repo = repo.resolve()
    if (
        subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
        != PINS[method]
    ):
        raise ValueError("unexpected upstream checkout")
    sys.path.insert(0, str(repo))
    torch.set_num_threads(1)
    lock = read_json(inputs / "window.json")
    if digest(capture) != lock["capture_sha"]:
        raise ValueError("capture hash differs from window lock")
    rows = lock["frames"]
    src = {
        r["frame_id"]: dict(r, path=asset(capture.parent, r["rgb_path"]))
        for r in read_json(capture)["frames"]
    }
    for r in rows:
        if digest(src[r["source"]]["path"]) != r["source_rgb_sha"]:
            raise ValueError("source pixel hash mismatch")
    baseline = digest(diy)
    baseline_index = read_json(diy.parent / "quality.json")
    if (
        baseline_index["diy_sha256"] != baseline
        or baseline_index["mapping"] != lock["capture_sha"]
        or baseline_index["evaluation"] != lock["reference_sha"]
    ):
        raise ValueError("fallback must be the geometry-only GIF for this exact split")
    if [f["target"] for f in baseline_index["frames"][: len(rows)]] != [
        r["target"] for r in rows
    ]:
        raise ValueError("baseline and model targets differ")
    result = (
        anyview(repo, inputs / "episode", src, rows)
        if method == "anyview"
        else street(inputs / "condition", rows)
    )
    missing = [p for p in WEIGHTS[method] if not (repo / p).is_file()]
    if digest(diy) != baseline:
        raise ValueError("DIY fallback changed during CPU interface check")
    from shutil import copyfile

    active = report.with_suffix(".diy.gif")
    if active.exists():
        raise ValueError("use a fresh fallback location")
    copyfile(diy, active)
    if digest(active) != baseline:
        raise ValueError("fallback copy changed")
    result.update(
        upstream=PINS[method],
        method=method,
        frame_count=len(rows),
        window_sha256=digest(inputs / "window.json"),
        weights_missing=missing,
        selection="DIY",
        selection_reason="missing_weights" if missing else "cpu_interface_only",
        active_output_sha256=baseline,
        generated_layers=[],
        model_quality=None,
        model_inference_seconds=None,
        cpu_versions={
            "torch": torch.__version__,
            "av": av.__version__,
            "imageio": imageio.__version__,
        },
    )
    write_json(report, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("method", choices=list(PINS))
    for name in ("repo", "inputs", "capture", "diy", "report"):
        p.add_argument(name, type=Path)
    check(**vars(p.parse_args()))
