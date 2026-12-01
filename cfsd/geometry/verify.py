"""Read exported products; compare target depths only after reconstruction."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from tools.export_web3d import decode_spz, morton_order

from .inputs import check, read, write


def check_spz(src, path, sigma):
    xyz, rgb, opacity, scale = decode_spz(path.read_bytes())
    orig, colors = src["xyz"], src["rgb"]
    check(len(xyz) == len(orig), "export point count differs")
    order = morton_order(orig) if len(orig) > 1 else np.arange(len(orig))
    err = float(np.max(np.abs(xyz - orig[order]), initial=0))
    color_err = int(np.max(np.abs(rgb.astype(int) - colors[order]), initial=0))
    check(
        err <= 0.5 / 512 + 1e-6 and color_err <= 1,
        "decoded position/RGB outside fixture quantization",
    )
    check(
        np.allclose(scale, np.exp(round((np.log(sigma) + 10) * 16) / 16 - 10)),
        "incorrect metric sigma",
    )
    check(np.allclose(opacity, round(0.9 * 255) / 255), "unexpected initial opacity")
    return dict(
        count=len(xyz),
        max_coordinate_error_m=err,
        max_color_error_u8=color_err,
        decoded_sigma_m=float(scale[0]) if len(scale) else None,
        bounds_m=[xyz.min(0).tolist(), xyz.max(0).tolist()] if len(xyz) else None,
    )


def verify(build, web, truth):
    result = []
    for i, item in enumerate(read(build / "index.json")["snapshots"]):
        src = build / item["path"]
        dst = web / item["path"]
        meta = read(src / "source.json")
        bundle = src / "bundle"
        timeline = read(dst / "timeline.json")
        (frame,) = timeline["frames"]
        check(
            read(dst / "source.json")["snapshot_id"] == meta["snapshot_id"],
            "snapshot mismatch",
        )
        check(
            np.shape(frame["T_we"]) == (16,)
            and np.allclose(
                np.reshape(frame["T_we"], (4, 4)),
                read(bundle / "timeline.json")["frames"][0]["T_we"],
                atol=1e-5,
            ),
            "web pose layout",
        )
        with np.load(bundle / "static.npz") as points:
            static = check_spz(points, dst / timeline["static"], float(points["sigma"]))
            header, payload = (
                (src / "static.ply").read_bytes().split(b"end_header\n", 1)
            )
            ply = np.frombuffer(
                payload, dtype=[("xyz", "<f4", (3,)), ("rgb", "u1", (3,))]
            )
            check(
                f"element vertex {len(ply)}".encode() in header
                and np.array_equal(ply["xyz"], points["xyz"])
                and np.array_equal(ply["rgb"], points["rgb"]),
                "PLY precision or axis mismatch",
            )
        with np.load(bundle / "objects/current.npz") as points:
            dynamic = check_spz(points, dst / frame["objects"], timeline["obj_sigma"])
        views = {}
        for name, view in meta["views"].items():
            z = np.load(src / view["depth"])
            support = np.asarray(Image.open(src / view["support"])) == 255
            current = np.asarray(Image.open(src / view["confirmed_at_snapshot"])) == 255
            moving = np.asarray(Image.open(src / view["dynamic"])) == 255
            check(
                np.array_equal(support, z > 0)
                and np.all(~(current | moving) | support),
                "mask polarity/unknown",
            )
            with np.load(truth / f"{i}-{name}.npz") as oracle:
                valid = oracle["depth"] > 0
                paired = support & valid
                error = np.abs(z[paired] - oracle["depth"][paired])
                views[name] = dict(
                    supported=int(support.sum()),
                    pixels=z.size,
                    coverage=float(support.mean()),
                    paired=int(paired.sum()),
                    supported_without_gt=int((support & ~valid).sum()),
                    p50_depth_error_m=float(np.median(error)),
                    p95_depth_error_m=float(np.quantile(error, 0.95)),
                    error_over_10cm=int((error > 0.10).sum()),
                    dynamic_pixels=int(moving.sum()),
                    dynamic_false_pixels=int((moving & ~oracle["dynamic"]).sum()),
                )
        result.append(
            dict(
                snapshot_id=meta["snapshot_id"],
                static=static,
                dynamic=dynamic,
                views=views,
            )
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("build", "web", "truth", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    write(a.output, verify(a.build, a.web, a.truth))
