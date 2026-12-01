"""Check published geometry against four original registered sensor pixels and odometry text."""

import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def verify(observed, package, voxel=0.025):
    raw = read(observed / "camera_primesense.json")
    k = np.array(raw["intrinsic_matrix"]).reshape(3, 3).T
    lines = (observed / "odometry.log").read_text().splitlines()
    assert len(lines) == 20
    report = []
    for i in range(4):
        folder = package / "build" / f"s{i:05d}"
        meta = read(folder / "source.json")
        photo = meta["originals"][0]
        raw_pose = np.loadtxt(lines[i * 5 + 1 : i * 5 + 5])
        with Image.open(observed / f"depth/{i:05d}.png") as im:
            depth = np.array(im)
        with np.load(folder / "bundle/static.npz") as cloud:
            xyz = cloud["xyz"]
        restore = np.asarray(meta["T_source_world_local"])
        cam = restore @ np.asarray(photo["T_world_camera"])
        results = []
        for u, v in [(320, 240), (192, 112), (430, 190)]:
            z = float(depth[v, u]) * 0.001
            assert z > 0
            optical = np.array(
                [(u - k[0, 2]) * z / k[0, 0], (v - k[1, 2]) * z / k[1, 1], z, 1]
            )
            expected = (raw_pose @ optical)[:3]
            measured = (cam @ optical)[:3]
            local = (np.linalg.inv(restore) @ np.r_[expected, 1])[:3]
            distances = np.linalg.norm(xyz - local, axis=1)
            error = float(np.linalg.norm(measured - expected))
            near = float(np.min(distances))
            assert error < 1e-5 and near <= np.sqrt(3) * voxel + 1e-5
            results.append(
                dict(
                    uv=[u, v],
                    raw_mm=int(depth[v, u]),
                    expected_source_m=expected.tolist(),
                    restored_source_m=measured.tolist(),
                    pose_projection_error_m=error,
                    nearest_fused_point_m=near,
                )
            )
        original = observed / f"color/{i:05d}.jpg"
        delivered = folder / photo["path"]
        assert photo["sha256"] == digest(delivered)
        with Image.open(original) as a, Image.open(delivered) as b:
            np.testing.assert_array_equal(a.convert("RGB"), b.convert("RGB"))
        report.append(
            dict(frame=photo["frame_id"], static_points=len(xyz), checks=results)
        )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("observed", "package", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    write(a.out, verify(a.observed, a.package))
