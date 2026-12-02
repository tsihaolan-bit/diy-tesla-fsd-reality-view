"""Admit a bounded, real RGB-D mobile-robot clip from IntRoLab's official ROS demo."""

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
from io import BytesIO
import json
from pathlib import Path
from shutil import copyfileobj
import sqlite3
import struct
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from PIL import Image

from .admission import build_recording
from .bag import _header_ns, _ros
from .capture_sequence import _index_hash
from .common import pose, require, write_json
from .isaac_bag import _depth_pair, _edge, _intrinsics
from .isaac_tf import TransformTree
from .rig import FLU_FROM_RDF
from rv.geom import make_T, quat_to_rot


RELEASE = "https://github.com/introlab/rtabmap_ros/releases/download/0.23.13/demo_mapping_bag.zip"
ZIP_SHA = "efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b"
DB_MEMBER = "demo_mapping_bag/demo_mapping.db3"
RGB = "data_throttled_image/compressed"
DEPTH = "data_throttled_image_depth/compressedDepth"
INFO = "data_throttled_camera_info"
ODOM = "/az3/base_controller/odom"
TF = "/tf"
OPTICAL = "openni_rgb_optical_frame"
BODY = "base_footprint"
WORLD = "odom"
NS = 1_000_000_000
TF_AGE_NS = 60_000_000
PAIR_NS = 20_000_000
CHAIN = (BODY, "base_link", "torso_link", "torso_top_frame", "neck_pan_link", "neck_tilt_link",
         "neck_bracket_link", "neck_top_frame", "head_link", "openni_base_link", "openni_camera_link",
         "openni_depth_frame", "openni_rgb_frame", OPTICAL)
DYNAMIC_HEAD = {"neck_tilt_link", "neck_bracket_link"}
TOPICS = {TF: "tf2_msgs/msg/TFMessage", ODOM: "nav_msgs/msg/Odometry", INFO: "sensor_msgs/msg/CameraInfo",
          RGB: "sensor_msgs/msg/CompressedImage", DEPTH: "sensor_msgs/msg/CompressedImage"}


def _sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _download(path):
    with urlopen(RELEASE, timeout=25) as response, path.open("xb") as output:
        remaining = 230_000_000
        while block := response.read(min(1_048_576, remaining + 1)):
            remaining -= len(block)
            require(remaining >= 0, "Official sample exceeded its download cap")
            output.write(block)


def _read(db, store, offset_s, duration_s):
    messages = {name: {} for name in (RGB, DEPTH, INFO, ODOM)}
    edges = set(zip(CHAIN, CHAIN[1:]))
    tree = TransformTree()
    with sqlite3.connect(f"{db.as_uri()}?mode=ro&immutable=1", uri=True) as connection:
        start, = connection.execute("SELECT min(timestamp) FROM messages").fetchone()
        begin = start + offset_s * NS
        topics = {name: (ident, kind) for ident, name, kind, wire in connection.execute(
            "SELECT id,name,type,serialization_format FROM topics") if wire == "cdr"}
        for name, kind in TOPICS.items():
            require(name in topics and topics[name][1] == kind, f"Required CDR topic absent or wrong type: {name}")
            ident = topics[name][0]
            for receipt, blob in connection.execute(
                    "SELECT timestamp,data FROM messages WHERE topic_id=? AND timestamp BETWEEN ? AND ? ORDER BY timestamp,id",
                    (ident, begin - NS, begin + (duration_s + 2) * NS)):
                message = store.deserialize_cdr(blob, kind)
                if name == TF:
                    for row in message.transforms:
                        if (row.header.frame_id, row.child_frame_id) in edges:
                            tree.add(row.header.frame_id, row.child_frame_id, _edge(row),
                                     _header_ns(row) if row.child_frame_id in DYNAMIC_HEAD else None)
                else:
                    stamp = _header_ns(message)
                    require(stamp not in messages[name], f"Duplicate {name} header time in selected window")
                    messages[name][stamp] = (receipt, message)
    tree.finish()
    require(all(tree.parents.get(child) == parent for parent, child in edges), "Incomplete source camera TF chain")
    return messages, tree, begin


