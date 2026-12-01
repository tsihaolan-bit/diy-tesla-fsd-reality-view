from collections import Counter
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from cfsd.sensors.capture_sequence import generate
from cfsd.sensors.common import ContractError, read_json
from cfsd.sensors.isaac_convert import axial_depth, convert, verify_episode
from cfsd.sensors.isaac_protocol import generate_protocol
from cfsd.sensors.isaac_record import read_config, topic_plan
from cfsd.sensors.isaac_tf import TransformTree, wall_and_clock


class ProtocolValidationTests(unittest.TestCase):
    def test_static_chain_causal_pose_and_stale_or_future_samples(self):
        tree = TransformTree()
        T_ego_cam = np.eye(4)
        T_ego_cam[0, 3] = .3
        T_map_ego = np.eye(4)
        T_map_ego[0, 3] = 4
        tree.add("base", "camera", T_ego_cam)
        tree.add("map", "base", T_map_ego, 100)
        tree.add("map", "base", np.eye(4), 200)
        tree.finish()
        self.assertIsNone(tree.transform("map", "camera", 99, 10))
        self.assertIsNone(tree.transform("map", "camera", 111, 10))
        cam_pose, used = tree.transform("map", "camera", 110, 10)
        np.testing.assert_allclose(cam_pose, T_map_ego @ T_ego_cam)
        np.testing.assert_allclose(tree.transform("base", "camera")[0], T_ego_cam)
        self.assertEqual(used, [100])

    def test_transform_conflicts_cycles_and_left_handed_rejected(self):
        tree = TransformTree()
        tree.add("base", "sensor", np.eye(4))
        with self.assertRaisesRegex(ContractError, "changes parent"):
            tree.add("map", "sensor", np.eye(4))
        with self.assertRaisesRegex(ContractError, "right-handed"):
            tree.add("base", "inverse", np.diag([1, 1, -1, 1]))
        tree.add("sensor", "base", np.eye(4))
        with self.assertRaisesRegex(ContractError, "TF cycle"):
            tree.finish()

    def test_wall_pause_and_clock_reset_are_distinct(self):
        paused = wall_and_clock([(200, 5), (210, 5), (220, 9)], 10)
        self.assertEqual(paused["equal_consecutive_ticks"], 1)
        self.assertEqual(paused["large_receipt_gaps"][0]["sim_advance_ns"], "0")
        with self.assertRaisesRegex(ContractError, "/clock reset"):
            wall_and_clock([(200, 5), (210, 4)], 10)

    def test_ray_range_to_axial_from_pixel_intrinsics_and_unknown_quantity(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "distance.npy"
            np.save(path, [[2000, 2000 * np.sqrt(2)], [float("nan"), 0]])
            frame = {
                "image_width": 2, "image_height": 2, "depth_unit": "mm", "depth_invalid_value": 0,
                "depth_quantity": "ray_range", "depth_registration": "rgb_aligned_ray_range",
                "K": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            }
            np.testing.assert_allclose(axial_depth(path, frame, "integer"), [[2, 2], [0, 0]])
            with self.assertRaisesRegex(ContractError, "Unknown depth quantity"):
                axial_depth(path, {**frame, "depth_quantity": "xyz"}, "integer")
            with self.assertRaisesRegex(ContractError, "not registered"):
                axial_depth(path, {**frame, "depth_registration": "unregistered"}, "integer")

    def test_capture_plan_lists_only_observation_topics(self):
        plan = Path(__file__).resolve().parents[1] / "isaac_example.json"
        topics = topic_plan(read_config(plan))
        self.assertEqual(topics["/clock"], "rosgraph_msgs/msg/Clock")
        self.assertEqual(topics["/tf_static"], "tf2_msgs/msg/TFMessage")
        self.assertNotIn("/cmd_vel", topics)


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.full = cls.root / "full"
        generate(cls.full, "full")

    def test_same_route_five_second_prefix_and_heldout_partition(self):
        clip, full = (self.root / name for name in ("first", "entire"))
        convert(self.full, clip, seconds=5, holdout=["left"])
        convert(self.full, full, seconds=30, holdout=["left"])
        self.assertEqual(verify_episode(clip)["mapping_batches"], 50)
        self.assertEqual(verify_episode(full)["mapping_batches"], 293)
        short = read_json(clip / "observed/capture.json")
        long = read_json(full / "observed/capture.json")
        self.assertEqual(short["frames"], long["frames"][:50])
        held = read_json(clip / "evaluation/capture.json")
        self.assertEqual(Counter(f["camera_id"] for f in held["frames"]), {"left": 50})
        first_left = self.full / "rgb/left-0000.ppm"
        self.assertEqual(first_left.read_bytes(), (clip / "evaluation" / held["frames"][0]["rgb_path"]).read_bytes())
        self.assertEqual(read_json(clip / "rig/snapshot.json")["camera_order"], ["front"])
        self.assertIn("left", read_json(clip / "evaluation/calibration.json")["cameras"])
        target = clip / "evaluation" / held["frames"][0]["rgb_path"]
        target.write_bytes(b"broken")
        with self.assertRaisesRegex(ContractError, "Asset content differs"):
            verify_episode(clip)

    def test_round2_strict_negative_still_rejected(self):
        raw = self.root / "skew"
        generate(raw, "skew33")
        output = self.root / "should-not-publish"
        with self.assertRaisesRegex(ContractError, "outside_strict_tolerance"):
            convert(raw, output, seconds=5)
        self.assertFalse(output.exists())

    @unittest.skipUnless(importlib.util.find_spec("rosbags"), "optional ROS bag package required")
    def test_real_sqlite_message_roundtrip_both_tf_and_pose_stamped(self):
        for mode in ("tf", "pose_stamped"):
            with self.subTest(pose_mode=mode):
                root, output = self.root / mode, self.root / f"capture-{mode}"
                fixture = generate_protocol(self.full, root, pose_mode=mode)
                self.assertEqual(fixture["ros_messages"], 43)
                convert(root, output, source_format="bag", seconds=5)
                record = read_json(output / "episode.json")
                self.assertEqual(verify_episode(output)["mapping_batches"], 4)
                self.assertEqual(record["source"], "synthetic")
                self.assertEqual(record["capture_diagnostics"]["simulation_clock"]["equal_consecutive_ticks"], 1)
                self.assertEqual(record["endpoint_exposures"]["first"]["timestamp_ns"], "1000000123")
                self.assertEqual(record["endpoint_exposures"]["last"]["timestamp_ns"], "1300000123")
                self.assertEqual(record["recording"]["wall_clock_basis"], "injected fixture timestamps, not actual capture time")
                camera = read_json(output / "evaluation/calibration.json")["cameras"]["left"]
                expected = read_json(self.full / "calibration.json")["cameras"]["left"]["T_ego_cam"]
                np.testing.assert_allclose(camera["T_ego_cam"], expected, atol=1e-10, rtol=0)
                frame = read_json(output / "observed/capture.json")["frames"][0]
                a = np.load(output / "observed" / frame["depth_path"])
                b = np.load(self.full / "depth/front-0115.npy").astype(float) / 1e3
                np.testing.assert_allclose(a, b, atol=1e-6, rtol=0)

    @unittest.skipUnless(importlib.util.find_spec("rosbags"), "optional ROS bag package required")
    def test_sqlite_clock_reset_wrong_depth_encoding_and_out_of_window_depth(self):
        for case, reason in (("clock-reset", "/clock reset"), ("bad-depth-unit", "encoding and declared unit")):
            with self.subTest(case=case):
                root, result = self.root / case, self.root / f"capture-{case}"
                generate_protocol(self.full, root, case=case)
                with self.assertRaisesRegex(ContractError, reason):
                    convert(root, result, source_format="bag", seconds=5)
                self.assertFalse(result.exists())
        root, result = self.root / "late", self.root / "capture-late"
        generate_protocol(self.full, root, case="late-depth")
        convert(root, result, source_format="bag", seconds=5)
        record = read_json(result / "episode.json")
        self.assertEqual(record["capture_diagnostics"]["camera_counts"]["front"]["missing_or_skewed_depth"], 1)
        self.assertIsNone(read_json(result / "observed/capture.json")["frames"][0]["depth_path"])
        self.assertEqual(record["mapping_batches"], 4)


    @unittest.skipUnless(importlib.util.find_spec("rosbags"), "optional ROS bag package required")
    def test_sqlite_dropped_front_preserves_wall_clock_and_reports_cadence_gap(self):
        bag, output = self.root / "missing-front", self.root / "converted-missing"
        self.assertEqual(generate_protocol(self.full, bag, case="missing-front")["ros_messages"], 40)
        convert(bag, output, source_format="bag", seconds=5)
        self.assertEqual(verify_episode(output)["mapping_batches"], 3)
        episode = read_json(output / "episode.json")
        clock = episode["recording"]
        self.assertEqual(clock["wall_clock_domain"], "unix_epoch_ns")
        self.assertEqual(int(clock["finished_wall_ns"]) - int(clock["started_wall_ns"]), 3_000_000_000)
        cadence = episode["cadence"]["observed"]["front"]
        self.assertEqual(cadence["estimated_missing_slots_within_retained_interval"], 1)
        self.assertEqual(cadence["capture_gaps"][0]["gap_ns"], "200000000")


if __name__ == "__main__":
    unittest.main()
