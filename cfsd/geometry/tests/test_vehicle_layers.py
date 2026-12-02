import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from cfsd.geometry.session import apply, digest
from cfsd.geometry.vehicle_track import mask_loss


class VehicleLayersTest(unittest.TestCase):
    def test_frame_bound_mask_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "input"
            shutil.copytree(
                Path(__file__).resolve().parents[3]
                / "reports/DIY-D/round4/first-packet",
                inputs,
            )
            packet = inputs / "packet.json"
            msg = json.loads(packet.read_text())
            msg["header"]["vehicle_layers"] = "measured_current_v1"
            f = msg["frames"][0]
            z = np.load(inputs / f["depth_path"])
            y, x = np.nonzero(z > 0)
            labels = np.zeros(z.shape, np.uint8)
            labels[y[::3], x[::3]] = 255
            mp = inputs / "car.png"
            Image.fromarray(labels).save(mp)
            f["vehicle_mask"] = {
                "path": mp.name,
                "timestamp_ns": str(int(f["timestamp_ns"]) + 1),
                "sha256": digest(mp),
            }
            packet.write_text(json.dumps(msg))
            with self.assertRaisesRegex(ValueError, "vehicle mask exposure mismatch"):
                apply(root / "live", packet)
            f["vehicle_mask"]["timestamp_ns"] = f["timestamp_ns"]
            packet.write_text(json.dumps(msg))
            apply(root / "live", packet)
            key = root / "live/build/s00000"
            src = json.loads((key / "source.json").read_text())
            with np.load(key / "bundle/objects/current.npz") as d:
                self.assertGreater(len(d["xyz"]), 0)
                self.assertEqual(len(d["xyz"]), src["dynamic_points"])
            before = digest(root / "live/web/s00000/static.spz")
            self.assertEqual(apply(root / "live", packet)["status"], "duplicate")
            Image.fromarray(labels * 0).save(mp)
            with self.assertRaisesRegex(ValueError, "changed replay vehicle mask"):
                apply(root / "live", packet)
            self.assertEqual(before, digest(root / "live/web/s00000/static.spz"))

    def test_training_box_at_odd_native_height(self):
        code = np.ones((188, 621), np.uint8)
        result = mask_loss(code, (450, 181, 523, 226), (1242, 375))
        self.assertTrue(np.all(result[90:114, 225:262] == 2))
        self.assertEqual(int((result == 2).sum()), 24 * 37)
        self.assertIs(mask_loss(code, None, (1242, 375)), code)
