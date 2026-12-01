"""Read D's published generations and keep stable URLs for accepted assets."""

import json
from threading import Lock
import time

from .catalog import Library, ns, read_json, relative


MAX_BUNDLES = 64
MAX_MEDIA = 12000


class LiveLibrary:
    def __init__(self, root, capture, enhancements=None, final_cutoff=None):
        self.root = root.resolve()
        self.capture = capture
        self.enhancements = enhancements
        self.final_cutoff = final_cutoff
        self.library = None
        self.lock = Lock()
        self.seen = None
        self.index = None
        self.cutoff = None
        self.sequence = None
        self.discarded = 0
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
        if key == self.seen:
            return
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
                            d_index=index, previous=self.library, live_cutoff=int(cutoff))
        if len(candidate.layer_assets) > MAX_MEDIA:
            raise ValueError("D publication exceeds the session media limit")
        previous_bundles = self.bundle_assets
        for key, files in candidate.bundle_assets.items():
            if key not in previous_bundles:
                for path in files.values():
                    if not path.is_file() or path.stat().st_size == 0:
                        raise ValueError(f"D snapshot resource missing or empty: {path.name}")
        scene = candidate.scenes[0]
        final = scene["snapshots"][-1]["snapshot_id"] if newest == self.final_cutoff else None
        self.library = candidate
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
                self.discarded += 1
                self.state = self.state | {"status": "rejected", "discarded": self.discarded,
                                           "error": str(error)}
            return json.dumps(self.state).encode()
