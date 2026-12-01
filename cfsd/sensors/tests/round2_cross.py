"""Verify the actual published D output and E catalog against B's shared recording."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from cfsd.sensors.admission import verified_input_sha
from cfsd.sensors.common import read_json, source_file, transform


def verify(recording, rig, d_checkout, d_export, e_catalog):
    checksum = verified_input_sha(recording / "capture.json", recording / "calibration.json")
    snapshot = read_json(rig / "snapshot.json")
    assert snapshot["input_sha256"] == checksum
    coordinate = read_json(rig / "coordinate_mapping.json")
    point = coordinate["known_point"]
    native = read_json(rig / "rig.json")
    exposures = {frame["frame_id"]: frame for frame in snapshot["frames"]}
    originals = {fid: source_file(rig, native["frames"][row["camera_id"]][row["rig_index"]][1])
                 for fid, row in exposures.items()}

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(d_checkout.resolve()))
    from cfsd.geometry import cloud, inputs

    assert Path(cloud.__file__).resolve() == d_checkout.resolve() / "cfsd/geometry/cloud.py"
    d_scene = inputs.load(rig / "observations.json")
    frame = next(item for item in d_scene["frames"] if item["frame_id"] == point["frame_id"])
    points, _, _ = cloud.observation(rig, frame)
    indexes, rows, cols, depths = cloud.project(points, frame)
    col, row = point["pixel_col_row"]
    match, = np.flatnonzero((rows == row) & (cols == col))
    d_local = points[indexes[match]]
    np.testing.assert_allclose(d_local, point["local_point_m"], atol=1e-9, rtol=0)
    np.testing.assert_allclose(depths[match], point["optical_depth_m"], atol=1e-9, rtol=0)

    d_index = read_json(d_export / "build/index.json")
    d_files = []
    max_sources = 0
    for item in d_index["snapshots"]:
        folder = d_export / "build" / item["path"]
        d_source = read_json(folder / "source.json")
        assert d_source["input_snapshot_id"] == snapshot["snapshot_id"]
        assert d_source["clock_domain"] == snapshot["observation_clock_domain"]
        max_sources = max(max_sources, len(d_source["source_frames"]))
        for record in d_source["source_frames"]:
            captured = exposures[record["frame_id"]]
            assert (record["camera_id"], record["rgb_ns"]) == (captured["camera_id"], captured["timestamp_ns"])
            assert int(record["last_ns"]) <= int(d_source["observation_cutoff_ns"])
        pictures = d_source["originals"]
        if isinstance(pictures, dict):
            pictures = pictures.values()
        for picture in pictures:
            if picture.get("available", True) is False:
                assert picture.get("path") is None and picture.get("frame_id") is None
                continue
            digest = hashlib.sha256(source_file(folder, picture["path"]).read_bytes()).hexdigest()
            assert digest == picture["sha256"]
            assert digest == hashlib.sha256(originals[picture["frame_id"]].read_bytes()).hexdigest()
            d_files.append(digest)
    assert max_sources == len(exposures)

    e, = read_json(e_catalog)["scenes"]
    assert e["source_profile"] == {
        "legacy_source": "synthetic", "nature": "synthetic", "acquisition": "procedural",
        "container": "directory_sequence",
    }
    assert e["primary_camera_id"] == "front"
    np.testing.assert_allclose(e["coordinates"]["T_source_world_local"], coordinate["T_source_world_local"],
                               atol=1e-9, rtol=0)
    recovered_e = transform(d_local, np.array(e["coordinates"]["T_source_world_local"]))
    np.testing.assert_allclose(recovered_e, point["source_world_point_m"], atol=1e-9, rtol=0)

    normal = next(view for view in e["snapshots"] if view["snapshot_id"].endswith("@1799999999007000123"))
    gap = next(view for view in e["snapshots"] if view["snapshot_id"].endswith("@1800000011507000123"))
    recovery = next(view for view in e["snapshots"] if view["snapshot_id"].endswith("@1800000012207000123"))
    cases = []
    for name, view, expected in [
        ("front_left", normal, ["front", "left"]),
        ("front_gap", gap, ["left"]),
        ("front_returned", recovery, ["front", "left"]),
    ]:
        assert [item["camera_id"] for item in view["cameras"]] == expected
        assert bool(view["front"]) == ("front" in expected)
        for camera in view["cameras"]:
            assert camera["media"]["status"] == "available"
            assert camera["captured"]["ns"] == exposures[camera["frame_id"]]["timestamp_ns"]
            assert camera["direction"] == camera["camera_id"]
        cases.append({"case": name, "snapshot_id": view["snapshot_id"],
                      "cameras": {cam["camera_id"]: cam["frame_id"] for cam in view["cameras"]}})
    return {
        "capture_sha256": checksum, "source_profile": e["source_profile"], "known_frame": point["frame_id"],
        "known_capture_ns": point["timestamp_ns"], "known_pixel_col_row": point["pixel_col_row"],
        "known_depth_m": point["optical_depth_m"], "d_local_point_m": d_local.tolist(),
        "e_recovered_source_m": recovered_e.tolist(), "max_axis_error_m": point["max_axis_error_m"],
        "d_published_snapshot_count": len(d_index["snapshots"]), "d_matching_original_digests": len(d_files),
        "d_final_matching_source_frames": max_sources, "e_switch_cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("recording", "rig", "d-checkout", "d-export", "e-catalog"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.recording, args.rig, args.d_checkout, args.d_export, args.e_catalog), indent=2))


if __name__ == "__main__":
    main()
