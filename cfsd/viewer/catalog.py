"""Read unmodified DIY export bundles and optional observer sidecars."""

import json
import math
from pathlib import Path, PurePosixPath
import re

from .handoff import check_exposures, d_coordinates, originals, read_capture
from .enhancement import read_index, review_layers
from .generated import read_generated
from .recording import source_info
from .sync import synchronized_replay

MEDIA = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
    "webp": "image/webp", "mp4": "video/mp4", "webm": "video/webm", "ppm": "image/png",
}
VIDEO = {"mp4", "webm"}
KINDS = ("geometry", "ai_repair", "ai_completion")
COMPLETION_CLOCKS = ("completed_clock_domain", "completed_at_clock_domain", "completion_clock_domain")
PROJECTIONS = ("follow", "side", "bev")


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        result = json.load(stream)
    if not isinstance(result, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return result


def relative(base, name):
    if not isinstance(name, str) or not name or not re.fullmatch(r"[\w@./-]+", name, re.ASCII):
        raise ValueError("Use a portable relative asset path")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Asset path leaves its directory")
    root = base.resolve()
    resolved = (root / name).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Asset symlink leaves its directory")
    return resolved


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise ValueError("Expected a portable identifier")
    return value


def snapshot_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.@:-]{1,140}", value):
        raise ValueError("Invalid snapshot ID")
    return value


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty label")
    return value


def ns(value):
    if type(value) is int and value >= 0:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,24}", value):
        return value
    raise ValueError("Expected a nonnegative integer timestamp")


def stamp(value, domain):
    return None if value is None else {"ns": ns(value), "clock_domain": label(domain)}


def completion(data):
    unix_aliases = {"unix", "unix_utc", "unix_epoch_ns"}
    values = {label(data[key]) for key in COMPLETION_CLOCKS if data.get(key) is not None}
    if values & unix_aliases:
        values = (values - unix_aliases) | {"unix_epoch_ns"}
    if len(values) > 1:
        raise ValueError("Conflicting completion clock domains")
    return stamp(data.get("completed_at_ns"), next(iter(values), None))


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def layer_observation(layer, observed):
    if layer.get("observed_until_ns") is None:
        return None
    if not observed:
        raise ValueError("Layer observation requires a snapshot cutoff")
    clocks = {label(layer[key]) for key in ("clock_domain", "observation_clock_domain") if layer.get(key)}
    if clocks and clocks != {observed["clock_domain"]}:
        raise ValueError("Layer observation clock does not match the snapshot")
    candidate = stamp(layer["observed_until_ns"], observed["clock_domain"])
    if candidate["clock_domain"] != observed["clock_domain"] or int(candidate["ns"]) > int(observed["ns"]):
        raise ValueError("Layer references observations outside this snapshot")
    return candidate


