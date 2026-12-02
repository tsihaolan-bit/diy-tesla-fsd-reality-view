from io import BytesIO, StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from cfsd.sensors.model_inputs import _condition
from cfsd.sensors.robot_capture import _depth_mm
from cfsd.sensors import timed_replay


class RobotAndDelayTests(unittest.TestCase):
    def test_compressed_optical_z_preserves_no_return(self):
        raster = BytesIO()
        Image.fromarray(np.array([[0, 90, 40]], dtype=np.uint16)).save(raster, format="PNG")
        payload = struct.pack("<iff", 0, 100., -10.) + raster.getvalue()
        message = SimpleNamespace(format="32FC1; compressedDepth png", data=np.frombuffer(payload, dtype=np.uint8))
        np.testing.assert_array_equal(_depth_mm(message, (3, 1)), [[0, 1000, 2000]])

    def test_condition_does_not_fill_unseen_target_pixels(self):
        rgb = np.full((8, 8, 3), [10, 20, 30], dtype=np.uint8)
        depth = np.zeros((8, 8), dtype=np.float32)
        depth[0, 0] = 2
        source = {"cam2world": np.eye(4), "K": np.eye(3), "image_size": (8, 8)}
        target_pose = np.eye(4)
        target_pose[0, 3] = -4
        colors, actual = _condition(rgb, depth, source, {**source, "cam2world": target_pose})
        self.assertEqual(np.count_nonzero(actual), 1)
        self.assertEqual(actual[0, 2], 2)
        np.testing.assert_array_equal(colors[0, 2], [10, 20, 30])
        self.assertEqual(np.count_nonzero(colors[actual == 0]), 0)

    def test_fixed_delay_queue_publishes_no_media_before_due_and_drains(self):
        start, delay = 1_000_000_000, 2_000_000_000
        period = 100_000_000
        slots = [timed_replay.Slot(index, index * period, []) for index in range(2)]
        schedule = [(slot.ready_ns, slot, [], False) for slot in slots]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            private, public = root / "private", root / "public"
            private.mkdir()
            public.mkdir()
            sends, receipts = StringIO(), StringIO()
            now = start
            checks = []

            def wait(deadline):
                nonlocal now
                expected = sum(start + slot.ready_ns + delay < deadline for slot in slots)
                self.assertEqual(len(list(public.glob("chunk-*"))), expected)
                checks.append(deadline)
                now = max(deadline, now)

            def stage(path, slot, _frames):
                path.mkdir()
                (path / "rgb.png").write_bytes(b"mock-media")
                return {"chunk_id": str(slot.sequence), "capture_sequence": slot.sequence,
                        "capture_ready_ns": str(slot.ready_ns), "source_frame_ids": [str(slot.sequence)]}

            with patch.object(timed_replay, "_wait_until", wait), patch.object(
                    timed_replay.time, "monotonic_ns", side_effect=lambda: now):
                count, peak = timed_replay._transport(schedule, private, public, sends, receipts, start, 1, delay, stage)
            self.assertEqual((count, peak), (2, 2))
            self.assertEqual(checks, [start, start + period, start + delay, start + delay + period])
            self.assertEqual(sorted(folder.name for folder in public.iterdir()), ["chunk-000000", "chunk-000001"])
            released = [json.loads(line) for line in receipts.getvalue().splitlines()]
            self.assertEqual([int(row["send_to_receive_ns"]) for row in released], [delay, delay])
