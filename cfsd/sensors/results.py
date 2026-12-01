"""Normalize legacy A–E view results into the DIY exchange format."""

from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile

import numpy as np
from PIL import Image

from .common import (
    binary_mask, clock_domain, depth_metres, identifier, int_ns, numeric_array, read_json, require,
    source_file, write_json,
)


KINDS = {"raw_observation", "geometry_reconstruction", "ai_repair", "ai_completion", "synthetic_fixture"}
STATUSES = {"pending", "running", "ready", "failed", "unavailable"}
BACKENDS = {"raw", "geometry", "streetnvs", "fixture", "difix", "view_synthesis"}


def _clock_alias(record, keys):
    domains = {clock_domain(record[key]) for key in keys if record.get(key) is not None}
    require(len(domains) <= 1, f"Conflicting clock aliases: {', '.join(keys)}")
    return domains.pop() if domains else None


def _error(value, status):
    if status not in {"failed", "unavailable"}:
        require(value is None, "Only failed or unavailable results can carry an error")
        return None
    if isinstance(value, str):
        return {"code": "legacy_error", "message": identifier(value.strip(), "error.message")}
    require(isinstance(value, dict), "Failure needs a code and message")
    return {key: identifier(value[key], f"error.{key}") for key in ("code", "message")}


def _kind(record, source, override):
    backend, generated = record["backend"], record["generated"]
    require(backend in BACKENDS and type(generated) is bool, "Unknown backend or generated flag")
    declared = record.get("content_kind")
    require(declared is None or override is None or declared == override, "Content kind declarations conflict")
    expected = {"raw": "raw_observation", "geometry": "geometry_reconstruction",
                "fixture": "synthetic_fixture"}.get(backend)
    kind = declared or override or expected
    if record["status"] == "ready":
        require(kind in KINDS, "Generated result needs explicit ai_repair or ai_completion classification")
        if expected is not None:
            require(kind == expected, "Content kind and backend conflict")
        else:
            require(kind in {"ai_repair", "ai_completion"}, "Unknown AI image operation")
    if kind == "synthetic_fixture":
        require(source == "synthetic", "Fixture result requires synthetic source")
    elif record["status"] == "ready":
        require(generated == (kind in {"ai_repair", "ai_completion"}), "Content kind and generated flag conflict")
    require(kind is None or kind in KINDS, "Unknown content kind")
    return kind


def _source_frames(raw, snapshot, observed, source_ids):
    ledger = {item["frame_id"]: item for item in snapshot["frames"]}
    require(len(ledger) == len(snapshot["frames"]), "Duplicate source frame IDs")
    if raw is not None and source_ids:
        require([item if isinstance(item, str) else item["frame_id"] for item in raw] == source_ids,
                "Explicit source frame IDs disagree with the producer")
    if raw is None:
        raw = source_ids or ([next(iter(ledger))] if observed is not None and len(ledger) == 1 else [])
    require(isinstance(raw, list), "source_frames must be a list")
    sources, seen = [], set()
    for item in raw:
        source = item if isinstance(item, dict) else {"frame_id": item}
        frame_id = source["frame_id"]
        require(frame_id in ledger and frame_id not in seen, "Unknown or duplicate result source frame")
        seen.add(frame_id)
        frame = ledger[frame_id]
        if source.get("camera_id") is not None:
            require(source["camera_id"] == frame["camera_id"], "Result source camera conflicts with capture")
        value = int_ns(source.get("observed_until_ns", frame["timestamp_ns"]), "source frame time")
        require(str(value) in frame["sensor_timestamps_ns"].values(), "Source frame time is not a recorded sample")
        sources.append({"frame_id": frame_id, "camera_id": frame["camera_id"], "observed_until_ns": str(value)})
    latest = max((int(item["observed_until_ns"]) for item in sources), default=None)
    require(observed == latest, "Result observation time must match its identified source frames")
    return sources