def _body_pose(message):
    require(message.header.frame_id == WORLD and message.child_frame_id == BODY, "Unexpected wheel odometry frames")
    p, q = message.pose.pose.position, message.pose.pose.orientation
    quaternion = np.array([q.w, q.x, q.y, q.z])
    require(abs(np.linalg.norm(quaternion) - 1) <= 1e-6, "Invalid recorded odometry quaternion")
    return pose(make_T(quat_to_rot(quaternion), np.array([p.x, p.y, p.z])), "T_odom_base")


def _depth_mm(message, size):
    require(message.format == "32FC1; compressedDepth png", f"Unexpected depth encoding: {message.format}")
    raw = memoryview(message.data).tobytes()
    mode, quant_a, quant_b = struct.unpack_from("<iff", raw)
    require(mode == 0 and np.isfinite([quant_a, quant_b]).all() and quant_a > 0,
            "Invalid compressedDepth inverse-Z header")
    with Image.open(BytesIO(raw[12:])) as image:
        require(image.format == "PNG" and image.size == size, "Unexpected registered depth raster")
        inverse = np.asarray(image, dtype=np.float64)
    valid = (inverse > 0) & (inverse > quant_b)
    depth = np.rint(np.divide(1000 * quant_a, inverse - quant_b, out=np.zeros_like(inverse), where=valid))
    require(depth.max() < 65535, "Depth cannot be represented in unsigned millimetres")
    return depth.astype("<u2")


def _write_frame(root, index, stamp, rgb, depth, info, body, mount, trace):
    require(rgb.header.frame_id == depth.header.frame_id == info.header.frame_id == OPTICAL,
            "RGB and registered depth must be in the recorded RGB optical frame")
    k, width, height = _intrinsics(info, {"intrinsics": "K"})
    size = (width, height)
    frame_id = f"az3-{index:04d}"
    rgb_path, depth_path, support_path = [f"{folder}/{frame_id}.png" for folder in ("rgb", "depth", "support")]
    for resource in (rgb_path, depth_path, support_path):
        (root / resource).parent.mkdir(exist_ok=True)
    require(rgb.format == "bgr8; jpeg compressed bgr8", f"Unexpected RGB format: {rgb.format}")
    with Image.open(BytesIO(rgb.data.tobytes())) as image:
        require(image.format == "JPEG" and image.size == size, "Unpaired RGB and calibration shape")
        image.convert("RGB").save(root / rgb_path, compress_level=1)
    mm = _depth_mm(depth, size)
    Image.fromarray(mm).save(root / depth_path, compress_level=1)
    Image.fromarray((mm > 0).astype(np.uint8) * 255).save(root / support_path, compress_level=1)
    camera = body @ mount
    return {
        "camera_id": "front", "frame_id": frame_id, "timestamp_ns": str(stamp),
        "depth_timestamp_ns": str(_header_ns(depth)), "rgb_path": rgb_path, "depth_path": depth_path,
        "support_path": support_path, "support_polarity": "white_observed", "depth_unit": "mm",
        "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z", "lidar_path": None,
        "K": k.tolist(), "image_width": width, "image_height": height,
        "T_world_ego": (camera @ FLU_FROM_RDF.T).tolist(), "T_source_world_camera": camera.tolist(),
        "T_odom_robot_body": body.tolist(), "T_robot_body_rgb": mount.tolist(),
        "source_video_index": index, "valid_depth_pixels": int((mm > 0).sum()),
        "source_rgb_jpeg_sha256": hashlib.sha256(rgb.data.tobytes()).hexdigest(),
        "source_depth_cdr_payload_sha256": hashlib.sha256(depth.data.tobytes()).hexdigest(),
        **trace,
    }


