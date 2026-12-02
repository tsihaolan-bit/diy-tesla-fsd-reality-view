"""Stage bounded B capture manifests from a read-only directory or ZIP."""

import hashlib
import json
import re
import shutil
import zipfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from .__main__ import write_json
from .offline import digest, safe_path

RESOURCES = {
    "rgb_path": (".png", ".jpg", ".jpeg", ".ppm", ".bmp"),
    "depth_path": (".npy", ".png"),
    "lidar_path": (".npy", ".npz"),
    "valid_path": (".png",),
    "support_path": (".png",),
    "validity_path": (".png",),
    "rgb_valid_mask_path": (".png",),
    "dynamic_path": (".png",),
    "dynamic_mask_path": (".png",),
}
AUXILIARY_CLOCKS = {
    "depth_path": "depth_timestamp_ns", "lidar_path": "lidar_timestamp_ns",
    "valid_path": "valid_timestamp_ns", "validity_path": "validity_timestamp_ns",
    "support_path": "support_timestamp_ns",
    "rgb_valid_mask_path": "rgb_valid_mask_timestamp_ns", "dynamic_path": "dynamic_timestamp_ns",
    "dynamic_mask_path": "dynamic_mask_timestamp_ns",
}
EXCLUDED = {"answer", "answers", "evaluation", "eval", "ground_truth", "heldout", "holdout",
            "mesh", "meshes", "sealed", "truth", "usd"}


def relative_media(name, kind):
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or "\\" in name
            or path.suffix.lower() not in RESOURCES[kind]
            or any(part.casefold() in EXCLUDED for part in path.parts)):
        raise ValueError(f"Invalid {kind} observation path: {name}")
    return path.as_posix()


@contextmanager
def open_recording(path):
    if path.is_dir():
        yield lambda name: safe_path(path, name).open("rb")
    elif path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            members = archive.namelist()
            if len(set(members)) != len(members):
                raise ValueError("ZIP contains duplicate member names")
            manifests = [name for name in members if PurePosixPath(name).name == "capture.json"]
            if len(manifests) != 1:
                raise ValueError("ZIP needs exactly one B capture.json")
            directory = PurePosixPath(manifests[0]).parent
            if directory.is_absolute() or ".." in directory.parts:
                raise ValueError("Invalid ZIP capture directory")
            yield lambda name: archive.open((directory / name).as_posix())
    else:
        raise ValueError("Supply a B capture directory or ZIP. Convert a native ROS 2 bag with B first.")


def read_entry(access, name, *, optional=False):
    try:
        with access(name) as stream:
            return stream.read()
    except (FileNotFoundError, KeyError):
        if optional:
            return None
        raise ValueError(f"Missing recording file: {name}") from None


def wall_clock(recording, episode_recording=None):
    """Report recorder elapsed time without equating its epoch to this host."""
    episode_recording = episode_recording or {}

    def ns(value):
        if type(value) is int and 0 <= value <= 2**63 - 1:
            return value
        if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
            return ns(int(value))
        return None

    declared = ns(recording.get("capture_wall_duration_ns"))
    for meta, name in ((episode_recording, "episode.recording"), (recording, "recording.json")):
        domain = meta.get("wall_clock_domain")
        start = ns(meta.get("started_wall_ns"))
        end = ns(meta.get("finished_wall_ns"))
        if (meta.get("recording_complete") is not False and domain and start is not None
                and end is not None and end >= start):
            elapsed = str(end - start)
            if declared is not None and declared != end - start:
                raise ValueError("Conflicting recorder-wall durations")
            return {"capture_wall_duration_ns": elapsed, "capture_wall_metadata": name,
                    "capture_wall_clock_domain": domain, "capture_wall_basis": meta.get("wall_clock_basis"),
                    "capture_wall_start_ns": str(start), "capture_wall_end_ns": str(end),
                    "capture_wall_to_host_offset_ns": None}
    return {"capture_wall_duration_ns": str(declared) if declared is not None else None,
            "capture_wall_metadata": "recording.json" if declared is not None else None,
            "capture_wall_clock_domain": recording.get("wall_clock_domain") if declared is not None else None,
            "capture_wall_basis": recording.get("wall_clock_basis") if declared is not None else None,
            "capture_wall_start_ns": None, "capture_wall_end_ns": None, "capture_wall_to_host_offset_ns": None}


