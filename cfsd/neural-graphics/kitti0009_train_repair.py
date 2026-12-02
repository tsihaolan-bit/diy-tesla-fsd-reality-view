"""Run D's checkpoint-enabled trainer with F's filtered seed and existing private CUDA extension."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile


def train(private):
    old, work = private / "kitti-v75", private / "kitti-v77"
    repair = work / "sky-fix"
    out = repair / "optimization"
    out.mkdir(exist_ok=True)
    diy = old / "diy"
    entry = work / "D/cfsd/geometry/kitti51"
    sys.path[:0] = [str(entry), str(diy), str(diy / "tools")]
    os.environ.setdefault("HF_HOME", str(old / "hf"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from train_export import KITTI, digest, patched_trainer, training_rig, publish
    import torch
    if os.name == "nt":
        import cv2
        import numpy as np
        # OpenCV's Windows file APIs fail on the non-ASCII private workspace name.
        def read_image(path, flags=cv2.IMREAD_COLOR):
            return cv2.imdecode(np.fromfile(path, dtype=np.uint8), flags)
        def write_image(path, image, params=()):
            ok, encoded = cv2.imencode(Path(path).suffix, image, params)
            if ok:
                encoded.tofile(path)
            return ok
        cv2.imread, cv2.imwrite = read_image, write_image
    if os.environ.get("KITTI_GSPLAT_EXTENSION"):
        binary = Path(os.environ["KITTI_GSPLAT_EXTENSION"]).resolve(strict=True)
        spec = importlib.util.spec_from_file_location("gsplat_cuda", binary)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules["gsplat.csrc"] = module
    from gsplat.cuda._backend import _C
    if _C is None:
        raise RuntimeError("gsplat CUDA extension failed to load")
    images = training_rig(work / "rig", out / "appearance")
    cache = next((repair / "cache").glob("v3_*"))
    inputs = [repair / "bundle/static.npz", repair / "bundle/timeline.json",
              out / "appearance/rig.json", entry / "train.patch", entry / "checkpoint.py",
              cache / "image_02.mask.npy", cache / "image_03.mask.npy"]
    key = hashlib.sha256(json.dumps([*images, *(digest(p) for p in inputs),
                                     "1500/120000/0", torch.__version__]).encode()).hexdigest()
    KITTI.update(cache=cache, checkpoint=out / "checkpoint.pt", key=key)
    destination = out / "trained"
    if not (destination / "train_gs.json").is_file():
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            # D normalizes the trainer to LF. Git for Windows can check out its patch as CRLF.
            import train_export
            normalized = Path(tmp) / "patch"
            normalized.mkdir()
            (normalized / "train.patch").write_bytes((entry / "train.patch").read_bytes().replace(b"\r\n", b"\n"))
            train_export.HERE = normalized
            trainer = patched_trainer(diy, Path(tmp))
            sys.argv = [str(trainer), "--kind", "rig", "--src", str(out / "appearance"),
                        "--bundle", str(repair / "bundle"), "--out", str(destination),
                        "--init", "120000", "--cap", "120000", "--steps", "1500", "--rounds", "0"]
            runpy.run_path(str(trainer), run_name="__main__")
    if not (out / "site/result.json").is_file():
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            release = diy
            if not (diy / "assets").is_dir():
                # The baseline kept the viewer's private assets in site/, alongside its HTML.
                release = Path(tmp)
                for relative in ("tools/export_web3d.py", "viewer/viewer3d.html"):
                    target = release / relative
                    target.parent.mkdir(exist_ok=True)
                    shutil.copy2(diy / relative, target)
                shutil.copytree(old / "site/assets", release / "assets")
                os.environ["PYTHONPATH"] = os.pathsep.join((str(diy), os.environ.get("PYTHONPATH", "")))
            print(json.dumps(publish(release, repair / "scene", destination, out), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    train(parser.parse_args().private.resolve())
