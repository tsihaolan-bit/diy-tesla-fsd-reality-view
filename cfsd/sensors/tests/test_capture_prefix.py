from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cfsd.sensors.capture_prefix import prepare
from cfsd.sensors.common import read_json, write_json
from cfsd.sensors.capture_sequence import _index_hash
from cfsd.sensors.round4_capture import generate
from cfsd.sensors.timed_replay import replay


class CapturePrefixTests(unittest.TestCase):
    def test_maps_only_causal_files_and_keeps_evaluation_separate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            mapping, evaluation, out = (root / name for name in ("mapping", "evaluation", "cut"))
            generate(mapping, evaluation, "64x40", "front-side", "short")
            result = prepare(mapping, evaluation, out, seconds=2)
            self.assertEqual((len(result["mapping_ids"]), len(result["evaluation_ids"])), (40, 20))
            self.assertNotIn("front-0135", result["mapping_ids"])
            self.assertFalse(list((out / "observed").rglob("*evaluation*")))
            self.assertFalse((out / "evaluation/rgb/front-0115.png").exists())
            first = read_json(out / "observed/capture.json")
            self.assertEqual(first["replay_duration_ns"], "2000000000")
            with self.assertRaisesRegex(ValueError, "extends past"):
                prepare(mapping, evaluation, root / "overrun", seconds=5)

    def test_d_origin_can_precede_first_rgb_without_releasing_early(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            mapping, evaluation, delivery = (root / name for name in ("mapping", "evaluation", "delivery"))
            generate(mapping, evaluation, "64x40", "front", "short")
            doc = read_json(mapping / "capture.json")
            frame = doc["frames"][0]
            first_rgb = int(frame["timestamp_ns"])
            frame["depth_timestamp_ns"] = str(first_rgb - 10_000_000)
            frame["pose_timestamp_ns"] = str(first_rgb + 7_000_000)
            write_json(mapping / "capture.json", doc)
            (mapping / "SHA256SUMS").unlink()
            _index_hash(mapping)
            replay(mapping, delivery, "normal", 200)
            packet = read_json(delivery / "chunk-000000/packet.json")
            self.assertEqual(packet["header"]["origin_ns"], str(first_rgb - 10_000_000))
            self.assertEqual(read_json(delivery / "feed.json")["first_capture_ns"], str(first_rgb))
            self.assertEqual(read_json(delivery / "chunk-000000/chunk.json")["capture_ready_ns"],
                             str(first_rgb + 7_000_000))
