"""Create a small synthetic ROS 2 protocol fixture; requires no simulator."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .bag import _messages, _quat_from_rotation, _ros
from .common import read_json, require, source_file, write_json
from .isaac_bag import CLOCK, RUB_FROM_RDF, TF
from .isaac_record import topic_plan


def _ns_message(store, stamp):
    return store.types["builtin_interfaces/msg/Time"](*divmod(stamp, 1_000_000_000))


def _tf_message(store, stamp, parent, child, T):
    types = store.types
    header = types["std_msgs/msg/Header"](_ns_message(store, stamp), parent)
    delta = types["geometry_msgs/msg/Vector3"](*T[:3, 3])
    q = types["geometry_msgs/msg/Quaternion"](*_quat_from_rotation(T[:3, :3]))
    transform = types["geometry_msgs/msg/Transform"](delta, q)
    return types[TF]([types["geometry_msgs/msg/TransformStamped"](header, child, transform)])


def generate_protocol(source, output, case="valid", pose_mode="tf"):
    require(case in {"valid", "clock-reset", "late-depth", "bad-depth-unit", "missing-front"}, "Unsupported protocol fixture case")
    require(pose_mode in {"tf", "pose_stamped"}, "Unsupported fixture pose mode")
    source, output = Path(source).resolve(), Path(output).absolute()
    require(not output.resolve().is_relative_to(source), "Fixture output must be outside the input")
    _, Writer, StoragePlugin, store = _ros()
    capture, calibration = [read_json(source / item) for item in ("capture.json", "calibration.json")]
    require(capture["source"] == "synthetic" and capture["pixel_center"] == "integer", "Expected round 2 synthetic input")
    rows = defaultdict(list)
    for frame in capture["frames"]:
        rows[frame["camera_id"]].append(frame)
    # Start at the turn. The two camera axes and all poses here are nontrivial.
    for camera in rows:
        valid = [frame for frame in rows[camera] if 115 <= int(frame["frame_id"].rsplit("-", 1)[1]) <= 118]
        rows[camera] = sorted(valid, key=lambda frame: int(frame["timestamp_ns"]))
    require(set(rows) == {"front", "left"} and all(len(frames) == 4 for frames in rows.values()),
            "Expected slots 115–118 from the round 2 short or full recording")
    first_raw = int(rows["front"][0]["timestamp_ns"])
    sim_start = 1_000_000_123
    wall = 1_799_999_999_000_000_123
    config = {
        "schema_version": "3.0", "scene_id": "isaac-ros-synthetic-protocol", "snapshot_id": f"{case}-{pose_mode}",
        "source": "synthetic", "world_frame": capture["map_frame"], "world_axes": calibration["world_axes"],
        "ego_frame": "base_link", "clock_topic": "/clock", "clock_domain": "synthetic_protocol_sim_ns",
        "primary_camera_id": "front", "nominal_size": [64, 40], "nominal_hz": 10,
        "pose": {"mode": pose_mode, "topic": "/tf" if pose_mode == "tf" else "/pose",
                 "static_topic": "/tf_static", "max_age_ns": "50000000", "source": "synthetic_reference_pose"},
        "cameras": {},
    }
    outputs = []
    make_image, make_info, make_pose, _ = _messages(store)
    world = config["world_frame"]
    pose_topic, ego = config["pose"]["topic"], config["ego_frame"]
    last_stamp = sim_start
    for camera, frames in rows.items():
        optical = f"{camera}_optical"
        source_depth = "ray_range" if camera == "front" else "optical_z"
        config["cameras"][camera] = {
            "usage": "mapping" if camera == "front" else "evaluation", "orientation": camera,
            "optical_frame": optical, "tf_camera_axes": "rdf" if camera == "front" else "rub",
            "rgb_topic": f"/{camera}/rgb", "info_topic": f"/{camera}/info", "intrinsics": "K",
            "depth": {"topic": f"/{camera}/depth", "frame_id": optical, "quantity": source_depth,
                      "unit": "mm" if camera == "left" or case == "bad-depth-unit" else "m",
                      "max_skew_ns": "20000000"},
        }
        mount = np.asarray(calibration["cameras"][camera]["T_ego_cam"])
        outputs.append((wall, "/tf_static", _tf_message(store, 0, ego, optical,
                                                        mount if camera == "front" else mount @ RUB_FROM_RDF)))
        for index, frame in enumerate(frames):
            delta = int(frame["timestamp_ns"]) - first_raw
            stamp = sim_start + delta
            receipt = wall + delta + (700_000_000 if delta else 0)
            outputs.append((receipt, "/clock", store.types[CLOCK](_ns_message(store, stamp))))
            matrix = np.asarray(frame["T_world_ego"])
            transform = (_tf_message(store, stamp, world, ego, matrix) if pose_mode == "tf"
                         else make_pose(stamp, world, matrix))
            outputs.append((receipt, pose_topic, transform))
            if case == "missing-front" and camera == "front" and index == 1:
                continue
            width, height = frame["image_width"], frame["image_height"]
            K = np.asarray(frame["K"])
            with Image.open(source_file(source, frame["rgb_path"])) as image:
                rgb = np.asarray(image.convert("RGB"))
            outputs.append((receipt, f"/{camera}/rgb", make_image(stamp, optical, rgb, "rgb8")))
            outputs.append((receipt, f"/{camera}/info", make_info(stamp, optical, K, width, height)))
            depth = np.load(source_file(source, frame["depth_path"]), allow_pickle=False)
            if source_depth == "ray_range":
                row, col = np.indices(depth.shape)
                rays = np.stack([col, row, np.ones_like(row)], -1) @ np.linalg.inv(K).T
                depth = (depth.astype(float) / 1000 * np.linalg.norm(rays, axis=-1)).astype("<f4")
            depth_timestamp = stamp
            if case == "late-depth" and camera == "front" and index == 0:
                depth_timestamp += 45_000_000
            outputs.append((receipt + (depth_timestamp - stamp) + 1, f"/{camera}/depth",
                            make_image(depth_timestamp, optical, depth,
                                       "32FC1" if source_depth == "ray_range" else "16UC1")))
            last_stamp = max(last_stamp, stamp)
    # The simulation clock repeats during a long receipt gap, then resumes.
    outputs.append((wall + 400_000_000, "/clock", store.types[CLOCK](_ns_message(store, sim_start))))
    if case == "clock-reset":
        outputs.append((wall + 2_000_000_000, "/clock", store.types[CLOCK](_ns_message(store, sim_start - 1))))

    output.mkdir(parents=True, exist_ok=False)
    topics = topic_plan(config)
    write_json(output / "config.json", config)
    with Writer(output / "bag", version=9, storage_plugin=StoragePlugin.SQLITE3) as writer:
        links = {name: writer.add_connection(name, kind, typestore=store) for name, kind in topics.items()}
        for receipt, name, msg in sorted(outputs, key=lambda event: (event[0], event[1])):
            writer.write(links[name], receipt, store.serialize_cdr(msg, topics[name]))
    write_json(output / "recording.json", {
        "schema_version": "3.0", "source": "synthetic", "recording_complete": True,
        "started_wall_ns": str(wall), "finished_wall_ns": str(wall + 3_000_000_000),
        "wall_clock_domain": "unix_epoch_ns", "wall_clock_basis": "injected fixture timestamps, not actual capture time",
        "source_notes": "Round 2 synthetic pixels, ROS 2 protocol only",
        "configuration_sha256": hashlib.sha256((output / "config.json").read_bytes()).hexdigest(),
    })
    return {"case": case, "pose_mode": pose_mode, "source": "synthetic", "ros_messages": len(outputs),
            "last_exposure_sim_ns": str(last_stamp)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--case", choices=("valid", "clock-reset", "late-depth", "bad-depth-unit", "missing-front"), default="valid")
    parser.add_argument("--pose-mode", choices=("tf", "pose_stamped"), default="tf")
    args = parser.parse_args()
    print(json.dumps(generate_protocol(args.input, args.output, args.case, args.pose_mode)))


if __name__ == "__main__":
    main()
