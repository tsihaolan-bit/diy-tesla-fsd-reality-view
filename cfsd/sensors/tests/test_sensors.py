import copy
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from cfsd.sensors.common import ContractError, backproject_pixel, depth_metres, read_json, transform, write_json
from cfsd.sensors.fixtures import EPOCH_NS, HEIGHT, WIDTH, make_fixture
from cfsd.sensors.results import normalize_result, validate_c_view, validate_result
from cfsd.sensors.rig import FLU_FROM_RDF, export_capture
from cfsd.sensors.validate import validate_capture
from rv.sources import load_rig


class ScratchTest(unittest.TestCase):
    def setUp(self):
        backup = TemporaryDirectory()
        self.addCleanup(backup.cleanup)
        self.root = Path(backup.name)
        self.capture = self.root / "capture"
        make_fixture(self.capture, "multi")
        self.manifest = self.capture / "capture.json"
        self.calibration_file = self.capture / "calibration.json"
        self.document = read_json(self.manifest)
        self.calibration = read_json(self.calibration_file)

    def build(self, name="rig", **kwargs):
        write_json(self.manifest, self.document)
        write_json(self.calibration_file, self.calibration)
        output = self.root / name
        export_capture(self.manifest, self.calibration_file, output, **kwargs)
        return output


class RigTests(ScratchTest):
    def test_native_multi_camera_round_trip_and_order(self):
        output = self.build()
        summary = validate_capture(output, run_loader=True)
        self.assertEqual(summary["camera_order"], ["front-wide", "offset-left"])
        self.assertEqual(summary["native_master_frames"], 2)
        snapshot = read_json(output / "snapshot.json")
        self.assertEqual(snapshot["time_origin_ns"], str(EPOCH_NS - 7_000_000))
        self.assertEqual(snapshot["observed_until_ns"], str(EPOCH_NS + 100_000_001))
        self.assertEqual(snapshot["translation_origin_m"], [1012.5, -75.0, 2.0])
        scene = load_rig(output)
        np.testing.assert_allclose(scene.ego_track()[0][:3, 3], [0, 0, 0], atol=1e-10)
        self.assertEqual(scene.frames["front-wide"][0].t, .007)
        self.assertEqual(scene.frames["offset-left"][0].t, 0)
        self.assertNotEqual(scene.frames["front-wide"][0].T_ego_cam.tolist(), np.eye(4).tolist())
        # The native loader rebases when a caller selects a different master camera.
        alternate = load_rig(output, cams=["offset-left"])
        np.testing.assert_allclose(alternate.ego_track()[0][:3, 3], [0, 0, 0], atol=1e-10)

    def test_native_monocular_missing_depth(self):
        self.capture = self.root / "mono"
        make_fixture(self.capture, "single")
        rig = self.root / "mono-rig"
        export_capture(self.capture / "capture.json", self.capture / "calibration.json", rig)
        self.assertEqual(validate_capture(rig, run_loader=True)["native_master_frames"], 2)
        self.assertEqual(read_json(rig / "depth.json")["frames"], [])
        self.assertEqual(read_json(rig / "lidar.json")["frames"], [])
        self.assertTrue(all(frame["depth_path"] is None for frame in read_json(rig / "scene_manifest.json")["frames"]))

    def test_mm_m_equivalence_and_diy_half_pixel(self):
        output = self.build()
        bridge = read_json(output / "scene_manifest.json")
        frame = next(frame for frame in bridge["frames"] if frame["frame_id"] == "front-wide-0")
        self.assertEqual(frame["K"][0][2], 3.5)
        self.assertEqual(frame["K"][1][2], 2.5)
        path = self.capture / "sample-m.npy"
        mm = depth_metres(self.capture / "depth-mm.png", (WIDTH, HEIGHT), "mm", 0)
        np.save(path, mm)
        np.testing.assert_array_equal(depth_metres(path, (WIDTH, HEIGHT), "m", "nan"), mm)
        normalized = np.load(output / frame["depth_path"], allow_pickle=False)
        self.assertEqual(normalized[0, 0], 0)
        xyz = transform(backproject_pixel(np.array(frame["K"]), (3, 2), normalized[2, 3]),
                        np.array(frame["T_world_camera"]))
        np.testing.assert_allclose(xyz, [3.17, .1725, 1.1225], atol=1e-10, rtol=0)

    def test_mismatch_future_and_skew_filter_before_open(self):
        raw = self.document["frames"]
        raw[0].update(depth_path="never-read-skew.png", depth_timestamp_ns=str(EPOCH_NS - 57_000_000))
        raw[1].update(depth_path="never-read-future.png", depth_timestamp_ns=str(EPOCH_NS + 300_000_000))
        raw.append(dict(raw[0], frame_id="future", timestamp_ns=str(EPOCH_NS + 400_000_000),
                        rgb_path="never-read-rgb.png"))
        result = self.build()
        snapshot = read_json(result / "snapshot.json")
        dropped = {(item["frame_id"], item["sensor"]): item["reason"] for item in snapshot["dropped"]}
        self.assertEqual(dropped, {("front-wide-0", "depth"): "skew_exceeds_limit",
                                   ("front-wide-1", "depth"): "after_cutoff", ("future", "rgb"): "after_cutoff"})
        self.assertEqual(len(read_json(result / "depth.json")["frames"]), 2)
        validate_capture(result)

    def test_missing_camera_bad_pose_or_conflicting_clocks(self):
        original = copy.deepcopy(self.document)
        mutations = [
            ("Missing camera", lambda d: d.update(frames=d["frames"][:2])),
            ("right-handed", lambda d: d["frames"][0]["T_world_ego"][0].__setitem__(0, -1)),
            ("world pose conflicts", lambda d: d["frames"][0]["T_world_ego"][0].__setitem__(3, 1000)),
            ("clock differs", lambda d: d["frames"][0].update(depth_clock_domain="other")),
            ("RGB timestamps conflict", lambda d: d["frames"][0].update(rgb_timestamp_ns="0")),
            ("Unknown raw RGB mask polarity", lambda d: d["frames"][0].update(rgb_valid_mask_polarity="unknown")),
        ]
        for message, change in mutations:
            with self.subTest(message=message):
                self.document = copy.deepcopy(original)
                change(self.document)
                with self.assertRaisesRegex(ContractError, message):
                    self.build()
                self.assertFalse((self.root / "rig").exists())

    def test_real_capture_cannot_use_fixture_extrinsics(self):
        self.document["source"] = "rosbag"
        with self.assertRaisesRegex(ContractError, "measured extrinsics"):
            self.build()

    def test_lidar_point_axes_extrinsics_no_hit_and_identity(self):
        frame = self.document["frames"][0]
        fields = ["z", "x", "y", "beam_hit"]
        np.save(self.capture / "lidar.npy", np.array([[4, 1, 2, 1], [8, 2, 1, 0]], dtype=float))
        self.calibration["lidars"] = {
            "sensor-rtx": {"axes": "rdf", "calibration_id": "fixture-rtx",
                           "T_ego_sensor": self.calibration["cameras"]["front-wide"]["T_ego_cam"]}
        }
        frame.update(lidar_path="lidar.npy", lidar_frame="sensor-rtx", lidar_fields=fields,
                     lidar_timestamp_ns=frame["timestamp_ns"], T_world_lidar=frame["T_world_camera"])
        output = self.build()
        validate_capture(output)
        record = read_json(output / "lidar.json")["frames"][0]
        bridge = next(item for item in read_json(output / "scene_manifest.json")["frames"] if item.get("lidar_path"))
        self.assertEqual(record["sensor_id"], "sensor-rtx")
        self.assertEqual(bridge["lidar_frame"], "lidar")
        points = np.load(output / record["path"], allow_pickle=False)
        self.assertEqual(points.tolist(), [[-2, 4, -1, 1]])
        np.testing.assert_allclose(np.array(record["T_ego_lidar"])[:3, :3], np.eye(3))
        raw_world = transform(np.array([1, 2, 4.0]), np.array(frame["T_world_lidar"]))
        local_world = transform(points[0, [1, 2, 0]], np.array(bridge["T_world_lidar"]))
        origin = read_json(output / "snapshot.json")["translation_origin_m"]
        np.testing.assert_allclose(local_world + origin, raw_world, atol=1e-10, rtol=0)
        self.assertEqual(FLU_FROM_RDF[0, 2], 1)
        d = read_json(output / "observations.json")
        d_frame = next(item for item in d["observations"] if item["frame_id"] == frame["frame_id"])
        self.assertEqual(d_frame["lidar_frame"], "sensor-rtx")
        self.assertEqual(d["lidars"]["sensor-rtx"]["T_ego_lidar"], record["T_ego_lidar"])

        sensor_pose = copy.deepcopy(frame["T_world_lidar"])
        sensor_pose[0][3] += 0.1
        frame.update(T_world_lidar=sensor_pose, lidar_timestamp_ns=str(int(frame["timestamp_ns"]) + 2_000_000))
        asynchronous = self.build("asynchronous")
        validate_capture(asynchronous)
        d = read_json(asynchronous / "observations.json")
        d_frame = next(item for item in d["observations"] if item["frame_id"] == frame["frame_id"])
        self.assertNotIn("lidar_path", d_frame)
        self.assertEqual(d["omitted_sensors"][0]["reason"], "diy_d_requires_lidar_pose_at_rgb_ego_pose")
        self.assertEqual(len(read_json(asynchronous / "lidar.json")["frames"]), 1)

    def test_capture_validator_rejects_lossy_json_ns(self):
        output = self.build()
        path = output / "snapshot.json"
        data = read_json(path)
        data["time_origin_ns"] = int(data["time_origin_ns"])
        write_json(path, data)
        with self.assertRaisesRegex(ContractError, "decimal-string timestamp"):
            validate_capture(output)


