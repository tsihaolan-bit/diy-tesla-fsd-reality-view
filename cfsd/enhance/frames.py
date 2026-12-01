"""Offline frame boundary for geometry producers and optional viewer sidecars."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def asset(root, name):
    root = Path(root).resolve()
    path = Path(name)
    if path.is_absolute() or not (root / path).resolve().is_relative_to(root):
        raise ValueError(f"asset outside frame directory: {name}")
    return root / path


def mask_image(path):
    with Image.open(path) as im:
        mask = np.array(im)
    if mask.dtype != np.uint8 or mask.ndim != 2 or not np.isin(mask, (0, 255)).all():
        raise ValueError("expected single channel 0/255 mask")
    return mask


@dataclass(frozen=True, eq=False)
class Frame:
    scene: str
    snapshot: str
    clock: str
    frame_id: str
    seq: int
    t: float
    observed: int
    cutoff: int
    sources: tuple
    confirmation: str
    rgb: np.ndarray
    depth: np.ndarray
    support: np.ndarray
    dynamic: np.ndarray
    K: np.ndarray
    T_cw: np.ndarray

    @property
    def scope(self):
        return self.scene, self.snapshot, self.clock


def load_frame(path):
    path = Path(path)
    d = read_json(path)
    if d["rgb_kind"] != "geometry_reconstruction" or d["depth_units"] != "m":
        raise ValueError("expected raw geometry RGB and axial depth in metres")
    if d.get("f_enhancer", "off") != "off":
        raise ValueError("F enhancement must be disabled for C's comparison")
    for name in ("observed_until_ns", "observation_cutoff_ns"):
        if not isinstance(d[name], str) or not re.fullmatch(r"0|[1-9][0-9]*", d[name]):
            raise ValueError(f"{name} must be a decimal string")
    mapping = d.get("time_mapping")
    if mapping is not None:
        if (mapping["clock_domain"] != d["clock_domain"] or not np.isfinite(mapping["t_origin_s"])
                or not all(isinstance(mapping[k], str) and re.fullmatch(r"0|[1-9][0-9]*", mapping[k])
                           for k in ("at_origin_ns", "ns_per_second"))
                or int(mapping["ns_per_second"]) == 0):
            raise ValueError("invalid relative-to-capture clock mapping")
    observed, cutoff = int(d["observed_until_ns"]), int(d["observation_cutoff_ns"])
    if observed > cutoff:
        raise ValueError("observation beyond cutoff")
    if type(d["sequence"]) is not int or d["sequence"] < 0 or not np.isfinite(d["t"]):
        raise ValueError("invalid view sequence or relative time")
    if d["confirmation"] not in ("historical", "current_confirmed", "unconfirmed"):
        raise ValueError("invalid input confirmation")
    if not isinstance(d["source_frame_ids"], list) or not d["source_frame_ids"]:
        raise ValueError("source frame IDs required")
    ids = [d[k] for k in ("scene_id", "snapshot_id", "clock_domain", "frame_id")]
    if not all(isinstance(i, str) and i for i in [*ids, *d["source_frame_ids"]]):
        raise ValueError("nonempty IDs required")
    with Image.open(asset(path.parent, d["rgb_path"])) as image:
        if image.mode != "RGB":
            raise ValueError("expected RGB image")
        rgb = np.array(image)
    depth = np.load(asset(path.parent, d["depth_path"]), allow_pickle=False)
    support, dynamic = (mask_image(asset(path.parent, d[key])) for key in ("support_path", "dynamic_path"))
    if any(a.shape != rgb.shape[:2] for a in (depth, support, dynamic)):
        raise ValueError("unaligned frame rasters")
    if depth.dtype.kind != "f" or np.any((support != 0) & (~np.isfinite(depth) | (depth <= 0))):
        raise ValueError("supported pixels need positive finite axial depth")
    K, pose = (np.asarray(d[key], dtype=np.float64) for key in ("K", "T_cw"))
    if (K.shape != (3, 3) or not np.isfinite(K).all() or min(K[0, 0], K[1, 1]) <= 0
            or np.linalg.det(K) == 0 or not np.allclose(K[2], (0, 0, 1))):
        raise ValueError("invalid camera intrinsics")
    if (pose.shape != (4, 4) or not np.isfinite(pose).all() or not np.allclose(pose[3], (0, 0, 0, 1))
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-5)
            or not np.isclose(np.linalg.det(pose[:3, :3]), 1)):
        raise ValueError("expected rigid camera-from-world T_cw")
    for a in (rgb, depth, support, dynamic, K, pose):
        a.setflags(write=False)
    return Frame(*ids, d["sequence"], d["t"], observed, cutoff, tuple(d["source_frame_ids"]),
                 d["confirmation"], rgb, depth, support, dynamic, K, pose)
