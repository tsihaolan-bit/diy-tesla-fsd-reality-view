"""Build an AnyView CPU-readable episode and a shared target manifest from B's real split."""

import argparse
import bisect
import json
import shutil
from pathlib import Path

import numpy as np

from .__main__ import REPO, read_json, write_json
from .offline import digest, safe_path

MODELS = {
    "StreetNVS": "fd002eafa62589bd84d44f87e4fc8461fcec3354",
    "AnyView-DVS": "11b7189e81087017265a72777a409896ea9f4098",
}


def verified_partition(root, manifest):
    index = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        if name in index:
            raise ValueError("Partition contains a duplicate checksum")
        index[name] = sha
    document = read_json(verified_file(root, manifest, index))
    return document, index


def verified_file(root, name, index):
    path = safe_path(root, name)
    if digest(path) != index.get(name):
        raise ValueError(f"B partition checksum differs for {name}")
    return path


def frame_description(row, hashes):
    if row["depth_registration"] != "rgb_aligned_optical_z":
        raise ValueError("Comparison requires documented optical-Z registration")
    matrix = np.asarray(row["T_source_world_camera"])
    if (matrix.shape != (4, 4) or not np.allclose(matrix[3], [0, 0, 0, 1])
            or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(matrix[:3, :3]), 1, atol=1e-6)):
        raise ValueError("Non-rigid c2w in the pinned B split")
    return {
        "frame_id": row["frame_id"], "camera_id": row["camera_id"], "timestamp_ns": row["timestamp_ns"],
        "K": row["K"], "cam2world": matrix.tolist(), "image_wh": [row["image_width"], row["image_height"]],
        "depth": {"unit": row["depth_unit"], "registration": row["depth_registration"],
                  "source": "measured OpenNI optical Z", "invalid": row["depth_invalid_value"]},
        "asset_sha256": {key: hashes[row[key]] for key in ("rgb_path", "depth_path", "support_path")},
    }


def prepare(robot, out):
    obs_root, eval_root = robot / "observed", robot / "evaluation"
    observed, obs_index = verified_partition(obs_root, "capture.json")
    reference, target_index = verified_partition(eval_root, "reference.json")
    report = read_json(robot / "robot.json")
    clock = observed["clock_domain"]
    if (reference["clock_domain"] != clock or reference["scene_id"] != observed["scene_id"]
            or reference["purpose"] != "evaluation_only"):
        raise ValueError("B split does not identify a shared scene and independent evaluation")
    obs = sorted(observed["frames"], key=lambda item: int(item["timestamp_ns"]))
    held = sorted(reference["frames"], key=lambda item: int(item["timestamp_ns"]))
    if {row["frame_id"] for row in obs} & {row["frame_id"] for row in held} or len(held) < 49:
        raise ValueError("Build from the original B time-held-out segment")
    times = [int(row["timestamp_ns"]) for row in obs]
    pairs = []
    for target in held[:49]:
        time_ns = int(target["timestamp_ns"])
        index = bisect.bisect_left(times, time_ns) - 1
        if index < 0 or time_ns - times[index] > 300_000_000:
            raise ValueError(f"No recent causal observation for {target['frame_id']}")
        source = obs[index]
        pairs.append((source, target, time_ns - times[index]))

    episode = out / "anyview"
    episode.mkdir(parents=True, exist_ok=False)
    for relative in ("rgb/cam1", "lowdim/cam0", "lowdim/cam1"):
        (episode / relative).mkdir(parents=True)
    width, height = pairs[0][0]["image_width"], pairs[0][0]["image_height"]
    for i, (source, target, _) in enumerate(pairs[:41]):
        name = f"{i:010d}"
        original = verified_file(obs_root, source["rgb_path"], obs_index)
        shutil.copyfile(original, episode / "rgb/cam1" / (name + ".png"))
        for cam, row in (("cam1", source), ("cam0", target)):
            params = frame_description(row, obs_index if cam == "cam1" else target_index)
            np.savez(episode / "lowdim" / cam / (name + ".npz"), timestep=i,
                     intrinsics=params["K"], extrinsics=params["cam2world"])
    write_json(episode / "metadata.json", {
        "info": {"name": "rtabmap-azimut3-diy-r5", "storage": "frames"},
        "cameras": ["cam0", "cam1"], "num_frames": 41, "resolution": [height, width],
        "framerate": None, "rgb": {"extension": "png"}, "extrinsics": {"transform": "cam2world"},
        "specific": {"roles": {"input": "cam1", "target": "cam0"}, "scale_factor": .125,
                     "source": {"dataset": "rtabmap_azimut3", "clock_domain": clock},
                     "resolution_per_camera": {"cam0": [height, width], "cam1": [height, width]}},
    })
    matrix = {
        "scene_id": observed["scene_id"], "clock_domain": clock, "source": report["source"], "pins": MODELS,
        "mapping_index_sha256": digest(obs_root / "SHA256SUMS"),
        "holdout_index_sha256": digest(eval_root / "SHA256SUMS"),
        "paired_target_start_ns": pairs[0][1]["timestamp_ns"], "paired_target_end_ns": pairs[40][1]["timestamp_ns"],
        "common_candidate_targets": 41, "extra_targets_for_streetnvs_native_length": 8,
        "pairing": "most recent strictly earlier mapping RGB for each target; original irregular timestamps retained",
        "scope": "offline temporal proof; later mapping context may affect a generated clip",
        "variants": {
            "DIY": {"geometry_source": "mapping RGB-D and wheel odometry/TF only"},
            "DIY+StreetNVS": {"admission": "D has a separate causal-reference condition example; same target/trajectory pairing still required",
                              "native_window": 49, "evaluation_target_rgb_is_input": False},
            "DIY+AnyView-DVS": {"admission": "camera+source CPU input prepared", "native_window": 41,
                                "evaluation_target_rgb_is_input": False},
        },
        "optional_output": {"kind": "generated_rgb_visual_layer", "required": [
            "scene_id", "snapshot_id", "target_camera_id", "timestamp_ns", "observation_cutoff_ns",
            "model_commit", "weights_sha256", "generated_rgb_sha256", "support_mask_sha256", "generation_config",
        ], "may_change_map": False, "may_replace_original": False, "unknown_pixels_confirmed": False},
        "samples": [{"source": frame_description(src, obs_index), "target": frame_description(dst, target_index),
                     "source_to_target_ns": str(skew)} for src, dst, skew in pairs],
    }
    write_json(out / "comparison.json", matrix)
    return {"comparison_sha256": digest(out / "comparison.json"),
            "anyview_metadata_sha256": digest(episode / "metadata.json"),
            "native_anyview_frames": 41, "targets_available": 49,
            "min_source_to_target_ns": min(skew for _, _, skew in pairs),
            "max_source_to_target_ns": max(skew for _, _, skew in pairs)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--robot", type=lambda s: Path(s).resolve(), required=True)
    cli.add_argument("--out", type=lambda s: Path(s).resolve(), required=True)
    args = cli.parse_args()
    if args.out.is_relative_to(REPO) or args.out.is_relative_to(args.robot):
        cli.error("Choose a private output outside the sources and checkout")
    try:
        print(json.dumps(prepare(args.robot, args.out)))
    except (OSError, ValueError, KeyError) as error:
        cli.exit(1, f"Comparison inputs rejected: {error}\n")


if __name__ == "__main__":
    main()