def _result_metadata(record, snapshot, declared_kind, source_ids):
    require(snapshot["schema_version"] == "1.0", "Expected DIY snapshot 1.0")
    status = record["status"]
    require(status in STATUSES, "Unknown result status")
    for key in ("scene_id", "snapshot_id", "source"):
        if key == "snapshot_id" or record.get(key) is not None:
            require(record.get(key) == snapshot[key], f"Result {key} differs from snapshot")
    request_id = identifier(record["request_id"], "request_id")
    request = next((r for r in snapshot["view_requests"] if r["request_id"] == request_id), None)
    require(request is not None and request["view_type"] == record["view_type"], "Unknown result request or view")
    obs_domain = clock_domain(snapshot["observation_clock_domain"])
    explicit = _clock_alias(record, ("observation_clock_domain", "clock_domain"))
    require(explicit is None or explicit == obs_domain, "Observation clock disagrees with capture")
    complete_domain = _clock_alias(record, ("completion_clock_domain", "completed_at_clock_domain",
                                             "completed_clock_domain"))
    completed = record.get("completed_at_ns")
    if completed is not None:
        completed = int_ns(completed, "completed_at_ns")
        require(complete_domain in {obs_domain, "unix_epoch_ns"}, "Missing or unknown completion clock")
    else:
        require(complete_domain is None, "Completion clock without completion time")
    observed = record.get("observed_until_ns")
    if observed is not None:
        observed = int_ns(observed, "observed_until_ns")
        require(observed <= int_ns(snapshot["observed_until_ns"], "snapshot observed", exchange=True),
                "Result observes beyond the snapshot")
        if completed is not None and complete_domain == obs_domain:
            require(completed >= observed, "Result completed before its observation in the same clock")
    require(status != "ready" or observed is not None, "Ready result requires an observation time")
    sources = _source_frames(record.get("source_frames"), snapshot, observed, source_ids)
    kind = _kind(record, snapshot["source"], declared_kind)
    freshness = record.get("freshness", "historical")
    require(freshness in {"historical", "current_confirmed"}, "Unknown result freshness")
    if freshness == "current_confirmed":
        confirmed_sources = {frame["frame_id"] for frame in snapshot["frames"]
                             if frame["freshness"] == "current_confirmed"}
        require(kind in {"raw_observation", "geometry_reconstruction"} and sources
                and {frame["frame_id"] for frame in sources} <= confirmed_sources,
                "Current result requires confirmed source observations")
    timings = record.get("timings_ms")
    require(timings is None or (isinstance(timings, dict) and
            all(type(v) in (int, float) and 0 <= v < float("inf") for v in timings.values())),
            "Invalid result timings")
    return {
        "schema_version": "1.0", "scene_id": snapshot["scene_id"], "snapshot_id": snapshot["snapshot_id"],
        "source": snapshot["source"], "request_id": request_id, "view_type": request["view_type"],
        "backend": record["backend"], "status": status, "content_kind": kind, "freshness": freshness,
        "generated": record["generated"], "source_frames": sources,
        "observation_clock_domain": obs_domain, "observed_until_ns": None if observed is None else str(observed),
        "completion_clock_domain": complete_domain, "completed_at_ns": None if completed is None else str(completed),
        "error": _error(record.get("error"), status), "timings_ms": timings,
    }, (request["image_width"], request["image_height"])


def _video_timeline(path, size):
    require(path.suffix.lower() == ".mp4", "Only local MP4 video is supported")
    command = [
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-threads", "1", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,time_base:frame=best_effort_timestamp", "-show_frames",
        "-of", "json", str(path),
    ]
    run = subprocess.run(command, capture_output=True, text=True)
    require(run.returncode == 0, f"ffprobe {path.name}: {run.stderr.strip()}")
    info = json.loads(run.stdout)
    streams = info.get("streams", [])
    require(len(streams) == 1 and (streams[0]["width"], streams[0]["height"]) == size,
            "Video dimensions differ from the target")
    stamps = [int(frame["best_effort_timestamp"]) for frame in info.get("frames", [])]
    require(stamps and all(a < b for a, b in zip(stamps, stamps[1:])), "Video requires increasing frame PTS")
    time_base = Fraction(streams[0]["time_base"])
    return [(t - stamps[0]) * time_base for t in stamps]


def _video_masks(path, size, count):
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-threads", "1",
        "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough", "-threads", "1",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    width, height = size
    pixels = width * height * 3
    with TemporaryFile() as stderr, subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderr) as process:
        with process.stdout:
            for _ in range(count):
                raster = process.stdout.read(pixels)
                require(len(raster) == pixels, "Missing decoded mask video frame")
                values = np.frombuffer(raster, dtype=np.uint8).reshape(height, width, 3)
                require(np.equal(values, values[..., :1]).all(), "Mask video must be grayscale")
                yield values[..., 0] >= 128
            require(not process.stdout.read(1), "Extra decoded mask video frame")
        if process.wait() != 0:
            stderr.seek(0)
            require(False, f"FFmpeg {path.name}: {stderr.read().decode(errors='replace')}")


