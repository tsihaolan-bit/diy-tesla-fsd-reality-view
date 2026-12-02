"""Extract a continuous IntRoLab outdoor stereo clip with metric stereo VO."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
import sqlite3
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from PIL import Image

from .admission import build_recording, validate_recording
from .bag import _header_ns, _ros
from .capture_sequence import _index_hash
from .common import intrinsics, pose, require, write_json
from .isaac_bag import _edge
from .rig import FLU_FROM_RDF


URL = "https://github.com/introlab/rtabmap_ros/releases/download/0.23.13/stereo_outdoorA_bag.zip"
ARCHIVE_SHA = "051a368f897b3c539f44c7110e1f4856bec9ccbe2fe7b44ec8dafd7f6f8805a5"
MEMBER = "stereo_outdoorA_bag/stereo_outdoorA.db3"
ARCHIVE_BYTES = 663758550
SECOND = 1_000_000_000
LEFT, RIGHT = ("left", "right")


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _download(path):
    with urlopen(URL, timeout=25) as response, path.open("xb") as target:
        remaining = ARCHIVE_BYTES
        while block := response.read(min(1_048_576, remaining + 1)):
            remaining -= len(block)
            require(remaining >= 0, "Official outdoorA example exceeded its published size")
            target.write(block)
        require(remaining == 0, "Incomplete outdoorA archive")


def _window(db, store, offset, length):
    rows = defaultdict(dict)
    odometry = {}
    with sqlite3.connect(f"{db.as_uri()}?immutable=1&mode=ro", uri=True) as sql:
        start, = sql.execute("SELECT min(timestamp) FROM messages").fetchone()
        begin = start + offset * SECOND
        end = begin + length * SECOND
        names = {name: (key, kind) for key, name, kind, wire in sql.execute(
            "SELECT id,name,type,serialization_format FROM topics") if wire == "cdr"}
        for short in ("left/rgb", "right/rgb", "left/info", "right/info", "/tf"):
            topic = "/tf"
            if short != "/tf":
                side, modality = short.split("/")
                leaf = "camera_info_throttle" if modality == "info" else "image_raw_throttle/compressed"
                topic = f"/stereo_camera/{side}/{leaf}"
            ident, kind = names[topic]
            for (payload,) in sql.execute(
                    "SELECT data FROM messages WHERE topic_id=? AND timestamp BETWEEN ? AND ? ORDER BY timestamp,id",
                    (ident, begin - 200_000_000, end + 400_000_000)):
                m = store.deserialize_cdr(payload, kind)
                if short == "/tf":
                    for edge in m.transforms:
                        if (edge.header.frame_id, edge.child_frame_id) == ("az3_odom", "az3_base_link"):
                            t = _header_ns(edge)
                            if begin <= t < end:
                                odometry[t] = _edge(edge)[:3, 3]
                else:
                    t = _header_ns(m)
                    if begin <= t < end:
                        require(t not in rows[short], f"Duplicate {topic} exposure")
                        rows[short][t] = m
    shared = sorted(set.intersection(*(set(rows[key]) for key in ("left/rgb", "right/rgb", "left/info", "right/info"))))
    require(len(shared) >= 10 * length and shared[-1] - shared[0] >= (length - .25) * SECOND
            and max(np.diff(shared)) <= 85_000_000, "No continuous calibrated stereo interval")
    wheel_positions = np.asarray([odometry[t] for t in sorted(odometry)])
    require(len(wheel_positions) > length, "Too few independent wheel-motion records")
    return rows, shared, float(np.linalg.norm(np.diff(wheel_positions, axis=0), axis=1).sum())


def _camera_info(message):
    size = (message.width, message.height)
    require(size == (640, 480) and message.distortion_model == "plumb_bob", "Unsupported stereo calibration")
    k = intrinsics(np.reshape(message.k, (3, 3)), "integer")
    rectify = np.reshape(message.r, (3, 3))
    projection = np.reshape(message.p, (3, 4))
    return k, np.asarray(message.d), rectify, projection


def _rectified(cv, message, rectification):
    require(message.format.strip() == "bayer_bggr8; jpeg compressed", "Unexpected outdoorA Bayer transport")
    bayer = cv.imdecode(message.data, cv.IMREAD_GRAYSCALE)
    require(bayer is not None and bayer.shape == (480, 640), "Malformed stereo image")
    rgb = cv.cvtColor(bayer, cv.COLOR_BayerBGGR2RGB)
    return cv.remap(rgb, *rectification, cv.INTER_LINEAR)


def _stereo_depth(cv, left, right, k, baseline, matchers, *, min_support=8000):
    # Use left/right consistency plus positive disparity. Zero means unknown.
    gray_l, gray_r = (frame if frame.ndim == 2 else cv.cvtColor(frame, cv.COLOR_RGB2GRAY)
                      for frame in (left, right))
    d = matchers[0].compute(gray_l, gray_r).astype(np.float32) / 16
    backward = matchers[1].compute(gray_r, gray_l).astype(np.float32) / 16
    row, col = np.indices(d.shape)
    r_col = np.rint(col - d).astype(int)
    comparison = backward[row, np.clip(r_col, 0, d.shape[1] - 1)]
    valid = (d > 1.25) & (r_col >= 0) & (r_col < d.shape[1]) & (comparison < 0) & (np.abs(comparison + d) <= 1.5)
    depth = np.divide(k[0, 0] * baseline, d, out=np.zeros_like(d), where=valid)
    depth[(depth < .6) | (depth > 40)] = 0
    require(np.count_nonzero(depth) >= min_support, "Insufficient stable disparity for the stereo capture")
    return gray_l, depth


def _step(cv, previous, gray, k):
    prev_gray, prev_depth, world_from_prev = previous
    mask = ((prev_depth > 0) & (prev_depth < 35)).astype(np.uint8) * 255
    corners = cv.goodFeaturesToTrack(prev_gray, 1600, .008, 6, mask=mask)
    require(corners is not None and len(corners) >= 100, "Too few prior metric features")
    tracked, fs, _ = cv.calcOpticalFlowPyrLK(prev_gray, gray, corners, None)
    back, bs, _ = cv.calcOpticalFlowPyrLK(gray, prev_gray, tracked, None)
    src, dst, back = corners[:, 0], tracked[:, 0], back[:, 0]
    keep = (fs[:, 0] > 0) & (bs[:, 0] > 0) & (np.linalg.norm(src - back, axis=1) <= 1)
    src, dst = src[keep], dst[keep]
    ix = np.rint(src).astype(int)
    depth = prev_depth[ix[:, 1], ix[:, 0]]
    good = depth > 0
    pixels = np.column_stack((src[good], np.ones(good.sum())))
    xyz = (pixels @ np.linalg.inv(k).T) * depth[good, None]
    uv = dst[good].astype(float)
    require(len(uv) >= 80, "Too few consistent stereo tracks")
    ok, r, t, inliers = cv.solvePnPRansac(xyz, uv, k, None, iterationsCount=120,
                                        reprojectionError=2., confidence=.999, flags=cv.SOLVEPNP_EPNP)
    require(ok and inliers is not None and len(inliers) >= 50 and len(inliers) / len(uv) >= .35,
            "Stereo VO rejected a weak pose")
    selection = inliers[:, 0]
    r, t = cv.solvePnPRefineLM(xyz[selection], uv[selection], k, None, r, t)
    new_from_previous = np.eye(4)
    new_from_previous[:3, :3] = cv.Rodrigues(r)[0]
    new_from_previous[:3, 3] = t.ravel()
    require(np.linalg.norm(t) <= .8 and np.linalg.norm(r) <= .45, "Implausible stereo VO step")
    pred, _ = cv.projectPoints(xyz[selection], r, t, k, None)
    error = np.linalg.norm(pred[:, 0] - uv[selection], axis=1)
    return pose(world_from_prev @ np.linalg.inv(new_from_previous), "stereo VO camera-to-world"), {
        "tracks": len(uv), "inliers": len(selection), "median_reprojection_px": float(np.median(error)),
    }


def _assets(root, index, stamp, rgb, z, world_from_cam, k, evidence, inputs):
    ident = f"outdoor-a-{index:04d}"
    paths = (f"rgb/{ident}.png", f"depth/{ident}.npy", f"support/{ident}.png")
    Image.fromarray(rgb).save(root / paths[0], compress_level=1)
    np.save(root / paths[1], z, allow_pickle=False)
    Image.fromarray((z > 0).astype(np.uint8) * 255).save(root / paths[2], compress_level=1)
    return {
        "frame_id": ident, "camera_id": "front", "timestamp_ns": str(stamp), "depth_timestamp_ns": str(stamp),
        "rgb_path": paths[0], "depth_path": paths[1], "support_path": paths[2], "support_polarity": "white_observed",
        "depth_unit": "m", "depth_invalid_value": 0, "depth_registration": "rgb_aligned_optical_z", "lidar_path": None,
        "image_width": 640, "image_height": 480, "K": k.tolist(), "T_source_world_camera": world_from_cam.tolist(),
        "T_world_ego": (world_from_cam @ FLU_FROM_RDF.T).tolist(), "valid_depth_pixels": int((z > 0).sum()),
        "stereo_vo": evidence, "stereo_jpeg_sha256": [hashlib.sha256(m.data.tobytes()).hexdigest() for m in inputs],
        "source_bytes": [int(m.data.nbytes) for m in inputs],
    }


def _process(cv, streams, shared, package):
    cv.setNumThreads(1)
    cv.setRNGSeed(654)
    matrices = {}
    rect_maps = {}
    for side in (LEFT, RIGHT):
        values = matrices[side] = _camera_info(streams[f"{side}/info"][shared[0]])
        rect_maps[side] = cv.initUndistortRectifyMap(*values, (640, 480), cv.CV_32FC1)
    k = intrinsics(matrices[LEFT][-1][:, :3], "integer")
    right_p = matrices[RIGHT][-1]
    require(np.allclose(k, right_p[:, :3]) and np.allclose(matrices[LEFT][-1][:, 3], 0),
            "Outdoor stereo P matrices disagree")
    baseline = float(-right_p[0, 3] / k[0, 0])
    require(.09 < baseline < .17, "Invalid stereo metric baseline")
    settings = {"numDisparities": 96, "blockSize": 5, "P1": 200, "P2": 800, "uniquenessRatio": 9,
                "speckleWindowSize": 45, "speckleRange": 2, "disp12MaxDiff": 1}
    matchers = [cv.StereoSGBM_create(minDisparity=minimum, **settings) for minimum in (0, -96)]
    frames = {"observed": [], "evaluation": []}
    for role in frames:
        for kind in ("rgb", "depth", "support"):
            (package / role / kind).mkdir(parents=True)
    previous = None
    for index, stamp in enumerate(shared[::2]):
        role = "evaluation" if index % 5 == 4 else "observed"
        for side in (LEFT, RIGHT):
            current = _camera_info(streams[f"{side}/info"][stamp])
            require(all(np.array_equal(a, b) for a, b in zip(current, matrices[side])), "Stereo calibration changed")
        inputs = [streams[f"{side}/rgb"][stamp] for side in (LEFT, RIGHT)]
        images = [_rectified(cv, sample, rect_maps[side]) for side, sample in zip((LEFT, RIGHT), inputs)]
        try:
            gray, depth = _stereo_depth(cv, *images, k, baseline, matchers)
            camera, info = (_step(cv, previous, gray, k) if previous is not None
                            else (FLU_FROM_RDF.astype(float), {"anchor": "first mapping camera"}))
        except ValueError as exc:
            raise ValueError(f"Frame {index} at {stamp}: {exc}") from exc
        if role == "observed":
            previous = gray, depth, camera
        frames[role].append(_assets(package / role, index, stamp, images[0], depth, camera, k, info, inputs))
    return frames, baseline, matrices


def _publish(package, frames, baseline, matrices, source):
    snapshot = "rtabmap-outdoor-a"
    capture = {"schema_version": "1.0", "source": "public_dataset", "scene_id": snapshot, "snapshot_id": snapshot,
               "capture_provenance": {"acquisition": "public_dataset", "container": "rosbag2_sqlite3", "nature": "real"},
               "map_frame": "stereo_first_camera_local_flu", "clock_domain": "outdoorA_ros_header_ns",
               "units": "m", "pixel_center": "integer", "replay_grouping": "individual"}
    calibration = {"schema_version": "1.0", "input_profile": "diy", "provenance": "dataset_calibration",
                   "world_frame": capture["map_frame"], "world_axes": "flu", "camera_order": ["front"],
                   "cameras": {"front": {"calibration_id": "rtabmap-outdoor-rect-left", "orientation": "front",
                                         "T_ego_cam": FLU_FROM_RDF.tolist()}}}
    indexes = {}
    for role, rows in frames.items():
        directory = package / role
        document = {**capture, "frames": rows, "observation_cutoff_ns": rows[-1]["timestamp_ns"]}
        if role == "observed":
            first = rows[0]
            document["replay_duration_ns"] = str(int(rows[-1]["timestamp_ns"]) - int(first["timestamp_ns"]))
            document["view_requests"] = [{"request_id": "recorded_front", "view_type": "follow",
                  "snapshot_id": snapshot, "K": first["K"], "image_width": 640, "image_height": 480,
                  "T_world_camera": first["T_source_world_camera"]}]
            filename = "capture.json"
        else:
            filename = "reference.json"
            document["purpose"] = "evaluation_only"
        write_json(directory / filename, document)
        write_json(directory / "calibration.json", calibration)
        write_json(directory / "stereo_calibration.json", {
            side: dict(zip(("K", "D", "R", "P"), (item.tolist() for item in value))) for side, value in matrices.items()})
        write_json(directory / "source.json", {**source, "role": role})
        indexes[role] = _index_hash(directory)
    rig = package / "rig"
    build_recording(package / "observed/capture.json", package / "observed/calibration.json", rig, mode="diagnostic")
    merged = sorted(frames["observed"] + frames["evaluation"], key=lambda f: int(f["timestamp_ns"]))
    xyz = np.asarray([f["T_source_world_camera"] for f in frames["observed"]])[:, :3, 3]
    reprojection = [f["stereo_vo"]["median_reprojection_px"] for f in merged if "inliers" in f["stereo_vo"]]
    result = {"source": source, "stereo_baseline_m": baseline, "observed_frames": len(frames["observed"]),
              "evaluation_frames": len(frames["evaluation"]), "span_ns": str(int(merged[-1]["timestamp_ns"])
                                                                          - int(merged[0]["timestamp_ns"])),
              "max_gap_ns": str(max(np.diff([int(f["timestamp_ns"]) for f in merged]))),
              "payload_bytes": sum(sum(f["source_bytes"]) for f in merged),
              "support_range": [min(f["valid_depth_pixels"] for f in merged), max(f["valid_depth_pixels"] for f in merged)],
              "stereo_vo_path_m": float(np.linalg.norm(np.diff(xyz, axis=0), axis=1).sum()),
              "min_pnp_inliers": min(f["stereo_vo"]["inliers"] for f in merged if "inliers" in f["stereo_vo"]),
              "median_pnp_reprojection_px": float(np.median(reprojection)),
              "max_pnp_median_reprojection_px": max(reprojection), "indexes": indexes,
              "rig_index_sha256": _index_hash(rig), "rig": validate_recording(rig)}
    write_json(package / "outdoor.json", result)
    return result


def prepare(output, archive=None, offset_s=172, duration_s=15):
    import cv2 as cv

    output = Path(output).resolve()
    require(not output.exists() and 10 <= duration_s <= 30 and 1 <= offset_s <= 195,
            "Choose a new directory and a bounded outdoor sample")
    output.parent.mkdir(parents=True, exist_ok=True)
    _, _, _, store = _ros()
    with TemporaryDirectory(prefix=".outdoor-", dir=output.parent) as tmp:
        root = Path(tmp)
        if archive is None:
            archive = root / "stereo_outdoorA_bag.zip"
            _download(archive)
        require(_sha(archive) == ARCHIVE_SHA, "Unexpected official outdoorA ZIP SHA-256")
        db = root / "stereo_outdoorA.db3"
        with ZipFile(archive) as az, az.open(MEMBER) as source, db.open("xb") as target:
            copyfileobj(source, target, 1_048_576)
        streams, shared, wheel = _window(db, store, offset_s, duration_s)
        package = root / "bundle"
        frames, baseline, matrices = _process(cv, streams, shared, package)
        source = {"source_url": URL, "archive_sha256": ARCHIVE_SHA, "archive_bytes": ARCHIVE_BYTES,
                  "source_scene": "outdoor_mobile_robot", "offset_s": offset_s, "duration_s": duration_s,
                  "media_terms": "official RTAB-Map ROS example for local replay; no separate archive media license",
                  "sensor": "calibrated 640x480 Bayer stereo; same hardware header on both images and CameraInfo",
                  "native_matched_pairs": len(shared), "selected_stride": 2,
                  "native_depth": False, "native_lidar": False,
                  "depth_source": "left-right filtered stereo disparity; focal length times known baseline over disparity",
                  "pose_source": "metric stereo VO in first left optical camera's local FLU; no odometry frame alias assumed",
                  "wheel_motion_crosscheck_m": wheel,
                  "wheel_motion_basis": "az3_odom to az3_base_link only; no TF link to camera tree",
                  "holdout": "every fifth selected pair excluded from map pose state; pose derived from last prior mapping sample",
                  "opencv_cpu_version": cv.__version__}
        result = _publish(package, frames, baseline, matrices, source)
        package.rename(output)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--offset-s", type=int, default=172)
    p.add_argument("--duration-s", type=int, default=15)
    try:
        print(json.dumps(prepare(**vars(p.parse_args()))))
    except (ValueError, OSError, sqlite3.Error) as exc:
        p.exit(1, f"Outdoor stereo failed: {exc}\n")
