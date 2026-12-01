"""Join the published B capture/result to a D export from the same inputs for browser verification."""

import argparse
import json
from pathlib import Path

from cfsd.viewer.catalog import read_json


def make_library(b_root, d_root, output, view_result=None):
    capture = read_json(b_root / "snapshot.json")
    index = read_json(d_root / "web/index.json")
    scene_id, sid = capture["scene_id"], capture["snapshot_id"]
    domain = capture["observation_clock_domain"]
    observed = capture["observed_until_ns"]
    if index["scene_id"] != scene_id or index["clock_domain"] != domain:
        raise ValueError("B capture and D export are in different scenes or clocks")
    item = next(item for item in index["snapshots"] if item["snapshot_id"] == f"{sid}@{observed}"
                and item["observation_cutoff_ns"] == observed)
    source = read_json(d_root / "build" / item["path"] / "source.json")
    b_frames = {frame["frame_id"]: frame["timestamp_ns"] for frame in capture["frames"]}
    d_frames = {frame["frame_id"]: frame["rgb_ns"] for frame in source["source_frames"]}
    if b_frames != d_frames or source["input_snapshot_id"] != sid:
        raise ValueError("B and D exposure identities do not agree")
    folder = output.parent.resolve()
    bundle = d_root / "web" / item["path"]
    timeline = read_json(bundle / "timeline.json")
    result = view_result or b_root / "view/view_result.json"
    doc = {"schema_version": "0.1", "scenes": [{
        "scene_id": scene_id, "title": "B 传感器与 D 几何交接验证", "source": capture["source"],
        "scope": "cutoff", "map_frame": f"{scene_id}_local_flu",
        "map_origin_m": capture["translation_origin_m"],
        "snapshots": [{
            "snapshot_id": sid, "bundle": bundle.resolve().relative_to(folder).as_posix(),
            "frame_index": len(timeline["frames"]) - 1, "clock_domain": domain,
            "observed_until_ns": observed,
            "source_frames": [{"frame_id": key, "captured_at_ns": value} for key, value in b_frames.items()],
            "front_frame_id": source["current_frames"][0],
            "layers": {"geometry": {"result": result.resolve().relative_to(folder).as_posix()}},
        }],
    }]}
    output.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--b", type=Path, required=True)
    parser.add_argument("--d", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--view-result", type=Path, help="optional B-normalized result file for this snapshot")
    args = parser.parse_args()
    make_library(args.b, args.d, args.output, args.view_result)


if __name__ == "__main__":
    main()
