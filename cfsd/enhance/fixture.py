"""Deterministic planar scene with integer parallax, moving foreground and unsupported holes."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from .frames import write_json


def generate(root):
    root.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(4217)
    h, w, f, distance = 32, 48, 32, 4
    v, u = np.indices((h, w))
    frame_paths = []
    start_ns = 1700000000123456789
    for i in range(9):
        folder = root / f"{i:03}"
        folder.mkdir()
        world_x = u+i
        clean = np.stack((40+2*world_x, 45+4*v, 65+60*((world_x//8 + v//8) % 2)), axis=-1).astype(np.uint8)
        dynamic = (u >= 6+2*i) & (u < 11+2*i) & (v >= 8) & (v < 16)
        clean[dynamic] = (205, 51, 39)
        support = ~((world_x % 13 == 0) & (v > 2) & ~dynamic)
        z = np.where(dynamic, 2, distance).astype(np.float32)
        z[~support] = 0
        rgb = np.clip(clean.astype(np.int16) + rng.integers(-16, 17, clean.shape), 0, 255).astype(np.uint8)
        rgb[~support] = 0
        for name, data in (("truth", clean), ("geometry", rgb), ("support", support.astype("u1")*255),
                           ("dynamic", dynamic.astype("u1")*255)):
            Image.fromarray(data).save(folder / (name+".png"))
        np.save(folder / "depth.npy", z)
        pose = np.eye(4)
        pose[0, 3] = -i*distance/f
        ns = start_ns + i*50_000_000
        mapping = dict(clock_domain="synthetic_sensor", t_origin_s=0.0,
                       at_origin_ns=str(start_ns), ns_per_second="1000000000")
        record = dict(source="synthetic", f_enhancer="off", time_mapping=mapping, scene_id="synthetic-plane", snapshot_id="snap-01", frame_id=f"view-{i}",
                      source_frame_ids=[f"sensor-{i}"], sequence=i, t=i/20, clock_domain="synthetic_sensor",
                      observed_until_ns=str(ns), observation_cutoff_ns=str(start_ns + 8*50_000_000), confirmation="historical",
                      K=[[f, 0, w/2], [0, f, h/2], [0, 0, 1]], T_cw=pose.tolist(),
                      depth_units="m", rgb_kind="geometry_reconstruction", rgb_path="geometry.png",
                      depth_path="depth.npy", support_path="support.png", dynamic_path="dynamic.png")
        write_json(folder / "frame.json", record)
        frame_paths.append(f"{i:03}/frame.json")
    write_json(root / "sequence.json", dict(source="synthetic", seed=4217, frames=frame_paths))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    generate(p.parse_args().output)
