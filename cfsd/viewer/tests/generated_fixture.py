"""Make a labelled interface fixture from C's published synthetic comparison."""

import argparse
import json
from pathlib import Path
import shutil

from cfsd.viewer.enhancement import digest
from cfsd.viewer.generated import MODELS


def build(d, c, output):
    index = json.loads((d / "build/index.json").read_text())
    panels = json.loads((c / "layers.json").read_text())["panels"]
    output.mkdir()
    views = []
    for slot in (125, 200):
        panel = next(row for row in panels if row["layers"]["基础几何"].startswith(f"{slot}-dual/"))
        snapshot = next(row for row in index["snapshots"] if row["snapshot_id"] == panel["snapshot"])
        folder = d / "build" / snapshot["path"]
        source = json.loads((folder / "source.json").read_text())
        last = max(source["source_frames"], key=lambda row: int(row["rgb_ns"]))
        files = {}
        for label, c_label in {"original": "独立评测相机", "diy": "基础几何",
                               "generated": "CPU mock（可选）", "valid_mask": "观测支持"}.items():
            src = c / panel["layers"][c_label]
            target = output / f"{slot}-{label}.png"
            shutil.copyfile(src, target)
            files[label] = {"path": target.name, "sha256": digest(target)}
        for name, commit in MODELS.items():
            views.append({
                "snapshot_id": snapshot["snapshot_id"], "geometry_cutoff_ns": snapshot["observation_cutoff_ns"],
                "clock_domain": index["clock_domain"], "projection": "side", "target_time_ns": panel["cutoff_ns"],
                "target_camera_id": "heldout-side", "target_frame_id": f"heldout-side-{slot:04d}",
                "target_projection_sha256": digest(folder / "views/side/frame.json"),
                "sources": [{"camera_id": last["camera_id"], "frame_id": last["frame_id"],
                             "captured_at_ns": last["rgb_ns"]}],
                "model": {"name": name, "commit": commit, "mode": "protocol_mock"}, "assets": files,
            })
    result = {"schema_version": "diy-generated-view/1", "scene_id": index["scene_id"],
              "input_sha256": "1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad",
              "views": views}
    (output / "generated.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("d", "c", "output"):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
