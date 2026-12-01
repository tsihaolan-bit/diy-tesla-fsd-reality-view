"""Decode an Isaac ROS 2 SQLite episode into the existing capture representation."""

from bisect import bisect_left, bisect_right
from collections import Counter
import hashlib
from pathlib import Path

import numpy as np

from .bag import _header_ns, _read_depth, _read_ego, _read_rgb, _ros
from .common import int_ns, intrinsics, pose, read_json, require, source_file, write_json
from .isaac_record import read_config, topic_plan
from .isaac_tf import TransformTree, wall_and_clock


TF = "tf2_msgs/msg/TFMessage"
CLOCK = "rosgraph_msgs/msg/Clock"
RUB_FROM_RDF = np.diag([1, -1, -1, 1])


def material_digests(root, names):
    digests = {}
    for name in sorted(set(names)):
        with source_file(root, name).open("rb") as stream:
            digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    total = hashlib.sha256("".join(f"{sha}  {name}\n" for name, sha in digests.items()).encode()).hexdigest()
    return {"sha256": total, "files": digests}


def _capture_ns(clock):
    require(0 <= clock.nanosec < 1_000_000_000, "Invalid simulation clock nanosecond component")
    return int_ns(clock.sec * 1_000_000_000 + clock.nanosec, "source clock")


def _edge(msg):
    from rv.geom import make_T, quat_to_rot

    p, q = msg.transform.translation, msg.transform.rotation
    values = np.array([q.w, q.x, q.y, q.z])
    require(np.isfinite(values).all() and abs(np.linalg.norm(values)-1) <= 1e-6, "Invalid TF quaternion")
    return make_T(quat_to_rot(values), np.array([p.x, p.y, p.z]))


def _collect(reader, config, store, reader_type):
    topics = topic_plan(config)
    received, extras, duplicate, out_of_order = Counter(), Counter(), Counter(), Counter()
    dynamic = config["pose"]["topic"]
    static = config["pose"].get("static_topic")
    clock_name = config["clock_topic"]
    tree = TransformTree()
    streams = {name: {} for name in topics if name not in {dynamic, static, clock_name}}
    last = {}
    trace = []
    with reader_type([reader], default_typestore=store) as bag:
        for connection, receipt, payload in bag.messages():
            name = connection.topic
            if name not in topics:
                extras[name] += 1
                continue
            require(connection.msgtype == topics[name], f"ROS type mismatch on {name}: {connection.msgtype}")
            msg = bag.deserialize(payload, connection.msgtype)
            received[name] += 1
            if name == clock_name:
                trace.append((receipt, _capture_ns(msg.clock)))
            elif name in (dynamic, static):
                if connection.msgtype == TF:
                    for edge in msg.transforms:
                        tree.add(edge.header.frame_id, edge.child_frame_id, _edge(edge),
                                 None if name == static else _header_ns(edge))
                else:
                    tree.add(config["world_frame"], config["ego_frame"], _read_ego(msg, config["world_frame"]),
                             _header_ns(msg))
            else:
                stamp = _header_ns(msg)
                if stamp < last.get(name, stamp):
                    out_of_order[name] += 1
                last[name] = stamp
                if stamp in streams[name]:
                    streams[name][stamp] = None
                    duplicate[name] += 1
                else:
                    streams[name][stamp] = msg
    tree.finish()
    timing = wall_and_clock(trace, int_ns(config.get("pause_receipt_gap_ns", "250000000"), "clock gap limit"))
    return streams, tree, timing, {
        "message_counts": dict(received), "unmapped_topic_counts": dict(extras),
        "missing_topics": sorted(topics.keys() - received.keys()),
        "duplicates_by_topic": dict(duplicate), "out_of_order_by_topic": dict(out_of_order),
        "topic_types": topics,
    }


def _mount(camera, config, tree):
    edge = tree.transform(config["ego_frame"], camera["optical_frame"])
    declared = camera.get("T_ego_sensor")
    if declared is None:
        require(edge is not None, f"No static mount for {camera['optical_frame']}")
        raw = edge[0]
        basis = "tf_static"
    else:
        raw = pose(declared, "explicit static mount")
        require(edge is None or np.allclose(edge[0], raw, atol=1e-6, rtol=0), "Explicit mount disagrees with TF")
        basis = "explicit_calibration"
    return raw @ (RUB_FROM_RDF if camera["tf_camera_axes"] == "rub" else np.eye(4)), basis


