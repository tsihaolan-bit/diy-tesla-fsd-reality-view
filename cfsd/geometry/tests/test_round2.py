from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image
from cfsd.geometry.fixture import make
from cfsd.geometry.inputs import read, write
from cfsd.geometry.pipeline import build, publish, export
from cfsd.geometry.visibility import apply_guard


class HistoryTests(unittest.TestCase):
    def test_guard_never_invents_depth(self):
        z = np.full((9, 9), 5, dtype=np.float32)
        z[3:6, 3:6] = 2
        z[0, 0] = 0
        old = z.copy()
        support = z > 0
        dyn = support.copy()
        current = support.copy()
        color = np.ones((9, 9, 3), np.uint8)
        reasons = apply_guard(color, z, support, dyn, current)
        np.testing.assert_array_equal(z, np.where(reasons == 0, old, 0))
        self.assertTrue(np.any(reasons))
        self.assertTrue((z[old == 0] == 0).all())
        np.testing.assert_array_equal(dyn, support)
        np.testing.assert_array_equal(current, support)

    def test_rgb_without_geometry_survives(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            make(root / "sensor")
            path = root / "sensor" / "observations.json"
            doc = read(path)
            f = doc["observations"][1]
            f["depth_path"] = f["lidar_path"] = None
            write(path, doc)
            publish(build, root / "build", path, front_camera="front", key_every=9)
            publish(export, root / "web", root / "build")
            for name in ("build", "web"):
                base = root / name
                groups = read(base / "trajectory.json")["groups"]
                self.assertEqual(len(groups), 2)
                image = groups[1]["originals"][0]
                self.assertEqual(image["frame_id"], f["frame_id"])
                self.assertEqual(
                    (base / image["path"]).read_bytes(),
                    (path.parent / "front-1.png").read_bytes(),
                )
                src = read(base / "s00001" / "source.json")
                self.assertEqual(src["source_frames"][-1]["points"], 0)
                if name == "build":
                    with Image.open(
                        base / "s00001" / src["views"]["side"]["confirmed_at_snapshot"]
                    ) as mask:
                        self.assertFalse(np.asarray(mask).any())
