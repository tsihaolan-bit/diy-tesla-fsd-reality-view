import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from cfsd.repro.e2e import detect_chunk, phase
from cfsd.repro.e2e_recording import open_recording, prefix, wall_clock


class PrefixTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.manifest = {
            "schema_version": "1.0", "source": "synthetic", "scene_id": "demo",
            "snapshot_id": "snapshot", "clock_domain": "synthetic", "observation_cutoff_ns": "6000000000",
            "view_requests": [{"snapshot_id": "snapshot"}],
            "frames": [
                {"timestamp_ns": "1000000000", "camera_id": "front", "image_width": 1, "image_height": 1,
                 "rgb_path": "rgb/0.ppm", "depth_path": "depth/future.npy", "depth_timestamp_ns": "6000000000"},
                {"timestamp_ns": "6000000000", "camera_id": "front", "image_width": 1, "image_height": 1,
                 "rgb_path": "rgb/1.ppm"},
            ],
        }

    def entries(self):
        return {
            "capture.json": json.dumps(self.manifest).encode(),
            "calibration.json": b"{}",
            "recording.json": b'{"source_clock_origin_ns":"1000000000","nominal_duration_ns":"6000000000"}',
            "rgb/0.ppm": b"P6\n1 1\n255\n\0\0\0",
        }

    def test_prefix_excludes_future_assets_and_keeps_request_identity(self):
        entries = self.entries()
        meta = prefix(lambda path: io.BytesIO(entries[path]), self.path / "slice", 5)
        actual = json.loads((self.path / "slice/capture.json").read_bytes())
        self.assertEqual(actual["view_requests"][0]["snapshot_id"], actual["snapshot_id"])
        self.assertEqual(len(actual["frames"]), 1)
        self.assertIsNone(actual["frames"][0]["depth_path"])
        self.assertFalse((self.path / "slice/depth").exists())
        self.assertEqual(meta["camera_counts"], {"front": 1})
        self.assertIsNone(meta["capture_wall_duration_ns"])

    def test_zip_only_opens_documented_references(self):
        package = self.path / "capture.zip"
        with zipfile.ZipFile(package, "w") as archive:
            for name, value in self.entries().items():
                archive.writestr("sequence/" + name, value)
            archive.writestr("evaluation/answer.usd", "evaluation data")
        with open_recording(package) as access:
            prefix(access, self.path / "slice", 5)
        self.assertFalse((self.path / "slice/evaluation").exists())

    def test_evaluation_named_rgb_reference_is_refused(self):
        self.manifest["frames"][0]["rgb_path"] = "evaluation/raw.ppm"
        entries = self.entries()
        with self.assertRaisesRegex(ValueError, "Invalid rgb_path observation"):
            prefix(lambda path: io.BytesIO(entries[path]), self.path / "slice", 5)

    def test_isaac_without_authorization_only_reads_capture_header(self):
        self.manifest["source"] = "isaac"
        entries = self.entries()
        requests = []

        def access(name):
            requests.append(name)
            return io.BytesIO(entries[name])

        with self.assertRaisesRegex(ValueError, "user-authorized"):
            prefix(access, self.path / "slice", 5)
        self.assertEqual(requests, ["capture.json"])

    def test_first_chunk_captures_producer_and_observed_clock(self):
        target = self.path / "d"
        target.mkdir()
        (target / "events.jsonl").write_text(json.dumps({
            "event": "first_chunk_ready", "static_points": 22, "snapshot_id": "one",
            "observation_cutoff_ns": "1001", "elapsed_ms": 12.5,
        }) + "\n")
        result = {"stages": {}}
        with phase(result, "d"):
            detect_chunk(self.path, result)
        first = result["first_geometry"]
        self.assertEqual(first["producer_elapsed_ms"], 12.5)
        self.assertEqual(first["observed_until_ns"], "1001")
        self.assertGreaterEqual(int(first["monotonic_ns"]), int(result["stages"]["d"]["start_ns"]))
        self.assertLessEqual(int(first["monotonic_ns"]), int(result["stages"]["d"]["end_ns"]))

    def test_episode_recorder_wall_clock_survives_staging(self):
        entries = self.entries()
        recorder = {"wall_clock_domain": "unix_epoch_ns", "started_wall_ns": "1799999999000000123",
                    "finished_wall_ns": "1800000002000000123", "recording_complete": True,
                    "wall_clock_basis": "injected synthetic recorder"}
        meta = prefix(lambda path: io.BytesIO(entries[path]), self.path / "slice", 5,
                      episode={"recording": recorder})
        self.assertEqual(meta["capture_wall_duration_ns"], "3000000000")
        self.assertEqual(meta["capture_wall_metadata"], "episode.recording")
        self.assertEqual(meta["capture_wall_basis"], "injected synthetic recorder")
        self.assertIsNone(meta["capture_wall_to_host_offset_ns"])

    def test_absent_incomplete_or_reversed_recorder_intervals_stay_unknown(self):
        domain = {"wall_clock_domain": "unix_epoch_ns", "started_wall_ns": "10"}
        for recorder in ({}, domain, {**domain, "finished_wall_ns": "9"},
                         {**domain, "finished_wall_ns": "12", "recording_complete": False}):
            with self.subTest(recorder=recorder):
                self.assertIsNone(wall_clock({}, recorder)["capture_wall_duration_ns"])
