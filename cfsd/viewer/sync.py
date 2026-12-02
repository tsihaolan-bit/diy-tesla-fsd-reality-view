"""Join a normalized sensor index and bounded geometry by observation cutoff."""


def synchronized_replay(capture, snapshots, groups, media, root, ns, live_cutoff=None):
    scene_id, domain = capture["identity"]
    exposures = {key: frame for key, frame in capture["frames"].items()
                 if live_cutoff is None or int(frame["rgb_ns"]) <= live_cutoff}
    buckets = {}
    assigned = set()
    exact = {}
    for frame_id, frame in exposures.items():
        same_time = exact.setdefault(int(frame["rgb_ns"]), {})
        if frame["camera_id"] in same_time:
            raise ValueError("B camera has more than one exposure at the same instant")
        same_time[frame["camera_id"]] = frame_id

    def add(cutoff, frame_ids):
        members = buckets.setdefault(cutoff, {})
        for frame_id in frame_ids:
            camera = exposures[frame_id]["camera_id"]
            if camera in members or frame_id in assigned:
                raise ValueError("Duplicate B exposure in synchronized replay")
            members[camera] = frame_id
            assigned.add(frame_id)

    if groups is not None:
        if (groups["scene_id"], groups["observation_clock_domain"], groups.get("input_sha256"),
                groups.get("snapshot_id")) != (scene_id, domain, capture["input_sha256"], capture["snapshot_id"]):
            raise ValueError("B synchronization index belongs to another recording")
        for group in groups["groups"]:
            cutoff = int(ns(group["available_at_ns"]))
            if live_cutoff is not None and cutoff > live_cutoff:
                continue
            member_ids = []
            for camera, item in group["members"].items():
                frame = exposures[item["frame_id"]]
                if (frame["camera_id"] != camera or frame["rgb_ns"] != ns(item["timestamp_ns"])
                        or frame["rig_index"] != item["rig_index"] or int(frame["rgb_ns"]) > cutoff):
                    raise ValueError("B synchronization group does not match its exposures")
                member_ids.append(item["frame_id"])
            add(cutoff, member_ids)
    for frame_id, frame in exposures.items():
        if frame_id not in assigned:
            add(int(frame["rgb_ns"]), [frame_id])
    if live_cutoff is not None:
        for timestamp, members in exact.items():
            buckets.setdefault(timestamp, dict(members))

    # A published D cutoff is eligible only after its own observation boundary.
    geometry = {}
    for item in snapshots:
        cutoff = item["cutoff"]
        if cutoff["clock_domain"] != domain or int(item["observed"]["ns"]) > int(cutoff["ns"]):
            raise ValueError("D geometry cannot be joined to the B observation clock")
        timestamp = int(cutoff["ns"])
        if timestamp in geometry:
            raise ValueError("D published more than one geometry for a replay cutoff")
        geometry[timestamp] = item["snapshot_id"]
        # A first chunk can precede its full camera group. Exact exposures are
        # already available at that cutoff, while later group members are not.
        members = buckets.setdefault(timestamp, dict(exact.get(timestamp, {})))
        # A registered RGB-D cutoff can be slightly later than the RGB
        # exposure. Use only the originals D explicitly bound to this snapshot.
        for photo in item.get("cameras", []):
            frame = exposures.get(photo["frame_id"])
            if (frame and frame["camera_id"] == photo["camera_id"] and
                    frame["rgb_ns"] == photo["captured"]["ns"] and int(frame["rgb_ns"]) <= timestamp):
                members.setdefault(frame["camera_id"], photo["frame_id"])

    originals = {}
    for frame_id, frame in exposures.items():
        descriptor = media(root, {"path": frame["file"]})
        originals[frame_id] = {
            "camera_id": frame["camera_id"], "frame_id": frame_id,
            "captured_at_ns": frame["rgb_ns"], "media": descriptor,
        }
    recent = None
    ticks = []
    for cutoff, members in sorted(buckets.items()):
        recent = geometry.get(cutoff, recent)
        ticks.append({"cutoff_ns": str(cutoff), "originals": members, "geometry_id": recent})

    return {
        "schema_version": "1.0", "clock_domain": domain, "recording_id": capture["snapshot_id"],
        "input_sha256": capture["input_sha256"], "source": capture["source"],
        "recording": capture["recording"], "clock_mapping": capture["clock_mapping"],
        "time_origin_ns": capture["time_origin_ns"], "grouped": groups is not None,
        "cameras": list(capture["cameras"].values()), "primary_camera_id": capture["primary_camera_id"],
        "originals": originals, "ticks": ticks,
    }