def _metadata(duration_s, window_start, offset_s):
    return {
        "source_url": RELEASE, "archive_sha256": ZIP_SHA, "source_scene": "indoor_mobile_robot",
        "source_license": "official example for local reproduction; bag has no explicit media redistribution license",
        "code_license": "RTAB-Map ROS code BSD-3-Clause, independent of demo media",
        "sensor": "registered OpenNI RGB-D with recorded CameraInfo; separate onboard 2D LaserScan not used",
        "depth_source": "measured registered OpenNI optical Z: ROS 32FC1 inverse-depth PNG to uint16 mm",
        "pose_source": "causal wheel odometry and recorded head TF chain in odom, not ground truth",
        "robot": "IntRoLab AZIMUT-3 indoor demonstration",
        "capture_time": "original ROS headers, never assigned from nominal FPS",
        "window": {"offset_s": offset_s, "duration_s": duration_s, "start_ns": str(window_start),
                   "end_exclusive_ns": str(window_start + duration_s * NS)},
    }


def _write_package(package, streams, tree, earliest, duration_s, offset_s):
    starts = sorted(t for t in streams[RGB] if t >= earliest)
    require(starts, "No camera observations near requested start")
    first = starts[0]
    cutoff = first + duration_s * NS
    stamps = [s for s in starts if s < cutoff]
    odom = sorted(streams[ODOM])
    depth_times = sorted(streams[DEPTH])
    bags = {name: package / name for name in ("observed", "evaluation")}
    for directory in bags.values():
        directory.mkdir(parents=True)
    rows = {name: [] for name in bags}
    used, rejected = set(), Counter()
    for index, stamp in enumerate(stamps):
        match = _depth_pair(depth_times, stamp, used, PAIR_NS, cutoff - 1)
        if match is None or match not in streams[INFO]:
            rejected["depth_or_camera_info_pair"] += 1
            continue
        causal = bisect_right(odom, stamp) - 1
        mount = tree.transform(BODY, OPTICAL, stamp, TF_AGE_NS)
        if causal < 0 or stamp - odom[causal] > TF_AGE_NS or mount is None:
            rejected["causal_pose"] += 1
            continue
        depth_receipt, depth_msg = streams[DEPTH][match]
        rgb_receipt, rgb_msg = streams[RGB][stamp]
        _, info = streams[INFO][match]
        odom_ns = odom[causal]
        body = _body_pose(streams[ODOM][odom_ns][1])
        target = "evaluation" if index % 5 == 4 else "observed"
        trace = {"source_rgb_bag_receipt_ns": str(rgb_receipt), "source_depth_bag_receipt_ns": str(depth_receipt),
                 "odometry_header_ns": str(odom_ns), "head_tf_header_ns": [str(t) for t in mount[1]]}
        rows[target].append(_write_frame(bags[target], index, stamp, rgb_msg, depth_msg, info, body, mount[0], trace))
        used.add(match)
    all_accepted = sorted(int(frame["timestamp_ns"]) for group in rows.values() for frame in group)
    require(len(all_accepted) > 2 and all(rows.values()), "No usable mapping/evaluation partition")
    span = all_accepted[-1] - all_accepted[0]
    largest_gap = max(np.diff(all_accepted))
    require(span >= (duration_s - .5) * NS and largest_gap <= 2 * NS / 5,
            f"Requested continuous window unavailable: span {span} ns, max gap {largest_gap} ns")
    snapshot = f"rtabmap-az3-{offset_s}s-{duration_s}s"
    meta = _metadata(duration_s, first, offset_s)
    base = {
        "schema_version": "1.0", "scene_id": "rtabmap-az3-indoor", "snapshot_id": snapshot,
        "source": "public_dataset", "capture_provenance": {"acquisition": "public_dataset",
                         "container": "rosbag2_sqlite3", "nature": "real"},
        "map_frame": WORLD, "units": "m", "pixel_center": "integer",
        "clock_domain": "rtabmap_original_ros_header_ns", "replay_grouping": "individual",
    }
    calibration = {
        "schema_version": "1.0", "input_profile": "diy", "provenance": "dataset_calibration",
        "world_frame": WORLD, "world_axes": "flu", "camera_order": ["front"],
        "cameras": {"front": {"calibration_id": "rtabmap-openni-camera-reference", "orientation": "front",
                               "T_ego_cam": FLU_FROM_RDF.tolist()}},
    }
    indexes = {}
    for role, root in bags.items():
        frames = rows[role]
        cutoff_ns = max(max(int(item["timestamp_ns"]), int(item["depth_timestamp_ns"])) for item in frames)
        payload = {**base, "observation_cutoff_ns": str(cutoff_ns), "frames": frames}
        if role == "observed":
            payload["replay_duration_ns"] = str(cutoff - int(frames[0]["timestamp_ns"]))
            write_json(root / "capture.json", payload)
        else:
            write_json(root / "reference.json", {**payload, "purpose": "evaluation_only"})
        write_json(root / "calibration.json", calibration)
        write_json(root / "source.json", {**meta, "role": role, "ego_reference": "centred at the RGB camera"})
        indexes[role] = _index_hash(root)
    result = {
        "source": meta, "requested_rgb": len(stamps), "accepted_observations": len(all_accepted),
        "rejected": dict(rejected), "observed_frames": len(rows["observed"]), "evaluation_frames": len(rows["evaluation"]),
        "earliest_exposure_ns": str(all_accepted[0]), "last_exposure_ns": str(all_accepted[-1]),
        "accepted_span_ns": str(span), "largest_rgb_gap_ns_before_holdout": str(largest_gap),
        "max_rgb_depth_skew_ns": max(abs(int(f["timestamp_ns"])-int(f["depth_timestamp_ns"])) for r in rows.values() for f in r),
        "max_odometry_age_ns": max(int(f["timestamp_ns"])-int(f["odometry_header_ns"]) for r in rows.values() for f in r),
        "source_body_path_length_m_mapping_only": float(np.linalg.norm(np.diff(
            np.asarray([f["T_odom_robot_body"] for f in rows["observed"]])[:, :3, 3], axis=0), axis=1).sum()),
        "observed_index_sha256": indexes["observed"], "evaluation_index_sha256": indexes["evaluation"],
    }
    rig = package / "rig"
    build_recording(bags["observed"] / "capture.json", bags["observed"] / "calibration.json", rig, mode="diagnostic")
    result["rig_index_sha256"] = _index_hash(rig)
    write_json(package / "robot.json", result)
    return result


def prepare(archive, output, offset_s=60, duration_s=30):
    require(10 <= duration_s <= 30 and 0 <= offset_s <= 200, "Use a bounded 10–30 s window")
    output = Path(output).resolve()
    require(not output.exists(), "Choose a fresh output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    _, _, _, store = _ros()
    with TemporaryDirectory(prefix=".robot-capture-", dir=output.parent) as directory:
        tmp = Path(directory)
        if archive is None:
            archive = tmp / "demo_mapping_bag.zip"
            _download(archive)
        require(_sha(archive) == ZIP_SHA, "Incorrect official RTAB-Map demo archive SHA-256")
        db = tmp / "demo_mapping.db3"
        with ZipFile(archive) as bundle, bundle.open(DB_MEMBER) as source, db.open("xb") as dest:
            copyfileobj(source, dest, length=1_048_576)
        streams, tree, earliest = _read(db, store, offset_s, duration_s)
        package = tmp / "package"
        result = _write_package(package, streams, tree, earliest, duration_s, offset_s)
        package.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offset-s", type=int, default=60)
    parser.add_argument("--duration-s", type=int, default=30)
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.archive, args.output, args.offset_s, args.duration_s)))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Robot capture failed: {exc}\n")


if __name__ == "__main__":
    main()
