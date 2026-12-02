import unittest

from cfsd.viewer.catalog import ns
from cfsd.viewer.sync import synchronized_replay


class SynchronizedReplayTest(unittest.TestCase):
    def setUp(self):
        self.start = 1799999999000000123
        self.capture = {
            "identity": ("same-route", "capture-clock"), "snapshot_id": "recording",
            "source": {"nature": "synthetic"}, "input_sha256": "a" * 64,
            "clock_mapping": None, "recording": None, "time_origin_ns": str(self.start),
            "primary_camera_id": "front", "cameras": {"front": {}, "left": {}},
            "frames": {
                "f0": self.frame("front", 0, 0),
                "l0": self.frame("left", 7, 0),
                "l1": self.frame("left", 107, 1),
            },
        }
        self.groups = {
            "scene_id": "same-route", "observation_clock_domain": "capture-clock",
            "input_sha256": "a" * 64, "snapshot_id": "recording",
            "groups": [{
                "available_at_ns": str(self.start + 7),
                "members": {
                    "front": {"frame_id": "f0", "timestamp_ns": str(self.start), "rig_index": 0},
                    "left": {"frame_id": "l0", "timestamp_ns": str(self.start + 7), "rig_index": 0},
                },
            }],
        }

    def frame(self, camera_id, offset, rig_index):
        return {"camera_id": camera_id, "rgb_ns": str(self.start + offset),
                "rig_index": rig_index, "file": f"{camera_id}-{rig_index}.png"}

    def geometry(self, delta, observed=None):
        def stamp(offset):
            return {"ns": str(self.start + offset), "clock_domain": "capture-clock"}
        return {"snapshot_id": "g", "cutoff": stamp(delta),
                "observed": stamp(delta if observed is None else observed)}

    def join(self, snapshots, groups):
        return synchronized_replay(self.capture, snapshots, groups,
                                   lambda _root, _: {"status": "available"}, None, ns)

    def test_first_geometry_at_front_exposure_precedes_complete_camera_group(self):
        replay = self.join([self.geometry(0)], self.groups)
        self.assertEqual(list(replay["originals"]), ["f0", "l0", "l1"])
        self.assertEqual(replay["ticks"], [
            {"cutoff_ns": str(self.start), "geometry_id": "g", "originals": {"front": "f0"}},
            {"cutoff_ns": str(self.start + 7), "geometry_id": "g", "originals": {"front": "f0", "left": "l0"}},
            {"cutoff_ns": str(self.start + 107), "geometry_id": "g", "originals": {"left": "l1"}},
        ])

    def test_before_geometry_has_no_future_match_and_missing_camera_stays_missing(self):
        ticks = self.join([self.geometry(100, observed=7)], None)["ticks"]
        self.assertEqual([row["geometry_id"] for row in ticks], [None, None, "g", "g"])
        self.assertEqual(ticks[2]["originals"], {})
        self.assertEqual(ticks[3]["originals"], {"left": "l1"})

    def test_rgbd_cutoff_keeps_the_explicit_earlier_rgb(self):
        geometry = self.geometry(3) | {"cameras": [
            {"frame_id": "f0", "camera_id": "front", "captured": {"ns": str(self.start)}},
            {"frame_id": "l0", "camera_id": "left", "captured": {"ns": str(self.start + 7)}},
        ]}
        ticks = self.join([geometry], self.groups)["ticks"]
        self.assertEqual(ticks[0]["geometry_id"], "g")
        self.assertEqual(ticks[0]["originals"], {"front": "f0"})
        self.assertEqual(ticks[1]["originals"], {"front": "f0", "left": "l0"})

    def test_group_and_geometry_future_observations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "another recording"):
            self.join([self.geometry(0)], self.groups | {"input_sha256": "b" * 64})
        self.groups["groups"][0]["available_at_ns"] = str(self.start)
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.join([self.geometry(0)], self.groups)
        with self.assertRaisesRegex(ValueError, "observation clock"):
            self.join([self.geometry(0, observed=1)], None)


if __name__ == "__main__":
    unittest.main()
