"""Seal physically separate causal prefixes of a delivered observation and holdout."""

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from .capture_sequence import _index_hash
from .common import int_ns, read_json, require, source_file, write_json
from .timed_replay import MEDIA


NS = 1_000_000_000


def _sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _manifest(root, name):
    sums = root / "SHA256SUMS"
    checks = {}
    for line in sums.read_text().splitlines():
        digest, relative = line.split("  ", 1)
        require(relative not in checks, f"Duplicate input index entry: {relative}")
        checks[relative] = digest
    require(_sha(source_file(root, name)) == checks.get(name), f"Unsealed manifest: {name}")
    return read_json(root / name), checks, _sha(sums)


def _readiness(row):
    fields = ("timestamp_ns", "depth_timestamp_ns", "lidar_timestamp_ns", "pose_timestamp_ns")
    return max(int_ns(row[key], key) for key in fields if row.get(key) is not None)


def _copy(root, output, checks, path):
    original = source_file(root, path)
    require(_sha(original) == checks.get(path), f"Missing or changed checksum: {path}")
    target = output / path
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(original, target)


def _partition(root, destination, name, doc, checks, begin, end):
    frames = [row for row in doc["frames"] if int_ns(row["timestamp_ns"], "exposure") >= begin and _readiness(row) < end]
    require(frames, f"No causal frames in the prefix: {name}")
    destination.mkdir(parents=True)
    assets = {row[key] for row in frames for key in MEDIA if row.get(key)}
    assets.update(key for key in ("calibration.json", "source.json") if key in checks)
    for path in sorted(assets):
        _copy(root, destination, checks, path)
    chunk = {**doc, "frames": frames, "observation_cutoff_ns": str(max(map(_readiness, frames)))}
    if name == "capture.json":
        chunk["replay_duration_ns"] = str(end-begin)
    write_json(destination / name, chunk)
    return frames, _index_hash(destination)


def prepare(observed, evaluation, output, seconds=5):
    observed, evaluation, output = (Path(folder).resolve() for folder in (observed, evaluation, output))
    require(not output.exists() and len({observed, evaluation, output}) == 3
            and all(not a.is_relative_to(b) for a in (observed, evaluation, output)
                    for b in (observed, evaluation, output) if a != b),
            "Choose disjoint existing inputs and an unused output")
    require(type(seconds) is int and 0 < seconds <= 30, "Expected whole-second prefix of at most 30 s")
    mapping, mapping_checks, mapping_sha = _manifest(observed, "capture.json")
    heldout, heldout_checks, heldout_sha = _manifest(evaluation, "reference.json")
    require(all(mapping[key] == heldout[key] for key in ("scene_id", "snapshot_id", "clock_domain")),
            "Heldout partition is for a different capture")
    require(heldout.get("purpose") == "evaluation_only" or heldout.get("reconstruction_input") is False,
            "Expected a labeled evaluation partition")
    require({f["frame_id"] for f in mapping["frames"]}.isdisjoint(f["frame_id"] for f in heldout["frames"]),
            "Heldout exposure ID appears in mapping")
    begin = min(int_ns(r["timestamp_ns"], "source exposure") for r in mapping["frames"])
    end = begin + seconds * NS
    require(end <= int_ns(mapping["observation_cutoff_ns"], "available source cutoff") + 1,
            "Prefix extends past the source observation cutoff")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".capture-prefix-", dir=output.parent) as temp:
        stage = Path(temp) / "clip"
        mapped, mapped_sha = _partition(observed, stage / "observed", "capture.json", mapping, mapping_checks, begin, end)
        held, held_sha = _partition(evaluation, stage / "evaluation", "reference.json", heldout, heldout_checks, begin, end)
        result = {"clock_domain": mapping["clock_domain"], "start_ns": str(begin), "end_exclusive_ns": str(end),
                  "requested_seconds": seconds, "source_mapping_sha256": mapping_sha,
                  "source_evaluation_sha256": heldout_sha, "mapping_index_sha256": mapped_sha,
                  "evaluation_index_sha256": held_sha, "mapping_ids": [f["frame_id"] for f in mapped],
                  "evaluation_ids": [f["frame_id"] for f in held], "scope": "exact_prefix_with_no_future_assets"}
        write_json(stage / "prefix.json", result)
        stage.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=5)
    print(json.dumps(prepare(**vars(parser.parse_args()))))
