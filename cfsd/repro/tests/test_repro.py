import gzip
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cfsd.repro.__main__ import REPO, asset, count_spz, inspect_bundle, read_json


class ReproTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.scratch = Path(temp.name)
        cls.out = cls.scratch / "build"
        subprocess.run([sys.executable, "-B", "-m", "cfsd.repro", "--profile", "small",
                        "--out", str(cls.out)], cwd=REPO, check=True, capture_output=True, text=True)
        cls.web = cls.out / "web" / "synth"

    def test_small_build_and_original_viewer(self):
        build = read_json(self.out / "build_result.json")
        self.assertEqual(build["status"], "ready")
        self.assertEqual(build["bundle"]["frames"], 12)
        self.assertEqual(build["bundle"]["front_images"], 12)
        self.assertEqual(build["bundle"]["static_points"], 128558)
        self.assertEqual(build["bundle"]["dynamic_files"], 6)
        self.assertEqual((self.out / "web/viewer3d.html").read_bytes(),
                         (REPO / "viewer/viewer3d.html").read_bytes())
        self.assertFalse((self.out / "web/assets/car.glb").exists())
        self.assertEqual((self.out / "web/NOTICE").read_bytes(), (REPO / "NOTICE").read_bytes())

    def test_clock_is_separate_and_lossless_in_javascript(self):
        meta = read_json(self.web / "scene_metadata.json")
        self.assertEqual(meta["source"], "synthetic")
        self.assertEqual(meta["capture_clock_domain"], "synthetic_scene_elapsed")
        self.assertEqual(meta["completion_clock_domain"], "unix_utc")
        self.assertIsInstance(meta["completed_at_ns"], str)
        self.assertEqual(meta["observed_until_ns"], "916666667")
        self.assertEqual(meta["source_frames"][1]["timestamp_ns"], "83333333")
        self.assertFalse(meta["observation_status"]["current_confirmed"])

    def test_rejects_empty_and_truncated_spz(self):
        for label, points in (("empty", 0), ("truncated", 1)):
            with self.subTest(label=label):
                path = self.scratch / f"{label}.spz"
                path.write_bytes(gzip.compress(struct.pack("<4sIIBBBB", b"NGSP", 2, points, 0, 9, 0, 0)))
                with self.assertRaises(ValueError):
                    count_spz(path)

    def test_rejects_pose_that_does_not_match_source(self):
        path = self.web / "timeline.json"
        original = path.read_bytes()
        try:
            timeline = json.loads(original)
            timeline["frames"][1]["T_we"][3] += 10
            path.write_text(json.dumps(timeline), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pose"):
                inspect_bundle(self.out / "bundle", self.web, 12)
        finally:
            path.write_bytes(original)

    def test_rejects_external_asset_path(self):
        with self.assertRaisesRegex(ValueError, "relative"):
            asset(self.web, "../viewer3d.html")

    def test_gpu_preflight_reports_missing_device_model_and_data(self):
        output = self.scratch / "gpu"
        result = subprocess.run([
            sys.executable, "-B", "-m", "cfsd.repro.gpu", "preflight", "--cpu-only",
            "--log", str(self.scratch / "log"), "--yolo", str(self.scratch / "model.pt"),
            "--hf-cache", str(self.scratch / "cache"), "--out", str(output),
        ], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        report = read_json(output / "gpu_result.json")
        self.assertFalse(report["started_gpu_pipeline"])
        self.assertEqual(report["status"], "unavailable")
        self.assertIn("Missing AV2 data", report["error"])
        self.assertIn("Missing model revision", report["error"])
        self.assertIn("skipped GPU discovery", report["error"])


if __name__ == "__main__":
    unittest.main()
