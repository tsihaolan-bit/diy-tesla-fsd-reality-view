"""Measure fixed geometry support near the observed vehicle and static surfaces."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from cfsd.sensors.capture_prefix import _sha
from cfsd.sensors.common import write_json
from road_witness import ODOM_VAN, RAW_PARKED, _odom, _raw, _world_points, vehicle_points


def _region_points(k, frame, bounds):
    row, _, depth = frame
    x0, y0, x1, y1 = bounds
    v, u = np.nonzero(depth[y0:y1, x0:x1] > 0)
    u, v = u + x0, v + y0
    return _world_points(k, np.column_stack((u, v)), depth[v, u], row)


def _support(k, frames, boxes, extra_regions, maps):
    rows = {frame[0]["source_index"]: frame for frame in frames}
    witnesses = {}
    for i, roi in boxes.items():
        witness, points = vehicle_points(k, roi, rows[i])
        witnesses[f"vehicle_{i}"] = (witness["frame_id"], roi, points)
    for region, i, roi in extra_regions:
        witnesses[region] = (rows[i][0]["frame_id"], roi, _region_points(k, rows[i], roi))
    result = {}
    for path in maps:
        with np.load(path, allow_pickle=False) as cloud:
            tree = cKDTree(cloud["xyz"])
        measurements = {}
        for key, (frame_id, box, points) in witnesses.items():
            nearest, _ = tree.query(points)
            measurements[key] = {"frame_id": frame_id, "box_xyxy": list(box), "measured": len(points),
                                 "map_within_0_20m": int((nearest <= .20).sum()),
                                 "median_nearest_m": float(np.median(nearest))}
        result[_sha(path)] = {"map_points": tree.n, "witnesses": measurements}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odom-raw", type=Path, required=True)
    parser.add_argument("--odom-lock", type=Path, required=True)
    parser.add_argument("--raw-observed", type=Path, required=True)
    parser.add_argument("--odom-map", type=Path, action="append", required=True)
    parser.add_argument("--raw-map", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    _, k1, odom = _odom(args.odom_raw, args.odom_lock)
    _, k2, raw = _raw(args.raw_observed)
    write_json(args.output, {
        "kitti04": _support(k1, odom, ODOM_VAN,
                           (("road_surface", 50, (445, 269, 745, 352)),
                            ("brick_wall", 50, (65, 154, 328, 200))), args.odom_map),
        "raw0009": _support(k2, raw, RAW_PARKED,
                            (("road_surface", 40, (395, 274, 704, 356)),
                             ("building", 40, (1122, 109, 1228, 156))), args.raw_map),
    })
