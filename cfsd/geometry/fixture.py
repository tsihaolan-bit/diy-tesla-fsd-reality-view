"""Two finite synthetic sensor exposures. The target oracle is optional and separately stored."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from rv.geom import inv_T, look_at
from .cloud import transform
from .inputs import FLU_FROM_OPTICAL, write

ORIGIN = np.array([12.0, -7.0, 0.0])
T0 = 1796100000000000123


def sensor(k, t, size, step):
    w, h = size
    v, u = np.indices((h, w))
    rays = (
        np.stack((u + 0.5, v + 0.5, np.ones_like(u)), axis=-1)
        @ np.linalg.inv(k).T
        @ t[:3, :3].T
    )
    eye = t[:3, 3]
    z = np.full((h, w), np.inf)
    img = np.zeros((h, w, 3), np.uint8)
    dyn = np.zeros((h, w), bool)
    car_y = -0.45 + step * 1.6
    surfaces = [
        ((-3, -4, -0.1), (10, 4, 0), (105, 117, 122), "floor"),
        ((8, -3.5, 0), (8.2, 3.5, 3.3), (87, 145, 169), "wall"),
        ((3.7, -1.25, 0), (4.3, -0.45, 1.8), (202, 111, 53), "occluder"),
        ((5.2, car_y - 0.38, 0), (6.2, car_y + 0.38, 1.1), (186, 54, 84), "moving"),
    ]
    for lo, hi, color, kind in surfaces:
        for axis in range(3):
            for coord in (lo[axis], hi[axis]):
                distance = np.divide(
                    coord - eye[axis],
                    rays[..., axis],
                    out=np.full((h, w), -1.0),
                    where=np.abs(rays[..., axis]) > 1e-10,
                )
                hit = eye + rays * distance[..., None]
                ok = (distance > 0) & (distance < z)
                for other in range(3):
                    if axis != other:
                        ok &= (hit[..., other] >= lo[other]) & (
                            hit[..., other] <= hi[other]
                        )
                if not np.any(ok):
                    continue
                x, y, height = hit[ok].T
                col = np.tile(np.array(color, dtype=float), (len(x), 1))
                if kind == "floor":
                    col *= np.where((np.floor(x) + np.floor(y)) % 2 == 0, 1, 0.85)[
                        :, None
                    ]
                    col[np.abs(np.abs(y) - 2.4) < 0.055] = [225, 187, 48]
                if kind == "wall":
                    col[(np.floor(y * 2) + np.floor(height * 2)) % 2 == 1] *= 0.86
                img[ok] = (col * (0.85, 0.75, 1)[axis]).astype(np.uint8)
                z[ok], dyn[ok] = distance[ok], kind == "moving"
    z[~np.isfinite(z)] = 0
    return img, z, dyn


def make(root, truth=None, depth_unit="mm"):
    root.mkdir(parents=True, exist_ok=False)
    if truth is not None:
        truth.mkdir(parents=True, exist_ok=False)
    cam_size = [128, 80]
    k = np.array([[98, 0, 64], [0, 98, 40], [0, 0, 1.0]])
    t_ec = FLU_FROM_OPTICAL.copy()
    t_ec[:3, 3] = [0.18, 0.03, 1.1]
    t_el = np.array([[0, -1, 0, 0.3], [1, 0, 0, -0.1], [0, 0, 1, 1.2], [0, 0, 0, 1.0]])
    rig = dict(
        name="two-observation-yard",
        cams={"front": {"size": cam_size, "K": k.tolist(), "T_ego_cam": t_ec.tolist()}},
        frames={"front": []},
    )
    views = []
    size = [96, 64]
    kv = np.array([[69.0, 0, 48], [0, 69, 32], [0, 0, 1.0]])
    for name, eye, aim, up in [
        ("follow", [-1.4, 0.1, 2.3], [5, 0, 0.7], [0, 0, 1]),
        ("side", [4.7, -3.7, 2.35], [5.5, 0, 0.65], [0, 0, 1]),
        ("bev", [5, 0, 7], [5, 0, 0], [1, 0, 0]),
    ]:
        t = inv_T(look_at(eye, aim, up))
        if truth is not None:
            for i in range(2):
                _, z, d = sensor(kv, t, size, i)
                np.savez_compressed(truth / f"{i}-{name}.npz", depth=z, dynamic=d)
        t[:3, 3] += ORIGIN
        views.append(
            dict(
                request_id=name,
                view_type=name,
                image_width=size[0],
                image_height=size[1],
                K=kv.tolist(),
                T_world_camera=t.tolist(),
            )
        )
    observations = []
    for i in range(2):
        t_we = np.eye(4)
        t_we[:3, 3] = [0.6 * i, 0.5 - 0.7 * i, 0]
        t_wc = t_we @ t_ec
        rgb, z, dynamic = sensor(k, t_wc, cam_size, i)
        Image.fromarray(rgb).save(root / f"front-{i}.png")
        Image.fromarray(dynamic.astype("u1") * 255).save(root / f"moving-{i}.png")
        # Identical millimetre quantization in both encodings makes the unit check unambiguous.
        mm = np.rint(z * 1000).astype("u2")
        np.save(
            root / f"depth-{i}.npy",
            mm if depth_unit == "mm" else mm.astype(float) * 0.001,
        )
        v, u = np.nonzero(
            (mm > 0)
            & (np.indices(z.shape)[0] % 7 == 0)
            & (np.indices(z.shape)[1] % 7 == 0)
        )
        rays = np.column_stack((u + 0.5, v + 0.5, np.ones(len(u)))) @ np.linalg.inv(k).T
        lidar = transform(rays * z[v, u, None], inv_T(t_we @ t_el) @ t_wc)
        np.save(root / f"lidar-{i}.npy", lidar.astype("f4"))
        stamp = T0 + i * 125000007
        t_we[:3, 3] += ORIGIN
        rig["frames"]["front"].append(
            [(stamp - T0) * 1e-9, f"front-{i}.png", t_we.tolist()]
        )
        observations.append(
            dict(
                frame_id=f"obs-{i}",
                camera_id="front",
                rig_index=i,
                epoch_ns=str(stamp),
                timestamp_ns=str(stamp),
                depth_path=f"depth-{i}.npy",
                depth_unit=depth_unit,
                depth_invalid_value=0,
                dynamic_path=f"moving-{i}.png",
                lidar_frame="synthetic_lidar",
                lidar_fields=list("xyz"),
                lidar_path=f"lidar-{i}.npy",
                lidar_timestamp_ns=str(stamp),
            )
        )
    write(root / "rig.json", rig)
    write(
        root / "observations.json",
        dict(
            format="diy-d-rig/1",
            rig_path="rig.json",
            source="synthetic",
            scene_id="yard",
            snapshot_id="yard-run",
            clock_domain="fixture_capture_ns",
            origin_ns=str(T0),
            observation_cutoff_ns=str(stamp),
            axes="FLU",
            units="m",
            world_origin_m=ORIGIN.tolist(),
            pixel_center="half_integer",
            lidars={
                "synthetic_lidar": dict(
                    frame_id="synthetic_lidar", units="m", T_ego_lidar=t_el.tolist()
                )
            },
            observations=observations,
            views=views,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--truth", type=Path)
    p.add_argument("--depth-unit", choices=["m", "mm"], default="mm")
    a = p.parse_args()
    make(a.input, a.truth, a.depth_unit)