class ResultTests(ScratchTest):
    def setUp(self):
        super().setUp()
        self.snapshot = self.build() / "snapshot.json"
        self.source = self.root / "source"
        self.source.mkdir()
        self.path = self.source / "view_result.json"
        self.record = {
            "schema_version": "0.1", "request_id": "side", "snapshot_id": "fixture-1", "view_type": "side",
            "backend": "geometry", "status": "ready", "generated": False, "observed_until_ns": EPOCH_NS,
            "source_frames": [{"frame_id": "front-wide-0", "observed_until_ns": EPOCH_NS}],
            "clock_domain": "synthetic_rig_ns", "completed_at_ns": EPOCH_NS + 5,
            "completed_at_clock_domain": "unix_utc", "rgb_path": "rgb.png",
            "observed_mask_path": "support.png", "error": None, "timings_ms": {"wall": 3.0},
        }
        Image.new("RGB", (WIDTH, HEIGHT), (12, 60, 98)).save(self.source / "rgb.png")
        mask = np.zeros((HEIGHT, WIDTH), np.uint8)
        mask[2, 3] = 255
        Image.fromarray(mask).save(self.source / "support.png")

    def normalize(self, name="result", **kwargs):
        write_json(self.path, self.record)
        return normalize_result(self.path, self.snapshot, self.root / name, **kwargs)

    def test_a_error_object_and_d_legacy_string(self):
        self.record.update(backend="streetnvs", status="failed", observed_until_ns=None, source_frames=[],
                           rgb_path=None, observed_mask_path=None,
                           error={"code": "child_failed", "message": "Exit 1", "log_tail": "source details"})
        record = self.normalize("a")
        self.assertEqual(record["error"], {"code": "child_failed", "message": "Exit 1"})
        self.assertIsNone(record["observed_masks"])
        self.record.update(backend="geometry", error="no points")
        self.assertEqual(self.normalize("d")["error"], {"code": "legacy_error", "message": "no points"})

    def test_c_d_e_clock_aliases_and_png(self):
        for origin, key, value, fields in [
            ("c", "completion_clock_domain", "unix", {"backend": "fixture", "generated": True}),
            ("d", "completed_at_clock_domain", "unix_utc", {}),
            ("e", "completed_at_clock_domain", "unix_epoch_ns", {"backend": "fixture"}),
            ("old-b", "completed_clock_domain", "unix_utc", {}),
        ]:
            with self.subTest(origin=origin):
                record = self.record.copy()
                record.pop("completed_at_clock_domain")
                record[key] = value
                record.update(fields)
                original, self.record = self.record, record
                try:
                    result = self.normalize(origin)
                finally:
                    self.record = original
                self.assertEqual(result["completion_clock_domain"], "unix_epoch_ns")
                self.assertEqual(result["completed_at_ns"], str(EPOCH_NS + 5))
                self.assertEqual(result["observation_clock_domain"], "synthetic_rig_ns")
                self.assertEqual(result["observed_masks"]["frames"][0]["frame_index"], 0)
                self.assertEqual(result, validate_result(self.root / origin / "view_result.json", self.snapshot))

    def test_conflicting_clocks_unknown_coverage_and_unattributed_sources(self):
        origin = self.record.copy()
        for fields, message in (
            ({"completion_clock_domain": "synthetic_rig_ns"}, "Conflicting clock"),
            ({"completed_at_clock_domain": "unmapped_monotonic"}, "unknown completion clock"),
            ({"mask_polarity": "white_is_unknown"}, "mask polarity"),
            ({"source_frames": []}, "identified source frames"),
        ):
            with self.subTest(message=message):
                self.record = dict(origin, **fields)
                with self.assertRaisesRegex(ContractError, message):
                    self.normalize()

    def test_generated_kind_is_explicit_and_freshness_separate(self):
        self.record.update(backend="streetnvs", generated=True)
        with self.assertRaisesRegex(ContractError, "explicit ai_repair"):
            self.normalize()
        self.assertEqual(self.normalize("repair", kind="ai_repair")["content_kind"], "ai_repair")
        completion = self.normalize("completion", kind="ai_completion")
        self.assertEqual(completion["content_kind"], "ai_completion")
        self.assertEqual(completion["freshness"], "historical")
        self.record.update(freshness="current_confirmed")
        with self.assertRaisesRegex(ContractError, "confirmed source"):
            self.normalize("bad", kind="ai_completion")

    def test_current_c_compound_view_keeps_separate_ai_masks(self):
        common = {
            "scene_id": "test", "snapshot_id": "s1", "frame_id": "v1", "source_frame_ids": ["f0"],
            "observed_until_ns": str(EPOCH_NS), "observation_cutoff_ns": str(EPOCH_NS + 1),
            "source": "synthetic", "sequence": 0, "t": 0.0, "clock_domain": "synthetic_rig_ns",
        }
        write_json(self.source / "geometry.json", dict(
            common, rgb_kind="geometry_reconstruction", confirmation="historical",
            rgb_path="rgb.png", support_path="support.png",
        ))
        completion = np.zeros((HEIGHT, WIDTH), np.uint8)
        completion[1, 1] = 255
        Image.fromarray(completion).save(self.source / "completion.png")
        view = dict(common, source_kind="geometry_reconstruction", source_frame_kind="original_observation",
                    completion_clock_domain="unix", completed_at_ns=str(EPOCH_NS + 2),
                    input_confirmation="historical", enhanced_confirmation="unconfirmed",
                    geometry="geometry.json", enhanced_rgb="rgb.png",
                    pixel_masks={"ai_repair": "support.png", "ai_completion": "completion.png"})
        path = self.source / "view.json"
        write_json(path, view)
        result = validate_c_view(path)
        self.assertEqual((result["ai_repair_pixels"], result["ai_completion_pixels"]), (1, 1))
        self.assertEqual(result["completion_clock_domain"], "unix_epoch_ns")
        view["pixel_masks"]["ai_completion"] = "support.png"
        write_json(path, view)
        with self.assertRaisesRegex(ContractError, "mask provenance"):
            validate_c_view(path)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe required")
    def test_video_masks_frame_and_pts_alignment(self):
        frames = np.zeros((3, HEIGHT, WIDTH, 3), dtype=np.uint8)
        frames[0, 1, 1] = 255
        frames[1, 2, 3] = 255
        frames[2, 3, 5] = 255

        def encode(name, fps):
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
                "-r", str(fps), "-i", "pipe:0", "-c:v", "libx264rgb", "-crf", "0", "-threads", "1",
                str(self.source / name),
            ], input=frames.tobytes(), check=True, capture_output=True)

        encode("video.mp4", 10)
        encode("mask.mp4", 10)
        encode("wrong.mp4", 11)
        self.record.update(rgb_path=None, video_path="video.mp4", observed_mask_path="mask.mp4")
        result = self.normalize()
        masks = result["observed_masks"]["frames"]
        self.assertEqual([f["presentation_time_ns"] for f in masks], ["0", "100000000", "200000000"])
        for index, mask in enumerate(masks):
            with Image.open(self.root / "result" / mask["path"]) as image:
                np.testing.assert_array_equal(np.asarray(image), frames[index, :, :, 0])
        self.record["observed_mask_path"] = "wrong.mp4"
        with self.assertRaisesRegex(ContractError, "PTS"):
            self.normalize("wrong")
        self.record["observed_mask_path"] = "support.png"
        with self.assertRaisesRegex(ContractError, "multi-frame"):
            self.normalize("wrong-png")


if __name__ == "__main__":
    unittest.main()
