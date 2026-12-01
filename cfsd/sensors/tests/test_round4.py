import hashlib
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from cfsd.sensors.common import read_json
from cfsd.sensors.road_probe import _z_buffer
from cfsd.sensors.round4_capture import _intrinsics, generate
from cfsd.sensors.timed_replay import replay


class Round4Tests(unittest.TestCase):
    def test_native_intrinsics_holdout_and_ordered_delivery(self):
        k = _intrinsics((640, 480))
        np.testing.assert_array_equal(k[:2, 2], [319.5, 239.5])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, holdout = (root / name for name in ("source", "holdout"))
            result = generate(source, holdout, "64x40", "front-side", "short")
            self.assertEqual((result["mapping_frames"], result["evaluation_frames"]), (60, 30))
            mapping = read_json(source / "capture.json")["frames"]
            evaluation = read_json(holdout / "reference.json")["frames"]
            self.assertEqual({row["camera_id"] for row in mapping}, {"front", "left"})
            self.assertEqual({row["camera_id"] for row in evaluation}, {"evaluation"})
            self.assertNotEqual(mapping[0]["T_source_world_camera"], evaluation[0]["T_source_world_camera"])
            with Image.open(holdout / evaluation[0]["depth_path"]) as raster:
                self.assertEqual(raster.size, (64, 40))
            feed = root / "faults"
            self.assertEqual(replay(source, feed, "network-faults", 160)["delivery_count"], 31)
            chunks = [read_json(path) for path in sorted(feed.glob("chunk-*/chunk.json"))]
            self.assertEqual([row["delivery_sequence"] for row in chunks], list(range(31)))
            self.assertEqual([r["capture_sequence"] for r in chunks][8:14], [8, 7, 9, 11, 12, 10])
            packet = []
            for row, directory in zip(chunks, sorted(feed.glob("chunk-*"))):
                if row["capture_sequence"] == 7:
                    packet.append((directory / row["d_geometry_packet"]).read_bytes())
            self.assertEqual(len(packet), 2)
            self.assertEqual(packet[0], packet[1])
            self.assertFalse(list(feed.rglob("*evaluation*")))
            feed = root / "missing"
            replay(source, feed, "missing-front", 160)
            missing = [read_json(path) for path in sorted(feed.glob("chunk-*/chunk.json"))]
            self.assertEqual([r["capture_sequence"] for r in missing if r["primary_missing"]], list(range(8, 15)))
            for index in range(8, 15):
                chunk = missing[index]
                self.assertEqual(chunk["source_frame_ids"], [f"left-{115 + index:04d}"])
                path = feed / f"chunk-{index:06d}" / chunk["d_geometry_packet"]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), chunk["assets_sha256"][path.name])

    def test_sparse_projection_uses_nearest_positive_axial_return_and_preserves_holes(self):
        depth, projected, supported = _z_buffer(
            np.array([[2., 2., 2.], [1., 1., 1.], [0., 0., -5.], [7., 0., 1.]]),
            np.eye(4), np.eye(4), (3, 3),
        )
        np.testing.assert_array_equal(depth, [[0, 0, 0], [0, 1, 0], [0, 0, 0]])
        self.assertEqual((projected, supported), (2, 1))
