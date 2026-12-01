"""Read a fixed B sensor sidecar for a D cutoff export."""

from hashlib import sha256
from pathlib import Path

from .recording import camera_heading, source_info, source_transform


def read_capture(folder, read_json, relative, timestamp):
    capture = read_json(relative(folder, "snapshot.json"))
    if capture.get("schema_version") not in {"1.0", "2.0"}:
        raise ValueError("Unsupported B snapshot schema (expected 1.0 or 2.0)")
    rig = read_json(relative(folder, "rig.json"))
    cameras = {}
    order = capture.get("camera_order", list(rig["cams"]))
    master = capture.get("primary_camera_id") or capture.get("master_camera_id") or (order[0] if order else None)
    roles = capture.get("cameras") or capture.get("camera_metadata") or {}
    if isinstance(roles, list):
        roles = {item["camera_id"]: item for item in roles}
    for camera, calibration in rig["cams"].items():
        declared = roles.get(camera, {})
        direction = (declared.get("direction") or declared.get("orientation")
                     or camera_heading(calibration["T_ego_cam"]))
        role = declared.get("role", "front" if camera == master and direction in {"front", "forward"} else "other")
        cameras[camera] = {"camera_id": camera, "direction": direction, "role": role}
    frames = {}
    for frame in capture["frames"]:
        idx, camera = frame["rig_index"], frame["camera_id"]
        if type(idx) is not int or not 0 <= idx < len(rig["frames"][camera]):
            raise ValueError("B rig_index does not identify a camera exposure")
        path = relative(folder, rig["frames"][camera][idx][1])
        frame_id = frame["frame_id"]
        if frame_id in frames:
            raise ValueError("Duplicate B source frame")
        frames[frame_id] = {
            **cameras[camera],
            "frame_id": frame_id, "rgb_ns": timestamp(frame["timestamp_ns"]),
            "file": path, "rig_index": idx,
        }
    return {
        "identity": (capture["scene_id"], capture["observation_clock_domain"]),
        "source": source_info(capture["source"], capture.get("source_descriptor") or capture.get("source_profile")
                              or capture.get("capture_provenance")),
        "input_sha256": capture.get("input_sha256"),
        "snapshot_id": capture.get("snapshot_id"),
        "time_origin_ns": capture.get("time_origin_ns"),
        "clock_mapping": capture.get("clock_mapping"),
        "recording": capture.get("capture_provenance"),
        "source_world_frame": capture["source_world_frame"],
        "T_flu_source_world": capture["T_flu_source_world"],
        "translation_origin_m": capture["translation_origin_m"],
        "primary_camera_id": master, "cameras": cameras, "frames": frames,
    }


def check_exposures(capture, frames):
    for frame in frames:
        acquired = capture["frames"].get(frame["frame_id"])
        if (not acquired or acquired["camera_id"] != frame["camera_id"]
                or acquired["rgb_ns"] != str(frame["rgb_ns"])):
            raise ValueError("B and D disagree on a source exposure")


def d_coordinates(source, capture):
    explicit = source.get("coordinates")
    explicit = explicit if isinstance(explicit, dict) else source
    offset = explicit.get("d_origin_in_input_m", explicit.get("rig_translation_subtracted_m",
                          explicit.get("local_origin_m", source.get("world_origin_m", [0, 0, 0]))))
    from_b = None
    if capture:
        from_b = source_transform(capture["source_world_frame"], capture["T_flu_source_world"],
                                  capture["translation_origin_m"], offset)
    if explicit.get("T_source_world_local") is not None:
        from .recording import pose, transform_point, vector
        transform = pose(explicit["T_source_world_local"])
        declared = {
            "source_world_frame": explicit.get("source_world_frame") or (from_b and from_b["source_world_frame"]),
            "T_source_world_local": transform,
            "source_origin_m": transform_point(transform, [0, 0, 0]),
            "d_origin_in_input_m": vector(offset),
        }
        if from_b and (declared["source_world_frame"] != from_b["source_world_frame"] or any(
            abs(a - b) > 1e-6 for left, right in zip(transform, from_b["T_source_world_local"])
            for a, b in zip(left, right)
        )):
            raise ValueError("B and D disagree on the local-to-source transform")
        return declared
    if from_b:
        return from_b
    if explicit.get("T_flu_source_world") is not None:
        return source_transform(explicit["source_world_frame"], explicit["T_flu_source_world"],
                                explicit["translation_origin_m"], offset)
    # A v1 D origin was only a local rebase. It did not identify an absolute coordinate transform.
    return {"source_world_frame": None, "T_source_world_local": None,
            "source_origin_m": None, "d_origin_in_input_m": offset}


def originals(source, build: Path, bundle: Path, timeline, capture, relative, timestamp):
    frames = {frame["frame_id"]: frame for frame in source["source_frames"]}
    photos = {}
    declared = source.get("originals", source.get("original_images"))
    if isinstance(declared, dict):
        declared = [{"camera_id": name, **value} for name, value in declared.items()]
    if declared is not None:
        for photo in declared:
            camera = photo["camera_id"]
            if camera in photos:
                raise ValueError("D declared multiple originals for one camera and cutoff")
            if photo.get("available", True) is False or photo.get("status") in {"missing", "unavailable"}:
                continue
            frame = frames[photo["frame_id"]]
            captured = timestamp(photo.get("rgb_ns", photo.get("timestamp_ns",
                                 photo.get("captured_at_ns", frame["rgb_ns"]))))
            if camera != frame["camera_id"] or captured != timestamp(frame["rgb_ns"]):
                raise ValueError("D original does not match its source exposure")
            path = photo.get("path") or photo.get("rgb_path") or photo.get("url")
            file = relative(build, path)
            if photo.get("sha256") and file.is_file() and sha256(file.read_bytes()).hexdigest() != photo["sha256"]:
                raise ValueError("D original does not match its published digest")
            photos[camera] = {
                "camera_id": camera, "frame_id": photo["frame_id"], "rgb_ns": captured,
                "direction": photo.get("direction"),
                "role": photo.get("role", "front" if camera == source.get("front_camera_id") else "other"),
                "file": file,
            }
    elif source.get("current_frames"):
        front = timeline["frames"][-1].get("front")
        if front:
            frame = frames[source["current_frames"][0]]
            photos[frame["camera_id"]] = {
                "camera_id": frame["camera_id"], "frame_id": frame["frame_id"],
                "rgb_ns": timestamp(frame["rgb_ns"]), "file": relative(bundle, front),
                "direction": "forward" if frame["camera_id"] == "front" else None,
                "role": "front" if frame["camera_id"] == "front" else "other",
            }
    if capture:
        if declared is None:
            for ident in source.get("current_frames", []):
                frame = capture["frames"][ident]
                photos.setdefault(frame["camera_id"], dict(frame))
        for photo in photos.values():
            identity = capture["cameras"][photo["camera_id"]]
            for name in ("role", "direction"):
                photo[name] = photo[name] or identity[name]
            if declared is None:
                # B identifies a legacy D thumbnail whose filename carried no camera role.
                photo["role"] = identity["role"]
    return list(photos.values())
