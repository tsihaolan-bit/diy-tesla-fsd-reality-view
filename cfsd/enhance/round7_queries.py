"""G-side query construction using only B's observed partition and pose-only manifest."""

import itertools

import numpy as np

from .d_export import digest
from .frames import read_json
from .round6_split import ready

TARGETS = "6ae0860530f92bd9ed9688ae8159c70de25e90cd256b9a91361c55d27e57c8c8"
SHARED = tuple(range(5, 46, 5))


def additional_queries(doc, poses):
    import hashlib

    from cfsd.sensors import kitti_clip as kitti

    if (
        digest(poses)
        != "1004a9531fc9887d1180b54076239320d65b6fe846e09590fe18432e0590230b"
    ):
        raise ValueError("unknown D pose requests")
    clocks = {}
    for sensor in ("image_03", "velodyne_points"):
        raw = kitti._fetch(f"{kitti.DRIVE}/{sensor}/timestamps.txt", 100000)
        if (
            hashlib.sha256(raw).hexdigest()
            != doc["source"]["original_metadata_sha256"][sensor]
        ):
            raise ValueError("unrecognized KITTI clock")
        clocks[sensor] = kitti._clock(raw)
    req = {q["id"]: q for q in read_json(poses)}
    result = []
    K = doc["cam03"]["K"]
    for i in range(4, 50, 5):
        cam = "CAM02" if i == 49 else "CAM03"
        q = req[f"{cam}-{i:04d}"]
        pose = np.array(q["T_world_camera"])
        if cam == "CAM02":
            pose = pose @ np.linalg.inv(doc["T_cam03_cam02"])
        else:
            assert int(q["timestamp_ns"]) == clocks["image_03"][i]
        edge = np.array(K)
        edge[:2, 2] += 0.5
        np.testing.assert_allclose(q["K_edge"], edge, rtol=0, atol=1e-9)
        result.append(
            {
                "frame_id": f"cam03-{i:04d}",
                "source_index": i,
                "camera_id": "CAM03",
                "trajectory": "measured",
                "timestamp_ns": str(clocks["image_03"][i]),
                "depth_timestamp_ns": str(clocks["velodyne_points"][i]),
                "T_source_world_camera": pose.tolist(),
                "K": K,
                "image_width": q["size"][0],
                "image_height": q["size"][1],
            }
        )
    return result


def allowed_pairs(root, targets, method, d_queries=None):
    if digest(targets / "SHA256SUMS") != TARGETS:
        raise ValueError("wrong B target package")
    doc = read_json(targets / "targets.json")
    if doc["purpose"] != "condition_poses_only":
        raise ValueError("expected pose-only input")
    capture = read_json(root / "observed/capture.json")
    rows = {s["frame_id"]: s for s in capture["frames"]}
    real = []
    for q in doc["frames"]:
        if not q["both_exposures_inside_shared_window"]:
            continue
        s = rows[q["left_frame_id"]]
        i = q["source_index"]
        real.append(
            dict(
                q,
                frame_id=f"cam03-{i:04d}",
                depth_timestamp_ns=s["depth_timestamp_ns"],
                trajectory="measured",
            )
        )
    if len(real) != 39:
        raise ValueError("unexpected number of in-window measured queries")
    if d_queries:
        extra = additional_queries(doc, d_queries)
        targets = (
            extra[:9]
            if method == "anyview"
            else sorted(real + extra, key=lambda q: q["source_index"])
        )
    elif method == "anyview":
        targets = [q for q in real if q["source_index"] in SHARED]
    else:
        targets = list(real)
        for left, right in itertools.pairwise(real):
            if (
                right["source_index"] - left["source_index"] == 1
                and right["source_index"] != 48
            ):
                continue
            A, B = (np.array(q["T_source_world_camera"]) for q in (left, right))
            # Polar factor of the rotation midpoint is the shortest-arc midpoint here.
            u, _, vh = np.linalg.svd(A[:3, :3] + B[:3, :3])
            pose = np.eye(4)
            pose[:3, :3] = u @ vh
            if np.linalg.det(pose[:3, :3]) < 0:
                raise ValueError("ambiguous rotation midpoint")
            pose[:3, 3] = (A[:3, 3] + B[:3, 3]) / 2
            stamp = (int(left["timestamp_ns"]) + int(right["timestamp_ns"])) // 2
            targets.append(
                dict(
                    left,
                    frame_id=f"plan-{left['source_index']:04d}-{right['source_index']:04d}",
                    source_index=None,
                    timestamp_ns=str(stamp),
                    depth_timestamp_ns=str(stamp),
                    T_source_world_camera=pose.tolist(),
                    trajectory="planned",
                )
            )
        targets.sort(key=lambda q: int(q["timestamp_ns"]))
        if len(targets) != 49:
            raise ValueError("39 measured and 10 planned required")
    pairs = []
    for q in targets:
        limit = min(int(q[k]) for k in ("timestamp_ns", "depth_timestamp_ns"))
        s = max((r for r in rows.values() if ready(r) <= limit), key=ready)
        pairs.append((s, q))
    return pairs