def d_scene(root, capture=None, index=None):
    """Map the published D index/source pair without copying or rewriting its bundles."""
    if index is None:
        index = read_json(relative(root, "web/index.json"))
    scene_id = token(index["scene_id"])
    domain = label(index["clock_domain"])
    records = []
    source_type = None
    coordinates = None
    provenance = None
    if capture and capture["identity"] != (scene_id, domain):
        raise ValueError("B and D scene identity or clock differs")
    if capture and index.get("input_sha256") is not None and index["input_sha256"] != capture["input_sha256"]:
        raise ValueError("B and D recording hashes differ")
    for item in index["snapshots"]:
        name = token(item["path"])
        bundle = f"web/{name}"
        build = f"build/{name}"
        source = read_json(relative(root, f"{build}/source.json"))
        cutoff = ns(item["observation_cutoff_ns"])
        if (source["scene_id"] != scene_id or source["clock_domain"] != domain
                or source["snapshot_id"] != item["snapshot_id"]
                or ns(source["observation_cutoff_ns"]) != cutoff
                or source["axes"] != "FLU" or source["units"] != "m"):
            raise ValueError("D source and replay index disagree")
        if source_type is not None and source_type != source["source"]:
            raise ValueError("D snapshot sources differ")
        coordinate = d_coordinates(source, capture)
        if coordinates is not None and coordinates != coordinate:
            raise ValueError("D snapshots changed local map origin")
        coordinates = coordinate
        source_type = source["source"]
        provenance = capture["source"] if capture else source_info(
            source_type, source.get("source_descriptor") or source.get("source_profile"))
        if capture:
            check_exposures(capture, source["source_frames"])
        observed = ns(source["observed_until_ns"])
        if int(observed) > int(cutoff):
            raise ValueError("D observations exceed the published cutoff")
        frames = []
        for frame in source["source_frames"]:
            rgb, last = ns(frame["rgb_ns"]), ns(frame["last_ns"])
            if not int(rgb) <= int(last) <= int(observed):
                raise ValueError("D source frame exposures exceed the observation cutoff")
            frames.append({"frame_id": frame["frame_id"], "camera_id": frame["camera_id"],
                           "captured_at_ns": rgb})
        bundle_root = relative(root, bundle)
        build_root = relative(root, build)
        timeline = read_json(relative(bundle_root, "timeline.json"))
        camera_photos = originals(source, build_root, bundle_root, timeline, capture, relative, ns)
        projected = {name: {"path": f"{build}/{view['support']}", "polarity": "white_observed"}
                     for name, view in source["views"].items() if name in PROJECTIONS and view.get("support")}
        records.append({
            "snapshot_id": source["snapshot_id"], "bundle": bundle,
            "frame_index": len(timeline["frames"]) - 1, "clock_domain": domain,
            "observed_until_ns": observed, "source_frames": frames,
            "observation_cutoff_ns": cutoff,
            "camera_photos": camera_photos,
            "layers": {"geometry": {"masks": projected}},
        })
    return {"scene_id": scene_id, "title": f"D 几何 · {scene_id}", "source": provenance["legacy_source"] if provenance else source_type,
            "source_profile": provenance, "coordinates": coordinates,
            "input_sha256": capture.get("input_sha256") if capture else index.get("input_sha256"),
            "primary_camera_id": capture["primary_camera_id"] if capture else (index.get("primary_camera_id") or source.get("front_camera_id")),
            "scope": "cutoff", "map_frame": f"{scene_id}_local_flu",
            "map_origin_m": (coordinates["source_origin_m"] or coordinates["d_origin_in_input_m"]) if coordinates else None,
            "snapshots": records}


def upstream_scene(bundle, timeline):
    metadata = relative(bundle, "scene_metadata.json")
    if not metadata.is_file():
        return {"scene_id": "upstream", "title": timeline.get("title", "DIY 场景"),
                "source": "unspecified", "scope": "offline_full_sequence",
                "snapshots": [{"snapshot_id": f"frame-{i:05d}", "bundle": bundle.name,
                               "frame_index": i} for i in range(len(timeline["frames"]))]}

    source = read_json(metadata)
    if source.get("schema_version") != "0.1" or source["assets"]["timeline_url"] != "timeline.json":
        raise ValueError("Unrecognized A export metadata")
    if source["assets"]["static_url"] != (timeline.get("static") or "static.spz"):
        raise ValueError("A sidecar and timeline static map disagree")
    scene_id = token(source["scene_id"])
    parent_id = snapshot_id(source["snapshot_id"])
    domain = label(source["capture_clock_domain"])
    overall = int(ns(source["observed_until_ns"]))
    mapping = source["clock_mapping"]
    origin = ns(mapping["timeline_origin_ns"])
    rows = source["source_frames"]
    by_id = {row["source_frame_id"]: ns(row["timestamp_ns"]) for row in rows}
    if len(rows) != len(timeline["frames"]) or len(by_id) != len(rows):
        raise ValueError("A sidecar requires unique capture rows for its timeline")
    records = []
    for i, (row, frame) in enumerate(zip(rows, timeline["frames"])):
        if (row["timeline_index"] != i or row.get("front_url") != frame.get("front")
                or row.get("objects_url") != frame.get("objects")):
            raise ValueError("A source row does not match the DIY timeline")
        front = row["source_frame_id"]
        referenced = list(dict.fromkeys(key for key in (front, row.get("object_source_frame_id")) if key))
        observed = max(int(by_id[key]) for key in referenced)
        if observed > overall:
            raise ValueError("A frame exceeds its published observation cutoff")
        records.append({
            "snapshot_id": f"{parent_id}@{front}", "parent_snapshot_id": parent_id,
            "bundle": bundle.name, "frame_index": i,
            "clock_domain": domain, "observed_until_ns": str(observed),
            "front_frame_id": front,
            "source_frames": [{"frame_id": key, "captured_at_ns": by_id[key]} for key in referenced],
            "completed_at_ns": source.get("completed_at_ns"),
            "completion_clock_domain": source.get("completion_clock_domain"),
        })
    result = {"scene_id": scene_id, "title": "A 原版导出 · " + timeline.get("title", "DIY 场景"),
              "source": source["source"], "scope": "offline_full_sequence",
              "map_frame": f"{scene_id}_local_flu", "snapshots": records}
    if mapping.get("utc_anchor_ns") is not None:
        result["clock_mapping"] = {"clock_domain": domain, "anchor_ns": origin,
                                   "unix_epoch_ns": ns(mapping["utc_anchor_ns"])}
    return result


