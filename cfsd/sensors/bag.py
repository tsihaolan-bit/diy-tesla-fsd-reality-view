"""Read an offline ROS 2 SQLite bag into a DIY directory sequence."""

import argparse
from collections import Counter
import hashlib
import math
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_sequence import _index_hash
from .common import clock_domain, int_ns, pose, read_json, require, source_file, write_json
from .rig import SOURCE_TYPES


IMAGE = "sensor_msgs/msg/Image"
INFO = "sensor_msgs/msg/CameraInfo"
POSE = "geometry_msgs/msg/PoseStamped"
CLOUD = "sensor_msgs/msg/PointCloud2"
FIELDS = "sensor_msgs/msg/PointField"
NANOSECONDS = 1_000_000_000


def _ros():
    try:
        from rosbags.highlevel import AnyReader
        from rosbags.rosbag2 import StoragePlugin, Writer
        from rosbags.typesys import Stores, get_typestore
    except ImportError as exc:
        raise ValueError("The offline bag entry needs the optional rosbags dependency") from exc
    return AnyReader, Writer, StoragePlugin, get_typestore(Stores.ROS2_HUMBLE)


def _header_ns(message):
    sec, ns = message.header.stamp.sec, message.header.stamp.nanosec
    require(0 <= ns < NANOSECONDS, "Invalid ROS header nanoseconds")
    return int_ns(sec * NANOSECONDS + ns, "ROS header capture time")


