"""CPU regression for the motion sidecar produced by the coverage exporter."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "cfsd/geometry/kitti51"), str(ROOT / "tools")]
from export_web3d import encode_spz
from repair_scene import repair_current
from train_export import digest, read


class MotionExportTest(unittest.TestCase):
    def test_confirmed_current_observations_only(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            scene = root / "scene"
            (scene / "objects").mkdir(parents=True)
            rng = np.random.default_rng(42)
            points = rng.uniform([-0.7, -0.3, 0.5], [0.7, 0.3, 1.2], (80, 3))
            times = [i * 0.1 for i in range(7)]
            timeline = {"obj_sigma": 0.03, "frames": [], "tracks": None}
            entries = []
            for i, t in enumerate(times):
                path = f"objects/f{i:05d}.spz"
                x = i * 0.2
                (scene / path).write_bytes(
                    encode_spz(points + [x, 0, 0], np.full(points.shape, 125), 0.03)
                )
                timeline["frames"].append({"t": t, "objects": path})
                entries.append([[7, x, 0, 0, 0]])
            timeline["frames"][4]["objects"] = timeline["frames"][3]["objects"]
            tracks = dict(
                tracks=[dict(id=7, type="car", scale=1, stretch=1, static=False, seen=7)],
                types={"car": [4, 1.8, 1.6]}, frames=entries,
            )

            def run_tracker(args, **kwargs):
                (Path(args[-1]) / "tracks.json").write_text(json.dumps(tracks))
                return type("Result", (), {"returncode": 0})()

            class Observed:
                def evidence(self, xyz, exposure):
                    votes = np.zeros((6, len(xyz)), np.uint8)
                    votes[0, :] = 1
                    return votes

            audit = {"frames": []}
            with patch("repair_scene.subprocess.run", side_effect=run_tracker):
                repair_current(root, root, scene, scene, timeline, Observed(), root, root, audit)
            motion = read(scene / timeline["motionTracks"])
            self.assertEqual(motion["times"], times)
            self.assertEqual(motion["coordinateFrame"], "world_FLU")
            self.assertEqual(motion["tracks"], tracks["tracks"])
            self.assertEqual(motion["frames"], [[], [], entries[2], entries[3], [], [], []])
            self.assertIsNone(timeline["frames"][4]["objects"])
            self.assertIsNone(timeline["tracks"])
            self.assertEqual(digest(scene / timeline["motionTracks"]), audit["motion_tracks_sha256"])


if __name__ == "__main__":
    unittest.main()
