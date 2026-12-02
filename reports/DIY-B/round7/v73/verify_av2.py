"""Fingerprint the Pittsburgh inputs and exercise the author's unchanged AV2 loader."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image


AUTHOR_SHA = "f85a15bfb09632c1699358f60fde584cc8795bbe"
LOG_ID = "04994d08-156c-3018-9717-ba0e29be8153"
REQUIRED = ("calibration/intrinsics.feather", "calibration/egovehicle_SE3_sensor.feather", "city_SE3_egovehicle.feather")


def verify(author, log, output):
    author, log, output = (path.resolve() for path in (author, log, output))
    revision = subprocess.check_output(["git", "-C", author, "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(["git", "-C", author, "status", "--porcelain"], text=True)
    if revision != AUTHOR_SHA or status:
        raise ValueError("Expected the clean pinned author checkout")
    if log.name != LOG_ID or not log.is_dir() or output.exists() or output.is_relative_to(log):
        raise ValueError("Supply the exact log directory and a fresh output outside it")
    sys.path.insert(0, str(author))
    from rv.sources import AV2_CAMS, load_av2
    import pandas as pd

    table = pd.read_feather(log / REQUIRED[0]).set_index("sensor_name")
    pose_table = pd.read_feather(log / REQUIRED[2]).sort_values("timestamp_ns")
    scene = load_av2(str(log))
    if scene.cams != AV2_CAMS or not scene.master:
        raise ValueError("Author loader found no synchronized seven-camera samples")
    files = {name: log / name for name in REQUIRED}
    camera_summary = {}
    for camera in scene.cams:
        frames = scene.frames[camera]
        stamps = [int(Path(frame.path).stem) for frame in frames]
        if not stamps or any(a >= b for a, b in zip(stamps, stamps[1:])):
            raise ValueError(f"Missing or repeated exposure for {camera}")
        paths = [Path(frame.path) for frame in frames]
        expected_size = tuple(int(table.loc[camera][key]) for key in ("width_px", "height_px"))
        for index in (0, len(frames) // 2, len(frames) - 1):
            with Image.open(paths[index]) as image:
                if image.size != expected_size or image.format != "JPEG":
                    raise ValueError(f"Native image size/calibration mismatch: {paths[index]}")
                image.load()
        files.update((path.relative_to(log).as_posix(), path) for path in paths)
        camera_summary[camera] = {"source_frames": len(frames), "size_wh": expected_size,
                                  "exposure_ns": [str(stamps[0]), str(stamps[-1])],
                                  "K": frames[0].K.tolist(), "T_ego_camera": frames[0].T_ego_cam.tolist()}
    hashes = []
    size = 0
    for name, path in sorted(files.items()):
        if not path.resolve().is_relative_to(log):
            raise ValueError(f"Path escapes the log: {name}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        size += path.stat().st_size
        hashes.append(f"{digest}  {name}\n")
    manifest = "".join(hashes)
    report = {"author_sha": revision, "log_id": LOG_ID, "scene": scene.name, "files": len(files), "size_bytes": size,
              "input_sha256sums_sha256": hashlib.sha256(manifest.encode()).hexdigest(), "cameras": camera_summary,
              "synchronized_frames": len(scene.master),
              "max_matched_skew_ms": max(abs(scene.frames[name][matches[name]].t - stamp) * 1000
                                         for stamp, matches in scene.master for name in scene.cams),
              "master_duration_seconds": scene.master[-1][0] - scene.master[0][0],
              "pose_samples": len(pose_table),
              "pose_timestamp_ns": [str(int(pose_table.timestamp_ns.iloc[i])) for i in (0, -1)]}
    output.mkdir(parents=True)
    (output / "SHA256SUMS").write_text(manifest, encoding="utf-8")
    (output / "input.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("author", "log", "output"):
        parser.add_argument(field, type=Path)
    verify(**vars(parser.parse_args()))
