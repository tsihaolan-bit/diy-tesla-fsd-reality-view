"""Extract a 20-second road candidate from comma.ai's public comma2k19 sample."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import urlopen

import numpy as np
from PIL import Image

from .capture_prefix import _sha
from .capture_sequence import _index_hash
from .common import pose, require, write_json


REV = "4c7f1a6e1957745beadc1def0e7225f559b09a2a"
ROOT = f"https://raw.githubusercontent.com/commaai/comma2k19/{REV}"
SEGMENT = "Example_1/b0c9d2329ad1606b|2018-08-02--08-34-47/40"
FILES = {
    "video.hevc": (37491754, "1551393e01bea2dc149d7f01dcbea6e7909f1436b0ddcacf8a3bc5654335cb87"),
    "global_pose/frame_times": (9728, "2bec8428f9302b30a7edef3b86de0bc797c77e6964f404b3d982af1ce4dfcb5d"),
    "global_pose/frame_positions": (28928, "85864c9632030f5b6f0a6a8a78f2c9079e7555725d38a28ae029ed5dd4fc9057"),
    "global_pose/frame_orientations": (38528, "0eee212a8a1e6cc79978d84217aba068bd3ab9f441a6c1eebb51052ba698d1bb"),
    "global_pose/frame_velocities": (28928, "2e2a3b5d222153b440db70b34ea91e4f0eda661d4b139f16d7b057754cd978c2"),
}
SIZE = (1164, 874)
K = [[910., 0., 582.], [0., 910., 437.], [0., 0., 1.]]
FRD_FROM_RDF = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
FIRST, STOP, STEP = 100, 500, 2


def _download(name, folder):
    size, _ = FILES[name]
    with urlopen(f"{ROOT}/{quote(SEGMENT + '/' + name)}", timeout=45) as response:
        content = response.read(size + 1)
    require(len(content) == size, f"Unexpected comma2k19 asset size: {name}")
    (folder / Path(name).name).write_bytes(content)


def _rotations(quaternions):
    require(np.allclose(np.linalg.norm(quaternions, axis=1), 1, atol=1e-6, rtol=0),
            "Expected unit scalar-first Hamilton quaternions")
    w, x, y, z = quaternions.T
    return np.array([
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ]).transpose(2, 0, 1)


def _read_poses(source):
    times, positions, quats, velocities = (
        np.load(source / name, allow_pickle=False)
        for name in ("frame_times", "frame_positions", "frame_orientations", "frame_velocities"))
    require(times.shape == (1200,) and positions.shape == velocities.shape == (1200, 3)
            and quats.shape == (1200, 4) and all(np.isfinite(v).all() for v in (times, positions, quats, velocities)),
            "Unexpected comma2k19 time/position/orientation dimensions")
    clocks = np.rint(times * 1_000_000_000).astype(np.int64)
    gaps = np.diff(clocks)
    require(0 < gaps.min() < gaps.max() < 60_000_000, "Discontinuous camera boot clock")
    # Follow the sample's device_from_ecef implementation. Confirm the convention using
    # the measured motion and Earth-down axes, independent of any image content.
    ecef_from_frd = _rotations(quats)
    direction = velocities / np.linalg.norm(velocities, axis=1, keepdims=True)
    down = -positions / np.linalg.norm(positions, axis=1, keepdims=True)
    forward_score = float(np.median(np.sum(direction * ecef_from_frd[:, :, 0], axis=1)))
    down_score = float(np.median(np.sum(down * ecef_from_frd[:, :, 2], axis=1)))
    require(min(forward_score, down_score) > .99, "Camera quaternion direction contradicts the source track")
    world_from_ecef = np.diag([1, -1, -1]) @ ecef_from_frd[FIRST].T
    local = (positions - positions[FIRST]) @ world_from_ecef.T
    return (clocks, local, world_from_ecef @ ecef_from_frd @ FRD_FROM_RDF,
            forward_score, down_score)


def _decode(video, destination, expected_count):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-threads", "2", "-count_frames", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,nb_read_frames", "-of", "json", str(video)], text=True)
    stream, = json.loads(raw)["streams"]
    require((stream["width"], stream["height"]) == SIZE and int(stream["nb_read_frames"]) == expected_count,
            "The pose rows do not match the native HEVC frame count or calibrated size")
    expression = f"select='between(n,{FIRST},{STOP-1})*not(mod(n-{FIRST},{STEP}))'"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-threads", "2", "-i", str(video),
        "-map", "0:v:0", "-vf", expression, "-fps_mode", "passthrough", "-an",
        "-frames:v", str(len(range(FIRST, STOP, STEP))), "-threads", "1", "-pix_fmt", "rgb24", "-compression_level", "1",
        "-start_number", "0", str(destination / "%06d.png")], check=True)


def prepare(output, source=None):
    output = Path(output).resolve()
    source = Path(source).resolve() if source is not None else None
    require(not output.exists() and (source is None or not output.is_relative_to(source)),
            "Choose a fresh output outside any source cache")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".comma-clip-", dir=output.parent) as temp:
        if source is None:
            source = Path(temp) / "source"
            source.mkdir()
            with ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(lambda name: _download(name, source), FILES))
        for name, (size, expected) in FILES.items():
            path = source / Path(name).name
            require(path.stat().st_size == size and _sha(path) == expected,
                    f"Changed pinned comma2k19 file: {name}")
        clocks, positions, rotations, forward, down = _read_poses(source)
        stage = Path(temp) / "clip"
        (stage / "rgb").mkdir(parents=True)
        _decode(source / "video.hevc", stage / "rgb", len(clocks))
        rows = []
        selected = list(range(FIRST, STOP, STEP))
        require(len(list((stage / "rgb").glob("*.png"))) == len(selected), "Missing selected decoded exposures")
        for output_index, source_index in enumerate(selected):
            relative = f"rgb/{output_index:06d}.png"
            with Image.open(stage / relative) as image:
                require(image.format == "PNG" and image.mode == "RGB" and image.size == SIZE,
                        f"Decoded image has unexpected geometry: {relative}")
                image.load()
            c2w = np.eye(4)
            c2w[:3, :3], c2w[:3, 3] = rotations[source_index], positions[source_index]
            rows.append({"source_index": source_index, "timestamp_ns": str(clocks[source_index]),
                         "rgb_path": relative, "rgb_sha256": _sha(stage / relative),
                         "T_world_camera": pose(c2w, "comma EON camera-to-world").tolist()})
        span = int(clocks[selected[-1]] - clocks[selected[0]])
        require(10_000_000_000 <= span <= 30_000_000_000, "Road sample duration outside the accepted window")
        source_path = positions[FIRST:selected[-1] + 1]
        header = {
            "dataset": "comma2k19 Example_1, RAV4 segment 40", "source_revision": REV, "source_path": SEGMENT,
            "source_capture": "real public road, California I-280 highway, forward comma EON",
            "license": "MIT on publisher dataset card and example repository; no media added to this repository",
            "native_image_size": SIZE, "K": K, "K_status": "nominal EON pinhole from utils/camera.py; no per-unit distortion",
            "depth_source": None, "pose_source": "comma.ai fused INS/GNSS/vision optimizer with Laika",
            "world_frame": "first selected camera local FLU", "camera_frame": "optical RDF", "translation_unit": "m",
            "clock_domain": "comma_eon_boot_ns", "clock_source": "global_pose/frame_times; preserve exposure order",
            "source_frames": len(clocks), "exported_frames": len(rows), "frame_step": STEP,
            "first_source_index": FIRST, "last_source_index": selected[-1], "exposure_span_ns": str(span),
            "selected_gap_ns_range": [int(gap) for gap in (np.diff(clocks[selected]).min(), np.diff(clocks[selected]).max())],
            "native_pose_path_length_m": float(np.linalg.norm(np.diff(source_path, axis=0), axis=1).sum()),
            "median_forward_velocity_cosine": forward, "median_down_radial_cosine": down,
            "source_file_sha256": {name: sha for name, (_, sha) in FILES.items()},
            "source_bytes": sum(size for size, _ in FILES.values()),
        }
        write_json(stage / "clip.json", {**header, "frames": rows})
        digest = _index_hash(stage)
        stage.rename(output)
    return {**header, "clip_index_sha256": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="Optional flat directory of the five pinned source files")
    print(json.dumps(prepare(**vars(parser.parse_args()))))
