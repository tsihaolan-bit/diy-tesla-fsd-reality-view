"""Train F's KITTI 0009 archive and publish a separate original-Viewer scene."""

import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

import numpy as np
from kitti51_runtime import KITTI

HERE = Path(__file__).resolve().parent
CAMS = ("image_02", "image_03")
TRAIN_SHA = "8addcbe1c481649ea12678026b8a61c7f3221695cd0c81408994bb8453979658"
F_SPZ = "e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e"
F_TIMELINE = "9324fbb1a3dd75f7fb9061d59564f678f93d9ec0fde92dfa858c49856fbf48a8"


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def training_rig(directory, target):
    rig = read(directory / "rig.json")
    ledger = read(directory / "capture.json")
    if (
        tuple(ledger["color_cameras"]) != CAMS
        or ledger["pixel_center"] != "integer"
        or len(ledger["frames"]) != 51
    ):
        raise ValueError("Expected F's 51-group integer-centred KITTI capture")
    images = []
    for cam in CAMS:
        spec = rig["cams"][cam]
        frames = rig["frames"][cam]
        if len(frames) != 51:
            raise ValueError(f"{cam}: expected all 51 exposures")
        K = np.asarray(spec["K"], dtype=float)
        K[:2, 2] += 0.5  # gsplat raster samples are at half-integer pixel centres.
        spec["K"] = K.tolist()
        for frame, row in zip(frames, ledger["frames"]):
            item = row["cameras"][cam]
            image = (directory / item["image"]).resolve()
            relative_t = (int(item["timestamp_ns"]) - int(ledger["timestamp_origin_ns"])) / 1e9
            if (
                image != (directory / frame[1]).resolve()
                or digest(image) != item["sha256"]
                or abs(frame[0] - relative_t) > 1e-8
                or not np.allclose(
                    np.array(frame[2]) @ spec["T_ego_cam"], item["T_world_camera"], atol=1e-8, rtol=0
                )
            ):
                raise ValueError(f"Changed exposure or calibration: {image}")
            frame[1] = str(image)
            images.append(item["sha256"])
    rig["cams"] = {cam: rig["cams"][cam] for cam in CAMS}
    rig["frames"] = {cam: rig["frames"][cam] for cam in CAMS}
    target.mkdir(exist_ok=True)
    write(target / "rig.json", rig)
    return images


def patched_trainer(up, folder):
    src = (up / "tools/train_gs.py").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(src).hexdigest() != TRAIN_SHA:
        raise ValueError("train_gs.py does not match author revision f85a15b")
    dest = folder / "tools/train_gs.py"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src)
    # Run outside any git worktree, so the patch touches only this private copy.
    with (HERE / "train.patch").open("rb") as patch:
        subprocess.run(
            ["git", "apply", "--unidiff-zero", "--whitespace=nowarn", "-"],
            cwd=folder,
            stdin=patch,
            check=True,
            env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder.parent.resolve())),
        )
    if b"first = restore(" not in dest.read_bytes():
        raise RuntimeError("Private trainer patch did not apply")
    return dest


def publish(up, base, trained, out):
    stats = read(trained / "train_gs.json")
    if stats["steps"] != 1500 or stats["rounds"] != 0:
        raise ValueError(f"Unexpected training completion record: {stats}")
    with np.load(trained / "static.npz") as m:
        if not len(m["xyz"]) or not {"scales", "quats", "opacity"} <= set(m.files):
            raise ValueError("Missing trained anisotropic map")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp) / "site"
        scene = stage / "trained"
        subprocess.run(
            [sys.executable, "-B", str(up / "tools/export_web3d.py"), str(trained), str(scene)],
            check=True,
        )
        meta = read(scene / "timeline.json")
        old = read(base / "timeline.json")
        if len(old["frames"]) != 51 or meta["n_static"] <= 0:
            raise ValueError("Invalid archive frame count or empty trained export")
        for a, b in zip(meta["frames"], old["frames"]):
            if a["T_we"] != b["T_we"] or a["t"] != b["t"] or a["ground"] != b["ground"]:
                raise ValueError("Export changed the source timeline or camera path")
        # Keep F's already-renderable traffic, photos and object stream byte-for-byte.
        for key in ("frames", "tracks", "obj_fps", "obj_cap", "obj_sigma", "car"):
            old_value = old.get(key)
            if old_value is not None:
                meta[key] = old_value
        layer_files = {f[k] for f in old["frames"] for k in ("front", "objects") if f.get(k)}
        if old.get("tracks"):
            layer_files.add(old["tracks"])
        for relative in sorted(layer_files):
            path = scene / relative
            path.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(base / relative, path)
        write(scene / "timeline.json", meta)
        shutil.copy2(up / "viewer/viewer3d.html", stage)
        shutil.copytree(up / "assets", stage / "assets")
        status = {
            "steps": stats["steps"],
            "rounds": stats["rounds"],
            "splats": meta["n_static"],
            "frames": len(meta["frames"]),
            "preserved_files": len(layer_files),
            "static_sha256": digest(scene / "static.spz"),
            "timeline_sha256": digest(scene / "timeline.json"),
            "input_spz_sha256": digest(base / "static.spz"),
            "metrics": stats,
        }
        write(stage / "result.json", status)
        stage.rename(out / "site")
        return status


