import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cfsd.viewer.catalog import Library, relative
from cfsd.viewer.serve import ROOT, extended_viewer

CUTOFF = "1779999999010000013"
POSE = [1, 0, 0, 3, 0, 1, 0, 5, 0, 0, 1, 1, 0, 0, 0, 1]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class CatalogTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "web"
        self.timeline = {"title": "test", "frames": [{"t": 0.2345, "T_we": POSE, "front": "photo.jpg"}]}
        write(self.folder / "timeline.json", self.timeline)
        (self.folder / "photo.jpg").touch()
        self.record = {
            "snapshot_id": "snap", "bundle": "web", "frame_index": 0,
            "clock_domain": "camera_clock_ns", "observed_until_ns": CUTOFF,
            "source_frames": [{"frame_id": "frameA", "captured_at_ns": str(int(CUTOFF) - 7)}],
            "front_frame_id": "frameA", "received_at_ns": str(int(CUTOFF) + 15),
            "received_clock_domain": "receiver_ns",
        }
        self.scene = {
            "scene_id": "one", "title": "test", "scope": "cutoff",
            "source": "synthetic", "snapshots": [self.record],
        }
        self.manifest = self.root / "library.json"

    def load(self):
        write(self.manifest, {"schema_version": "0.1", "scenes": [self.scene]})
        return Library(manifest=self.manifest)

    def test_legacy_bundle_stays_readable_and_has_unknown_clock_and_source(self):
        lib = Library(bundle=self.folder)
        scene = lib.scenes[0]
        self.assertEqual(scene["scope"], "offline_full_sequence")
        self.assertEqual(scene["source"], "unspecified")
        snapshot = scene["snapshots"][0]
        self.assertEqual(snapshot["t"], 0.2345)
        self.assertIsNone(snapshot["observed"])
        self.assertIsNone(snapshot["front_captured"])
        self.assertEqual(lib.bundle_assets[0]["timeline.json"].read_bytes(),
                         (self.folder / "timeline.json").read_bytes())

    def test_independent_clocks_and_front_capture_keep_exact_decimal_nanoseconds(self):
        self.record["completed_at_ns"] = int(CUTOFF) + 8
        self.record["completed_clock_domain"] = "result_ns"
        self.record["completed_at_clock_domain"] = "result_ns"
        snap = self.load().scenes[0]["snapshots"][0]
        self.assertEqual(snap["observed"], {"ns": CUTOFF, "clock_domain": "camera_clock_ns"})
        self.assertEqual(snap["front_captured"]["ns"], str(int(CUTOFF) - 7))
        self.assertEqual(snap["received"]["clock_domain"], "receiver_ns")
        self.assertEqual(snap["completed"], {"ns": str(int(CUTOFF) + 8), "clock_domain": "result_ns"})
        self.record["completed_at_clock_domain"] = "unix_epoch_ns"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.load()

    def test_png_and_mp4_mask_and_unsupported_or_missing_degrade(self):
        for name in ("a.png", "a.mp4", "bad.bmp"):
            (self.root / name).touch()
        self.record["layers"] = {
            "geometry": {"mask": {"path": "a.png", "polarity": "white_observed"}},
            "ai_repair": {"mask": {"path": "a.mp4", "polarity": "white_unknown"}},
            "ai_completion": {"mask": {"path": "bad.bmp", "polarity": "white_unknown"}},
        }
        masks = self.load().scenes[0]["snapshots"][0]["layers"]
        self.assertEqual(masks["geometry"]["mask"]["type"], "image")
        self.assertEqual(masks["ai_repair"]["mask"]["type"], "video")
        self.assertEqual(masks["ai_repair"]["mask"]["polarity"], "white_unknown")
        self.assertEqual(masks["ai_completion"]["mask"]["status"], "unsupported")
        self.record["layers"]["geometry"]["mask"]["path"] = "absent.png"
        self.assertEqual(self.load().scenes[0]["snapshots"][0]["layers"]["geometry"]["mask"]["status"], "missing")

    def test_view_result_bridge_maps_legacy_clock_and_rejects_future_or_wrong_provenance(self):
        path = self.root / "result/view_result.json"
        result = {
            "schema_version": "0.1", "snapshot_id": "snap", "status": "ready",
            "generated": True, "observed_until_ns": CUTOFF, "completed_at_ns": int(CUTOFF) + 42,
            "completed_clock_domain": "generator_ns", "video_path": "image.webm",
            "observed_mask_path": "mask.mp4",
        }
        write(path, result)
        for name in ("image.webm", "mask.mp4"):
            (path.parent / name).touch()
        self.record["layers"] = {"ai_repair": {"result": "result/view_result.json",
                                               "mask_polarity": "white_unknown"}}
        layer = self.load().scenes[0]["snapshots"][0]["layers"]["ai_repair"]
        self.assertEqual(layer["media"]["type"], "video")
        self.assertEqual(layer["mask"]["format"], "mp4")
        self.assertEqual(layer["observed"]["ns"], CUTOFF)
        self.assertEqual(layer["completed"]["clock_domain"], "generator_ns")
        write(path, result | {"generated": False})
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.load()
        write(path, result | {"observed_until_ns": int(CUTOFF) + 1})
        with self.assertRaisesRegex(ValueError, "outside"):
            self.load()

    def test_cutoff_guards_future_frame_and_reuse_across_cutoffs(self):
        frame = self.record["source_frames"][0]
        frame["captured_at_ns"] = str(int(CUTOFF) + 1)
        with self.assertRaisesRegex(ValueError, "before this cutoff"):
            self.load()
        frame["captured_at_ns"] = CUTOFF
        self.scene["snapshots"].append(self.record | {
            "snapshot_id": "second", "observed_until_ns": str(int(CUTOFF) + 1),
        })
        with self.assertRaisesRegex(ValueError, "separate exported bundles"):
            self.load()

    def test_traversal_and_symlink_rejected_and_upstream_extension_uses_pins(self):
        (self.folder / "broken.png").symlink_to(self.root / "outside.png")
        for resource in ("../outside.png", "broken.png"):
            with self.subTest(resource=resource), self.assertRaises(ValueError):
                relative(self.folder, resource)
        base = ROOT / "viewer/viewer3d.html"
        original = base.read_bytes()
        rendered = extended_viewer(base, local_dependencies=True)
        self.assertIn(b"/deps/spark/dist/spark.module.min.js", rendered)
        self.assertIn(b"window.diyObserverBridge", rendered)
        self.assertEqual(base.read_bytes(), original)

    def test_d_index_joins_sources_and_keeps_published_id_and_projection(self):
        sid = f"yard-run@{CUTOFF}"
        write(self.root / "web/index.json", {
            "scene_id": "yard", "clock_domain": "fixture_capture_ns",
            "snapshots": [{"snapshot_id": sid, "path": "s00000", "observation_cutoff_ns": CUTOFF}],
        })
        write(self.root / "web/s00000/timeline.json", self.timeline)
        (self.root / "web/s00000/photo.jpg").touch()
        sidecar = self.root / "build/s00000/source.json"
        record = {
            "scene_id": "yard", "snapshot_id": sid, "clock_domain": "fixture_capture_ns",
            "observed_until_ns": CUTOFF, "observation_cutoff_ns": CUTOFF,
            "axes": "FLU", "units": "m", "world_origin_m": [12, -7, 0], "source": "synthetic",
            "source_frames": [{"frame_id": "obs-0", "camera_id": "front", "rgb_ns": CUTOFF,
                               "last_ns": CUTOFF}],
            "current_frames": ["obs-0"], "views": {"side": {"support": "mask.png"}},
        }
        write(sidecar, record)
        (sidecar.parent / "mask.png").touch()
        scene = Library(d_export=self.root).scenes[0]
        snapshot = scene["snapshots"][0]
        self.assertEqual(scene["map_origin_m"], [12, -7, 0])
        self.assertEqual(scene["scope"], "cutoff")
        self.assertEqual(snapshot["snapshot_id"], sid)
        self.assertEqual(snapshot["front_captured"]["ns"], CUTOFF)
        self.assertEqual(snapshot["layers"]["geometry"]["masks"]["side"]["polarity"], "white_observed")
        record["source_frames"][0]["last_ns"] = str(int(CUTOFF) + 1)
        write(sidecar, record)
        with self.assertRaisesRegex(ValueError, "exposures exceed"):
            Library(d_export=self.root)

    def test_a_sidecar_preserves_parent_and_uses_exact_nearest_object_source(self):
        timeline = self.timeline | {"frames": [
            {"t": 0, "T_we": POSE, "front": "photo.jpg", "objects": "later.spz"},
            {"t": .0833, "T_we": POSE, "objects": "later.spz"},
        ]}
        write(self.folder / "timeline.json", timeline)
        path = self.folder / "scene_metadata.json"
        metadata = {
            "schema_version": "0.1", "scene_id": "street", "snapshot_id": "parent",
            "source": "synthetic", "capture_clock_domain": "synthetic_elapsed", "observed_until_ns": "83333333",
            "clock_mapping": {"timeline_origin_ns": "0", "utc_anchor_ns": None},
            "assets": {"timeline_url": "timeline.json", "static_url": "static.spz"},
            "completed_at_ns": CUTOFF, "completion_clock_domain": "unix_utc",
            "source_frames": [{"source_frame_id": "f0", "timeline_index": 0, "timestamp_ns": "0",
                               "front_url": "photo.jpg", "objects_url": "later.spz", "object_source_frame_id": "f1"},
                              {"source_frame_id": "f1", "timeline_index": 1, "timestamp_ns": "83333333",
                               "objects_url": "later.spz", "object_source_frame_id": "f1"}],
        }
        write(path, metadata)
        scene = Library(bundle=self.folder).scenes[0]
        first = scene["snapshots"][0]
        self.assertEqual(first["snapshot_id"], "parent@f0")
        self.assertEqual(first["parent_snapshot_id"], "parent")
        self.assertEqual(first["front_captured"]["ns"], "0")
        self.assertEqual(first["observed"]["ns"], "83333333")
        self.assertEqual(first["completed"]["clock_domain"], "unix_epoch_ns")
        self.assertIsNone(scene["clock_mapping"])
        metadata["source_frames"][1]["objects_url"] = "wrong.spz"
        write(path, metadata)
        with self.assertRaisesRegex(ValueError, "does not match"):
            Library(bundle=self.folder)


if __name__ == "__main__":
    unittest.main()
