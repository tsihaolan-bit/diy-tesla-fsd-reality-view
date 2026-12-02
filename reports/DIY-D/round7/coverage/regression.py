"""Exercise the released exporter on real KITTI caches and deliberately sparse checkpoint parameters."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
import torch


def exercise(rig, author, tools, binder, tmp):
    sys.path[:0] = [str(tools), str(author), str(author / "tools"), str(binder)]
    import coverage_export as exporter
    from repair_geometry import Splat
    from trajectory import Trajectory
    from train_export import digest, write

    old = tmp / "kitti-v75"
    old.mkdir()
    (old / "diy").symlink_to(author)
    work = tmp / "kitti-v77"
    work.mkdir()
    (work / "rig").symlink_to(rig)
    fix = work / "sky-fix"
    bundle = fix / "bundle"
    bundle.mkdir(parents=True)
    (bundle / "objects").mkdir()
    (bundle / "front").mkdir()
    source = next((rig / "cache").glob("v3_*"))
    cache = fix / "cache" / source.name
    cache.mkdir(parents=True)
    data = json.loads((rig / "capture.json").read_bytes())
    rows = data["frames"]
    for cam in data["color_cameras"]:
        for kind in ("depth", "rgb"):
            name = cam + "." + kind + ".npy"
            (cache / name).symlink_to(source / name)
        shape = np.load(cache / (cam + ".depth.npy"), mmap_mode="r").shape
        mask = np.lib.format.open_memmap(
            cache / (cam + ".mask.npy"), mode="w+", dtype=np.uint8, shape=shape
        )
        mask[:, 190:250, 400:700] = 1
        del mask
    cam = "image_02"
    D = np.load(cache / (cam + ".depth.npy"), mmap_mode="r")
    C = np.load(cache / (cam + ".rgb.npy"), mmap_mode="r")
    origin = np.array(rows[0]["cameras"][cam]["T_world_ego"])[:3, 3]
    K = np.asarray(data["calibration"][cam]["K"])
    xyz = []
    rgb = []
    frames = []
    for i, r in enumerate(rows):
        c = r["cameras"][cam]
        pose = np.array(c["T_world_camera"])
        ego = np.array(c["T_world_ego"])
        v, u = np.nonzero((D[i] > 1) & (D[i] < 35))
        v, u = v[::500], u[::500]
        z = D[i, v, u].astype(float)
        pts = (
            np.c_[(u - K[0, 2]) * z / K[0, 0], (v - K[1, 2]) * z / K[1, 1], z]
            @ pose[:3, :3].T
            + pose[:3, 3]
            - origin
        )
        color = C[i, v, u]
        dynamic = (u >= 400) & (u < 700) & (v >= 190) & (v < 250)
        xyz.append(pts[~dynamic])
        rgb.append(color[~dynamic])
        obj = f"objects/f{i:05}.npz"
        photo = f"front/f{i:05}.jpg"
        np.savez(bundle / obj, xyz=pts[dynamic].astype(np.float32), rgb=color[dynamic])
        with Image.open(rig / c["image"]) as image:
            image.thumbnail((320, 100))
            image.convert("RGB").save(bundle / photo)
        ego[:3, 3] -= origin
        t = (
            int(c["timestamp_ns"]) - int(rows[0]["cameras"][cam]["timestamp_ns"])
        ) / 1e9
        frames.append(
            dict(t=t, T_we=ego.tolist(), ground=-0.92, front=photo, objects=obj)
        )
    xyz = np.vstack(xyz).astype(np.float32)
    rgb = np.vstack(rgb)
    tl = dict(frames=frames, sigma=0.056, voxel=0.08, obj_sigma=0.028)
    write(bundle / "timeline.json", tl)
    # A controlled color bias gives the measured photos a known direction of improvement.
    biased = np.clip(rgb.astype(int) + 24, 0, 255).astype(np.uint8)
    np.savez(
        bundle / "static.npz",
        xyz=xyz,
        rgb=biased,
        w=np.ones(len(xyz)),
        sigma=0.056,
        voxel=0.08,
    )

    def original_export(base, out):
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(author / "tools/export_web3d.py"),
                str(base),
                str(out),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )

    original_export(bundle, fix / "scene")
    opt = fix / "optimization"
    trained = opt / "trained"
    trained.mkdir(parents=True)
    for name in ("timeline.json", "objects", "front"):
        (trained / name).symlink_to(bundle / name)
    means = xyz[::4]
    col = rgb[::4]
    n = len(means)
    opacity = np.full(n, 0.85, np.float32)
    opacity[::7] = 0.005
    scales = np.full((n, 3), 0.055, np.float32)
    scales[1::19] = 0.7
    quats = np.tile([1.0, 0.0, 0.0, 0.0], (n, 1)).astype(np.float32)
    params = dict(
        means=torch.from_numpy(means),
        opacities=torch.logit(torch.from_numpy(opacity)),
        scales=torch.tensor(scales).log(),
        quats=torch.tensor(quats),
        sh0=torch.tensor((col.astype(np.float32) / 255 - 0.5) / exporter.SH_C0)[
            :, None, :
        ],
    )
    torch.save(dict(step=1500, params=params), opt / "checkpoint.pt")
    keep = opacity > 0.02
    np.savez(
        trained / "static.npz",
        xyz=means[keep],
        rgb=col[keep],
        w=opacity[keep],
        opacity=opacity[keep],
        scales=scales[keep],
        quats=quats[keep],
        voxel=0.08,
        sigma=0.055,
    )
    original_export(trained, opt / "site/trained")
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(binder / "bind.py"),
            str(fix / "scene"),
            str(fix / "native"),
            "--stage",
            "untrained",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    trajectory = Trajectory(
        json.loads((fix / "scene/timeline.json").read_bytes())["frames"]
    )
    (fix / "follow-all").mkdir()
    row = []
    for i in range(151):
        camera, exposure = trajectory.sample(i / 30, "tesla")
        row.append(dict(time=i / 30, exposure=exposure, camera=camera))
    write(fix / "follow-all/frames.json", row)
    # Substitute the fixture's pins only in this test process.
    exporter.PIN = {k: digest(fix / k) for k in exporter.PIN}
    out = exporter.export(tmp)
    repeat = exporter.export(tmp)
    assert repeat == out
    a, b = Splat(fix / "scene/static.spz"), Splat(out / "scene/static.spz")
    assert a.header == b.header and all(
        np.array_equal(a.fields[k], b.fields[k]) for k in (0, 1, 3, 4)
    )
    result = json.loads((out / "result.json").read_bytes())
    assert result["appearance"]["color_changed"] > 0 and result["appearance"][
        "color_changed"
    ] < len(a.xyz)
    assert all(digest(fix / k) == v for k, v in exporter.PIN.items())
    project = json.loads((out / "follow-2p5.vkgs").read_bytes())
    assert project["camera"] == row[75]["camera"] and all(
        (out / item["path"]).is_file() for item in project["splatSets"]
    )
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(binder / "vk_sr/play.py"),
            str(out / "scene"),
            "--mode",
            "native",
            "--prepare",
            str(tmp / "replay"),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    keys = json.loads((tmp / "replay/drive.vkgs").read_bytes())["diyReplay"]
    assert len(keys) == 51
    return dict(
        density=result["density"],
        appearance=result["appearance"],
        geometry_fields_byte_identical=[0, 1, 3, 4],
        current_layers=len(result["frames"]),
        native_replay_exposures=len(keys),
        original_static=digest(fix / "scene/static.spz"),
        output_static=digest(out / "scene/static.spz"),
        output_timeline=digest(out / "scene/timeline.json"),
        tracker=result.get("tracker"),
        cache_retry_ok=repeat == out,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("rig", "author", "tools", "binder"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="d-coverage-check-") as d:
        print(
            json.dumps(
                exercise(*(v.resolve() for v in vars(args).values()), Path(d)), indent=2
            )
        )
