"""Bind KITTI measured CAM02 RGB and optical Z to the original run.py DepthCache."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .capture_prefix import _manifest, _sha
from .capture_sequence import _index_hash
from .common import require, size_of, source_file, write_json
from .kitti_training import MAPPING_INDICES, SOURCE_INDEX


def prepare(observed, rig, output):
    # Import the unchanged upstream interface only for this optional CPU smoke.
    from rv.depth import DepthCache
    from rv.sources import load_rig

    observed, rig, output = (Path(path).resolve() for path in (observed, rig, output))
    require(not output.exists() and all(not output.is_relative_to(root) for root in (observed, rig)),
            "Choose a fresh cache directory outside the input bundles")
    capture, checks, observed_sha = _manifest(observed, "capture.json")
    mapping, _, rig_sha = _manifest(rig, "mapping.json")
    require(observed_sha == SOURCE_INDEX and mapping["source_index_sha256"] == observed_sha
            and mapping["training_pixel_center"] == "integer", "Expected the native-integer CAM02 run.py rig")
    _, rig_checks, _ = _manifest(rig, "rig.json")
    scene = load_rig(rig)
    rows = capture["frames"]
    require(scene.cams == ["front"] and len(scene.master) == len(rows)
            and tuple(row["source_index"] for row in rows) == MAPPING_INDICES,
            "Unexpected run.py source split")
    width, height = size_of(rows[0])
    require(scene.size == (width, height), "Unexpected original rig size")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".kitti-run-cache-", dir=output.parent) as temp:
        stage = Path(temp) / "cache"
        cache = DepthCache(str(stage / f"v3_{scene.name}_S_{width}"))
        depth_path, rgb_path, meta_path = cache.paths("front")
        depth = np.lib.format.open_memmap(depth_path, mode="w+", dtype="<f4", shape=(len(rows), height, width))
        rgb = np.lib.format.open_memmap(rgb_path, mode="w+", dtype=np.uint8, shape=(*depth.shape, 3))
        samples = []
        for i, (row, frame) in enumerate(zip(rows, scene.frames["front"], strict=True)):
            color_file = source_file(rig, row["rgb_path"])
            require(Path(frame.path) == color_file and _sha(color_file) == rig_checks[row["rgb_path"]]
                    and rig_checks[row["rgb_path"]] == row["source_rgb_sha256"]
                    and np.array_equal(frame.K, row["K"]), "Original rig changed the sealed CAM02 input")
            with Image.open(color_file) as image:
                require(image.mode == "RGB" and image.size == (width, height), "Unexpected CAM02 color geometry")
                rgb[i] = np.asarray(image)
            file = source_file(observed, row["depth_path"])
            require(_sha(file) == checks[row["depth_path"]], "Changed Velodyne depth")
            measured = np.load(file, allow_pickle=False)
            require(measured.shape == (height, width) and np.isfinite(measured).all() and measured.min() == 0
                    and row["depth_unit"] == "m", "Unexpected sparse optical Z")
            depth[i] = measured
            samples.append(int(np.count_nonzero(measured)))
        depth.flush()
        rgb.flush()
        del depth, rgb
        write_json(meta_path, {"n": len(rows), "infer_size": [width, height], "keep_every": 1,
                              "f_px_infer": float(scene.frames["front"][0].K[0, 0]), "seconds": 0, "fps": None,
                              "model": "measured_sparse_velodyne_optical_z", "device": "cpu",
                              "note": "Prepared measured cache. No depth inference."})
        result = {"source_index_sha256": observed_sha, "rig_index_sha256": rig_sha, "camera": "CAM02",
                  "rows": len(rows), "native_size": [width, height], "depth_w": width, "model_option": "S",
                  "source": "unresized sealed Velodyne float32 optical Z in metres; zero means unknown",
                  "measured_pixels_range": [min(samples), max(samples)], "info": str(Path(meta_path).relative_to(stage))}
        write_json(stage / "binding.json", result)
        result["cache_index_sha256"] = _index_hash(stage)
        stage.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("observed", "rig", "output"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    print(json.dumps(prepare(**vars(parser.parse_args()))))
