"""Snapshot provenance and image exchange. All poses act on column vectors."""

import hashlib
import shutil

import numpy as np

from rv.geom import inv_T
from .inputs import check, pose, read, resource, write


def calibration_context(scene, root, front):
    local_shift = np.eye(4)
    local_shift[:3, 3] = scene["world_origin_m"]
    restore = local_shift.copy()
    if (root / "snapshot.json").is_file() and scene["input_profile"] == "diy-d-rig/1":
        b = read(root / "snapshot.json")
        check(
            (b["scene_id"], b["snapshot_id"], b["observation_clock_domain"])
            == (scene["scene_id"], scene["snapshot_id"], scene["clock_domain"]),
            "mixed rig and snapshot",
        )
        declared_mapping = scene.get("capture_world_mapping")
        if declared_mapping:
            check(
                all(
                    declared_mapping[k] == b[k]
                    for k in (
                        "source_world_frame",
                        "T_flu_source_world",
                        "translation_origin_m",
                    )
                ),
                "conflicting source-world mapping",
            )
        origin = np.eye(4)
        origin[:3, 3] = b["translation_origin_m"]
        restore = inv_T(pose(b["T_flu_source_world"])) @ origin @ local_shift
        source_poses = {r["frame_id"]: r["T_source_world_ego"] for r in b["frames"]}
        for f in scene["frames"]:
            check(
                np.allclose(
                    restore @ f["T_we"],
                    pose(source_poses[f["frame_id"]]),
                    atol=1e-6,
                    rtol=0,
                ),
                "source-world and rig pose disagree",
            )
    elif scene["input_profile"] == "B-v0.1-optical":
        from .inputs import FLU_FROM_OPTICAL

        restore = inv_T(FLU_FROM_OPTICAL)
    directions = {}
    if scene.get("rig_path"):
        rig = read(resource(root, scene["rig_path"]))
        for cid, cal in rig["cams"].items():
            forward = pose(cal["T_ego_cam"])[:3, 2]
            labels = (
                ["front", "left", "up"]
                if forward[np.argmax(abs(forward))] >= 0
                else ["rear", "right", "down"]
            )
            directions[cid] = labels[np.argmax(abs(forward))]
    else:
        directions = {f["camera_id"]: "front" for f in scene["frames"]}
    if scene.get("camera_identity"):
        for cid, identity in scene["camera_identity"].items():
            if identity["available"]:
                expected = pose(rig["cams"][cid]["T_ego_cam"])[:3, 2]
                check(
                    np.allclose(
                        expected, identity["optical_forward_in_ego"], atol=1e-6
                    ),
                    "camera direction disagrees with extrinsic",
                )
            directions[cid] = identity["orientation"]
        declared = scene.get("primary_camera_id")
        if front is None and directions.get(declared) == "front":
            front = declared
    candidates = [k for k, v in directions.items() if v == "front"]
    if front is None:
        check(
            len(candidates) <= 1,
            "multiple front-facing cameras: specify --front-camera",
        )
        front = next(iter(candidates), None)
    else:
        # The caller may name the expected front stream in an entirely side-only recording.
        directions.setdefault(front, "front")
        check(
            directions.get(front) == "front",
            "selected front camera is missing or not front-facing",
        )
    return dict(
        front_camera_id=front,
        camera_directions=directions,
        rig_translation_subtracted_m=scene["world_origin_m"],
        T_source_world_local=restore.tolist(),
    )


def originals(folder, root, batch, context, prefix="originals/c"):
    available = {f["camera_id"]: f for f, _, _ in batch}
    check(len(available) == len(batch), "duplicate camera exposure in one sync group")
    items = []
    for i, (cid, direction) in enumerate(context["camera_directions"].items()):
        row = dict(
            camera_id=cid,
            direction=direction,
            available=cid in available,
            path=None,
            frame_id=None,
            timestamp_ns=None,
        )
        if cid in available:
            f = available[cid]
            src = resource(root, f["rgb_path"])
            name = f"{prefix}{i:02d}{src.suffix.lower()}"
            dst = folder / name
            dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(src, dst)
            row.update(
                path=name,
                frame_id=f["frame_id"],
                timestamp_ns=str(f["timestamp_ns"]),
                sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),
                T_world_camera=f["T_world_camera"].tolist(),
                T_we=f["T_we"].tolist(),
            )
        items.append(row)
    return items


def c_frame(dest, cam, meta, seq, t):
    # C v1 projects integer pixel centres. D's source.json and raster use edge coordinates.
    k = cam["K"].copy()
    k[:2, 2] -= 0.5
    write(
        dest / "frame.json",
        dict(
            scene_id=meta["scene_id"],
            snapshot_id=meta["snapshot_id"],
            clock_domain=meta["clock_domain"],
            frame_id=cam["request_id"] + "@" + meta["snapshot_id"],
            sequence=seq,
            t=t,
            observed_until_ns=meta["observed_until_ns"],
            observation_cutoff_ns=meta["observation_cutoff_ns"],
            source_frame_ids=[f["frame_id"] for f in meta["source_frames"]],
            confirmation="historical",
            rgb_kind="geometry_reconstruction",
            depth_units="m",
            f_enhancer="off",
            rgb_path="rgb.png",
            depth_path="depth.npy",
            support_path="support.png",
            dynamic_path="dynamic.png",
            dynamic_undetermined_path="undetermined.png",
            K=k.tolist(),
            T_cw=inv_T(cam["T_world_camera"]).tolist(),
            pixel_center="integer",
            time_mapping=dict(
                clock_domain=meta["clock_domain"],
                at_origin_ns=meta["origin_ns"],
                t_origin_s=0,
                ns_per_second="1000000000",
            ),
        ),
    )
