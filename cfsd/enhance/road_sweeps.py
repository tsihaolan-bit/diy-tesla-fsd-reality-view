"""Score two real Argoverse 2 LiDAR sweeps on one calibrated, rectified pinhole grid."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import write_json
from .observed_view import evaluate

SWEEPS = (315966265259836000, 315966265360032000)
LOG = "7fab2350-7eaf-3b7e-a39d-6937a4c1bede"
CAMERA = "ring_front_center"


def transform(row):
    w, x, y, z = (row[k] for k in ("qw", "qx", "qy", "qz"))
    if not np.isclose(w * w + x * x + y * y + z * z, 1):
        raise ValueError("expected unit quaternion")
    t = np.eye(4)
    t[:3, :3] = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]
    t[:3, 3] = [row[k] for k in ("tx_m", "ty_m", "tz_m")]
    return t


def score(raw, output):
    import pyarrow.feather as feather
    from cfsd.geometry.cloud import project

    files = {}

    def read(name):
        path = raw / (name + ".feather")
        files[path.name] = digest(path)
        return feather.read_table(path)

    poses = {
        r["timestamp_ns"]: transform(r)
        for r in read("city_SE3_egovehicle").to_pylist()
        if r["timestamp_ns"] in SWEEPS
    }
    extr = next(
        r
        for r in read("egovehicle_SE3_sensor").to_pylist()
        if r["sensor_name"] == CAMERA
    )
    intr = next(r for r in read("intrinsics").to_pylist() if r["sensor_name"] == CAMERA)
    K = np.array(
        [
            [intr["fx_px"], 0, intr["cx_px"]],
            [0, intr["fy_px"], intr["cy_px"]],
            [0, 0, 1.0],
        ]
    )
    # Both sweeps are projected to the same ideal pinhole; no distorted raw image is sampled.
    cam = dict(
        T_world_camera=poses[SWEEPS[1]] @ transform(extr),
        K=np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1.0]]) @ K,
        image_width=intr["width_px"],
        image_height=intr["height_px"],
    )
    shape = (cam["image_height"], cam["image_width"])
    depths = []
    sizes = []
    intensity_layers = []
    for time in SWEEPS:
        sweep = read(str(time))
        xyz = np.column_stack(
            [sweep[k].to_numpy().astype(float) for k in ("x", "y", "z")]
        )
        world = xyz @ poses[time][:3, :3].T + poses[time][:3, 3]
        ids, v, u, z = project(world, cam)
        depth = np.zeros(shape, np.float32)
        depth[v, u] = z
        intensity = np.zeros(shape, np.uint8)
        intensity[v, u] = sweep["intensity"].to_numpy()[ids]
        depths.append(depth)
        sizes.append(len(xyz))
        intensity_layers.append(intensity)
    output.mkdir(parents=True, exist_ok=False)
    stats = evaluate(depths[0], None, depths[1], None, output)
    for name, layer in zip(
        ("prediction-intensity", "holdout-intensity"), intensity_layers
    ):
        Image.fromarray(layer).save(output / f"{name}.png")
    write_json(
        output / "score.json",
        dict(
            source="Argoverse 2 Sensor, real road, Pittsburgh",
            log_id=LOG,
            api_commit="b7321d1f71f6ce0ecdd151f4f2b648338c191edd",
            camera_grid=CAMERA,
            mapping_ns=str(SWEEPS[0]),
            heldout_ns=str(SWEEPS[1]),
            registered_lidar_points=sizes,
            pose_translation_m=float(
                np.linalg.norm(poses[SWEEPS[0]][:3, 3] - poses[SWEEPS[1]][:3, 3])
            ),
            pose_source="exact city_SE3_egovehicle at each motion-compensated sweep epoch",
            RGB_available=False,
            raw_hashes=files,
            integer_center_K=K.tolist(),
            T_city_camera=cam["T_world_camera"].tolist(),
            **stats,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("output", type=Path)
    score(**vars(p.parse_args()))
