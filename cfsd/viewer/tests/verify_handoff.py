"""Check the published B known point through D and both normalized E entries."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np

from cfsd.viewer.catalog import Library, read_json


def check(raw, capture, d_export, replay):
    fixture = read_json(raw / "known_point.json")
    trajectory = read_json(d_export / "build/trajectory.json")
    samples = [row for group in trajectory["groups"] for row in group["observations"]]
    exposure = next(item for item in samples if item["frame_id"] == fixture["frame_id"])
    assert exposure["timestamp_ns"] == fixture["timestamp_ns"]
    rig = read_json(capture / "rig.json")
    K = np.array(rig["cams"][fixture["camera_id"]]["K"], dtype=float)
    pixel = [*fixture["pixel_col_row"], 1]
    ray = np.linalg.solve(K, pixel) * fixture["optical_depth_m"]
    local = np.array(exposure["T_world_camera"]) @ [*ray, 1]
    direct = Library(d_export=d_export, b_capture=capture).scenes[0]
    manifest = Library(manifest=replay).scenes[0]
    versions = (direct["coordinates"], manifest["coordinates"])
    assert versions[0] == versions[1]
    standalone = Library(d_export=d_export).scenes[0]
    matrix = np.array(direct["coordinates"]["T_source_world_local"])
    np.testing.assert_allclose(standalone["coordinates"]["T_source_world_local"], matrix, atol=1e-10, rtol=0)
    recovered = (matrix @ local)[:3]
    reference = np.array(fixture["source_world_point_m"])
    error = float(np.linalg.norm(recovered - reference))
    assert error <= 1e-6
    for plain, rich in zip(standalone["snapshots"], direct["snapshots"], strict=True):
        assert (plain["snapshot_id"], plain["observed"], plain["source_frames"]) == (
            rich["snapshot_id"], rich["observed"], rich["source_frames"])
        keys = ("camera_id", "frame_id", "role", "direction", "captured")
        for a, b in zip(plain["cameras"], rich["cameras"], strict=True):
            assert all(a[key] == b[key] for key in keys)

    def exact(path):
        with path.open("rb") as data:
            return file_digest(data, "sha256").hexdigest()
    return {"known_frame": fixture["frame_id"], "point_local_m": local[:3].tolist(),
            "source_world_m": recovered.tolist(), "error_m": error,
            "coordinates": direct["coordinates"],
            "manifest_sha256": exact(raw / "SHA256SUMS"),
            "trajectory_sha256": exact(d_export / "build/trajectory.json")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "capture", "d-export", "replay"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.raw, args.capture, args.d_export, args.replay), indent=2))
