"""Expose E's B sidecar incrementally using only acknowledged feed media."""

import json
from pathlib import Path
from shutil import copyfile


def write_atomic(path, document):
    stage = path.with_suffix(".new")
    stage.write_text(json.dumps(document) + "\n", encoding="utf-8")
    stage.replace(path)


class ViewerInput:
    def __init__(self, path):
        self.path = path
        (path / "rgb").mkdir(parents=True)
        self.rows = []
        self.rig = {"cams": {}, "frames": {}}

    def ingest(self, packet_path):
        packet = json.loads(packet_path.read_bytes())
        h = packet["header"]
        for frame in packet["frames"]:
            camera = frame["camera_id"]
            c = self.rig["cams"]
            c[camera] = {"K": frame["K"], "size": [frame["image_width"], frame["image_height"]],
                         "T_ego_cam": frame["T_ego_camera"]}
            rgb = Path(frame["rgb_path"])
            target = self.path / "rgb" / rgb.name
            copyfile(packet_path.parent / rgb, target)
            camera_rows = self.rig["frames"].setdefault(camera, [])
            self.rows.append({"frame_id": frame["frame_id"], "camera_id": camera,
                              "timestamp_ns": frame["timestamp_ns"], "rig_index": len(camera_rows)})
            camera_rows.append([(int(frame["timestamp_ns"]) - int(h["origin_ns"])) / 1e9,
                                target.relative_to(self.path).as_posix(), frame["T_we"]])
        # The old snapshot references a strict prefix of the new Rig, so readers
        # can safely observe either side of this append.
        write_atomic(self.path / "rig.json", self.rig)
        write_atomic(self.path / "snapshot.json", {
            "schema_version": "2.0", "scene_id": h["scene_id"], "snapshot_id": h["snapshot_id"],
            "source": h["source"], "source_descriptor": h["source_descriptor"],
            "observation_clock_domain": h["clock_domain"], "time_origin_ns": h["origin_ns"],
            "source_world_frame": h["source_world_frame"], "primary_camera_id": h["front_camera_id"],
            "camera_order": list(self.rig["cams"]),
            "camera_metadata": {camera: {"orientation": h["camera_directions"][camera]}
                                for camera in self.rig["cams"]},
            "frames": self.rows, "T_flu_source_world": [[1, 0, 0, 0], [0, 1, 0, 0],
                                                       [0, 0, 1, 0], [0, 0, 0, 1]],
            "translation_origin_m": [row[3] for row in h["T_source_world_local"][:3]],
        })