def prefix(access, output, seconds, *, authorized_isaac=False, episode=None):
    output.mkdir()
    raw_capture = read_entry(access, "capture.json")
    capture = json.loads(raw_capture)
    if capture["source"] == "isaac" and not authorized_isaac:
        raise ValueError("Isaac capture needs the user-authorized recording input")
    raw_calibration = read_entry(access, "calibration.json")
    recording_raw = read_entry(access, "recording.json", optional=True)
    recording = json.loads(recording_raw) if recording_raw else {}
    source_raw = read_entry(access, "source.json", optional=True)
    provenance = json.loads(source_raw) if source_raw else {}
    sums = read_entry(access, "SHA256SUMS", optional=True)
    expected = {}
    if sums is not None:
        for line in sums.decode().splitlines():
            value, name = line.split("  ", 1)
            if name in expected or not re.fullmatch("[a-f0-9]{64}", value):
                raise ValueError(f"Invalid source checksum entry: {name}")
            expected[name] = value
        for name, data in (("capture.json", raw_capture), ("calibration.json", raw_calibration),
                           ("recording.json", recording_raw), ("source.json", source_raw)):
            if data is not None and hashlib.sha256(data).hexdigest() != expected.get(name):
                raise ValueError(f"Source checksum differs for {name}")

    frames = capture["frames"]
    if not frames:
        raise ValueError("Recording has no source frames")
    start = int(recording.get("source_clock_origin_ns", min(int(f["timestamp_ns"]) for f in frames)))
    source_cutoff = int(capture["observation_cutoff_ns"])
    duration = seconds * 1_000_000_000 if seconds is not None else None
    nominal = recording.get("nominal_duration_ns")
    if duration is not None and nominal is not None and duration > int(nominal):
        raise ValueError(f"Requested {seconds}s exceeds documented recording duration")
    cutoff = min(source_cutoff, start + duration - 1) if duration is not None else source_cutoff
    selected = [f.copy() for f in frames if start <= int(f["timestamp_ns"]) <= cutoff]
    if not selected:
        raise ValueError(f"No exposures in {seconds}s recording prefix")
    by_camera = Counter(f["camera_id"] for f in selected)
    media = {}
    for f in selected:
        for kind in [key for key in f if key.endswith("_path") and f[key] is not None]:
            if kind not in RESOURCES:
                raise ValueError(f"Unexpected observation resource field: {kind}")
            stamp = AUXILIARY_CLOCKS.get(kind)
            if stamp and f.get(stamp) is not None and int(f[stamp]) > cutoff:
                f[kind] = None
                continue
            relative = relative_media(f[kind], kind)
            if relative not in media:
                target = safe_path(output, relative)
                target.parent.mkdir(parents=True, exist_ok=True)
                with access(relative) as source, target.open("wb") as dst:
                    shutil.copyfileobj(source, dst)
                media[relative] = digest(target)
                if sums is not None and media[relative] != expected.get(relative):
                    raise ValueError(f"Source checksum differs for {relative}")
    capture["frames"] = selected
    capture["observation_cutoff_ns"] = str(cutoff)
    source_snapshot = capture["snapshot_id"]
    if seconds is not None:
        capture["snapshot_id"] += f"-prefix-{seconds}s"
    for request in capture.get("view_requests", []):
        if request["snapshot_id"] != source_snapshot:
            raise ValueError("View request does not belong to the source recording")
        request["snapshot_id"] = capture["snapshot_id"]
    write_json(output / "capture.json", capture)
    (output / "calibration.json").write_bytes(raw_calibration)
    media.update((name, digest(output / name)) for name in ("capture.json", "calibration.json"))
    checksum = output / "SHA256SUMS"
    checksum.write_text("".join(f"{media[name]}  {name}\n" for name in sorted(media)), encoding="utf-8")
    sensor_times = [int(f["timestamp_ns"]) for f in selected]
    if duration is not None and nominal is None and max(sensor_times) - start < duration * .9:
        raise ValueError(f"Unproven {seconds}s prefix: observed source stops before 90% of the window")
    return {
        "scene_id": capture["scene_id"], "source": capture["source"], "source_snapshot_id": source_snapshot,
        "capture_provenance": capture.get("capture_provenance", recording.get("capture_provenance")),
        "clock_domain": capture["clock_domain"], "recording": recording.get("recording"),
        "recording_format": recording.get("format_version", capture["schema_version"]),
        "original_checksums_sha256": hashlib.sha256(sums).hexdigest() if sums else None,
        "original_capture_sha256": hashlib.sha256(raw_capture).hexdigest(),
        "prefix_sha256": digest(checksum), "source_frames_total": len(frames),
        "prefix_seconds": seconds, "source_nominal_duration_ns": nominal,
        **wall_clock(recording, (episode or {}).get("recording")),
        "source_descriptor": {key: value for key, value in {**recording, **provenance}.items() if key in {
            "data_class", "source_url", "archive_sha256", "sensor", "pose_source", "source_timestamp_basis",
            "rights", "source_license", "depth_source", "source_scene", "robot",
        }},
        "source_variant": recording.get("variant"),
        "seed": recording.get("seed"), "window_origin_ns": str(start),
        "prefix_cutoff_ns": str(cutoff), "earliest_exposure_ns": str(min(sensor_times)),
        "latest_exposure_ns": str(max(sensor_times)), "exposure_span_ns": str(max(sensor_times)-min(sensor_times)),
        "camera_counts": dict(by_camera), "file_count": len(media),
        "resolutions": sorted({(f["image_width"], f["image_height"]) for f in selected}),
    }
