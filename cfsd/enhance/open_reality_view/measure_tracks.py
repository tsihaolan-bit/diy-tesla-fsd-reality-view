"""Estimate visible vehicle boxes from image tracks and measured KITTI depth, frame by frame."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


def measured_box(mask, depth, intrinsic, world_from_camera, timestamp, prior):
    """Bound the supported surface in world FLU; leave undersupported or ambiguous surfaces out."""
    mask = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    yy, xx = np.nonzero(mask & (depth > 1) & (depth < 50))
    if len(xx) < 60:
        return None
    zz = depth[yy, xx]
    # At depth discontinuities a mask can also include distant returns. Use the nearest dense mode.
    hist, edges = np.histogram(zz, bins=np.arange(0, 51, 0.5))
    counts = np.convolve(hist, [1, 1, 1], mode="same")
    supported = np.flatnonzero((counts >= 0.55 * counts.max()) & (counts >= 0.12 * len(zz)))
    if not supported.size:
        return None
    surface_range = edges[supported[0]] + 0.25
    keep = np.abs(zz - surface_range) < 2.5
    if keep.sum() < max(50, 0.45 * len(zz)):
        return None
    camera = np.column_stack(((xx[keep] - intrinsic[0, 2]) / intrinsic[0, 0],
                              (yy[keep] - intrinsic[1, 2]) / intrinsic[1, 1],
                              np.ones(keep.sum()))) * zz[keep, None]
    world = camera @ world_from_camera[:3, :3].T + world_from_camera[:3, 3]
    _, axes = np.linalg.eigh(np.cov(world[:, :2], rowvar=False))
    angle = np.arctan2(axes[1, -1], axes[0, -1])
    if prior is not None:
        # PCA axes have sign ambiguity. Keep the observed longitudinal axis continuous across exposures.
        delta = (angle - prior["yaw"] + np.pi / 2) % np.pi - np.pi / 2
        if abs(delta) > np.deg2rad(35):
            return None
        angle = prior["yaw"] + delta * 0.2
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
    oriented = world @ rotation
    lo, hi = np.percentile(oriented, [2, 98], axis=0)
    size = hi - lo
    if not (1.5 < size[0] < 9 and 0.5 < size[1] < 3.8 and 0.6 < size[2] < 4):
        return None
    center = rotation @ ((lo + hi) * 0.5)
    if prior is not None:
        dt = (timestamp - int(prior["timestamp_ns"])) / 1e9
        if np.linalg.norm(center - prior["center_m"]) > 1.0 + 23 * dt:
            return None
    return center, size, float(angle), int(keep.sum())


def tracked_surface(previous, gray, mask, depth, intrinsic, pose):
    """Compare persistent on-car image features with their predicted stationary projections."""
    xy, world = previous["xy"], previous["world"]
    if len(xy) < 7:
        return None
    current, good, _ = cv2.calcOpticalFlowPyrLK(previous["gray"], gray, xy, None)
    back, rev, _ = cv2.calcOpticalFlowPyrLK(gray, previous["gray"], current, None)
    x, y = np.rint(current).astype(int).T
    inside = (x >= 0) & (x < gray.shape[1]) & (y >= 0) & (y < gray.shape[0])
    x, y = np.clip(x, 0, gray.shape[1] - 1), np.clip(y, 0, gray.shape[0] - 1)
    valid = (good.ravel() != 0) & (rev.ravel() != 0) & inside & (mask[y, x] != 0)
    valid &= (np.linalg.norm(back - xy, axis=1) < 1.0) & (depth[y, x] > 1)
    if valid.sum() < 7:
        return None
    current, world = current[valid], world[valid]
    projected = (world - pose[:3, 3]) @ pose[:3, :3] @ intrinsic.T
    error = current - projected[:, :2] / projected[:, 2:]
    if np.median(np.linalg.norm(error, axis=1)) < 2.0:
        return np.zeros(3), "stationary", len(current)
    rays = np.column_stack((current, np.ones(len(current)))) @ np.linalg.inv(intrinsic).T
    camera_xyz = rays * depth[y[valid], x[valid], None]
    measured = camera_xyz @ pose[:3, :3].T + pose[:3, 3]
    delta = np.median(measured - world, axis=0)
    scatter = np.linalg.norm(measured - world - delta, axis=1)
    # Reject inconsistent depth changes and mixed image motion at occlusions.
    image_scatter = np.median(np.linalg.norm(error - np.median(error, axis=0), axis=1))
    if np.median(scatter) > 0.35 or image_scatter > 1.5 or np.linalg.norm(delta[:2]) < 0.15:
        return None
    return delta, "displaced", len(current)


def surface_features(gray, mask, depth, intrinsic, pose, center, size, yaw):
    footprint = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8))
    footprint[(depth <= 1) | (depth >= 50)] = 0
    corners = cv2.goodFeaturesToTrack(gray, 100, 0.01, 3, mask=footprint)
    if corners is None:
        return dict(gray=gray, xy=np.empty((0, 2)), world=np.empty((0, 3)))
    xy = corners.reshape(-1, 2)
    x, y = np.rint(xy).astype(int).T
    rays = np.column_stack((xy, np.ones(len(xy)))) @ np.linalg.inv(intrinsic).T
    camera_xyz = rays * depth[y, x, None]
    world = camera_xyz @ pose[:3, :3].T + pose[:3, 3]
    c, s = np.cos(yaw), np.sin(yaw)
    local = (world - center) @ np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
    ok = (np.abs(local) < 0.5 * size + 0.2).all(axis=1)
    return dict(gray=gray, xy=xy[ok], world=world[ok])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads((args.input / "capture.json").read_text())
    if data["dataset"] != "2011_09_26_drive_0009_sync":
        raise ValueError("Wrong KITTI drive")
    camera = "image_02"
    k = np.array(data["calibration"][camera]["K"])
    depths = np.load(args.input / "cache/v3_kitti-0009-multisensor_S_768/image_02.depth.npy", mmap_mode="r")
    model = YOLO(str(args.weights))
    last = {}
    features = {}
    segments = {}
    accepted = []
    cv2.setNumThreads(1)
    for i, row in enumerate(data["frames"]):
        obs = row["cameras"][camera]
        timestamp = int(obs["timestamp_ns"])
        track = model.track(str(args.input / obs["image"]), device="cpu", imgsz=960, retina_masks=True,
                            tracker="bytetrack.yaml", classes=[2, 5, 7], conf=0.30, persist=True, verbose=False)[0]
        if track.masks is None or track.boxes.id is None:
            continue
        gray = cv2.cvtColor(track.orig_img, cv2.COLOR_BGR2GRAY)
        pose = np.array(obs["T_world_camera"])
        for box, mask, identity in zip(track.boxes, track.masks.data, track.boxes.id.int().tolist()):
            prior = last.get(identity)
            if prior is None or i - prior["frame"] > 2:
                # Never extrapolate a missing track. ByteTrack can legitimately recover the same ID later.
                prior = None
            mask = mask.cpu().numpy().astype(np.uint8)
            measured = measured_box(mask, depths[i], k, pose, timestamp, prior)
            if measured is None:
                continue
            center, size, yaw, count = measured
            previous = features.get(identity)
            features[identity] = dict(frame=i, **surface_features(gray, mask, depths[i], k, pose, center, size, yaw))
            evidence, support = "first_observation", 0
            if identity in last:
                if previous is None or previous["frame"] != i - 1 or last[identity]["frame"] != i - 1:
                    segments[identity] = segments.get(identity, 0) + 1
                    evidence = "new_segment"
                else:
                    step = tracked_surface(previous, gray, mask, depths[i], k, pose)
                    if step is None:
                        continue
                    delta, evidence, support = step
                    anchor = np.array(last[identity]["center_m"]) + delta
                    if np.linalg.norm(anchor - center) > max(1.0, 0.5 * size[0]):
                        continue
                    center, size, yaw = anchor, np.array(last[identity]["size_m"]), last[identity]["yaw"]
            record = dict(frame=i, motion_evidence=evidence, feature_pairs=support,
                          timestamp_ns=str(timestamp), track_id=identity, segment=segments.get(identity, 0),
                          category={2: "REGULAR_VEHICLE", 5: "BUS", 7: "TRUCK"}[int(box.cls.item())],
                          center_m=center.tolist(), size_m=size.tolist(), yaw=yaw, depth_pixels=count)
            last[identity] = record
            if support:
                accepted.append(record)
    if not accepted:
        raise ValueError("No supported tracks")
    result = dict(source="YOLO11n-seg + ByteTrack, CAM02 mask + registered KITTI stereo/LiDAR depth",
                  dataset=data["dataset"], coordinates="world_FLU", weights_sha256=hashlib.sha256(
                      args.weights.read_bytes()).hexdigest(), observations=accepted)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
