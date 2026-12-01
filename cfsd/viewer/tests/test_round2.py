from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from cfsd.viewer.catalog import Library
from cfsd.viewer.raster import ppm_as_png
from cfsd.viewer.recording import camera_heading, source_info, source_transform, transform_point
from cfsd.viewer.serve import video_range


class ProtocolTests(unittest.TestCase):
    def test_sources_describe_protocol_without_creating_a_capture(self):
        expected = {
            "synthetic": "synthetic", "isaac": "simulated",
            "rosbag": "unknown", "waymo": "replayed", "captured": "captured", "unspecified": "unknown",
        }
        for source, nature in expected.items():
            with self.subTest(source=source):
                self.assertEqual(source_info(source)["nature"], nature)
        packaged = source_info("rosbag", {"container": "mcap", "nature": "synthetic"})
        self.assertEqual(packaged["nature"], "synthetic")
        self.assertEqual(packaged["container"], "mcap")
        with self.assertRaises(ValueError):
            source_info("synthetic", {"nature": "real"})

    def test_protocol_only_inputs_pass_the_original_library_entry(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            (root / "scene").mkdir()
            pose = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
            (root / "scene/timeline.json").write_text(json.dumps({"frames": [{"t": 0, "T_we": pose}]}))
            for tag in ("rosbag", "isaac", "waymo"):
                manifest = root / "library.json"
                manifest.write_text(json.dumps({"schema_version": "0.1", "scenes": [{
                    "title": "protocol only", "scene_id": "protocol", "scope": "offline_full_sequence",
                    "source": tag, "snapshots": [{"snapshot_id": "only", "bundle": "scene", "frame_index": 0}],
                }]}))
                scene = Library(manifest=manifest).scenes[0]
                self.assertEqual(scene["source"], tag)
                self.assertIsNone(scene["snapshots"][0]["front"])

    def test_source_space_is_inverse_rotation_plus_both_origins(self):
        flu = [[0, -1, 0, 2], [1, 0, 0, 3], [0, 0, 1, 4], [0, 0, 0, 1]]
        transform = source_transform("world", flu, [10, 11, 12], [3, 4, 5])
        self.assertEqual(transform["source_origin_m"], [12, -11, 13])
        self.assertEqual(transform_point(transform["T_source_world_local"], [1, 2, 3]), [14, -12, 16])
        rdf_forward = [[0, 0, 1, 0], [-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1]]
        self.assertEqual(camera_heading(rdf_forward), "forward")

    def test_ppm_pixels_with_whitespace_prefix_are_not_consumed_as_header(self):
        data = b"P6\n# demo\n2 1\n255\n" + bytes([10, 32, 0, 255, 1, 7])
        out = ppm_as_png(data)
        self.assertTrue(out.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            ppm_as_png(data[:-1])

    def test_video_ranges(self):
        self.assertEqual(video_range("bytes=2-7", 12), (2, 8))
        self.assertEqual(video_range("bytes=3-", 12), (3, 12))
        self.assertEqual(video_range("bytes=-3", 12), (9, 12))
        self.assertEqual(video_range("bytes=1-2,7-8", 12), (0, 0))

    def test_mask_pts_integrity(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            for i in range(2):
                (root / f"mask{i}.png").touch()
            reader = Library.__new__(Library)
            reader.layer_assets = {}
            reader.media_keys = {}
            frames = [{"path": "mask0.png", "presentation_time_ns": "0", "frame_index": 0},
                      {"path": "mask1.png", "presentation_time_ns": "250000000", "frame_index": 1}]
            value = reader.sequence_mask(root, frames, "white_observed", True)
            self.assertEqual(value["type"], "sequence")
            self.assertEqual(value["frames"][1]["presentation_time_ns"], "250000000")
            with self.assertRaisesRegex(ValueError, "increasing"):
                reader.sequence_mask(root, [frames[0], frames[1] | {"presentation_time_ns": "0"}],
                                     "white_observed", True)