def execute(args):
    root = args.private.resolve()
    old, archive = root / "kitti-v75", root / "kitti-v77"
    up = old / "diy"
    base, bundle = archive / "site/color", archive / "bundle"
    out = root / "kitti-v79"
    out.mkdir(exist_ok=True)
    # Advisory process lock is automatically released on process exit.
    import filelock

    with filelock.FileLock(str(out / "run.lock"), timeout=0):
        if (out / "site/result.json").is_file():
            status = read(out / "site/result.json")
            if (
                digest(out / "site/trained/static.spz") != status["static_sha256"]
                or digest(out / "site/trained/timeline.json") != status["timeline_sha256"]
            ):
                raise ValueError("Published map has changed")
            print(json.dumps(status, indent=2))
            return out
        if digest(base / "static.spz") != F_SPZ or digest(base / "timeline.json") != F_TIMELINE:
            raise ValueError("Expected F's fixed 51-group site/color archive at e251306")
        os.environ.setdefault("HF_HOME", str(old / "hf"))
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        sys.path.insert(0, str(up))
        from rv.sources import load_rig

        images = training_rig(archive / "rig", out / "appearance")
        sc = load_rig(out / "appearance")
        with np.load(bundle / "static.npz") as seed:
            if len(seed["xyz"]) != read(base / "timeline.json")["n_static"] or "scales" in seed.files:
                raise ValueError("Expected F's full untrained fusion bundle")
        tl = read(bundle / "timeline.json")["frames"]
        if len(sc.master) != 51 or len(tl) != 51:
            raise ValueError("Expected 51 synchronized fused poses")
        for i, ((t, row), fr) in enumerate(zip(sc.master, tl)):
            if (
                any(row[c] != i for c in CAMS)
                or abs(t - fr["t"]) > 1e-6
                or not np.allclose(sc.frames[CAMS[0]][i].T_world_ego, fr["T_we"], atol=1e-5, rtol=0)
            ):
                raise ValueError(f"Fused pose or exposure differs from training rig at {i}")
        cache = archive / "cache/v3_kitti-0009-multisensor_S_768"
        masks = [cache / (cam + ".mask.npy") for cam in CAMS]
        for mask in masks:
            data = np.load(mask, mmap_mode="r")
            if data.ndim != 3 or len(data) != 51:
                raise ValueError(f"Missing per-exposure segmentation: {mask}")
        import importlib.metadata

        import torch

        parts = [
            TRAIN_SHA,
            "1500/120000/0/scale=0.5",
            torch.__version__,
            importlib.metadata.version("gsplat"),
            F_TIMELINE,
            F_SPZ,
            *images,
            *(
                digest(p)
                for p in [
                    archive / "rig/rig.json",
                    bundle / "timeline.json",
                    bundle / "static.npz",
                    HERE / "train.patch",
                    HERE / "checkpoint.py",
                    *masks,
                ]
            ),
        ]
        key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
        KITTI.update(cache=cache, checkpoint=out / "checkpoint.pt", key=key)
        from windows_build import load_and_probe

        build = Path(os.environ.get("KITTI_BUILD", tempfile.gettempdir())) / ("kitti51-" + key[:12])
        load_and_probe(root, build)
        trained = out / "trained"
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            trainer = patched_trainer(up, Path(tmp))
            sys.argv = [
                str(trainer),
                "--kind",
                "rig",
                "--src",
                str(out / "appearance"),
                "--bundle",
                str(bundle),
                "--out",
                str(trained),
                "--init",
                "120000",
                "--cap",
                "120000",
                "--steps",
                "1500",
                "--rounds",
                "0",
            ]
            runpy.run_path(str(trainer), run_name="__main__")
        for name in ("tracks.json", "objects_rest"):
            src, dst = bundle / name, trained / name
            if src.is_file():
                shutil.copy2(src, dst)
            elif src.is_dir():
                shutil.copytree(src, dst, dirs_exist_ok=True)
        print(json.dumps(publish(up, base, trained, out), indent=2))
        return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private", type=Path, required=True, help="F's f-private directory"
    )
    parser.add_argument(
        "--open", action="store_true", help="Serve and open the completed Viewer"
    )
    parser.add_argument(
        "--repair-only",
        action="store_true",
        help="Repair F's existing scene without starting or repeating training",
    )
    parser.add_argument("--sky-map", type=Path, help="F sky-filtered static SPZ from the same untrained map")
    flags = parser.parse_args()
    if not flags.repair_only:
        execute(flags)
    from repair_scene import repair

    output = repair(flags.private, flags.sky_map)
    print(
        f'python -m http.server 8799 --bind 127.0.0.1 --directory "{output / "site"}"'
    )
    print("http://127.0.0.1:8799/viewer3d.html?d=trained&t=2.5&view=side&play=0&dpr=1")
    if flags.open:
        from functools import partial
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

        handler = partial(SimpleHTTPRequestHandler, directory=str(output / "site"))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            url = f"http://127.0.0.1:{server.server_port}/viewer3d.html?d=trained&t=2.5&view=side&play=0&dpr=1"
            print(url, flush=True)
            webbrowser.open(url)
            server.serve_forever()