def _quat_from_rotation(R):
    # Largest-component construction is stable at both zero and half turns.
    diagonal = R.diagonal()
    candidates = [1 + np.trace(R), *(1 + 2 * diagonal - np.trace(R))]
    component = int(np.argmax(candidates))
    s = 2 * math.sqrt(candidates[component])
    if component == 0:
        w, x, y, z = s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s
    elif component == 1:
        w, x, y, z = (R[2, 1] - R[1, 2]) / s, s / 4, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s
    elif component == 2:
        w, x, y, z = (R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, s / 4, (R[1, 2] + R[2, 1]) / s
    else:
        w, x, y, z = (R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, s / 4
    return x, y, z, w


def _messages(store):
    t = store.types

    def header(ns, frame_id):
        sec, tail = divmod(ns, NANOSECONDS)
        require(sec < 2**31, "Timestamp is outside ROS 2 signed seconds")
        return t["std_msgs/msg/Header"](t["builtin_interfaces/msg/Time"](sec, tail), frame_id)

    def image(stamp, frame_id, values, encoding):
        h, w = values.shape[:2]
        return t[IMAGE](header(stamp, frame_id), h, w, encoding, 0, values.nbytes // h,
                        np.frombuffer(values.tobytes(), dtype=np.uint8))

    def info(stamp, frame_id, K, width, height):
        zero_roi = t["sensor_msgs/msg/RegionOfInterest"](0, 0, 0, 0, False)
        P = np.column_stack((K, np.zeros(3)))
        return t[INFO](header(stamp, frame_id), height, width, "plumb_bob",
                       np.zeros(5), K.ravel(), np.eye(3).ravel(), P.ravel(), 0, 0, zero_roi)

    def ego(stamp, frame_id, T):
        position = t["geometry_msgs/msg/Point"](*T[:3, 3])
        quaternion = t["geometry_msgs/msg/Quaternion"](*_quat_from_rotation(T[:3, :3]))
        return t[POSE](header(stamp, frame_id), t["geometry_msgs/msg/Pose"](position, quaternion))

    def cloud(stamp, frame_id, values):
        xyz = np.asarray(values, dtype="<f4")
        fields = [t[FIELDS](axis, index * 4, 7, 1) for index, axis in enumerate("xyz")]
        return t[CLOUD](header(stamp, frame_id), 1, len(xyz), fields, False, 12, 12 * len(xyz),
                        np.frombuffer(xyz.tobytes(), dtype=np.uint8), True)

    return image, info, ego, cloud


def fixture_bag(capture_path, calibration_path, output, per_camera=4):
    """Store a small subset of the actual shared capture using normal ROS messages."""
    require(type(per_camera) is int and 1 <= per_camera <= 10, "Fixture bag accepts 1–10 exposures per camera")
    _, Writer, StoragePlugin, store = _ros()
    capture_path, output = Path(capture_path).resolve(), Path(output).absolute()
    capture, calibration = read_json(capture_path), read_json(calibration_path)
    require(capture["source"] == "synthetic" and capture["pixel_center"] == "integer",
            "Fixture bag expects the synthetic integer-centred sequence")
    require(not output.exists() and not output.is_symlink(), "Choose a new fixture bag directory")
    require(not output.resolve().is_relative_to(capture_path.parent), "Fixture bag must be outside its source directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    image, info, ego, cloud = _messages(store)
    namespace = "/diy_capture"
    pose_topic = f"{namespace}/ego/pose"
    topics = {}
    world_frame = capture["map_frame"]
    selected = []
    for cid in calibration["camera_order"]:
        rows = [row for row in capture["frames"] if row["camera_id"] == cid]
        rows.sort(key=lambda row: int(row["timestamp_ns"]))
        selected.extend(rows[:per_camera])
        prefix = f"{namespace}/{cid}"
        topics[cid] = {"optical_frame_id": f"{cid}_optical", "rgb": f"{prefix}/image_rect",
                       "info": f"{prefix}/camera_info", "depth": f"{prefix}/depth_registered"}
        identity = next((row["lidar_frame"] for row in rows if row.get("lidar_path")), None)
        if identity:
            topics[cid]["lidar"] = {"topic": f"{prefix}/points", "frame_id": identity, "sensor_id": identity}
    new_id = f"{capture['snapshot_id']}-bag"
    messages, source_ids = [], {}
    by_pose = {}
    for row in selected:
        cid, stamp = row["camera_id"], int_ns(row["timestamp_ns"], "timestamp_ns")
        topic, size = topics[cid], (row["image_width"], row["image_height"])
        optical = topic["optical_frame_id"]
        source_ids.setdefault(cid, {})[str(stamp)] = row["frame_id"]
        with Image.open(source_file(capture_path.parent, row["rgb_path"])) as im:
            rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
        messages.append((stamp, topic["rgb"], IMAGE, image(stamp, optical, rgb, "rgb8")))
        messages.append((stamp, topic["info"], INFO, info(stamp, optical, np.asarray(row["K"], float), *size)))
        T = pose(row["T_world_ego"], "fixture ego pose")
        if stamp in by_pose:
            require(np.array_equal(T, by_pose[stamp]), "Conflicting fixture ego poses at the same time")
        else:
            by_pose[stamp] = T
            messages.append((stamp, pose_topic, POSE, ego(stamp, world_frame, T)))
        if row.get("depth_path"):
            require(int(row["depth_timestamp_ns"]) == stamp and row["depth_unit"] == "mm",
                    "Fixture bag encodes registered millimetre depth at RGB time")
            depth = np.load(source_file(capture_path.parent, row["depth_path"]), allow_pickle=False)
            messages.append((stamp, topic["depth"], IMAGE, image(stamp, optical, depth.astype("<u2"), "16UC1")))
        if row.get("lidar_path"):
            require(int(row["lidar_timestamp_ns"]) == stamp and row["lidar_fields"] == list("xyz"),
                    "Fixture bag encodes exposure-aligned XYZ32 point clouds")
            points = np.load(source_file(capture_path.parent, row["lidar_path"]), allow_pickle=False)
            sensor = topic["lidar"]
            messages.append((stamp, sensor["topic"], CLOUD, cloud(stamp, sensor["frame_id"], points)))

    mapping = {
        "schema_version": "2.0", "storage": "rosbag2_sqlite3", "source": "synthetic",
        "acquisition": "procedural", "nature": "synthetic", "scene_id": capture["scene_id"], "snapshot_id": new_id,
        "world_frame": world_frame, "clock_domain": capture["clock_domain"], "pose_topic": pose_topic,
        "observation_cutoff_ns": str(max(int(row["timestamp_ns"]) for row in selected)),
        "cameras": topics, "source_frame_ids": source_ids,
        "view_requests": [{**v, "snapshot_id": new_id} for v in capture["view_requests"]],
    }
    point = capture_path.parent / "known_point.json"
    if point.is_file():
        known = read_json(point)
        if known["frame_id"] in {row["frame_id"] for row in selected}:
            mapping["known_point"] = known
    with TemporaryDirectory(prefix=".fixture-bag-", dir=output.parent) as temporary:
        stage = Path(temporary) / "fixture"
        stage.mkdir()
        bag = stage / "recording"
        with Writer(bag, version=9, storage_plugin=StoragePlugin.SQLITE3) as writer:
            connections = {}
            for capture_ns, topic, msgtype, msg in sorted(messages, key=lambda row: (row[0], row[1])):
                if topic not in connections:
                    connections[topic] = writer.add_connection(topic, msgtype, typestore=store)
                writer.write(connections[topic], capture_ns + 2345, store.serialize_cdr(msg, msgtype))
        write_json(stage / "topics.json", mapping)
        copyfile(calibration_path, stage / "calibration.json")
        stage.rename(output)
    return {"storage": mapping["storage"], "nature": mapping["nature"], "exposures": len(selected),
            "written_messages": len(messages), "clock_domain": mapping["clock_domain"]}


def _rows(image, width, height, minimum_step):
    require((image.width, image.height) == (width, height) and image.step >= minimum_step and
            len(image.data) == image.step * height, "Invalid ROS image size, stride or buffer")
    return np.asarray(image.data, dtype=np.uint8).reshape(height, image.step)[:, :minimum_step].copy()


def _read_rgb(msg, width, height):
    require(msg.encoding in {"rgb8", "bgr8"}, "ROS RGB image must be rgb8/bgr8")
    values = _rows(msg, width, height, width * 3).reshape(height, width, 3)
    return values if msg.encoding == "rgb8" else np.ascontiguousarray(values[..., ::-1])


def _read_depth(msg, width, height):
    formats = {"16UC1": ("u2", "mm"), "32FC1": ("f4", "m")}
    require(msg.encoding in formats, "ROS depth image must be 16UC1 or 32FC1")
    data_type, unit = formats[msg.encoding]
    dtype = np.dtype((">" if msg.is_bigendian else "<") + data_type)
    values = _rows(msg, width, height, width * dtype.itemsize).view(dtype).reshape(height, width)
    return values.astype(values.dtype.newbyteorder("<")), unit


def _read_ego(msg, world_frame):
    from rv.geom import make_T, quat_to_rot

    require(msg.header.frame_id == world_frame, "ROS ego pose world frame differs from configuration")
    p, q = msg.pose.position, msg.pose.orientation
    quaternion = np.array([q.w, q.x, q.y, q.z], dtype=float)
    require(np.isclose(np.linalg.norm(quaternion), 1, atol=1e-6, rtol=0), "Invalid ROS pose quaternion")
    return pose(make_T(quat_to_rot(quaternion), np.array([p.x, p.y, p.z])), "ROS ego pose")


def _read_cloud(msg):
    byte_order = ">" if msg.is_bigendian else "<"
    fields = {field.name: field for field in msg.fields}
    require(msg.height == 1 and msg.point_step > 0 and
            msg.row_step >= msg.width * msg.point_step and len(msg.data) == msg.row_step,
            "ROS reader requires an unorganized PointCloud2")
    offsets = []
    for axis in "xyz":
        field = fields.get(axis)
        require(field is not None and field.datatype == 7 and field.count == 1
                and 0 <= field.offset <= msg.point_step - 4, "ROS PointCloud2 XYZ must be float32 scalar fields")
        offsets.append(field.offset)
    ordered = sorted(offsets)
    require(all(b - a >= 4 for a, b in zip(ordered, ordered[1:])), "Overlapping ROS PointCloud2 XYZ fields")
    cols = [np.ndarray((msg.width,), dtype=f"{byte_order}f4", buffer=msg.data, offset=offset,
                      strides=(msg.point_step,)) for offset in offsets] if msg.width else [np.empty(0)] * 3
    return np.column_stack(cols).astype("<f4")


def _collect(bag, topic_types, store, reader_type):
    streams = {topic: {} for topic in topic_types}
    previous, type_errors = {}, []
    diagnostics = {"received": Counter(), "unmapped_topics": Counter(), "out_of_order": [], "duplicates": [],
                   "transport_before_capture": [], "receipt_minus_header_ns_histogram": Counter()}
    with reader_type([bag], default_typestore=store) as reader:
        for connection, receipt, data in reader.messages():
            topic = connection.topic
            if topic not in topic_types:
                diagnostics["unmapped_topics"][topic] += 1
                continue
            if connection.msgtype != topic_types[topic]:
                type_errors.append(f"{topic}: {connection.msgtype}")
                continue
            msg = reader.deserialize(data, connection.msgtype)
            stamp = _header_ns(msg)
            diagnostics["received"][topic] += 1
            diagnostics["receipt_minus_header_ns_histogram"][str(receipt - stamp)] += 1
            row = {"topic": topic, "header_ns": str(stamp), "receipt_ns": str(receipt)}
            if receipt < stamp:
                diagnostics["transport_before_capture"].append(row)
            if stamp < previous.get(topic, stamp):
                diagnostics["out_of_order"].append(row)
            previous[topic] = stamp
            if stamp in streams[topic]:
                # Ambiguous repeated exposures are removed rather than selected implicitly.
                streams[topic][stamp] = None
                diagnostics["duplicates"].append(row)
            else:
                streams[topic][stamp] = msg
    require(not type_errors, f"ROS topic types do not match mapping: {type_errors}")
    diagnostics["missing_topics"] = [topic for topic in topic_types if not diagnostics["received"][topic]]
    return streams, diagnostics


def read_bag(bag, mapping_path, calibration_path, output):
    reader, _, _, store = _ros()
    from ruamel.yaml import YAML

    bag, output = Path(bag).resolve(), Path(output).absolute()
    mapping, calibration = read_json(mapping_path), read_json(calibration_path)
    require(mapping["schema_version"] == "2.0" and mapping["storage"] == "rosbag2_sqlite3",
            "Expected explicit ROS 2 SQLite topic mapping v2.0")
    metadata = YAML(typ="safe").load((bag / "metadata.yaml").read_text(encoding="utf-8"))
    require(metadata["rosbag2_bagfile_information"]["storage_identifier"] == "sqlite3",
            "ROS bag metadata does not describe SQLite storage")
    require(mapping["source"] in SOURCE_TYPES and mapping["world_frame"] == calibration["world_frame"],
            "ROS mapping disagrees with calibration source world")
    require(set(mapping["cameras"]) == set(calibration["cameras"]), "ROS mapping needs every calibrated camera")
    require(not output.exists() and not output.is_symlink(), "Choose a new bag export directory")
    require(not output.resolve().is_relative_to(bag), "Bag export must be outside the bag directory")
    clock = clock_domain(mapping["clock_domain"])
    limit = int_ns(mapping["observation_cutoff_ns"], "ROS capture cutoff")
    expected = {mapping["pose_topic"]: POSE}
    for camera in mapping["cameras"].values():
        for key, msgtype in (("rgb", IMAGE), ("info", INFO), ("depth", IMAGE)):
            if key in camera:
                name = camera[key]
                require(name not in expected, "ROS topic mapping contains repeated topics")
                expected[name] = msgtype
        if camera.get("lidar"):
            name = camera["lidar"]["topic"]
            require(name not in expected, "ROS topic mapping contains repeated topics")
            expected[name] = CLOUD
    streams, diagnostics = _collect(bag, expected, store, reader)
    diagnostics.update(clock_domain=clock, topic_mapping=mapping["cameras"], pose_topic=mapping["pose_topic"],
                       transport_clock_relationship="unspecified; receipt offsets are not synchronization evidence",
                       dropped_exposures=[], missing_optional=[], retained_by_camera=Counter(),
                       observation_cutoff_ns=str(limit))
    provenance = {"acquisition": mapping["acquisition"], "container": mapping["storage"], "nature": mapping["nature"]}
    output.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    with TemporaryDirectory(prefix=".read-bag-", dir=output.parent) as temporary:
        stage = Path(temporary) / "input"
        for name in ("rgb", "depth", "lidar"):
            (stage / name).mkdir(parents=True)
        for cid in calibration["camera_order"]:
            camera = mapping["cameras"][cid]
            for stamp, msg in sorted(streams[camera["rgb"]].items()):
                row = {"camera_id": cid, "timestamp_ns": str(stamp)}
                arrival_info = streams[camera["info"]].get(stamp)
                ego = streams[mapping["pose_topic"]].get(stamp)
                issues = [name for condition, name in ((stamp > limit, "after_cutoff"),
                          (msg is None, "duplicate_rgb"), (arrival_info is None, "missing_or_duplicate_camera_info"),
                          (ego is None, "missing_or_duplicate_ego_pose")) if condition]
                if issues:
                    diagnostics["dropped_exposures"].append({**row, "reasons": issues})
                    continue
                optical = camera["optical_frame_id"]
                require(msg.header.frame_id == arrival_info.header.frame_id == optical,
                        "ROS camera optical frame differs from mapping")
                width, height = arrival_info.width, arrival_info.height
                roi = arrival_info.roi
                K = np.asarray(arrival_info.k).reshape(3, 3)
                projection = np.asarray(arrival_info.p).reshape(3, 4)
                require(np.all(np.asarray(arrival_info.d) == 0) and arrival_info.binning_x in (0, 1)
                        and arrival_info.binning_y in (0, 1) and not roi.do_rectify
                        and (roi.x_offset, roi.y_offset) == (0, 0)
                        and roi.width in (0, width) and roi.height in (0, height)
                        and np.allclose(np.asarray(arrival_info.r).reshape(3, 3), np.eye(3))
                        and np.allclose(projection, np.column_stack((K, np.zeros(3)))),
                        "ROS reader requires a rectified, uncropped CameraInfo")
                RGB = _read_rgb(msg, width, height)
                T = _read_ego(ego, mapping["world_frame"])
                frame_id = mapping.get("source_frame_ids", {}).get(cid, {}).get(str(stamp), f"{cid}-{stamp}")
                relative = f"rgb/{len(frames):06d}.ppm"
                (stage / relative).write_bytes(f"P6\n{width} {height}\n255\n".encode() + RGB.tobytes())
                frame = {
                    **row, "frame_id": frame_id, "rgb_path": relative, "image_width": width, "image_height": height,
                    "K": K.tolist(), "T_world_ego": T.tolist(),
                    "depth_path": None, "lidar_path": None,
                }
                if "depth" in camera:
                    depth = streams[camera["depth"]].get(stamp)
                    if depth is None:
                        diagnostics["missing_optional"].append({**row, "sensor": "depth"})
                    else:
                        require(depth.header.frame_id == optical, "Registered depth frame differs from RGB")
                        values, unit = _read_depth(depth, width, height)
                        path = f"depth/{len(frames):06d}.npy"
                        np.save(stage / path, values, allow_pickle=False)
                        frame.update(depth_path=path, depth_unit=unit, depth_invalid_value=0,
                                     depth_timestamp_ns=str(stamp), depth_registration="rgb_aligned_optical_z")
                if camera.get("lidar"):
                    sensor = camera["lidar"]
                    cloud = streams[sensor["topic"]].get(stamp)
                    if cloud is None:
                        diagnostics["missing_optional"].append({**row, "sensor": "lidar"})
                    else:
                        require(cloud.header.frame_id == sensor["frame_id"], "ROS LiDAR frame differs from mapping")
                        path = f"lidar/{len(frames):06d}.npy"
                        np.save(stage / path, _read_cloud(cloud), allow_pickle=False)
                        frame.update(lidar_path=path, lidar_frame=sensor["sensor_id"], lidar_fields=list("xyz"),
                                     lidar_timestamp_ns=str(stamp))
                frames.append(frame)
                diagnostics["retained_by_camera"][cid] += 1
        write_json(stage / "calibration.json", calibration)
        write_json(stage / "capture.json", {
            "schema_version": "1.0", "scene_id": mapping["scene_id"], "snapshot_id": mapping["snapshot_id"],
            "source": mapping["source"], "capture_provenance": provenance, "units": "m", "pixel_center": "integer",
            "map_frame": mapping["world_frame"], "clock_domain": clock, "observation_cutoff_ns": str(limit),
            "view_requests": mapping["view_requests"], "frames": frames,
        })
        if "known_point" in mapping:
            write_json(stage / "known_point.json", mapping["known_point"])
        write_json(stage / "bag_diagnostics.json", diagnostics)
        digest = _index_hash(stage)
        stage.rename(output)
    return {"capture_provenance": provenance, "retained": len(frames), "dropped": len(diagnostics["dropped_exposures"]),
            "missing_topics": diagnostics["missing_topics"], "duplicate_messages": len(diagnostics["duplicates"]),
            "out_of_order_messages": len(diagnostics["out_of_order"]), "input_sha256": digest}


def main():
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    write = sub.add_parser("write-fixture")
    write.add_argument("--manifest", required=True, type=Path)
    write.add_argument("--per-camera", type=int, default=4)
    read = sub.add_parser("read")
    read.add_argument("--bag", required=True, type=Path)
    read.add_argument("--topics", required=True, type=Path)
    for command in (write, read):
        command.add_argument("--calibration", required=True, type=Path)
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "write-fixture":
            result = fixture_bag(args.manifest, args.calibration, args.output, args.per_camera)
        else:
            result = read_bag(args.bag, args.topics, args.calibration, args.output)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"cfsd.sensors.bag: {exc}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
