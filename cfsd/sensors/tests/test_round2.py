import copy
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from cfsd.sensors.admission import build_recording, provenance_for, validate_recording, verified_input_sha
from cfsd.sensors.bag import _ros, fixture_bag, read_bag
from cfsd.sensors.capture_sequence import generate
from cfsd.sensors.common import ContractError, read_json, write_json
from cfsd.sensors.fixtures import EPOCH_NS, make_fixture


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.input = self.root / "input"
        make_fixture(self.input, "multi")
        self.manifest = self.input / "capture.json"
        self.calibration = self.input / "calibration.json"
        self.doc = read_json(self.manifest)

    def build(self, name, **kwargs):
        write_json(self.manifest, self.doc)
        out = self.root / name
        return build_recording(self.manifest, self.calibration, out, **kwargs), out

    def _only_pair(self, skew):
        self.doc["frames"] = [self.doc["frames"][0], self.doc["frames"][2]]
        for frame, stamp in zip(self.doc["frames"], (EPOCH_NS, EPOCH_NS + skew)):
            frame.update(timestamp_ns=str(stamp), depth_timestamp_ns=str(stamp))

    def test_strict_boundary_before_at_and_after_twenty_ms(self):
        original = copy.deepcopy(self.doc)
        for skew, groups in ((19_999_999, 1), (20_000_000, 0), (20_000_001, 0)):
            with self.subTest(skew=skew):
                self.doc = copy.deepcopy(original)
                self._only_pair(skew)
                report, path = self.build(str(skew))
                self.assertEqual(report["exact_groups"], groups)
                self.assertEqual(report["native_loader"]["master_groups"], groups)
                self.assertEqual(path.exists(), groups == 1)
                self.assertEqual(report["geometry_available"], True)
                self.assertEqual(report["skew_candidates"]["offset-left"]["histogram"], {str(skew): 1})

    def test_readable_and_geometry_are_independent_from_sync(self):
        self._only_pair(7_000_000)
        for frame in self.doc["frames"]:
            frame["depth_path"] = None
        report, path = self.build("rgb-only")
        self.assertTrue(report["multi_camera_synchronized"])
        self.assertFalse(report["geometry_available"])
        self.assertEqual(validate_recording(path)["exact_groups"], 1)
        self.doc["frames"] = [self.doc["frames"][1]]
        report, path = self.build("strict-missing")
        self.assertFalse(path.exists())
        self.assertEqual(report["missing_camera_ids"], ["front-wide"])
        report, path = self.build("diagnostic", mode="diagnostic")
        self.assertTrue(path.exists())
        self.assertEqual(report["readable_camera_ids"], ["offset-left"])
        sync = read_json(path / "sync_groups.json")
        self.assertEqual(sync["primary_camera_id"], "front-wide")
        self.assertEqual(sync["rig_primary_camera_id"], "offset-left")
        self.assertEqual(sync["native_loader"]["master_groups"], 1)
        self.assertEqual(sync["groups"], [])

    def test_shuffled_exposures_sorted_and_duplicate_times_rejected(self):
        self.doc["frames"].reverse()
        report, path = self.build("shuffled")
        self.assertEqual(report["exact_groups"], 2)
        snapshot = read_json(path / "snapshot.json")
        stamps = [int(frame["timestamp_ns"]) for frame in snapshot["frames"]]
        self.assertEqual(stamps, sorted(stamps))
        self.doc["frames"].append(dict(self.doc["frames"][0], frame_id="same-time"))
        with self.assertRaisesRegex(ContractError, "Duplicate or unrepresentable rig time"):
            self.build("duplicate")

    def test_future_rgb_and_late_depth_are_diagnosed_before_reading(self):
        future = dict(self.doc["frames"][0], frame_id="future", rgb_path="does-not-exist.ppm",
                      timestamp_ns=str(EPOCH_NS + 1_000_000_000))
        self.doc["frames"][0].update(depth_timestamp_ns=str(EPOCH_NS - 57_000_000), depth_path="also-absent.npy")
        self.doc["frames"].append(future)
        _, path = self.build("timing")
        data = read_json(path / "sensor_diagnostics.json")
        self.assertEqual(data["per_sensor"]["rgb"]["counts"]["after_cutoff"], 1)
        self.assertEqual(data["per_sensor"]["depth"]["counts"]["skew_exceeds_limit"], 1)
        sync = read_json(path / "sync_groups.json")
        for group in sync["groups"]:
            self.assertGreaterEqual(int(group["available_at_ns"]), max(int(member["timestamp_ns"])
                                                                    for member in group["members"].values()))

    def test_source_tags_keep_unrecorded_attributes_unknown(self):
        self.assertEqual(provenance_for({"source": "rosbag"}), {
            "acquisition": "unknown", "container": "rosbag", "nature": "unknown", "basis": "legacy_mapping",
        })
        self.assertEqual(provenance_for({"source": "isaac"})["container"], "unknown")
        data = {"source": "synthetic", "capture_provenance": {
            "acquisition": "procedural", "container": "rosbag2_sqlite3", "nature": "synthetic",
        }}
        self.assertEqual(provenance_for(data)["container"], "rosbag2_sqlite3")
        data["capture_provenance"]["nature"] = "real"
        with self.assertRaisesRegex(ContractError, "conflicts"):
            provenance_for(data)


class RecordingFixtureTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.capture = self.root / "short"
        self.truth = self.root / "short-truth"
        self.capture_summary = generate(self.capture, "short", truth=self.truth)

    def test_reproducible_30_slots_and_capture_truth_boundary(self):
        duplicate = self.root / "short-duplicate"
        self.assertEqual(generate(duplicate, "short"), self.capture_summary)
        self.assertEqual(verified_input_sha(self.capture / "capture.json", self.capture / "calibration.json"),
                         self.capture_summary["sha256_manifest"])
        self.assertEqual(self.capture_summary["frames"], 53)
        truth = read_json(self.truth / "evaluation_only.json")["sampled_exposures"]
        self.assertTrue(any(frame["hidden_background_pixels"] > 0 for frame in truth))
        manifest = read_json(self.capture / "capture.json")
        self.assertEqual({f["camera_id"] for f in manifest["frames"]}, {"front", "left"})
        self.assertNotIn("front-0125", {f["frame_id"] for f in manifest["frames"]})
        self.assertIn("left-0125", {f["frame_id"] for f in manifest["frames"]})
        self.assertFalse((self.capture / "evaluation_only.json").exists())
        (duplicate / "known_point.json").write_text("{}")
        with self.assertRaisesRegex(ContractError, "SHA256 mismatch"):
            verified_input_sha(duplicate / "capture.json", duplicate / "calibration.json")

    @unittest.skipUnless(importlib.util.find_spec("rosbags"), "optional ROS bag package required")
    def test_ros2_round_trip_preserves_exposure_ids_rasters_world_and_geometry(self):
        bag, recovered, rig = (self.root / name for name in ("bag", "from-bag", "rig"))
        fixture_bag(self.capture / "capture.json", self.capture / "calibration.json", bag)
        read_bag(bag / "recording", bag / "topics.json", bag / "calibration.json", recovered)
        report = build_recording(recovered / "capture.json", recovered / "calibration.json", rig)
        self.assertEqual(report["exact_groups"], 4)
        self.assertEqual(report["capture_provenance"]["nature"], "synthetic")
        self.assertEqual(report["capture_provenance"]["container"], "rosbag2_sqlite3")
        self.assertTrue(validate_recording(rig)["contains_known_point"])
        source_frames = {f["frame_id"]: f for f in read_json(self.capture / "capture.json")["frames"]}
        for frame in read_json(recovered / "capture.json")["frames"]:
            source = source_frames[frame["frame_id"]]
            self.assertEqual(frame["timestamp_ns"], source["timestamp_ns"])
            self.assertEqual((recovered / frame["rgb_path"]).read_bytes(), (self.capture / source["rgb_path"]).read_bytes())
            np.testing.assert_allclose(frame["T_world_ego"], source["T_world_ego"], atol=1e-10, rtol=0)
            for name in ("depth_path", "lidar_path"):
                if frame.get(name):
                    np.testing.assert_array_equal(np.load(recovered / frame[name]), np.load(self.capture / source[name]))

    @unittest.skipUnless(importlib.util.find_spec("rosbags"), "optional ROS bag package required")
    def test_ros2_missing_camera_info_duplicate_and_disordered_receipts(self):
        bag = self.root / "bag"
        fixture_bag(self.capture / "capture.json", self.capture / "calibration.json", bag)
        reader, writer, storage, store = _ros()
        variant = self.root / "variant"
        with reader([bag / "recording"], default_typestore=store) as r, writer(
            variant, version=9, storage_plugin=storage.SQLITE3
        ) as w:
            connections = {}
            delayed = None
            last = 0
            for connection, stamp, data in r.messages():
                if connection.topic == "/diy_capture/front/camera_info":
                    continue
                if connection.topic not in connections:
                    connections[connection.topic] = w.add_connection(connection.topic, connection.msgtype, typestore=store)
                conn = connections[connection.topic]
                if delayed is None and connection.topic == "/diy_capture/left/image_rect":
                    delayed = (conn, data)
                w.write(conn, stamp, data)
                last = max(last, stamp)
            w.write(delayed[0], last + 1, delayed[1])
        recovered = self.root / "missing"
        recorded = read_bag(variant, bag / "topics.json", bag / "calibration.json", recovered)
        self.assertEqual(recorded["duplicate_messages"], 1)
        self.assertEqual(recorded["out_of_order_messages"], 1)
        self.assertEqual(recorded["missing_topics"], ["/diy_capture/front/camera_info"])
        self.assertEqual(recorded["dropped"], 5)
        summary = build_recording(recovered / "capture.json", recovered / "calibration.json",
                                  self.root / "diagnostic", mode="diagnostic")
        self.assertEqual(summary["readable_camera_ids"], ["left"])
        self.assertFalse(summary["multi_camera_synchronized"])


if __name__ == "__main__":
    unittest.main()
