"""Print or execute a local Isaac ROS 2 recording plan."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shlex
import signal
from shutil import which
import subprocess
from time import time_ns

from .common import identifier, read_json, require, write_json


def read_config(path):
    config = read_json(path)
    require(config["schema_version"] == "3.0", "Expected Isaac recording config v3.0")
    require(config["source"] in {"isaac", "synthetic"}, "Expected Isaac or synthetic protocol source")
    require(config["world_axes"] in {"flu", "rdf"}, "Declare a supported right-handed source world")
    for key in ("scene_id", "snapshot_id", "world_frame", "ego_frame", "clock_domain"):
        identifier(config[key], key)
    cameras = config["cameras"]
    require(isinstance(cameras, dict) and cameras, "Configure at least one camera")
    primary = config["primary_camera_id"]
    require(primary in cameras and cameras[primary]["usage"] == "mapping", "Primary camera must be a mapping camera")
    for name, camera in cameras.items():
        identifier(name, "camera ID")
        require(camera["usage"] in {"mapping", "evaluation"} and camera["tf_camera_axes"] in {"rdf", "rub"},
                "Camera requires a usage and an explicit RDF or RUB convention")
        identifier(camera["optical_frame"], "camera frame")
        require(camera["intrinsics"] in {"K", "P"}, "Choose K or rectified P explicitly")
        if camera.get("depth"):
            depth = camera["depth"]
            require(depth["quantity"] in {"optical_z", "ray_range"} and depth["unit"] in {"m", "mm"},
                    "Declare registered depth quantity and units")
    require(config["pose"]["mode"] in {"tf", "pose_stamped"}, "Expected tf or pose_stamped")
    if config["source"] == "isaac":
        require(config["pose"].get("source") in {"simulator_ground_truth", "simulated_odometry"},
                "Declare whether Isaac pose uses simulator ground truth or simulated odometry")
    return config


def topic_plan(config):
    topics = {config["clock_topic"]: "rosgraph_msgs/msg/Clock",
              config["pose"]["topic"]: "tf2_msgs/msg/TFMessage" if config["pose"]["mode"] == "tf"
              else "geometry_msgs/msg/PoseStamped"}
    require(len(topics) == 2, "Clock and pose require distinct topics")

    def add(topic, msgtype):
        require(topic not in topics, f"Duplicate configured topic: {topic}")
        topics[topic] = msgtype

    if static := config["pose"].get("static_topic"):
        add(static, "tf2_msgs/msg/TFMessage")
    for camera in config["cameras"].values():
        add(camera["rgb_topic"], "sensor_msgs/msg/Image")
        add(camera["info_topic"], "sensor_msgs/msg/CameraInfo")
        if depth := camera.get("depth"):
            add(depth["topic"], "sensor_msgs/msg/Image")
    for topic in topics:
        require(isinstance(topic, str) and topic.startswith("/") and len(topic) > 1
                and all(part.isidentifier() and part.isascii() for part in topic[1:].split("/")),
                f"Expected a fully qualified ROS topic: {topic}")
    return topics


def record(config_path, output, version, wall_seconds):
    config = read_config(config_path)
    require(config["source"] == "isaac", "This local recorder expects an Isaac capture plan")
    identifier(version, "Isaac Sim version")
    require(shutil_ros := which("ros2"), "Source the ROS 2 environment before using the local recorder")
    output = Path(output).absolute()
    output.mkdir(parents=True, exist_ok=False)
    config_bytes = Path(config_path).read_bytes()
    (output / "config.json").write_bytes(config_bytes)
    topics = topic_plan(config)
    command = [shutil_ros, "bag", "record", "--storage", "sqlite3", "-o", str(output / "bag")]
    if static := config["pose"].get("static_topic"):
        qos = output / "qos.yaml"
        qos.write_text(f"{static}:\n  history: keep_last\n  depth: 100\n  reliability: reliable\n"
                       "  durability: transient_local\n", encoding="utf-8")
        command.extend(("--qos-profile-overrides-path", str(qos)))
    command.extend(topics)
    started = time_ns()
    print("Recording locally. End with Ctrl+C, or wait for the requested wall-clock window.", flush=True)
    with (output / "recorder.log").open("wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            process.wait(timeout=wall_seconds)
        except (KeyboardInterrupt, subprocess.TimeoutExpired):
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            process.wait()
    finished = time_ns()
    complete = (output / "bag/metadata.yaml").is_file() and process.returncode in (0, -signal.SIGINT, 130)
    metadata = {
        "schema_version": "3.0", "source": "isaac", "isaac_sim_version": version,
        "started_wall_ns": str(started), "finished_wall_ns": str(finished), "wall_clock_domain": "unix_epoch_ns",
        "wall_limit_seconds": wall_seconds, "topic_types": topics, "recorder_status": process.returncode,
        "recording_complete": complete, "configuration_sha256": sha256(config_bytes).hexdigest(),
        "receipt_clock_policy": "rosbag2 recorder clock; source timeline uses simulated header time",
        "source_notes": "Isaac observation topics; pose source and depth quantity are declared in config.json",
    }
    write_json(output / "recording.json", metadata)
    require(complete, f"ROS recorder returned {process.returncode}; see {output / 'recorder.log'}")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--isaac-version")
    parser.add_argument("--wall-seconds", type=int)
    args = parser.parse_args()
    try:
        if args.plan:
            config = read_config(args.config)
            topics = topic_plan(config)
            print(json.dumps({"topics": topics, "source_clock": config["clock_domain"],
                              "command_preview": shlex.join(["ros2", "bag", "record", "--storage", "sqlite3",
                                                                 "-o", "NEW_DIRECTORY/bag", *topics])}, indent=2))
            return
        if args.output is None or not args.isaac_version:
            parser.error("Local recording requires --output and --isaac-version")
        if args.wall_seconds is not None and args.wall_seconds < 1:
            parser.error("--wall-seconds must be positive")
        print(json.dumps(record(args.config, args.output, args.isaac_version, args.wall_seconds)))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"cfsd.sensors.isaac_record: {exc}\n")


if __name__ == "__main__":
    main()
