"""Exercise the pinned upstream input loaders without weights, CUDA or inference."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import torch

from cfsd.sensors.common import read_json, write_json


def original_module(name, source, root):
    sys.path.insert(0, str(root.resolve()))
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def street_loader(root, model, common):
    loader = original_module("round5_street_data", root / "streetnvs/data.py", root)
    sample, row = loader.load_sample(model, scene="0", camera="cam0", refs=("cam1",), num_frames=49)
    camera = torch.from_numpy(np.asarray([pair["target"]["cam2world"] for pair in common["pairs"]])).float()
    camera[:, :3, 3] *= .1
    expected = torch.linalg.inv(torch.linalg.inv(camera[:1]) @ camera)
    torch.testing.assert_close(sample["camera_w2cs"], expected)
    for key in ("cond_video", "cond_video_mask", "cond_depth_video"):
        assert len(sample[key]) == 49
        assert all(im.size == (832, 480) for im in sample[key])
    counts = []
    for mask, depth, rgb in zip(sample["cond_video_mask"], sample["cond_depth_video"], sample["cond_video"]):
        mask, depth, rgb = np.asarray(mask), np.asarray(depth), np.asarray(rgb)
        assert np.isin(mask, [0, 255]).all() and np.array_equal(mask[..., 0], mask[..., 1])
        unknown = mask[..., 0] == 255
        assert not (depth[unknown].any() or rgb[unknown].any())
        counts.append(int((~unknown).sum()))
    assert not row["video"] and len(sample["camref_images"]) == 1
    np.testing.assert_array_equal(np.asarray(sample["camref_images"][0]), np.asarray(sample["input_image"]))
    np.testing.assert_array_equal(counts, read_json(model / "condition_source.json")["supports_by_target"])
    return {"frames": 49, "size": [832, 480], "references": 1, "native_lidar": False,
            "support_pixels_min": min(counts), "support_pixels_max": max(counts),
            "unknown_pixels_preserved": True, "loader_sha256": digest(root / "streetnvs/data.py")}


def anyview_loader(root, model, common):
    loader = original_module("round5_anyview_infer", root / "scripts/infer.py", root)
    video, cameras, target_hw = loader.load_episode(model, num_frames=41)
    assert video.shape == (41, 480, 640, 3) and tuple(target_hw) == (480, 640)
    assert not (model / "rgb/cam0").exists()
    for view, part in ((0, "target"), (1, "source")):
        expected = np.linalg.inv(np.array([pair[part]["cam2world"] for pair in common["pairs"][:41]]))
        np.testing.assert_allclose(cameras["world2cam"][view].numpy(), expected, atol=3e-6, rtol=0)
        np.testing.assert_allclose(cameras["intrinsics"][view].numpy(), common["pairs"][0][part]["K"], atol=1e-6)
    anchored = loader.reanchor_world2cam(cameras["world2cam"])
    torch.testing.assert_close(anchored[0][0], torch.eye(4), rtol=0, atol=2e-6)
    infer_hw = loader.snap_shape(*target_hw)
    resized = loader.resize_video(video, infer_hw)
    return {"frames": len(video), "native_size": list(target_hw[::-1]), "preprocessed_shape": list(resized.shape),
            "device": str(resized.device), "native_lidar": False, "target_rgb_present": False,
            "loader_sha256": digest(root / "scripts/infer.py"), "reader_sha256": digest(root / "anyview/unified.py")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--streetnvs", type=Path, required=True)
    parser.add_argument("--anyview", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(1)
    common = read_json(args.models / "scene.json")
    result = {"common_manifest_sha256": digest(args.models / "scene.json"), "torch": torch.__version__,
              "streetnvs": street_loader(args.streetnvs, args.models / "streetnvs", common),
              "anyview": anyview_loader(args.anyview, args.models / "anyview", common)}
    write_json(args.out, result)
    print(json.dumps(result))
