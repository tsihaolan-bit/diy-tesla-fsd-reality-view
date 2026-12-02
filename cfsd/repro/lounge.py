"""Fetch only a bounded registered RGB-D slice from the released Stanford Lounge ZIP."""

import argparse
import concurrent.futures
import hashlib
import json
import struct
import urllib.request
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from .__main__ import REPO, write_json
from .offline import digest
from .public_rgbd import RDF_TO_FLU

URL = ("https://github.com/isl-org/open3d_downloads/releases/download/"
       "20220301-data/LoungeRGBDImages.zip")
AUTHOR = "https://qianyi.info/scenedata.html"
ARCHIVE_SIZE = 1_836_869_113
CENTRAL = (1_836_304_648, 564_443)
CENTRAL_SHA256 = "37aac2e2e1424dfd55815ccb39d0e1b2794cd82ed4bdb7374d4ceea4a8f5b4d6"
K = [[525.0, 0, 319.5], [0, 525.0, 239.5], [0, 0, 1]]
OBSERVED = range(1, 302, 5)
HELD = (153, 233, 293)
WORLD = "stanford_lounge_flu"
CLOCK = "stanford_lounge_index_at_30hz_ns"


def fetch(start, length):
    end = start + length - 1
    request = urllib.request.Request(URL, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"})
    with urllib.request.urlopen(request, timeout=22) as response:
        want = f"bytes {start}-{end}/{ARCHIVE_SIZE}"
        if response.status != 206 or response.headers.get("Content-Range") != want:
            raise ValueError(f"Range refused or changed for {start}..{end}")
        data = response.read(length + 1)
    if len(data) != length:
        raise ValueError(f"Truncated range {start}..{end}")
    return data


def directory():
    data = fetch(*CENTRAL)
    if hashlib.sha256(data).hexdigest() != CENTRAL_SHA256:
        raise ValueError("Lounge directory hash differs from pinned release")
    items, index = {}, 0
    while index < len(data):
        row = struct.unpack_from("<4s6H3I5H2I", data, index)
        if row[0] != b"PK\x01\x02":
            raise ValueError("Invalid Lounge ZIP directory member")
        length, extra, comment = row[10:13]
        name = data[index + 46:index + 46 + length].decode()
        if name in items:
            raise ValueError(f"Duplicate ZIP member {name}")
        items[name] = (row[16], row[8], row[9], row[7], row[4])
        index += 46 + length + extra + comment
    return items


def member(name, items):
    offset, size, unpacked, crc, compression = items[name]
    if size > 800_000 or unpacked > 1_000_000 or compression != 8:
        raise ValueError(f"Unexpected Lounge ZIP member size or format for {name}")
    data = fetch(offset, size + 512)
    magic = data[:4]
    n, extra = struct.unpack_from("<HH", data, 26)
    start = 30 + n + extra
    if magic != b"PK\x03\x04" or data[30:30 + n].decode() != name or start > 512:
        raise ValueError(f"Invalid local ZIP header for {name}")
    payload = zlib.decompress(data[start:start + size], -15)
    if len(payload) != unpacked or zlib.crc32(payload) != crc:
        raise ValueError(f"ZIP integrity failed for {name}")
    return payload


def stamp(number):
    return str(round((number - 1) * 1_000_000_000 / 30))


def poses(data):
    lines = data.decode().splitlines()
    result = {}
    for index in range(0, len(lines), 5):
        number = int(lines[index].split()[2])
        if number > 301:
            continue
        matrix = np.array([[float(item) for item in line.split()] for line in lines[index + 1:index + 5]])
        if (number in result or matrix.shape != (4, 4) or not np.isfinite(matrix).all()
                or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-4, rtol=0)
                or not np.isclose(np.linalg.det(matrix[:3, :3]), 1, atol=1e-4, rtol=0)
                or not np.array_equal(matrix[3], [0, 0, 0, 1])):
            raise ValueError(f"Invalid Lounge camera pose at index {number}")
        u, _, vh = np.linalg.svd(matrix[:3, :3])
        matrix[:3, :3] = u @ vh
        result[number] = (np.asarray(RDF_TO_FLU) @ matrix).tolist()
    return result


def asset_paths(number):
    return f"color/{number:06d}.png", f"depth/{number:06d}.png"


