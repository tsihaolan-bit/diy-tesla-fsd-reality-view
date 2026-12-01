"""Group exposures by the upstream rig synchronizer; preserve unmatched observations as singletons."""

from rv.sources import load_rig
from .inputs import check, ns, pose, read


def align(scene, root, front, require_sync):
    check(
        scene.get("rig_path") == "rig.json", "sync mode requires the original rig.json"
    )
    rig = read(root / "rig.json")
    names = list(rig["cams"])
    if front is not None:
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
