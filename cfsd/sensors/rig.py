"""Build native DIY rigs, sensor sidecars and a narrow legacy geometry bridge."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .common import (
    binary_mask, clock_domain, depth_metres, identifier, int_ns, intrinsics, pose,
    read_json, require, size_of, source_file, transform, write_json,
)


VERSION = "1.0"
RIG_PROFILE = "diy"
PIXEL_CENTRES = {"legacy-b": "half_integer", "legacy-d": "integer"}
FLU_FROM_RDF = np.array([[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1]])
AXES = {"flu": np.eye(4), "rdf": FLU_FROM_RDF}
SOURCE_TYPES = {"synthetic", "isaac", "rosbag", "waymo", "public_dataset"}
VIEWS = {"follow", "side", "bev"}


def capture_time(frame, key, default):
    if key in frame:
        return int_ns(frame[key], key)
    return default


def _coordinate_setup(document, calibration):
    profile = calibration["input_profile"]
    require(profile in {RIG_PROFILE, *PIXEL_CENTRES}, "Unknown source profile")
    require(document["schema_version"] == ("1.0" if profile == RIG_PROFILE else "0.1"),
            "Scene schema version does not match capture profile")
    require(document["units"] == "m" and document["source"] in SOURCE_TYPES,
            "Unknown capture source or spatial units")
    require(calibration["world_frame"] == document["map_frame"], "Calibration world frame differs from capture")
    axes = calibration["world_axes"]
    require(axes in AXES, "Unknown source world axes")
    pixel_center = document.get("pixel_center", PIXEL_CENTRES.get(profile))
    require(pixel_center in {"integer", "half_integer"}, "Declare source pixel center")
    require(profile == RIG_PROFILE or pixel_center == PIXEL_CENTRES[profile],
            "Source pixel center conflicts with legacy profile")
    provenance = calibration["provenance"]
    allowed_provenance = {"synthetic_fixture"} if document["source"] == "synthetic" else {"measured"}
    if document["source"] == "isaac":
        allowed_provenance.add("simulation_calibration")
    if document["source"] == "public_dataset":
        allowed_provenance.add("dataset_calibration")
    require(provenance in allowed_provenance,
            "Calibration provenance conflicts with capture source; measured extrinsics are required")
    cameras = calibration["cameras"]
    require(isinstance(cameras, dict) and bool(cameras), "Explicit calibrated camera rig is required")
    order = calibration["camera_order"]
    require(isinstance(order, list) and len(order) == len(cameras) and set(order) == set(cameras),
            "camera_order must list each calibrated camera once")
    camera_poses = {}
    for camera_id in order:
        identifier(camera_id, "camera_id")
        identifier(cameras[camera_id]["calibration_id"], "calibration_id")
        camera_poses[camera_id] = pose(cameras[camera_id]["T_ego_cam"], "T_ego_cam")
    return profile, pixel_center, AXES[axes], order, camera_poses


def _ego_and_camera(frame, T_ego_cam):
    camera = frame.get("T_world_camera")
    ego = frame.get("T_world_ego")
    old_ego = frame.get("T_world_base")
    if ego is not None and old_ego is not None:
        require(np.allclose(pose(ego, "T_world_ego"), pose(old_ego, "T_world_base"), atol=1e-6, rtol=0),
                "T_world_ego conflicts with T_world_base")
    ego = old_ego if ego is None else ego
    require(ego is not None or camera is not None, "An exposure ego or camera pose is required")
    if ego is None:
        T_world_cam = pose(camera, "T_world_camera")
        return T_world_cam @ np.linalg.inv(T_ego_cam), T_world_cam, "derived_from_camera"
    T_world_ego = pose(ego, "T_world_ego")
    T_world_cam = T_world_ego @ T_ego_cam
    if camera is not None:
        require(np.allclose(pose(camera, "T_world_camera"), T_world_cam, atol=1e-6, rtol=0),
                "Camera world pose conflicts with ego pose and camera extrinsics")
    return T_world_ego, T_world_cam, "supplied_ego_pose"


def _select_frames(document, source_clock, camera_poses, cutoff, max_skew_ns):
    selected, dropped = [], []
    seen = set()
    for raw in document["frames"]:
        frame_id = identifier(raw["frame_id"], "frame_id")
        require(frame_id not in seen, f"Duplicate frame_id: {frame_id}")
        seen.add(frame_id)
        stamp = int_ns(raw["timestamp_ns"], "timestamp_ns")
        require(capture_time(raw, "rgb_timestamp_ns", stamp) == stamp, f"{frame_id}: RGB timestamps conflict")
        if "clock_domain" in raw:
            require(clock_domain(raw["clock_domain"]) == source_clock, f"{frame_id}: frame clock differs")
        if stamp > cutoff:
            dropped.append({"frame_id": frame_id, "sensor": "rgb", "reason": "after_cutoff", "timestamp_ns": str(stamp)})
            continue

        camera_id = identifier(raw["camera_id"], "camera_id")
        require(camera_id in camera_poses, f"Uncalibrated camera: {camera_id}")
        sensors = {"rgb": stamp}
        for sensor in ("depth", "lidar"):
            if raw.get(f"{sensor}_path") is None:
                continue
            sensor_clock = clock_domain(raw.get(f"{sensor}_clock_domain", source_clock))
            require(sensor_clock == source_clock, f"{frame_id}: {sensor} clock differs")
            if document["schema_version"] == VERSION:
                require(f"{sensor}_timestamp_ns" in raw, f"{frame_id}: declare {sensor} capture time")
            sensor_stamp = capture_time(raw, f"{sensor}_timestamp_ns", stamp)
            signed_skew = sensor_stamp - stamp
            reason = None
            if sensor_stamp > cutoff:
                reason = "after_cutoff"
            elif abs(signed_skew) > max_skew_ns:
                reason = "skew_exceeds_limit"
            if reason:
                dropped.append({"frame_id": frame_id, "sensor": sensor, "reason": reason,
                                "timestamp_ns": str(sensor_stamp), "skew_ns": str(signed_skew)})
            else:
                sensors[sensor] = sensor_stamp
        selected.append((stamp, frame_id, raw, sensors))
    selected.sort(key=lambda item: item[:2])
    return selected, dropped


def _camera_model(record, centre, profile):
    declared = record.get("pixel_center", centre)
    require(profile == RIG_PROFILE or declared == centre, "Record pixel center conflicts with legacy profile")
    return intrinsics(record["K"], declared), size_of(record)


def _local_pose(world_pose, world_axes, origin):
    local = world_axes @ world_pose
    local[:3, 3] -= origin
    return local


def _lidar_data(root, frame, calibration, sensors, T_world_ego):
    name = identifier(frame["lidar_frame"], "lidar_frame")
    sensor_id = frame.get("lidar_sensor_id", name)
    if name == "lidar" and "lidar_sensor_id" not in frame:
        sensor_id = calibration.get("legacy_lidar_sensor_id")
    require(sensor_id in calibration.get("lidars", {}), f"Unknown LiDAR sensor mapping: {sensor_id}")
    require(name in {sensor_id, "lidar"}, "LiDAR ID conflicts with frame name")
    sensor = calibration["lidars"][sensor_id]
    calibration_id = identifier(sensor["calibration_id"], "LiDAR calibration_id")
    axes = sensor["axes"]
    require(axes in AXES, "Unknown LiDAR point axes")
    T_ego_sensor = pose(sensor["T_ego_sensor"], "T_ego_sensor")
    T_world_sensor = frame.get("T_world_lidar")
    T_world_ego_sample = frame.get("T_world_ego_at_lidar")
    if T_world_ego_sample is not None:
        T_world_ego_sample = pose(T_world_ego_sample, "T_world_ego_at_lidar")
    elif sensors["rgb"] == sensors["lidar"]:
        T_world_ego_sample = T_world_ego
    if T_world_sensor is not None:
        T_world_sensor = pose(T_world_sensor, "T_world_lidar")
    else:
        require(T_world_ego_sample is not None, "An asynchronous LiDAR needs its own acquisition pose")
        T_world_sensor = T_world_ego_sample @ T_ego_sensor
    if T_world_ego_sample is not None:
        require(np.allclose(T_world_ego_sample @ T_ego_sensor, T_world_sensor, atol=1e-6, rtol=0),
                "LiDAR world pose conflicts with calibrated extrinsics")
    require(frame.get("lidar_unit", "m") == "m", "LiDAR positions must be metres")
    fields = frame["lidar_fields"]
    require(isinstance(fields, list) and all(isinstance(f, str) and f for f in fields)
            and len(set(fields)) == len(fields) and set("xyz") <= set(fields), "Invalid LiDAR fields")
    require(set(fields) <= {"x", "y", "z", "r", "g", "b", "intensity", "beam_hit"},
            "Unknown LiDAR field semantics")
    source = source_file(root, frame["lidar_path"])
    require(source.suffix == ".npy", "LiDAR requires numeric NPY")
    points = np.load(source, allow_pickle=False)
    require(points.ndim == 2 and points.shape[1] == len(fields) and points.dtype.kind in "fiu",
            "Invalid LiDAR array shape or type")
    xyz_indices = [fields.index(key) for key in ("x", "y", "z")]
    valid = np.isfinite(points[:, xyz_indices]).all(axis=1)
    if "beam_hit" in fields:
        hits = points[:, fields.index("beam_hit")]
        require(np.isin(hits, [0, 1]).all(), "Unrecognized LiDAR beam_hit value")
        valid &= hits == 1
    points = points[valid].astype(float)
    rgb_fields = set("rgb") & set(fields)
    if rgb_fields:
        require(rgb_fields == set("rgb"), "D renderer requires all three LiDAR RGB fields")
        color = points[:, [fields.index(key) for key in "rgb"]]
        require(np.isfinite(color).all() and ((0 <= color) & (color <= 255)).all(), "Invalid LiDAR RGB range")
    if "intensity" in fields:
        intensity = points[:, fields.index("intensity")]
        require(np.isfinite(intensity).all() and ((0 <= intensity) & (intensity <= 1)).all(),
                "LiDAR intensity must be normalized to [0,1]")
    points[:, xyz_indices] = transform(points[:, xyz_indices], AXES[axes])
    return points, fields, sensor_id, calibration_id, axes, T_world_sensor, T_ego_sensor


def _request_records(document, pixel_center, profile, world_axes, origin):
    requests = []
    seen = set()
    for request in document.get("view_requests", []):
        request_id = identifier(request["request_id"], "request_id")
        require(request_id not in seen, f"Duplicate request: {request_id}")
        seen.add(request_id)
        require(request["snapshot_id"] == document["snapshot_id"] and request["view_type"] in VIEWS,
                "Invalid view request links")
        require(not request.get("trajectory"), "This geometry bridge requires fixed target views")
        K, (width, height) = _camera_model(request, pixel_center, profile)
        target_pose = _local_pose(pose(request["T_world_camera"], "request T_world_camera"), world_axes, origin)
        requests.append({"request_id": request_id, "snapshot_id": document["snapshot_id"],
                         "view_type": request["view_type"], "K": K.tolist(),
                         "image_width": width, "image_height": height, "T_world_camera": target_pose.tolist()})
    return requests


def _write_frame(stage, root, raw, sensors, index, size, local_camera, local_ego, K,
                 profile, calibration, world_axes, origin, T_world_ego):
    frame_id, camera_id = raw["frame_id"], raw["camera_id"]
    rgb_path = f"rgb/{index:06d}.png"
    with Image.open(source_file(root, raw["rgb_path"])) as image:
        require(image.size == size, f"{frame_id}: RGB size differs from calibration")
        image.convert("RGB").save(stage / rgb_path)
    bridge = {
        "frame_id": frame_id, "camera_id": camera_id, "timestamp_ns": sensors["rgb"],
        "rgb_path": rgb_path, "depth_path": None, "lidar_path": None, "K": K.tolist(),
        "image_width": size[0], "image_height": size[1], "T_world_camera": local_camera.tolist(),
        "T_world_base": local_ego.tolist(),
    }
    masks = {"frame_id": frame_id, "camera_id": camera_id, "image_size": list(size),
             "rgb_valid_mask_path": None, "depth_valid_mask_path": None}
    rgb_valid = None
    if raw.get("rgb_valid_mask_path") is not None:
        require(raw.get("rgb_valid_mask_polarity") == "white_is_valid", "Unknown raw RGB mask polarity")
        rgb_valid = binary_mask(source_file(root, raw["rgb_valid_mask_path"]), size)
        masks["rgb_valid_mask_path"] = f"validity/{index:06d}-rgb.png"
        Image.fromarray(np.uint8(rgb_valid) * 255).save(stage / masks["rgb_valid_mask_path"])

    depth_record, lidar_record = None, None
    if "depth" in sensors:
        registration = raw.get("depth_registration", "rgb_aligned_optical_z" if profile != RIG_PROFILE else None)
        require(registration == "rgb_aligned_optical_z", "Depth must be registered optical-axis Z")
        unit, sentinel = raw["depth_unit"], raw["depth_invalid_value"]
        depth = depth_metres(source_file(root, raw["depth_path"]), size, unit, sentinel)
        if rgb_valid is not None:
            depth[~rgb_valid] = 0
        depth_path = f"depth/{index:06d}.npy"
        np.save(stage / depth_path, depth, allow_pickle=False)
        masks["depth_valid_mask_path"] = f"validity/{index:06d}-depth.png"
        Image.fromarray(np.uint8(depth > 0) * 255).save(stage / masks["depth_valid_mask_path"])
        bridge.update(depth_path=depth_path, depth_unit="m", depth_invalid_value=0,
                      depth_timestamp_ns=sensors["depth"])
        depth_record = {
            "frame_id": frame_id, "camera_id": camera_id, "path": depth_path, "image_size": list(size),
            "timestamp_ns": str(sensors["depth"]), "skew_from_rgb_ns": str(sensors["depth"] - sensors["rgb"]),
            "unit": "m", "invalid_value": 0, "registration": registration,
            "input_unit": unit, "input_invalid_value": sentinel,
        }

    if "lidar" in sensors:
        points, fields, sensor_id, calibration_id, axes, T_world_input_sensor, T_ego_sensor = _lidar_data(
            root, raw, calibration, sensors, T_world_ego,
        )
        local_lidar = _local_pose(T_world_input_sensor @ AXES[axes].T, world_axes, origin)
        lidar_path = f"lidar/{index:06d}.npy"
        np.save(stage / lidar_path, points, allow_pickle=False)
        bridge.update(lidar_path=lidar_path, lidar_fields=fields, lidar_frame="lidar",
                      T_world_lidar=local_lidar.tolist(), lidar_timestamp_ns=sensors["lidar"])
        lidar_record = {
            "frame_id": frame_id, "sensor_id": sensor_id, "calibration_id": calibration_id,
            "path": lidar_path, "fields": fields, "timestamp_ns": str(sensors["lidar"]),
            "skew_from_rgb_ns": str(sensors["lidar"] - sensors["rgb"]),
            "input_axes": axes, "axes": "flu", "unit": "m", "T_ego_input_sensor": T_ego_sensor.tolist(),
            "T_source_world_input_sensor": T_world_input_sensor.tolist(),
            "T_local_world_lidar": local_lidar.tolist(),
            "T_ego_lidar": (T_ego_sensor @ AXES[axes].T).tolist(),
        }
    return bridge, masks, depth_record, lidar_record


def _diy_d_sidecar(snapshot, frames, validity, lidars):
    """Map an already rebased rig to the published DIY-D build input."""
    frame_records = {frame["frame_id"]: frame for frame in frames}
    validity_records = {frame["frame_id"]: frame for frame in validity}
    lidar_records = {frame["frame_id"]: frame for frame in lidars}
    observations, omitted = [], []
    sensors = {}
    for record in snapshot["frames"]:
        frame_id, stamp = record["frame_id"], record["timestamp_ns"]
        frame = frame_records[frame_id]
        row = {
            "frame_id": frame_id, "camera_id": record["camera_id"], "rig_index": record["rig_index"],
            "timestamp_ns": stamp, "epoch_ns": stamp, "depth_path": frame["depth_path"],
            "valid_path": validity_records[frame_id]["rgb_valid_mask_path"],
        }
        if frame["depth_path"] is not None:
            row.update(depth_timestamp_ns=str(frame["depth_timestamp_ns"]), depth_unit="m", depth_invalid_value=0)
        if frame_id in lidar_records:
            lidar = lidar_records[frame_id]
            mount = np.asarray(lidar["T_ego_lidar"])
            if not np.allclose(np.asarray(frame["T_world_base"]) @ mount,
                               lidar["T_local_world_lidar"], atol=1e-6, rtol=0):
                # D's pinned consumer uses the RGB ego pose for any LiDAR points.
                omitted.append({"frame_id": frame_id, "sensor_id": lidar["sensor_id"],
                                "reason": "diy_d_requires_lidar_pose_at_rgb_ego_pose"})
            else:
                sensor_id = lidar["sensor_id"]
                sensor = {"frame_id": sensor_id, "units": "m", "T_ego_lidar": lidar["T_ego_lidar"]}
                require(sensor_id not in sensors or sensors[sensor_id] == sensor,
                        "LiDAR extrinsics change within one DIY-D rig")
                sensors[sensor_id] = sensor
                row.update(lidar_path=lidar["path"], lidar_frame=sensor_id, lidar_fields=lidar["fields"],
                           lidar_timestamp_ns=lidar["timestamp_ns"])
        observations.append(row)
    output = {
        "format": "diy-d-rig/1", "rig_path": "rig.json", "axes": "FLU", "units": "m",
        "scene_id": snapshot["scene_id"], "snapshot_id": snapshot["snapshot_id"], "source": snapshot["source"],
        "clock_domain": snapshot["observation_clock_domain"], "origin_ns": snapshot["time_origin_ns"],
        "world_origin_m": [0, 0, 0], "pixel_center": "integer",
        "observation_cutoff_ns": snapshot["observation_cutoff_ns"], "views": snapshot["view_requests"],
        "observations": observations, "lidars": sensors, "omitted_sensors": omitted,
    }
    for key in ("capture_provenance", "input_sha256", "primary_camera_id", "camera_identity", "source_descriptor"):
        if key in snapshot:
            output[key] = snapshot[key]
    if "primary_camera_id" in snapshot:
        output["capture_world_mapping"] = {
            key: snapshot[key] for key in ("source_world_frame", "T_flu_source_world", "translation_origin_m")
        }
        output["sync_index_path"] = "sync_groups.json"
    return output


def export_capture(manifest, calibration_path, output, max_skew_ns=50_000_000, *, allow_missing_cameras=False):
    manifest = Path(manifest).resolve()
    document = read_json(manifest)
    calibration = read_json(calibration_path)
    require(calibration["schema_version"] == VERSION, "Unknown calibration version")
    scene_id = identifier(document["scene_id"], "scene_id")
    snapshot_id = identifier(document["snapshot_id"], "snapshot_id")
    source_clock = clock_domain(document["clock_domain"])
    if "observation_clock_domain" in document:
        require(clock_domain(document["observation_clock_domain"]) == source_clock,
                "Capture observation clocks conflict")
    cutoff = int_ns(document["observation_cutoff_ns"], "observation_cutoff_ns")
    max_skew_ns = int_ns(max_skew_ns, "max_skew_ns")
    profile, centre, world_axes, order, camera_poses = _coordinate_setup(document, calibration)
    captures, dropped = _select_frames(document, source_clock, camera_poses, cutoff, max_skew_ns)
    counts = Counter(item[2]["camera_id"] for item in captures)
    missing = [camera for camera in order if not counts[camera]]
    require(not missing or allow_missing_cameras, f"Missing camera observations: {missing}")
    order = [camera for camera in order if counts[camera]]
    require(order, "No readable RGB observations before cutoff")

    master = next(frame for _, _, frame, _ in captures if frame["camera_id"] == order[0])
    master_ego, _, _ = _ego_and_camera(master, camera_poses[order[0]])
    origin = (world_axes @ master_ego)[:3, 3]
    t0 = captures[0][0]
    requests = _request_records(document, centre, profile, world_axes, origin)
    common = {"schema_version": VERSION, "scene_id": scene_id, "snapshot_id": snapshot_id}
    rig = {"name": scene_id, "description": f"DIY capture from {document['source']}",
           "cams": {}, "frames": {camera: [] for camera in order}}
    bridge = {
        "schema_version": "0.1", "scene_id": scene_id, "snapshot_id": snapshot_id,
        "source": document["source"],
        "map_frame": "diy_local_flu", "units": "m", "clock_domain": source_clock,
        "observation_cutoff_ns": cutoff, "view_requests": requests, "frames": [],
    }
    exported, depth_records, lidar_records, validity_records = [], [], [], []
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".diy-rig-", dir=output.parent) as temporary:
        stage = Path(temporary) / "capture"
        for directory in ("rgb", "depth", "lidar", "validity"):
            (stage / directory).mkdir(parents=True)
        for index, (stamp, frame_id, raw, sensors) in enumerate(captures):
            camera_id = raw["camera_id"]
            extrinsic = camera_poses[camera_id]
            K, size = _camera_model(raw, centre, profile)
            camera_model = {"K": K.tolist(), "size": list(size), "T_ego_cam": extrinsic.tolist()}
            if camera_id not in rig["cams"]:
                rig["cams"][camera_id] = camera_model
            else:
                require(rig["cams"][camera_id] == camera_model, f"Camera calibration changes within rig: {camera_id}")
            ego, camera, pose_source = _ego_and_camera(raw, extrinsic)
            local_ego = _local_pose(ego, world_axes, origin)
            local_camera = _local_pose(camera, world_axes, origin)
            frame, masks, depth, lidar = _write_frame(
                stage, manifest.parent, raw, sensors, index, size, local_camera, local_ego, K,
                profile, calibration, world_axes, origin, ego,
            )
            stream = rig["frames"][camera_id]
            delta = stamp - t0
            seconds = delta / 1_000_000_000
            require(not stream or seconds > stream[-1][0], f"Duplicate or unrepresentable rig time for {camera_id}")
            freshness = raw.get("freshness", "historical")
            require(freshness in {"historical", "current_confirmed"}, "Unknown observation freshness")
            confirmation = raw.get("confirmed_at_ns")
            if freshness == "current_confirmed":
                require(document["source"] != "synthetic" and confirmation is not None
                        and stamp <= int_ns(confirmation, "confirmed_at_ns") <= cutoff,
                        "Current observation requires a non-synthetic confirmation before cutoff")
            else:
                require(confirmation is None, "Historical observation cannot claim current confirmation")
            exported.append({
                "frame_id": frame_id, "camera_id": camera_id, "rig_index": len(stream),
                "timestamp_ns": str(stamp), "relative_time_ns": str(delta),
                "sensor_timestamps_ns": {key: str(value) for key, value in sensors.items()},
                "ego_pose_source": pose_source, "T_source_world_ego": ego.tolist(),
                "kind": "raw_observation", "freshness": freshness,
                "confirmed_at_ns": str(int_ns(confirmation, "confirmed_at_ns")) if confirmation is not None else None,
            })
            stream.append([seconds, frame["rgb_path"], local_ego.tolist()])
            bridge["frames"].append(frame)
            validity_records.append(masks)
            if depth is not None:
                depth_records.append(depth)
            if lidar is not None:
                lidar_records.append(lidar)
        rig["cams"] = {camera: rig["cams"][camera] for camera in order}
        observed = max(int(t) for record in exported for t in record["sensor_timestamps_ns"].values())
        snapshot = {
            **common, "source": document["source"], "observation_clock_domain": source_clock,
            "observation_cutoff_ns": str(cutoff), "observed_until_ns": str(observed),
            "time_origin_ns": str(t0), "source_world_frame": document["map_frame"], "local_world_axes": "flu",
            "T_flu_source_world": world_axes.tolist(), "translation_origin_m": origin.tolist(),
            "camera_order": order, "calibration_provenance": calibration["provenance"],
            "camera_calibration_ids": {key: calibration["cameras"][key]["calibration_id"] for key in order},
            "pixel_center": "integer", "source_pixel_center": centre, "max_skew_ns": str(max_skew_ns),
            "frames": exported, "dropped": dropped, "view_requests": requests,
        }
        write_json(stage / "rig.json", rig)
        write_json(stage / "snapshot.json", snapshot)
        write_json(stage / "depth.json", {**common, "frames": depth_records})
        write_json(stage / "lidar.json", {**common, "frames": lidar_records})
        write_json(stage / "validity.json", {**common, "polarity": "white_is_valid", "frames": validity_records})
        write_json(stage / "observations.json", _diy_d_sidecar(snapshot, bridge["frames"], validity_records, lidar_records))
        write_json(stage / "scene_manifest.json", bridge)
        stage.rename(output)
    return {"scene_id": scene_id, "snapshot_id": snapshot_id, "camera_order": order, "frames": len(exported),
            "depth_frames": len(depth_records), "lidar_frames": len(lidar_records), "dropped": len(dropped),
            "observed_until_ns": str(observed)}
