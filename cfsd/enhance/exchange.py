"""Materialize a self-contained E-side output. Input paths stay read-only."""
import shutil
from time import time_ns

import numpy as np
from PIL import Image

from .frames import asset, read_json, write_json


def export(directory, input_path, frame, view, backend):
    directory.mkdir(parents=True, exist_ok=False)
    src = read_json(input_path)
    for field, target in (("rgb_path", "geometry" + asset(input_path.parent, src["rgb_path"]).suffix), ("depth_path", "depth.npy"),
                          ("support_path", "support.png"), ("dynamic_path", "dynamic.png")):
        shutil.copyfile(asset(input_path.parent, src[field]), directory / target)
        src[field] = target
    write_json(directory / "geometry.json", src)
    paths = {}
    for kind, mask in (("ai_repair", view.repair), ("ai_completion", view.completion)):
        Image.fromarray(mask.astype(np.uint8) * 255).save(directory / (kind + ".png"))
        paths[kind] = kind + ".png"
    key = view.key
    if key:
        Image.fromarray(view.rgb).save(directory / "enhanced.png")
    key_ref = None
    if key:
        k = key.frame
        key_ref = dict(frame_id=k.frame_id, sequence=k.seq, source_frame_ids=list(k.sources),
                       scene_id=k.scene, snapshot_id=k.snapshot, t=k.t, clock_domain=k.clock,
                       observed_until_ns=str(k.observed), observation_cutoff_ns=str(k.cutoff),
                       completed_at_ns=str(key.completed), completion_clock_domain="unix",
                       timings_ms=key.timings)
    result = dict(scene_id=frame.scene, snapshot_id=frame.snapshot, frame_id=frame.frame_id,
                  sequence=frame.seq, t=frame.t, source_frame_ids=list(frame.sources),
                  observed_until_ns=str(frame.observed), observation_cutoff_ns=str(frame.cutoff),
                  clock_domain=frame.clock, completed_at_ns=str(time_ns()), completion_clock_domain="unix",
                  source=src.get("source"), time_mapping=src.get("time_mapping"),
                  geometry="geometry.json", source_kind="geometry_reconstruction",
                  source_frame_kind="original_observation", input_confirmation=frame.confirmation,
                  enhanced_confirmation="unconfirmed" if key else None, backend=backend,
                  other_enhancer=src.get("f_enhancer", "unverified"), reason=view.reason, keyframe=key_ref,
                  enhanced_rgb="enhanced.png" if key else None, pixel_masks=paths)
    write_json(directory / "view.json", result)