def subset(output):
    items = directory()
    odometry = member("lounge_trajectory.log", items)
    trajectory = poses(odometry)
    # Check all native pairs and poses across the interval before selecting the 6 Hz mapping subset.
    for number in range(1, 302):
        if number not in trajectory or not all(path in items for path in asset_paths(number)):
            raise ValueError(f"Missing native pair or pose at index {number}")

    output.mkdir(parents=True)
    observed, withheld = output / "observed", output / "evaluation"
    for root in (observed, withheld):
        for name in ("color", "depth"):
            (root / name).mkdir(parents=True)

    def capture(job):
        root, number = job
        rgb, depth = asset_paths(number)
        for name in (rgb, depth):
            dest = root / name
            dest.write_bytes(member(name, items))
            with Image.open(dest) as image:
                if image.size != (640, 480) or image.mode not in ({"RGB"} if name == rgb else {"I;16", "I"}):
                    raise ValueError(f"Unexpected raster shape or type in {name}")
        return {
            "frame_id": f"lounge-{number:06d}", "camera_id": "front", "timestamp_ns": stamp(number),
            "rgb_path": rgb, "depth_path": depth, "depth_timestamp_ns": stamp(number), "depth_unit": "mm",
            "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z", "K": K,
            "image_width": 640, "image_height": 480, "T_world_camera": trajectory[number],
        }

    jobs = [(observed, n) for n in OBSERVED] + [(withheld, n) for n in HELD]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        frames = list(pool.map(capture, jobs))
    provenance = {"acquisition": "public_dataset", "container": "directory_sequence", "nature": "real"}
    info = {
        "dataset": "Stanford Lounge RGB-D", "data_class": "public real handheld indoor RGB-D",
        "source_url": URL, "dataset_terms_url": AUTHOR, "source_clock_origin_ns": "0",
        "capture_wall_duration_ns": None, "capture_wall_to_host_offset_ns": None,
        "source_timestamp_basis": "published frame number at documented 30 Hz; no per-frame sensor timestamps in ZIP",
        "sensor": "ASUS Xtion Pro Live, registered optical Z in millimetres",
        "pose_source": "published estimated camera-to-world trajectory, rounded rotations projected to SO(3); author default intrinsics",
        "rights": "dataset authors permit use with attribution; Qianyi Zhou and Vladlen Koltun, SIGGRAPH 2013",
        "native_frames_verified": 301, "observed_stride": 5, "evaluation_indices": list(HELD),
        "archive_directory_sha256": CENTRAL_SHA256, "source_trajectory_sha256": hashlib.sha256(odometry).hexdigest(),
    }
    calibration = {
        "schema_version": "1.0", "input_profile": "diy", "provenance": "dataset_calibration",
        "world_frame": WORLD, "world_axes": "flu", "camera_order": ["front"],
        "cameras": {"front": {"calibration_id": "stanford-lounge-default-K", "orientation": "front",
                              "T_ego_cam": RDF_TO_FLU}},
    }
    for root, subset_frames, purpose in ((observed, frames[:len(OBSERVED)], "mapping"),
                                         (withheld, frames[len(OBSERVED):], "evaluation_only")):
        write_json(root / "capture.json", {
            "schema_version": "1.0", "scene_id": "stanford-lounge", "snapshot_id": f"stanford-lounge-{purpose}",
            "source": "public_dataset", "capture_provenance": provenance,
            "map_frame": WORLD, "units": "m", "pixel_center": "integer", "clock_domain": CLOCK,
            "observation_cutoff_ns": subset_frames[-1]["timestamp_ns"], "frames": subset_frames,
        })
        write_json(root / "calibration.json", calibration)
        write_json(root / "recording.json", {**info, "purpose": purpose})
        write_json(root / "partition.json", {"purpose": purpose})
        paths = [path for path in sorted(root.rglob("*")) if path.is_file()]
        (root / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.relative_to(root)}\n" for path in paths))
    result = {**info, "mapping_frames": len(OBSERVED), "withheld_frames": len(HELD),
              "nominal_observation_span_ns": stamp(301), "observed_sha256": digest(observed / "SHA256SUMS"),
              "evaluation_sha256": digest(withheld / "SHA256SUMS"),
              "compressed_media_bytes": sum(items[path][1] for _, n in jobs for path in asset_paths(n))}
    write_json(output / "source.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if args.out.is_relative_to(REPO):
        parser.error("Use a fresh private directory outside the checkout")
    try:
        print(json.dumps(subset(args.out), ensure_ascii=False))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Lounge preparation failed: {exc}\n")


if __name__ == "__main__":
    main()