class Library:
    def __init__(self, manifest=None, bundle=None, d_export=None, b_capture=None, c_results=None, *,
                 d_index=None, previous=None, live_cutoff=None, c_review=None, generated_review=None):
        self.bundles = list(previous.bundles) if previous else []
        self.bundle_numbers = dict(previous.bundle_numbers) if previous else {}
        self.bundle_assets = dict(previous.bundle_assets) if previous else {}
        self.layer_assets = dict(previous.layer_assets) if previous else {}
        self.media_keys = {path: key for key, path in self.layer_assets.items()}
        self.scenes = []
        if d_export:
            self.scenes.append(self.load_recording(d_export, b_capture, c_results, d_index, live_cutoff,
                                                   c_review, generated_review))
        elif bundle:
            bundle = bundle.resolve()
            timeline = read_json(relative(bundle, "timeline.json"))
            self.scenes.append(self.scene(bundle.parent, upstream_scene(bundle, timeline)))
        else:
            manifest = manifest.resolve()
            data = read_json(manifest)
            if data.get("schema_version") == "2.0":
                spec = data["recording"]
                self.scenes.append(self.load_recording(relative(manifest.parent, spec["d_export"]),
                    relative(manifest.parent, spec["b_capture"]) if spec.get("b_capture") else None,
                    relative(manifest.parent, spec["c_results"]) if spec.get("c_results") else None))
            elif data.get("schema_version") == "0.1" and data.get("scenes"):
                self.scenes = [self.scene(manifest.parent, s) for s in data["scenes"]]
            else:
                raise ValueError("Expected observer library v0.1 or v2.0")
        if len({s["scene_id"] for s in self.scenes}) != len(self.scenes):
            raise ValueError("Duplicate scene ID")

    def load_recording(self, d_export, b_capture, c_results, d_index=None, live_cutoff=None,
                       c_review=None, generated_review=None):
        root = d_export.resolve()
        if d_index is None:
            d_index = read_json(relative(root, "web/index.json"))
        capture = read_capture(b_capture.resolve(), read_json, relative, ns) if b_capture else None
        scene = self.scene(root, d_scene(root, capture, d_index))
        if capture:
            groups_path = relative(b_capture.resolve(), "sync_groups.json")
            groups = read_json(groups_path) if groups_path.is_file() else None
            scene["sensor_replay"] = synchronized_replay(
                capture, scene["snapshots"], groups, self.media, root, ns, live_cutoff)
        if c_review:
            reviews = review_layers(c_review.resolve(), root, d_index, read_json, relative, ns, self.media)
            for snapshot in scene["snapshots"]:
                snapshot["reviews"] = reviews.get(snapshot["snapshot_id"], [])
        if generated_review:
            try:
                scene["generated_views"] = read_generated(
                    generated_review.resolve(), root, d_index, scene, read_json, relative, ns, self.media)
            except (ValueError, OSError, KeyError, TypeError) as error:
                scene["generated_views"] = []
                scene["generated_error"] = str(error)
        if c_results:
            scene_id, results = read_index(c_results.resolve(), relative(root, "build"), read_json, relative)
            if scene_id != scene["scene_id"]:
                raise ValueError("C index is for another scene")
            snapshots = {item["snapshot_id"]: item for item in scene["snapshots"]}
            for (sid, view), row in results.items():
                if sid not in snapshots:
                    raise ValueError("C result is for an unknown D snapshot")
                snapshot = snapshots[sid]
                observed = layer_observation(row, snapshot["observed"])
                if not set(row["source_ids"]) <= {item["frame_id"] for item in snapshot["source_frames"]}:
                    raise ValueError("C result references an unknown observation")
                for kind, mask in row["masks"].items():
                    if row["enhanced"] is None:
                        continue
                    # Category membership is not an observation-support mask.
                    descriptor = self.media(root, {"path": mask})
                    descriptor["polarity"] = "white_changed"
                    layer = {"media": self.media(root, {"path": row["enhanced"]}), "mask": descriptor,
                             "comparison": self.media(root, {"path": row["original"]}), "observed": observed,
                             "backend": row["backend"], "completed": completion(row)}
                    snapshot["layers"].setdefault(kind, {"projections": {}})["projections"][view] = layer
        return scene

    def register_bundle(self, folder):
        if folder in self.bundle_numbers:
            index = self.bundle_numbers[folder]
            return index, self.bundles[index]
        timeline_path = relative(folder, "timeline.json")
        timeline = read_json(timeline_path)
        frames = timeline.get("frames")
        if not isinstance(frames, list) or not frames:
            raise ValueError("DIY timeline has no frames")
        previous = None
        aliases = {"timeline.json": timeline_path}
        for frame in frames:
            t = frame.get("t")
            pose = frame.get("T_we")
            if not finite(t) or (previous is not None and t <= previous):
                raise ValueError("DIY timeline must have increasing relative seconds")
            if not isinstance(pose, list) or len(pose) != 16 or not all(map(finite, pose)):
                raise ValueError("Expected row-major 4×4 T_we")
            previous = t
            for name, formats in ((frame.get("objects"), {"spz"}), (frame.get("front"), set(MEDIA) - VIDEO)):
                if name:
                    path = relative(folder, name)
                    if path.suffix[1:].lower() not in formats:
                        raise ValueError("Unsupported DIY frame asset format")
                    aliases[name] = path
        for name in (timeline.get("static") or "static.spz", timeline.get("static_lite")):
            if name:
                path = relative(folder, name)
                if path.suffix != ".spz":
                    raise ValueError("Expected SPZ static geometry")
                aliases[name] = path
        index = len(self.bundles)
        self.bundles.append(timeline)
        self.bundle_numbers[folder] = index
        self.bundle_assets[index] = aliases
        return index, timeline

    def media(self, root, item, mask=False):
        if item is None:
            return None
        # Only the internal B/D adapter can construct a validated Path object.
        name = item["path"]
        path = name if isinstance(name, Path) else relative(root, name)
        suffix = path.suffix[1:].lower()
        declared = item.get("format", suffix)
        allowed = ({"png"} | VIDEO) if mask else set(MEDIA)
        if suffix != declared or suffix not in allowed:
            return {"status": "unsupported", "format": str(declared)}
        polarity = item.get("polarity")
        if mask and polarity not in {"white_observed", "white_unknown"}:
            return {"status": "unsupported", "format": suffix}
        if not path.is_file():
            return {"status": "missing", "format": suffix}
        key = self.media_keys.get(path)
        if key is None:
            key = str(len(self.layer_assets))
            self.media_keys[path] = key
            self.layer_assets[key] = path
        return {
            "status": "available", "url": f"/layers/{key}", "format": suffix,
            "type": "video" if suffix in VIDEO else "image",
            **({"polarity": polarity} if mask else {}),
        }

    def layer(self, root, layer, sid, observed, kind, scene_id, source_frames):
        if layer.get("snapshot_id", sid) != sid:
            raise ValueError("Layer snapshot identity is invalid")
        if "result" not in layer:
            masks = layer.get("masks", {})
            if any(name not in PROJECTIONS for name in masks):
                raise ValueError("Unknown fixed mask projection")
            return {
                "media": self.media(root, layer.get("media")),
                "mask": self.media(root, layer.get("mask"), mask=True),
                "masks": {name: self.media(root, item, mask=True) for name, item in masks.items()},
                "completed": completion(layer),
                "observed": layer_observation(layer, observed),
            }
        path = relative(root, layer["result"])
        result = read_json(path)
        version = result.get("schema_version")
        if version not in {"0.1", "1.0"} or result.get("snapshot_id") != sid:
            raise ValueError("Expected a supported view_result for this snapshot")
        if version == "1.0" and result.get("scene_id") != scene_id:
            raise ValueError("Result scene does not match the snapshot")
        completed = completion(result)
        if result.get("status") != "ready":
            return {"media": None, "mask": None, "completed": completed, "observed": None}
        if result.get("generated") is not (kind != "geometry"):
            raise ValueError("Result generated flag conflicts with layer provenance")
        if version == "1.0" and result.get("content_kind") != (
            "geometry_reconstruction" if kind == "geometry" else kind
        ):
            raise ValueError("B result content_kind conflicts with layer provenance")
        layer_time = layer_observation(result, observed)
        if not layer_time:
            raise ValueError("Ready result needs an observation cutoff")
        if version == "1.0":
            known = {frame["frame_id"]: int(frame["captured"]["ns"]) for frame in source_frames}
            for frame in result.get("source_frames", []):
                earliest = known.get(frame["frame_id"])
                used = int(ns(frame["observed_until_ns"]))
                if earliest is None or not earliest <= used <= int(layer_time["ns"]):
                    raise ValueError("B result source frame is outside the snapshot sources")
        media = result.get("rgb_path") or result.get("video_path")
        mask = result.get("observed_mask_path")
        descriptor = self.media(path.parent, {"path": mask, "polarity": layer.get("mask_polarity")},
                                mask=True) if mask else None
        if version == "1.0" and (observed_masks := result.get("observed_masks")):
            frames = observed_masks.get("frames", [])
            polarity = {"white_is_observed": "white_observed", "white_is_unknown": "white_unknown"}.get(observed_masks.get("polarity"))
            descriptor = self.sequence_mask(path.parent, frames, polarity, bool(result.get("video_path")))
        projection = result.get("view_type")
        return {
            "media": self.media(path.parent, {"path": media}) if media else None,
            "mask": descriptor if kind != "geometry" or projection not in PROJECTIONS else None,
            "masks": {projection: descriptor} if kind == "geometry" and projection in PROJECTIONS else {},
            "completed": completed,
            "observed": layer_time,
            "freshness": result.get("freshness"),
        }

    def sequence_mask(self, folder, frames, polarity, video):
        if not frames or not polarity or (len(frames) != 1 and not video):
            return {"status": "unsupported", "format": "B per-frame sequence"}
        previous = -1
        items = []
        for index, frame in enumerate(frames):
            present = ns(frame.get("presentation_time_ns"))
            if type(frame.get("frame_index")) is not int or frame["frame_index"] != index or int(present) <= previous:
                raise ValueError("B masks need increasing presentation time and consecutive indices")
            previous = int(present)
            asset = self.media(folder, {"path": frame["path"], "polarity": polarity, "format": "png"}, mask=True)
            items.append({"presentation_time_ns": present, "frame_index": index, **asset})
        if not video:
            if items[0]["presentation_time_ns"] != "0":
                return {"status": "unsupported", "format": "B image mask time"}
            return items[0]
        return {"status": "available", "type": "sequence", "polarity": polarity, "frames": items}

    def scene(self, root, spec):
        scene_id = token(spec["scene_id"])
        scope = spec["scope"]
        if scope not in {"offline_full_sequence", "cutoff"}:
            raise ValueError("Unknown geometry scope")
        source = source_info(spec.get("source", "unspecified"), spec.get("source_profile"))
        scene = {
            "scene_id": scene_id, "title": label(spec["title"]), "scope": scope,
            "source": source["legacy_source"], "source_profile": source,
            "map_frame": spec.get("map_frame"),
            "clock_anchor": None, "clock_mapping": None, "snapshots": [],
        }
        if isinstance(spec.get("coordinates"), dict):
            scene["coordinates"] = spec["coordinates"]
        if (input_hash := spec.get("input_sha256")) is not None:
            if not isinstance(input_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", input_hash):
                raise ValueError("Invalid recording SHA-256")
            scene["input_sha256"] = input_hash
        if spec.get("primary_camera_id"):
            scene["primary_camera_id"] = token(spec["primary_camera_id"])
        if scene["map_frame"] is not None:
            label(scene["map_frame"])
        if (origin := spec.get("map_origin_m")) is not None:
            if not isinstance(origin, list) or len(origin) != 3 or not all(map(finite, origin)):
                raise ValueError("Invalid map origin")
            scene["map_origin_m"] = origin
        if (anchor := spec.get("clock_anchor")) is not None:
            if scene["source_profile"]["nature"] not in {"synthetic", "simulated"}:
                raise ValueError("A fixture clock requires a synthetic source")
            scene["clock_anchor"] = stamp(anchor["now_ns"], anchor["clock_domain"])
        if (mapping := spec.get("clock_mapping")) is not None:
            scene["clock_mapping"] = {
                "clock_domain": label(mapping["clock_domain"]),
                "anchor_ns": ns(mapping["anchor_ns"]),
                "unix_epoch_ns": ns(mapping["unix_epoch_ns"]),
            }
        ids, cutoffs = set(), {}
        most_recent = None
        for record in spec["snapshots"]:
            sid = snapshot_id(record["snapshot_id"])
            bundle, timeline = self.register_bundle(relative(root, record["bundle"]))
            index = record["frame_index"]
            if sid in ids or type(index) is not int or not 0 <= index < len(timeline["frames"]):
                raise ValueError("Duplicate snapshot ID or invalid DIY frame index")
            ids.add(sid)
            frame = timeline["frames"][index]
            observed = stamp(record.get("observed_until_ns"), record.get("clock_domain"))
            received = stamp(record.get("received_at_ns"), record.get("received_clock_domain"))
            source_frames = []
            for source in record.get("source_frames", []):
                captured = stamp(source["captured_at_ns"], source.get("clock_domain", record.get("clock_domain")))
                if not observed or captured["clock_domain"] != observed["clock_domain"] or int(captured["ns"]) > int(observed["ns"]):
                    raise ValueError("Source frame cannot be proven at or before this cutoff")
                source_frames.append({"frame_id": token(source["frame_id"]), "captured": captured,
                                      **({"camera_id": token(source["camera_id"])} if source.get("camera_id") else {})})
            if scope == "cutoff":
                if not observed or not source_frames or index != len(timeline["frames"]) - 1:
                    raise ValueError("Cutoff scene needs bounded sources and the last frame of its bundle")
                identity = observed["clock_domain"], observed["ns"]
                if bundle in cutoffs and cutoffs[bundle] != identity:
                    raise ValueError("Different cutoffs must use separate exported bundles")
                cutoffs[bundle] = identity
            if observed:
                if most_recent and (observed["clock_domain"] != most_recent["clock_domain"]
                                    or int(observed["ns"]) < int(most_recent["ns"])):
                    raise ValueError("Snapshot order must be chronological in one known clock domain")
                most_recent = observed
            layers = {}
            for kind, layer in record.get("layers", {}).items():
                if kind not in KINDS:
                    raise ValueError("Layer provenance is invalid")
                layers[kind] = self.layer(root, layer, sid, observed, kind, scene_id, source_frames)
            front = frame.get("front")
            front_captured = next((source["captured"] for source in source_frames
                                   if source["frame_id"] == record.get("front_frame_id")), None)
            if "front_frame_id" in record and not front_captured:
                raise ValueError("Front photo frame ID is absent from snapshot sources")
            cameras = []
            for photo in record.get("camera_photos", []):
                camera = token(photo["camera_id"])
                source = next((item for item in source_frames if item["frame_id"] == photo["frame_id"]), None)
                if not source or source.get("camera_id") != camera or source["captured"]["ns"] != photo["rgb_ns"]:
                    raise ValueError("Original photo does not match the snapshot source")
                asset = self.media(root, {"path": photo["file"]})
                if asset["status"] == "available" and asset["type"] == "image":
                    cameras.append({"camera_id": camera, "frame_id": source["frame_id"],
                                    "captured": source["captured"], "media": asset,
                                    "role": photo.get("role") or "other",
                                    "direction": photo.get("direction") or "unknown"})
            if "camera_photos" in record:
                front_view = next((photo for photo in cameras if photo["role"] == "front" and
                                  (not scene.get("primary_camera_id") or photo["camera_id"] == scene["primary_camera_id"])), None)
                front = front_view["media"]["url"] if front_view else None
                front_captured = front_view["captured"] if front_view else None
            elif front:
                front = f"/bundles/{bundle}/{front}"
            scene["snapshots"].append({
                "snapshot_id": sid, "bundle": bundle, "frame_index": index,
                "parent_snapshot_id": snapshot_id(record["parent_snapshot_id"]) if record.get("parent_snapshot_id") else None,
                "t": frame["t"], "observed": observed, "received": received,
                **({"cutoff": stamp(record["observation_cutoff_ns"], record["clock_domain"])}
                   if "observation_cutoff_ns" in record else {}),
                "source_frames": source_frames, "completed": completion(record),
                "front": front,
                "front_captured": front_captured, "layers": layers,
                **({"cameras": cameras} if "camera_photos" in record else {}),
            })
        if not scene["snapshots"]:
            raise ValueError("No snapshots in scene")
        return scene
