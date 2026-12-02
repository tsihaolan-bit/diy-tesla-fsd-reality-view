"""Read D's published generations and keep stable URLs for accepted assets."""

import json
from threading import Lock
import time

from .catalog import Library, ns, read_json, relative, token
from .enhancement import digest
from .sync import synchronized_replay


MAX_BUNDLES = 64
MAX_MEDIA = 12000
MAX_BATCHES = 1200


def d_sensor_replay(library, root, trajectory, groups, cutoff):
    """Use only D's committed original index when no B archive is mounted."""
    scene = library.scenes[0]
    first = scene["snapshots"][0]
    identity = (scene["scene_id"], first["cutoff"]["clock_domain"])
    recording = first["snapshot_id"].split("@", 1)[0]
    primary = trajectory["front_camera_id"]
    cameras = {token(camera): {"camera_id": camera, "direction": direction,
                              "role": "front" if camera == primary else "other"}
               for camera, direction in trajectory["camera_directions"].items()}
    frames, sync = {}, []
    for group in groups:
        group_ns = ns(group["observed_until_ns"])
        if int(group_ns) > int(cutoff):
            raise ValueError("D original group exceeds its publication cutoff")
        members = {}
        for photo in group["originals"]:
            if not photo["available"]:
                continue
            camera, frame_id = token(photo["camera_id"]), token(photo["frame_id"])
            rgb = ns(photo["timestamp_ns"])
            path = relative(root, f"web/{photo['path']}")
            if path.is_file() and path not in library.media_keys and digest(path) != photo["sha256"]:
                raise ValueError("D original bytes differ from the published digest")
            if camera in members or frame_id in frames or camera not in cameras:
                raise ValueError("D original index repeats a frame or unknown camera")
            frames[frame_id] = {"camera_id": camera, "rgb_ns": rgb, "rig_index": len(frames),
                                "file": path}
            members[camera] = {"frame_id": frame_id, "timestamp_ns": rgb,
                               "rig_index": frames[frame_id]["rig_index"]}
        sync.append({"available_at_ns": group_ns, "members": members})
    capture = {"identity": identity, "snapshot_id": recording, "input_sha256": scene.get("input_sha256"),
               "time_origin_ns": min((row["rgb_ns"] for row in frames.values()), key=int, default=None),
               "source": scene["source_profile"], "recording": trajectory.get("source_descriptor"),
               "clock_mapping": scene.get("clock_mapping"), "cameras": cameras, "primary_camera_id": primary,
               "frames": frames}
    group_index = {"scene_id": identity[0], "observation_clock_domain": identity[1],
                   "snapshot_id": recording, "input_sha256": capture["input_sha256"], "groups": sync}
    return synchronized_replay(capture, scene["snapshots"], group_index, library.media, root, ns, int(cutoff))


