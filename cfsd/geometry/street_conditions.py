"""Build a causal StreetNVS novel-trajectory conditioning clip from one DIY checkpoint."""

import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .cloud import project
from .inputs import K_edge, check, ns, pose, read, write
from .session import digest


def encode(path, frames, fps):
    """Lossless RGB video keeps the discrete support mask exact on CPU decode."""
    h, w = frames[0].shape[:2]
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        f"{w}x{h}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264rgb",
        "-threads",
        "1",
        "-crf",
        "0",
        "-preset",
        "ultrafast",
        str(path),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for f in frames:
            p.stdin.write(np.ascontiguousarray(f).tobytes())
        p.stdin.close()
        if p.wait():
            raise subprocess.CalledProcessError(p.returncode, cmd)


def build(scene, name, packet_path, out, count=49, fps=10, offset_m=0.6, max_width=320):
    import cv2

    check(
        count in (49, 81) and fps > 0 and max_width > 0 and np.isfinite(offset_m),
        "invalid clip settings",
    )
    check(not out.exists(), "choose a new output directory")
    index = read(scene / "build/index.json")
    row = next((s for s in index["snapshots"] if s["path"] == name), None)
    check(row is not None and Path(name).name == name, "unknown published snapshot")
    folder = scene / "build" / name
    meta = read(folder / "source.json")
    packet = read(packet_path)
    header = packet["header"]
    cutoff = ns(meta["observation_cutoff_ns"])
    check(
        (header["scene_id"], header["snapshot_id"], header["clock_domain"])
        == (meta["scene_id"], meta["input_snapshot_id"], meta["clock_domain"]),
        "packet source/clock mismatch",
    )
    available = [f for f in meta["originals"] if f["available"]]
    check(bool(available), "snapshot has no available camera image")
    captures = {f["frame_id"]: f for f in packet["frames"]}
    check(
        set(captures) == {f["frame_id"] for f in available},
        "source and packet membership mismatch",
    )
    for original in available:
        f = captures[original["frame_id"]]
        check(
            f["camera_id"] == original["camera_id"]
            and ns(f["timestamp_ns"]) == ns(original["timestamp_ns"]) <= cutoff
            and f["rgb_sha256"]
            == digest(folder / original["path"])
            == original["sha256"],
            "unavailable reference",
        )
        expected = pose(f["T_we"]) @ pose(f["T_ego_camera"])
        check(
            np.allclose(expected, original["T_world_camera"], atol=1e-7),
            "reference camera pose mismatch",
        )
    anchor = next(
        (f for f in available if f["camera_id"] == meta["front_camera_id"]),
        available[0],
    )
    source = captures[anchor["frame_id"]]
    width, height = source["image_width"], source["image_height"]
    scale = min(1.0, max_width / width)
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    K = np.diag([w / width, h / height, 1]) @ K_edge(
        source["K"], header["pixel_center"]
    )
    # Camera JSON uses integer-centred K. Renderer uses edge coordinates.
    model_k = K.copy()
    model_k[:2, 2] -= 0.5
    poses = []
    images = []
    zs = []
    masks = []
    with np.load(folder / "bundle/static.npz") as cloud:
        xyz, rgb = cloud["xyz"], cloud["rgb"]
    for t in np.linspace(0, 1, count):
        c2w = pose(anchor["T_world_camera"]).copy()
        c2w[:3, 3] += c2w[:3, 0] * offset_m * t
        ids, v, u, z = project(
            xyz, dict(K=K, T_world_camera=c2w, image_width=w, image_height=h)
        )
        image = np.zeros((h, w, 3), np.uint8)
        depth = np.zeros((h, w), np.float32)
        image[v, u] = rgb[ids]
        depth[v, u] = z
        images.append(image)
        zs.append(depth)
        masks.append(depth > 0)
        poses.append(c2w.tolist())
    observed = np.concatenate([z[m] for z, m in zip(zs, masks)])
    check(len(observed) > 0, "trajectory sees no geometry")
    low, high = map(float, (observed.min(), observed.max()))
    span, base = (high - low, low) if high > low else (1.0, 0.0)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        d = Path(tmp) / "conditions"
        d.mkdir()
        encode(d / "cond_rgb.mp4", images, fps)
        encode(
            d / "cond_mask.mp4",
            [
                np.repeat((~m)[:, :, None], 3, axis=2).astype("uint8") * 255
                for m in masks
            ],
            fps,
        )
        depth_frames = []
        for z, m in zip(zs, masks):
            normalized = np.clip((z - base) / span, 0, 1)
            jet = cv2.applyColorMap(
                (normalized * 255).astype("uint8"), cv2.COLORMAP_JET
            )[:, :, ::-1].copy()
            jet[~m] = 0
            depth_frames.append(jet)
        encode(d / "cond_depth.mp4", depth_frames, fps)
        np.savez_compressed(
            d / "metric.npz", depth_m=np.stack(zs), support=np.stack(masks)
        )
        with Image.open(folder / anchor["path"]) as im:
            im.convert("RGB").save(d / "anchor.png")
        fields = "video prompt cond_video cond_video_mask cond_video_depth cond_reference_image scene_id camera_id start_frame end_frame".split()
        target = "diy_novel"
        rows = [
            dict(
                prompt="A view of the observed scene",
                scene_id="0",
                camera_id=target,
                start_frame=0,
                end_frame=count,
                cond_video="cond_rgb.mp4",
                cond_video_mask="cond_mask.mp4",
                cond_video_depth="cond_depth.mp4",
                cond_reference_image="anchor.png",
            )
        ]
        cameras = {
            target: dict(
                intrinsics=model_k.tolist(),
                image_width=w,
                image_height=h,
                c2w_per_frame=poses,
            )
        }
        references = []
        for i, orig in enumerate(available):
            cid = f"ref{i}"
            f = captures[orig["frame_id"]]
            video = f"{cid}.mp4"
            with Image.open(folder / orig["path"]) as im:
                encode(d / video, [np.array(im.convert("RGB"))], fps)
            k = K_edge(f["K"], header["pixel_center"])
            k[:2, 2] -= 0.5
            cameras[cid] = dict(
                intrinsics=k.tolist(),
                image_width=f["image_width"],
                image_height=f["image_height"],
                c2w_per_frame=[orig["T_world_camera"]] * count,
            )
            rows.append(
                dict(
                    prompt="",
                    scene_id="0",
                    camera_id=cid,
                    video=video,
                    start_frame=0,
                    end_frame=1,
                )
            )
            references.append(
                dict(
                    loader_id=cid,
                    physical_camera=orig["camera_id"],
                    frame_id=orig["frame_id"],
                    timestamp_ns=orig["timestamp_ns"],
                    sha256=orig["sha256"],
                    video=video,
                )
            )
        write(d / "camera_data.json", {"0": cameras})
        write(
            d / "depth_normalization.json",
            dict(
                depth_min=low,
                depth_max=high,
                offset=base,
                scale=span,
                normalization_mode="per_sequence",
            ),
        )
        with (d / "metadata_cond.csv").open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        write(
            d / "condition.json",
            dict(
                snapshot=row["snapshot_id"],
                clock=meta["clock_domain"],
                cutoff_ns=str(cutoff),
                source=meta["source"],
                spz_sha256=digest(scene / "web" / name / "static.spz"),
                measured_geometry="DIY fused registered observations; not raw sensor LiDAR",
                depth="positive optical Z metres, zero unknown",
                mask="0=projected supported, 255=unknown; metric support True=observed",
                depth_video=dict(
                    palette="OpenCV JET, invalid black", offset=base, scale=span
                ),
                K_pixel_center="integer",
                camera_axis="OpenCV RDF",
                translation_unit="metre",
                T_source_world_local=meta["T_source_world_local"],
                anchor_id=anchor["frame_id"],
                anchor_timestamp_ns=anchor["timestamp_ns"],
                references=references,
                reference_pose_policy="one observed image each; pose held static for loader array length",
                trajectory="planned lateral motion in the anchor camera frame, frozen geometry",
                frame_times_ns=[
                    str(cutoff + round(i * 1e9 / fps)) for i in range(count)
                ],
                visible_pixels=[int(m.sum()) for m in masks],
                size=[w, h],
                target_video_supplied=False,
            ),
        )
        d.rename(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("scene", "snapshot", "packet", "output"):
        p.add_argument(key, type=str if key == "snapshot" else Path)
    p.add_argument("--count", type=int, default=49)
    p.add_argument("--offset-m", type=float, default=0.6)
    a = p.parse_args()
    build(a.scene, a.snapshot, a.packet, a.output, count=a.count, offset_m=a.offset_m)