def _intrinsics(message, camera):
    width, height = message.width, message.height
    roi = message.roi
    require(width > 0 and height > 0 and roi.x_offset == roi.y_offset == 0 and not roi.do_rectify
            and roi.width in (0, width) and roi.height in (0, height) and message.binning_x in (0, 1)
            and message.binning_y in (0, 1), "Expected uncropped rectified CameraInfo")
    if camera["intrinsics"] == "P":
        P = np.asarray(message.p).reshape(3, 4)
        require(np.allclose(P[:, 3], 0), "Rectified P requires zero stereo translation")
        source = P[:, :3]
    else:
        require(np.all(np.asarray(message.d) == 0), "K path requires zero declared distortion; rectify first")
        source = np.asarray(message.k).reshape(3, 3)
    return intrinsics(source, "integer"), width, height


def _at_or_before(candidates, source, stamp, limit):
    index = bisect_right(candidates, stamp) - 1
    return None if index < 0 or stamp - candidates[index] > limit else source[candidates[index]]


def _depth_pair(times, stamp, used, tolerance, cutoff):
    start = bisect_left(times, stamp - tolerance)
    stop = bisect_right(times, min(stamp + tolerance, cutoff))
    return min((ts for ts in times[start:stop] if ts not in used), key=lambda ts: (abs(ts-stamp), ts), default=None)


