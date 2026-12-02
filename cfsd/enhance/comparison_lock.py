"""Record the exact common exposure/camera prefix and extra native model context."""

import argparse
from pathlib import Path

from .d_export import digest
from .frames import read_json, write_json


def lock(diy, street, anyview, output, b_scene=None):
    quality = read_json(diy)
    windows = [read_json(path) for path in (street, anyview)]
    a, b = (w["frames"] for w in windows)
    if len(a) != 49 or len(b) != 41 or a[: len(b)] != b:
        raise ValueError(
            "native windows must share the same actual 41 source-target pairs"
        )
    for window in windows:
        if (
            window["capture_sha"] != quality["mapping"]
            or window["reference_sha"] != quality["evaluation"]
        ):
            raise ValueError("different dataset used for comparison")
    for q, r in zip(quality["frames"], a, strict=True):
        if (
            q["target"] != r["target"]
            or q["time"] != r["target_ns"]
            or q["source"][0] != r["source"]
            or q["source_rgb"][0] != r["source_rgb_sha"]
        ):
            raise ValueError("DIY and native model window differ")
    if b_scene is not None:
        pairs = read_json(b_scene)["pairs"]
        for r, p in zip(a, pairs, strict=True):
            if (
                p["target"]["frame_id"] != r["target"]
                or p["source"]["frame_id"] != r["source"]
                or p["target"]["timestamp_ns"] != r["target_ns"]
                or p["source"]["timestamp_ns"] != r["source_ns"]
                or p["target"]["cam2world"] != r["target_c2w"]
                or p["target"]["K"] != r["target_K"]
                or p["source"]["assets"]["rgb_path"]["sha256"] != r["source_rgb_sha"]
            ):
                raise ValueError("B scene differs from comparison lock")
    write_json(
        output,
        {
            "B_scene_sha256": digest(b_scene) if b_scene is not None else None,
            "baseline_sha256": quality["diy_sha256"],
            "quality_sha256": digest(diy),
            "street_window_sha256": digest(street),
            "anyview_window_sha256": digest(anyview),
            "common": b,
            "street_extra": a[len(b) :],
            "anyview_extra": [],
            "camera_axes": "OpenCV right/down/forward",
            "geometry_units": "m",
            "active_layer": "DIY",
            "optional_outputs": {
                "street": ["outputs/scene.mp4", "outputs/scene.json"],
                "anyview": [
                    "outputs/demo/pred.mp4",
                    "outputs/demo/frames/*.png",
                    "outputs/demo/info.json",
                ],
            },
            "results": {
                name: {
                    "generated": False,
                    "image_quality": None,
                    "inference_s": None,
                    "peak_vram_bytes": None,
                }
                for name in ("DIY+StreetNVS", "DIY+AnyView")
            },
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("diy", "street", "anyview", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("--b-scene", type=Path)
    lock(**vars(p.parse_args()))
