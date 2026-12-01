"""Group exposures by the upstream rig synchronizer; preserve unmatched observations as singletons."""

import hashlib
from rv.sources import load_rig
from .inputs import check, ns, pose, read, resource


def published_groups(scene, root, require_sync, limit):
    path = resource(root, scene["sync_index_path"])
    index = read(path)
    for key in ("scene_id", "snapshot_id", "input_sha256"):
        check(index[key] == scene[key], "mixed B sync index: " + key)
    check(
        index["schema_version"] == "2.0"
        and index["observation_clock_domain"] == scene["clock_domain"],
        "unsupported B sync version or clock",
    )
    tolerance = ns(index["tolerance_ns"])
    captures = read(root / "snapshot.json")
    clocks = {r["frame_id"]: r["sensor_timestamps_ns"] for r in captures["frames"]}

    by_id = {f["frame_id"]: f for f in scene["frames"]}
    used = set()
    count = 0
    for group in index["groups"]:
        clock = ns(group["available_at_ns"])
        if clock > limit:
            continue
        members = group["members"]
        check(
            set(members) == set(index["required_camera_ids"]) and len(members) > 1,
            "incomplete B sync group",
        )
        available = max(
            ns(value)
            for item in members.values()
            for value in clocks[item["frame_id"]].values()
        )
        check(clock == available, "B group availability disagrees with sensor clock")
        primary = ns(members[index["primary_camera_id"]]["timestamp_ns"])
        for cid, item in members.items():
            fid = item["frame_id"]
            check(
                fid in by_id and fid not in used, "unknown or duplicate B sync exposure"
            )
            f = by_id[fid]
            stamp = ns(item["timestamp_ns"])
            check(
                cid == f["camera_id"]
                and item["rig_index"] == f["rig_index"]
                and stamp == ns(f["timestamp_ns"]),
                "B sync member disagrees with rig",
            )
            check(
                stamp <= clock
                and stamp - primary == ns(item["skew_ns"])
                and abs(stamp - primary) < tolerance,
                "invalid B sync member time",
            )
            f["epoch_ns"] = str(clock)
            used.add(fid)
        count += 1
    check(
        count or not require_sync,
        "no synchronized multicamera group at "
        + str(tolerance / 1e6).rstrip("0").rstrip(".")
        + " ms",
    )
    return dict(
        method="B.sync_groups/2",
        index_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        input_sha256=index["input_sha256"],
        tolerance_ns=str(tolerance),
        matched=count,
        unmatched=len(by_id) - len(used),
        master=index["primary_camera_id"],
    )


def align(scene, root, front, require_sync, limit):
    if scene.get("sync_index_path"):
        return published_groups(scene, root, require_sync, limit)
    check(
        scene.get("rig_path") == "rig.json", "sync mode requires the original rig.json"
    )
    rig = read(root / "rig.json")
    names = list(rig["cams"])
    if front in names:
        names.remove(front)
        names.insert(0, front)
    raw = load_rig(root, cams=names, tol=0.020)
    frames = {(f["camera_id"], f["rig_index"]): f for f in scene["frames"]}
    used = set()
    matches = []
    for _, row in raw.master:
        keys = [(c, row[c]) for c in names]
        if not all(key in frames for key in keys):
            continue
        ids = tuple(frames[key]["frame_id"] for key in keys)
        check(
            not used.intersection(ids), "ambiguous repeated exposure across sync groups"
        )
        if len(ids) > 1:
            matches.append(ids)
            used.update(ids)
            stamp = max(ns(frames[key]["timestamp_ns"]) for key in keys)
            for key in keys:
                frames[key]["epoch_ns"] = str(stamp)
    check(matches or not require_sync, "no synchronized multicamera group at 20 ms")
    return dict(
        method="rv.sources.load_rig",
        tolerance_ns="20000000",
        matched=len(matches),
        unmatched=len(frames) - len(used),
        master=names[0],
    )


def lidar_samples(scene, root):
    # Canonical B payload contains the extrinsic at the LiDAR exposure, even if the
    # legacy observations bridge omitted a scan acquired between two ego poses.
    records = read(root / "lidar.json")
    check(
        records["scene_id"] == scene["scene_id"]
        and records["snapshot_id"] == scene["snapshot_id"],
        "mixed LiDAR sidecar",
    )
    by_id = {f["frame_id"]: f for f in scene["frames"]}
    for row in records["frames"]:
        f = by_id.get(row["frame_id"])
        if f is None:
            continue
        check(
            row["unit"] == "m" and row["axes"] == "flu",
            "expected canonical metric FLU scan",
        )
        f.update(
            lidar_frame=row["sensor_id"],
            lidar_fields=row["fields"],
            lidar_path=row["path"],
            lidar_timestamp_ns=row["timestamp_ns"],
            T_world_lidar=pose(row["T_local_world_lidar"]),
        )