class LiveLibrary:
    def __init__(self, root, capture, enhancements=None, final_cutoff=None, review=None, *, link_delay_ms=None,
                 generated_review=None):
        self.root = root.resolve()
        self.capture = capture
        self.enhancements = enhancements
        self.review = review
        self.link_delay_ms = link_delay_ms
        self.generated_review = generated_review
        self.final_cutoff = final_cutoff
        self.library = None
        self.lock = Lock()
        self.seen = None
        self.accepted = None
        self.retry_after = 0
        self.index = None
        self.cutoff = None
        self.sequence = None
        self.discarded = 0
        self.groups = []
        self.state = {"status": "waiting", "scene": None, "revision": 0,
                      "final_snapshot_id": None, "discarded": 0}

    @property
    def scenes(self):
        return self.library.scenes if self.library else []

    @property
    def bundle_assets(self):
        return self.library.bundle_assets if self.library else {}

    @property
    def layer_assets(self):
        return self.library.layer_assets if self.library else {}

    def inputs(self):
        pointer = self.root / "latest"
        if pointer.is_symlink() or pointer.is_dir():
            version = pointer.resolve(strict=True)
            if version.parent != (self.root / "versions").resolve():
                raise ValueError("D latest points outside its versions directory")
            event = read_json(relative(version, "event.json"))
            sequence = event["sequence"]
            if type(sequence) is not int or sequence < 0:
                raise ValueError("D event has invalid sequence")
            cutoff = ns(event["cutoff_ns"])
            index = relative(version, "index.json")
            key = (version, sequence)
        else:
            index = relative(self.root, "web/index.json")
            stat = index.stat()
            cutoff, sequence = None, None
            key = (index, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        return index, key, cutoff, sequence

    def refresh(self):
        try:
            path, key, cutoff, sequence = self.inputs()
        except FileNotFoundError as error:
            if self.library:
                self.state = self.state | {"status": "stale", "error": str(error)}
            return
        if key == self.accepted:
            if self.state["status"] != "live":
                self.state = {k: v for k, v in self.state.items() if k != "error"} | {"status": "live"}
            return
        if key == self.seen and time.monotonic() < self.retry_after:
            return
        if key != self.seen:
            self.retry_after = 0
        self.seen = key
        index = read_json(path)
        snapshots = index["snapshots"]
        if not snapshots:
            if self.library:
                raise ValueError("D publication dropped all accepted snapshots")
            return
        newest = ns(snapshots[-1]["observation_cutoff_ns"])
        cutoff = cutoff if cutoff is not None else newest
        if int(newest) > int(cutoff):
            raise ValueError("D geometry is newer than the published batch cutoff")
        if self.index and (
            index["scene_id"] != self.index["scene_id"]
            or index["clock_domain"] != self.index["clock_domain"]
            or snapshots[:len(self.index["snapshots"])] != self.index["snapshots"]
            or int(cutoff) < int(self.cutoff)
            or (self.sequence is not None and (sequence is None or sequence < self.sequence))
        ):
            raise ValueError("D publication is out of order or rewrites accepted history")
        if len(snapshots) > MAX_BUNDLES:
            raise ValueError("D publication exceeds the session snapshot limit")
        candidate = Library(d_export=self.root, b_capture=self.capture, c_results=self.enhancements,
                            d_index=index, previous=self.library, live_cutoff=int(cutoff), c_review=self.review,
                            generated_review=self.generated_review)
        scene = candidate.scenes[0]
        groups = self.groups
        if not self.capture:
            trajectory = read_json(relative(self.root, "web/trajectory.json") if sequence is None else
                                   relative(path.parent, "trajectory.json"))
            if sequence is None:
                groups = trajectory["groups"]
            elif sequence >= MAX_BATCHES:
                raise ValueError("D batch limit exceeded")
            else:
                groups = self.groups + [
                    read_json(relative(self.root, f"versions/{i:05d}/batch.json"))["trajectory"]
                    for i in range(len(self.groups), sequence + 1)]
            scene["sensor_replay"] = d_sensor_replay(candidate, self.root, trajectory, groups, cutoff)
        if len(candidate.layer_assets) > MAX_MEDIA:
            raise ValueError("D publication exceeds the session media limit")
        previous_bundles = self.bundle_assets
        for key, files in candidate.bundle_assets.items():
            if key not in previous_bundles:
                for path in files.values():
                    if not path.is_file() or path.stat().st_size == 0:
                        raise ValueError(f"D snapshot resource missing or empty: {path.name}")
        final = scene["snapshots"][-1]["snapshot_id"] if newest == self.final_cutoff else None
        self.library = candidate
        self.groups = groups
        self.accepted = key
        self.index, self.cutoff, self.sequence = index, cutoff, sequence
        self.state = {
            "status": "live", "scene": scene, "revision": self.state["revision"] + 1,
            "sequence": sequence, "cutoff_ns": cutoff, "final_snapshot_id": final,
            "received_unix_ms": time.time_ns() // 1000000, "discarded": self.discarded,
        }

    def response(self):
        with self.lock:
            try:
                self.refresh()
            except (KeyError, ValueError, OSError, TypeError) as error:
                if self.state["status"] != "rejected" or self.state.get("error") != str(error):
                    self.discarded += 1
                self.retry_after = time.monotonic() + 2
                self.state = self.state | {"status": "rejected", "discarded": self.discarded,
                                           "error": str(error)}
            return json.dumps(self.state | {"link_delay_ms": self.link_delay_ms}).encode()
