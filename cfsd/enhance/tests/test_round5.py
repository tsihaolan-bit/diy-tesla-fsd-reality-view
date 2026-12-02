"""Regression cases for asynchronous depth, temporal isolation and coverage denominators."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from cfsd.enhance.clip_quality import paired, summary
from cfsd.enhance.frames import write_json


class TestHoldout(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.cap = root / "mapping" / "capture.json"
        self.ref = root / "evaluation" / "reference.json"
        self.cap.parent.mkdir()
        self.ref.parent.mkdir()
        self.identity = {
            "scene_id": "scene",
            "snapshot_id": "clip",
            "clock_domain": "sensor",
        }

    def write(self, source, target):
        def row(key, rgb, depth):
            return {
                "frame_id": key,
                "camera_id": "front",
                "timestamp_ns": str(rgb),
                "depth_timestamp_ns": str(depth),
            }

        write_json(self.cap, dict(self.identity, frames=[row(*r) for r in source]))
        write_json(
            self.ref,
            dict(
                self.identity,
                frames=[row(*r) for r in target],
                purpose="evaluation_only",
            ),
        )

    def test_source_depth_after_target_is_ineligible(self):
        self.write([("old", 10, 11), ("new", 20, 24)], [("held", 22, 23)])
        self.assertEqual(paired(self.cap, self.ref, "front")[0][0]["frame_id"], "old")

    def test_earliest_target_sensor_bounds_source(self):
        self.write([("old", 10, 11), ("new", 20, 22)], [("held", 23, 21)])
        self.assertEqual(paired(self.cap, self.ref, "front")[0][0]["frame_id"], "old")

    def test_reject_shared_exposure(self):
        self.write([("shared", 10, 11)], [("shared", 10, 11)])
        with self.assertRaisesRegex(ValueError, "also present"):
            paired(self.cap, self.ref, "front")

    def test_no_measured_depth(self):
        truth = np.zeros((3, 4), np.float32)
        rgb = np.zeros((3, 4, 3), np.uint8)
        stats = summary(
            np.ones_like(truth), rgb, rgb, truth, np.zeros_like(truth, bool)
        )
        self.assertEqual(
            (stats["pixels"], stats["supported"], stats["common"]), (12, 12, 0)
        )
        self.assertIsNone(stats["depth"]["median_m"])
        self.assertIsNone(stats["rgb_mae"])
