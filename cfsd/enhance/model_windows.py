"""Build weight-free, source-only native model inputs on one locked DIY timeline."""

import argparse
import csv
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from PIL import Image

from .clip_quality import paired, pixels, render
from .d_export import digest
from .frames import asset, read_json, write_json


def video(path, images, fps):
    with av.open(str(path), "w") as container:
        stream = container.add_stream(
            "libx264rgb", rate=Fraction(fps).limit_denominator(10000)
        )
        stream.pix_fmt = "rgb24"
        stream.options = {"crf": "0", "preset": "ultrafast", "g": "1", "threads": "1"}
        for i, array in enumerate(images):
            if i == 0:
                stream.height, stream.width = array.shape[:2]
            frame = av.VideoFrame.from_ndarray(array, format="rgb24")
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)


def source_frames(root, rows):
    for r in rows:
        yield np.array(Image.open(asset(root, r["rgb_path"])).convert("RGB"))


def episode(root, pairs, output, fps, scale):
    n = len(pairs)
    if n > 41 or (n - 1) % 4:
        raise ValueError("AnyView requires 1+4k actual frames, at most 41")
    (output / "rgb").mkdir(parents=True)
    (output / "lowdim").mkdir()
    src, target = zip(*pairs)
    video(output / "rgb/cam1.mp4", source_frames(root, src), fps)
    resolutions = {}
    for cam, rows in (("cam1", src), ("cam0", target)):
        intr = np.array([r["K"] for r in rows])
        if not np.allclose(intr, intr[0], atol=1e-7, rtol=0):
            raise ValueError("AnyView infer.py uses constant K per view")
        resolutions[cam] = [rows[0]["image_height"], rows[0]["image_width"]]
        np.savez(
            output / "lowdim" / (cam + ".npz"),
            camera=np.repeat(cam, n),
            timestep=np.array([int(r["timestamp_ns"]) for r in rows], np.int64),
            intrinsics=intr,
            extrinsics=np.array([r["T_source_world_camera"] for r in rows]),
        )
    write_json(
        output / "metadata.json",
        {
            "info": {"name": "diy", "storage": "videos"},
            "cameras": ["cam0", "cam1"],
            "num_frames": n,
            "framerate": fps,
            "rgb": {"extension": "mp4"},
            "extrinsics": {"transform": "cam2world"},
            "specific": {
                "roles": {"input": "cam1", "target": "cam0"},
                "resolution_per_camera": resolutions,
                "scale_factor": scale,
            },
        },
    )


def condition(root, pairs, output, fps):
    """Source OpenNI optical depth as geometry proxy; no target photographs."""
    import cv2

    if len(pairs) not in (49, 81):
        raise ValueError("StreetNVS requires 49 or 81 actual frames")
    output.mkdir()
    src, targets = zip(*pairs)
    source = next(source_frames(root, src[:1]))
    Image.fromarray(source).save(output / "first.png")
    video(output / "references.mp4", source_frames(root, src), fps)
    depths = []

    def render_frames():
        for s, t in pairs:
            d, rgb = render([(s, *pixels(root, s))], t, 1)
            depths.append(d)
            yield rgb

    video(output / "cond.mp4", render_frames(), fps)
    video(
        output / "unknown.mp4",
        (
            np.repeat(((z == 0) * 255).astype(np.uint8)[:, :, None], 3, axis=2)
            for z in depths
        ),
        fps,
    )
    lo = min(float(z[z > 0].min()) for z in depths if np.any(z > 0))
    hi = max(float(z.max()) for z in depths)

    def colored():
        for z in depths:
            norm = np.clip((z - lo) / (hi - lo or 1.0), 0, 1)
            out = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)[
                :, :, ::-1
            ].copy()
            out[z == 0] = 0
            yield out

    video(output / "depth.mp4", colored(), fps)
    write_json(
        output / "depth_normalization.json",
        {"depth_min": lo, "depth_max": hi, "scale": hi - lo, "offset": lo},
    )
    poses = {}
    for key, rows in (("target", targets), ("source", src)):
        if any(not np.allclose(r["K"], rows[0]["K"]) for r in rows):
            raise ValueError("StreetNVS loader expects constant intrinsics per camera")
        poses[key] = {
            "c2w_per_frame": [r["T_source_world_camera"] for r in rows],
            "intrinsics": rows[0]["K"],
            "image_width": rows[0]["image_width"],
            "image_height": rows[0]["image_height"],
        }
    write_json(output / "camera_data.json", {"0": poses})
    shared = {
        "scene_id": "0",
        "start_frame": 0,
        "end_frame": len(src),
        "prompt": "A view from the recorded camera",
    }
    rows = [
        dict(
            shared,
            camera_id="target",
            cond_reference_image="first.png",
            cond_video="cond.mp4",
            cond_video_mask="unknown.mp4",
            cond_video_depth="depth.mp4",
            video="",
        ),
        dict(shared, camera_id="source", video="references.mp4"),
    ]
    with (output / "metadata_cond.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build(capture, reference, output, method, camera, scale):
    pairs = paired(capture, reference, camera)
    n = min(41, len(pairs)) if method == "anyview" else 49
    if method == "anyview":
        n -= (n - 1) % 4
    if len(pairs) < n:
        raise ValueError(f"only {len(pairs)} source/target pairs, need {n}")
    rows = pairs[:n]
    times = [int(t["timestamp_ns"]) for _, t in rows]
    fps = (n - 1) * 1e9 / (times[-1] - times[0]) if n > 1 else 1
    output.mkdir(parents=True, exist_ok=False)
    if method == "anyview":
        episode(capture.parent, rows, output / "episode", fps, scale)
    else:
        condition(capture.parent, rows, output / "condition", fps)
    # Lock source and target cameras without reading a single held-out RGB/depth asset.
    write_json(
        output / "window.json",
        {
            "method": method,
            "scene": read_json(capture)["scene_id"],
            "capture_sha": digest(capture),
            "reference_sha": digest(reference),
            "fps_for_container_only": fps,
            "frames": [
                {
                    "source": s["frame_id"],
                    "source_ns": s["timestamp_ns"],
                    "source_rgb_sha": digest(asset(capture.parent, s["rgb_path"])),
                    "target": t["frame_id"],
                    "target_ns": t["timestamp_ns"],
                    "target_K": t["K"],
                    "target_c2w": t["T_source_world_camera"],
                }
                for s, t in rows
            ],
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("method", choices=["anyview", "street"])
    for k in ("capture", "reference", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("--camera", default="front")
    p.add_argument(
        "--scale",
        type=float,
        default=0.125,
        help="explicit robotics cross-channel scale",
    )
    build(**vars(p.parse_args()))