def decode_episode(episode, out):
    """Materialize only observation topics. The caller partitions and publishes the final package."""
    reader_type, _, _, store = _ros()
    from ruamel.yaml import YAML

    episode, out = Path(episode).resolve(), Path(out)
    config_path = source_file(episode, "config.json")
    config = read_config(config_path)
    metadata = read_json(source_file(episode, "recording.json"))
    require(metadata["schema_version"] == "3.0" and metadata["source"] == config["source"]
            and metadata["recording_complete"] is True, "Recording provenance is inconsistent or incomplete")
    require(metadata["configuration_sha256"] == hashlib.sha256(config_path.read_bytes()).hexdigest(),
            "Recording configuration hash mismatch")
    if config["source"] == "isaac":
        require(isinstance(metadata.get("isaac_sim_version"), str) and metadata["isaac_sim_version"].strip(),
                "Isaac session must declare its actual simulator version")
    start_wall = int_ns(metadata["started_wall_ns"], "recording start")
    finish_wall = int_ns(metadata["finished_wall_ns"], "recording finish")
    require(metadata["wall_clock_domain"] == "unix_epoch_ns" and finish_wall >= start_wall,
            "Expected ordered Unix wall-clock capture bounds")
    bag_metadata = YAML(typ="safe").load(source_file(episode, "bag/metadata.yaml").read_text(encoding="utf-8"))
    bag_info = bag_metadata["rosbag2_bagfile_information"]
    require(bag_info["storage_identifier"] == "sqlite3", "Expected a ROS 2 SQLite episode")
    names = bag_info["relative_file_paths"]
    for name in names:
        source_file(episode / "bag", name)
    files = ["config.json", "recording.json", "bag/metadata.yaml", *(f"bag/{name}" for name in names)]
    material = material_digests(episode, files)
    streams, tree, timing, diag = _collect(episode / "bag", config, store, reader_type)
    minimum, cutoff = int(timing["first_ns"]), int(timing["last_ns"])
    for folder in ("rgb", "depth"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    frames, mounts, drops = [], {}, []
    poses = config["pose"]
    max_age = int_ns(poses["max_age_ns"], "pose age")
    required_primary = config["primary_camera_id"]
    camera_counts = {}
    order = [required_primary, *(cid for cid in config["cameras"] if cid != required_primary)]
    for camera_slot, cid in enumerate(order):
        camera = config["cameras"][cid]
        rgb, info = streams[camera["rgb_topic"]], streams[camera["info_topic"]]
        depth_options = camera.get("depth")
        depth = streams[depth_options["topic"]] if depth_options else {}
        usable_info = sorted(ts for ts, item in info.items() if item is not None)
        usable_depth = sorted(ts for ts, item in depth.items() if item is not None and ts >= minimum)
        info_age = int_ns(camera.get("camera_info_max_age_ns", "500000000"), "CameraInfo age")
        depth_skew = int_ns(depth_options["max_skew_ns"], "depth skew") if depth_options else 0
        depth_used = set()
        count = Counter()
        T, mount_source = _mount(camera, config, tree)
        mounts[cid] = {"T_ego_cam": T.tolist(), "calibration_id": f"{cid}-{mount_source}",
                       "orientation": camera["orientation"], "mount_basis": mount_source,
                       "input_axes": camera["tf_camera_axes"], "source_optical_frame_id": camera["optical_frame"]}
        for i, (stamp, msg) in enumerate(sorted(rgb.items())):
            row = {"camera_id": cid, "timestamp_ns": str(stamp)}
            if msg is None or not minimum <= stamp <= cutoff:
                reason = "duplicate_rgb" if msg is None else "outside_sim_clock"
                drops.append({**row, "reason": reason})
                count[reason] += 1
                continue
            info_msg = _at_or_before(usable_info, info, stamp, info_age)
            vehicle_pose = tree.transform(config["world_frame"], config["ego_frame"], stamp, max_age)
            if info_msg is None or vehicle_pose is None:
                reason = "missing_causal_info" if info_msg is None else "missing_causal_pose"
                drops.append({**row, "reason": reason})
                count[reason] += 1
                continue
            require(msg.header.frame_id == info_msg.header.frame_id == camera["optical_frame"],
                    "Configured optical frame differs from RGB or CameraInfo header")
            K, width, height = _intrinsics(info_msg, camera)
            rgb_values = _read_rgb(msg, width, height)
            path = f"rgb/c{camera_slot:02}-{i:06}.ppm"
            (out / path).write_bytes(f"P6\n{width} {height}\n255\n".encode() + rgb_values.tobytes())
            frame = {
                **row, "frame_id": f"{cid}-{stamp}", "rgb_path": path, "K": K.tolist(),
                "image_width": width, "image_height": height, "T_world_ego": vehicle_pose[0].tolist(),
                "source_optical_frame_id": camera["optical_frame"],
                "pose_source_sample_ns": [str(x) for x in vehicle_pose[1]], "camera_info_ns": str(_header_ns(info_msg)),
                "depth_path": None, "lidar_path": None,
            }
            sample = _depth_pair(usable_depth, stamp, depth_used, depth_skew, cutoff)
            if sample is not None:
                depth_used.add(sample)
                d = depth[sample]
                require(d.header.frame_id == depth_options["frame_id"] == camera["optical_frame"],
                        "Depth must use the registered RGB optical frame")
                values, unit = _read_depth(d, width, height)
                require(unit == depth_options["unit"], "Depth encoding and declared unit differ")
                depth_path = f"depth/c{camera_slot:02}-{i:06}.npy"
                np.save(out / depth_path, values, allow_pickle=False)
                frame.update(depth_path=depth_path, depth_timestamp_ns=str(sample), depth_unit=unit,
                             depth_invalid_value=0, depth_quantity=depth_options["quantity"],
                             depth_registration="rgb_aligned_optical_z" if depth_options["quantity"] == "optical_z"
                             else "rgb_aligned_ray_range")
                count["paired_depth"] += 1
            elif depth_options:
                count["missing_or_skewed_depth"] += 1
            count["retained_rgb"] += 1
            frames.append(frame)
        camera_counts[cid] = dict(count)
    diag.update(camera_counts=camera_counts, dropped_rgb=drops, simulation_clock=timing)
    calibration = {
        "schema_version": "1.0", "input_profile": "diy", "world_frame": config["world_frame"],
        "world_axes": config["world_axes"], "camera_order": order, "cameras": mounts,
        "provenance": "simulation_calibration" if config["source"] == "isaac" else "synthetic_fixture",
    }
    document = {
        "schema_version": "1.0", "scene_id": config["scene_id"], "snapshot_id": config["snapshot_id"],
        "source": config["source"], "capture_provenance": {
             "acquisition": "simulation" if config["source"] == "isaac" else "procedural",
             "container": "rosbag2_sqlite3", "nature": "synthetic"},
        "map_frame": config["world_frame"], "clock_domain": config["clock_domain"],
        "pixel_center": "integer", "units": "m", "observation_cutoff_ns": str(cutoff),
        "nominal_hz": config["nominal_hz"], "nominal_size": config["nominal_size"],
        "frames": frames, "view_requests": [],
    }
    write_json(out / "capture.json", document)
    write_json(out / "calibration.json", calibration)
    return document, calibration, {
        "input": material, "recording": metadata, "capture_diagnostics": diag,
        "usage": {cid: cam["usage"] for cid, cam in config["cameras"].items()},
        "pose_input": poses.get("source", "unspecified"),
        "depth_input": {cid: cam["depth"]["quantity"] for cid, cam in config["cameras"].items() if cam.get("depth")},
    }