def _assets(root, stage, record, size, snapshot_result):
    keys = ("rgb_path", "video_path", "depth_path", "observed_mask_path")
    values = {key: None for key in keys if key != "observed_mask_path"}
    values["observed_masks"] = None
    if snapshot_result["status"] != "ready":
        require(not any(record.get(key) for key in keys), "Nonready result declares view media")
        return values
    require(bool(record.get("rgb_path")) != bool(record.get("video_path")), "Ready result needs exactly one RGB or video")
    require(record.get("observed_mask_path") is not None, "Ready result requires observed support")
    require(record.get("mask_polarity", "white_is_observed") == "white_is_observed"
            and record.get("white_means", "observed") == "observed", "Unknown or conflicting mask polarity")
    if record.get("rgb_path"):
        with Image.open(source_file(root, record["rgb_path"])) as image:
            require(image.size == size, "Result RGB dimensions differ from request")
            image.convert("RGB").save(stage / "rgb.png")
        values["rgb_path"] = "rgb.png"
        times = [Fraction(0)]
    else:
        path = source_file(root, record["video_path"])
        times = _video_timeline(path, size)
        shutil.copyfile(path, stage / "video.mp4")
        values["video_path"] = "video.mp4"
    source_mask = source_file(root, record["observed_mask_path"])
    if source_mask.suffix.lower() == ".png":
        require(len(times) == 1, "A PNG mask cannot stand in for a multi-frame video mask")
        rasters = iter([binary_mask(source_mask, size)])
    else:
        require(_video_timeline(source_mask, size) == times, "Mask video PTS do not match output video")
        rasters = _video_masks(source_mask, size, len(times))
    (stage / "masks").mkdir()
    masks = []
    for index, raster in enumerate(rasters):
        path = f"masks/{index:06d}.png"
        Image.fromarray(np.uint8(raster) * 255).save(stage / path)
        masks.append({"frame_index": index, "presentation_time_ns": str(round(times[index] * 1_000_000_000)),
                      "path": path})
    values["observed_masks"] = {"polarity": "white_is_observed", "frames": masks}
    if record.get("depth_path") is not None:
        require(len(times) == 1, "A single depth raster cannot accompany a multi-frame movie")
        depth = depth_metres(source_file(root, record["depth_path"]), size,
                             record["depth_unit"], record["depth_invalid_value"])
        np.save(stage / "depth.npy", depth, allow_pickle=False)
        values.update(depth_path="depth.npy", depth_unit="m", depth_invalid_value=0)
    return values


def normalize_result(result_path, snapshot_path, output, *, kind=None, source_ids=None):
    result_path = Path(result_path).resolve()
    record, snapshot = read_json(result_path), read_json(snapshot_path)
    require(record.get("schema_version") == "0.1",
            "Expected legacy view_result.json 0.1; use validate-c-view for a compound DIY-C view.json")
    canonical, size = _result_metadata(record, snapshot, kind, source_ids)
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a new result directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".diy-result-", dir=output.parent) as temporary:
        stage = Path(temporary) / "result"
        stage.mkdir()
        canonical.update(_assets(result_path.parent, stage, record, size, canonical))
        write_json(stage / "view_result.json", canonical)
        validate_result(stage / "view_result.json", snapshot_path)
        stage.rename(output)
    return canonical


def validate_result(path, snapshot_path):
    path = Path(path).resolve()
    result = read_json(path)
    require(result["schema_version"] == "1.0", "Expected DIY view result 1.0")
    require(all(key in result for key in ("rgb_path", "video_path", "depth_path", "observed_masks")),
            "Incomplete canonical result media fields")
    canonical, size = _result_metadata(result, read_json(snapshot_path), None, None)
    require(all(key in result and result[key] == value for key, value in canonical.items()), "Result metadata is not canonical")
    require("observed_mask_path" not in result, "Canonical result requires explicit per-frame masks")
    if result["status"] != "ready":
        require(all(result[key] is None for key in ("rgb_path", "video_path", "depth_path", "observed_masks")),
                "Nonready result declares view media")
        return result
    require(bool(result["rgb_path"]) != bool(result["video_path"]), "Ready result needs exactly one RGB or video")
    if result["rgb_path"]:
        with Image.open(source_file(path.parent, result["rgb_path"])) as image:
            require(image.size == size, "Result RGB dimensions differ from request")
            image.load()
        timeline = [Fraction(0)]
    else:
        timeline = _video_timeline(source_file(path.parent, result["video_path"]), size)
    masks = result["observed_masks"]
    require(masks["polarity"] == "white_is_observed" and len(masks["frames"]) == len(timeline),
            "Wrong mask polarity or frame count")
    paths = set()
    for index, mask in enumerate(masks["frames"]):
        timestamp = int_ns(mask["presentation_time_ns"], "mask presentation time", exchange=True)
        require(type(mask["frame_index"]) is int and mask["frame_index"] == index
                and timestamp == round(timeline[index] * 1_000_000_000) and mask["path"] not in paths,
                "Invalid mask frame index, time or path")
        paths.add(mask["path"])
        binary_mask(source_file(path.parent, mask["path"]), size)
    if result["depth_path"] is not None:
        require(len(timeline) == 1 and (result["depth_unit"], result["depth_invalid_value"]) == ("m", 0),
                "Invalid depth result convention")
        depth = numeric_array(source_file(path.parent, result["depth_path"]))
        require(depth.shape == size[::-1] and np.isfinite(depth).all() and (depth >= 0).all(),
                "Invalid normalized depth raster")
    return result


