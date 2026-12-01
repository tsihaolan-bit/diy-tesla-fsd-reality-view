"""Adapt finite calibrated observations to metre/FLU world and edge-coordinate K."""

import json
from pathlib import Path

import numpy as np

from rv.geom import inv_T

FLU_FROM_OPTICAL = np.array(
    [[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=float
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ns(value):
    check(
        type(value) is int or isinstance(value, str) and value.lstrip("-").isdigit(),
        "nanoseconds must be a decimal integer",
    )
    return int(value)


def pose(value):
    t = np.asarray(value, dtype=float)
    check(
        t.shape == (4, 4)
        and np.isfinite(t).all()
        and np.allclose(t[3], [0, 0, 0, 1])
        and np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3), atol=1e-5)
        and np.isclose(np.linalg.det(t[:3, :3]), 1, atol=1e-5),
        "expected SE(3) pose",
    )
    return t


def K_edge(value, center):
    k = np.array(value, dtype=float)
    check(
        k.shape == (3, 3)
        and np.isfinite(k).all()
        and k[0, 0] > 0
        and k[1, 1] > 0
        and np.allclose(k[2], [0, 0, 1])
        and np.isclose(k[1, 0], 0),
        "invalid pinhole K",
    )
    check(center in ("half_integer", "integer"), "undeclared pixel center")
    if center == "integer":
        k[:2, 2] += 0.5
    return k


def resource(root, name):
    check(
        isinstance(name, str) and name and not Path(name).is_absolute(),
        "relative asset path required",
    )
    p = (root / name).resolve()
    check(
        p.is_relative_to(root.resolve()) and p.is_file(),
        f"missing or outside input: {name}",
    )
    return p


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def legacy_b(doc):
    """The named B fixture defines both source world and lidar in optical axes."""
    check(
        doc["schema_version"] == "0.1"
        and doc["map_frame"] == "synthetic_optical_world"
        and doc["source"] == "synthetic"
        and doc["units"] == "m",
        "legacy profile is only calibrated for B's synthetic optical world",
    )
    frames = []
    for f in doc["frames"]:
        camera = FLU_FROM_OPTICAL @ pose(f["T_world_camera"])
        row = dict(
            f,
            T_world_camera=camera,
            T_we=camera @ inv_T(FLU_FROM_OPTICAL),
            K=K_edge(f["K"], "half_integer"),
            epoch_ns=f["timestamp_ns"],
        )
        if f.get("lidar_path"):
            check(
                f["lidar_frame"] == "synthetic_lidar",
                "unknown B fixture lidar calibration",
            )
            row["T_world_lidar"] = FLU_FROM_OPTICAL @ pose(f["T_world_lidar"])
        frames.append(row)
    views = [
        dict(
            v,
            T_world_camera=FLU_FROM_OPTICAL @ pose(v["T_world_camera"]),
            K=K_edge(v["K"], "half_integer"),
        )
        for v in doc["view_requests"]
    ]
    return dict(
        doc,
        frames=frames,
        views=views,
        origin_ns=min(ns(f["timestamp_ns"]) for f in frames),
        input_profile="B-v0.1-optical",
        world_origin_m=[0, 0, 0],
    )


def rig_sidecar(doc, root, rig=None):
    check(
        doc["format"] == "diy-d-rig/1" and doc["axes"] == "FLU" and doc["units"] == "m",
        "expected metre FLU rig sidecar",
    )
    if rig is None:
        rig = read(resource(root, doc["rig_path"]))
    origin = np.asarray(doc["world_origin_m"], dtype=float)
    check(origin.shape == (3,) and np.isfinite(origin).all(), "invalid world origin")
    frames = []
    for f in doc["observations"]:
        cid = f["camera_id"]
        cal = rig["cams"][cid]
        index = f["rig_index"]
        check(
            type(index) is int and 0 <= index < len(rig["frames"][cid]), "bad rig index"
        )
        t, rgb, ego = rig["frames"][cid][index]
        stamp = ns(f["timestamp_ns"])
        check(
            abs(t - (stamp - ns(doc["origin_ns"])) * 1e-9) < 1e-8,
            "rig/sidecar time mismatch",
        )
        ego = pose(ego).copy()
        ego[:3, 3] -= origin
        row = dict(
            f,
            rgb_path=rgb,
            T_we=ego,
            T_world_camera=ego @ pose(cal["T_ego_cam"]),
            K=K_edge(cal["K"], doc["pixel_center"]),
            image_width=cal["size"][0],
            image_height=cal["size"][1],
        )
        if f.get("lidar_path"):
            sensor = doc["lidars"][f["lidar_frame"]]
            check(
                sensor["frame_id"] == f["lidar_frame"] and sensor["units"] == "m",
                "lidar frame/unit mismatch",
            )
            row["T_world_lidar"] = ego @ pose(sensor["T_ego_lidar"])
        frames.append(row)
    views = []
    for v in doc["views"]:
        t = pose(v["T_world_camera"]).copy()
        t[:3, 3] -= origin
        views.append(dict(v, T_world_camera=t, K=K_edge(v["K"], doc["pixel_center"])))
    return dict(doc, frames=frames, views=views, input_profile=doc["format"])


def load(path, cutoff=None):
    doc = read(path)
    limit = ns(doc["observation_cutoff_ns"])
    if cutoff is not None:
        limit = min(limit, ns(cutoff))
    key = "observations" if "rig_path" in doc else "frames"
    doc[key] = [
        f
        for f in doc[key]
        if ns(f["timestamp_ns"]) <= limit
        and ns(f.get("epoch_ns", f["timestamp_ns"])) <= limit
    ]
    check(doc[key], "no observations at cutoff")
    scene = rig_sidecar(doc, path.parent) if "rig_path" in doc else legacy_b(doc)
    ids = [f["frame_id"] for f in scene["frames"]]
    check(len(ids) == len(set(ids)), "duplicate observation ID")
    check(scene["frames"] and scene["views"], "missing observations or target cameras")
    for v in scene["views"]:
        key = v["request_id"]
        check(
            isinstance(key, str)
            and key.isascii()
            and key.replace("-", "").replace("_", "").isalnum(),
            "unsafe view request ID",
        )
    check(
        len({v["request_id"] for v in scene["views"]}) == len(scene["views"]),
        "duplicate view request",
    )
    return scene
