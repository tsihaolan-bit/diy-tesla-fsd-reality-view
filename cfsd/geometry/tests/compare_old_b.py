"""Optional cross-project regression. Put the pinned old B nvs/ package on PYTHONPATH."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from nvs.sensors.geometry import collect_observations, visible_pixels
from nvs.sensors.manifest import load_scene
from rv.geom import inv_T
from cfsd.geometry.cloud import observation, project, transform
from cfsd.geometry.inputs import FLU_FROM_OPTICAL, check, load, read, write


def compare(manifest, build):
    b = load_scene(manifest)
    d = load(manifest)
    evidence = []
    for bf, df in zip(b["frames"], d["frames"], strict=True):
        b_xyz, b_rgb, _ = collect_observations(
            dict(b, frames=[bf]), manifest.parent, 50_000_000
        )
        xyz, rgb, _ = observation(manifest.parent, df)
        np.testing.assert_allclose(xyz, transform(b_xyz, FLU_FROM_OPTICAL), atol=1e-6)
        np.testing.assert_array_equal(rgb, b_rgb)
        # B's pixel mapper and D's mapper see the same world points after axis conversion.
        target = b["view_requests"][0]
        b_cam = transform(b_xyz, inv_T(np.array(target["T_world_camera"])))
        bi, bv, bu = visible_pixels(
            b_cam,
            np.array(target["K"]),
            (target["image_width"], target["image_height"]),
        )
        di, dv, du, _ = project(xyz, d["views"][0])
        np.testing.assert_array_equal(bi, di)
        np.testing.assert_array_equal(bv, dv)
        np.testing.assert_array_equal(bu, du)
        evidence.append(
            dict(
                frame_id=df["frame_id"],
                sensor_id=df["lidar_frame"],
                points=len(xyz),
                matching_target_pixels=len(bu),
            )
        )
    known = np.array([[-0.5 / 580, 0.5 / 580, 1], [0.51 / 580, -0.51 / 580, 1]])
    v = b["view_requests"][0]
    _, br, bc = visible_pixels(
        known, np.array(v["K"]), (v["image_width"], v["image_height"])
    )
    cam = d["views"][0]
    _, dr, dc, _ = project(transform(known, cam["T_world_camera"]), cam)
    np.testing.assert_array_equal([br, bc], [dr, dc])
    index = read(build / "index.json")
    check(len(index["snapshots"]) == 2, "expected two CLI-generated snapshots")
    return dict(
        manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        known_camera_xyz=known.tolist(),
        matching_row_column=np.column_stack((br, bc)).tolist(),
        frames=evidence,
        output_snapshot_ids=[e["snapshot_id"] for e in index["snapshots"]],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("manifest", "build", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    write(a.output, compare(a.manifest, a.build))
