"""Exercise the exact legacy D unprojection and rasterization on a shared known point."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

from .common import backproject_pixel, read_json, source_file, transform


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--d", type=Path, required=True, help="Pinned legacy D source directory")
    parser.add_argument("--diy-d", type=Path, help="Pinned DIY-D source directory")
    parser.add_argument("--data", type=Path, required=True, help="Adapted multi-camera rig")
    parser.add_argument("--answer", type=Path, required=True)
    args = parser.parse_args()

    legacy = args.d.resolve()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(legacy))
    import nvs.geometry.render as renderer

    if Path(renderer.__file__).resolve() != legacy / "nvs/geometry/render.py":
        raise RuntimeError("Expected the supplied read-only D renderer")
    source = read_json(args.data / "scene_manifest.json")
    answer = read_json(args.answer)
    frame = next(frame for frame in source["frames"] if frame["frame_id"] == answer["frame_id"])
    camera = renderer.camera(frame)
    K, width, height, T = camera
    col, row = answer["pixel_col_row"]
    xyz = transform(backproject_pixel(K, (col, row), answer["depth_m"]), T)
    d_xyz, colors, _ = renderer.rgbd_points(args.data, frame, camera, source_file(args.data, frame["rgb_path"]), 1)
    np.testing.assert_allclose(d_xyz, xyz[None], atol=1e-10, rtol=0)
    np.testing.assert_allclose(xyz, answer["expected_local_point_flu_m"], atol=1e-10, rtol=0)
    image = np.zeros((height, width, 3), dtype=np.uint8)
    z = np.full((height, width), np.inf)
    renderer.project(d_xyz, colors, camera, image, z, 40, 0.05, 40)
    np.testing.assert_array_equal(np.argwhere(np.isfinite(z)), [[row, col]])
    np.testing.assert_allclose(z[row, col], answer["depth_m"], atol=1e-10, rtol=0)
    summary = {"B_point": xyz.tolist(), "legacy_D_point": d_xyz[0].tolist(),
               "legacy_D_reprojected_col_row": [col, row], "depth_m": z[row, col]}
    if args.diy_d is not None:
        diy = args.diy_d.resolve()
        sys.path.insert(0, str(diy))
        from cfsd.geometry import cloud, inputs

        if Path(cloud.__file__).resolve() != diy / "cfsd/geometry/cloud.py":
            raise RuntimeError("Expected the supplied read-only DIY-D geometry source")
        d_scene = inputs.load(args.data / "observations.json")
        d_frame = next(frame for frame in d_scene["frames"] if frame["frame_id"] == answer["frame_id"])
        d_points, _, _ = cloud.observation(args.data, d_frame)
        np.testing.assert_allclose(d_points, xyz[None], atol=1e-10, rtol=0)
        _, d_rows, d_cols, d_z = cloud.project(d_points, d_frame)
        np.testing.assert_array_equal(d_rows, [row])
        np.testing.assert_array_equal(d_cols, [col])
        np.testing.assert_allclose(d_z, [answer["depth_m"]], atol=1e-10, rtol=0)
        summary.update(DIY_D_point=d_points[0].tolist(), DIY_D_reprojected_col_row=[col, row])
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