def validate_c_view(path):
    """Validate the published DIY-C format without assigning a synthetic request or collapsing its two masks."""
    path = Path(path).resolve()
    view = read_json(path)
    geometry_path = source_file(path.parent, view["geometry"])
    geometry = read_json(geometry_path)
    for key in ("scene_id", "snapshot_id", "frame_id", "source_frame_ids", "observation_cutoff_ns",
                "observed_until_ns", "source", "sequence", "t", "time_mapping"):
        require(view.get(key) == geometry.get(key), f"DIY-C geometry and enhancement conflict on {key}")
    require(view["source_kind"] == geometry["rgb_kind"] == "geometry_reconstruction"
            and view["source_frame_kind"] == "original_observation", "Unknown DIY-C source lineage")
    ids = view["source_frame_ids"]
    require(isinstance(ids, list) and ids and len(set(ids)) == len(ids), "Invalid DIY-C source frame list")
    for frame_id in ids:
        identifier(frame_id, "source_frame_id")
    obs_domain = _clock_alias(view, ("observation_clock_domain", "clock_domain"))
    require(obs_domain is not None and clock_domain(geometry["clock_domain"]) == obs_domain,
            "DIY-C geometry clock conflicts with result")
    completion_domain = _clock_alias(view, ("completion_clock_domain", "completed_at_clock_domain",
                                            "completed_clock_domain"))
    require(completion_domain == "unix_epoch_ns", "Unknown DIY-C completion clock")
    observed = int_ns(view["observed_until_ns"], "observed_until_ns", exchange=True)
    cutoff = int_ns(view["observation_cutoff_ns"], "observation_cutoff_ns", exchange=True)
    completed = int_ns(view["completed_at_ns"], "completed_at_ns", exchange=True)
    require(observed <= cutoff and (obs_domain != completion_domain or observed <= completed),
            "DIY-C time is inconsistent with its cutoff or completion")
    if view.get("time_mapping") is not None:
        mapping = view["time_mapping"]
        require(clock_domain(mapping["clock_domain"]) == obs_domain
                and int_ns(mapping["ns_per_second"], "ns_per_second", exchange=True) == 1_000_000_000,
                "Unknown DIY-C relative time mapping")
        int_ns(mapping["at_origin_ns"], "at_origin_ns", exchange=True)
        require(type(mapping["t_origin_s"]) in (int, float), "Invalid DIY-C relative time origin")
    require(view["input_confirmation"] == geometry["confirmation"]
            and view["input_confirmation"] in {"historical", "current_confirmed", "unconfirmed"},
            "Conflicting DIY-C input confirmation")
    with Image.open(source_file(geometry_path.parent, geometry["rgb_path"])) as image:
        size = image.size
        image.load()
    support = binary_mask(source_file(geometry_path.parent, geometry["support_path"]), size)
    masks = view["pixel_masks"]
    require(set(masks) == {"ai_repair", "ai_completion"}, "DIY-C requires separate repair and completion masks")
    repair, completion = [binary_mask(source_file(path.parent, masks[k]), size)
                          for k in ("ai_repair", "ai_completion")]
    require(not np.any(repair & ~support) and not np.any(completion & support), "DIY-C mask provenance conflicts")
    if view["enhanced_rgb"]:
        require(view["enhanced_confirmation"] == "unconfirmed", "DIY-C enhancement has unknown confirmation")
        with Image.open(source_file(path.parent, view["enhanced_rgb"])) as image:
            require(image.size == size, "DIY-C enhancement size differs from geometry")
            image.load()
    else:
        require(not repair.any() and not completion.any(), "DIY-C declares enhanced pixels without RGB")
    return {
        "scene_id": view["scene_id"], "snapshot_id": view["snapshot_id"], "source_frame_ids": ids,
        "observation_clock_domain": obs_domain, "observed_until_ns": str(observed),
        "completion_clock_domain": completion_domain, "completed_at_ns": str(completed),
        "input_confirmation": view["input_confirmation"], "enhanced_confirmation": view["enhanced_confirmation"],
        "support_pixels": int(support.sum()), "ai_repair_pixels": int(repair.sum()),
        "ai_completion_pixels": int(completion.sum()),
    }
