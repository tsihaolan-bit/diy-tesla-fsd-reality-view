import copy
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import apply, digest
from cfsd.geometry.session_export import seal


class IncrementTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.live = self.tmp / "session"
        src = Path(__file__).resolve().parents[3] / "reports/DIY-D/round4/first-packet"
        self.inputs = self.tmp / "arrival"
        shutil.copytree(src, self.inputs)
        self.packet = self.inputs / "packet.json"
        self.message = read(self.packet)

    def send(self, seq, **kw):
        message = copy.deepcopy(self.message)
        message["sequence"] = seq
        for f in message["frames"]:
            f["frame_id"] = f"f{seq}"
            for k in ("timestamp_ns", "depth_timestamp_ns"):
                f[k] = str(int(f[k]) + seq * 100000000)
        message.update(kw)
        write(self.packet, message)
        return apply(self.live, self.packet)

    def test_pose_availability_is_a_committed_cutoff(self):
        f = self.message["frames"][0]
        pose_time = str(
            max(int(f["timestamp_ns"]), int(f["depth_timestamp_ns"])) + 10_000_000
        )
        result = apply(self.live, self.packet, available_at_ns=pose_time)
        self.assertEqual(result["cutoff_ns"], pose_time)
        self.assertEqual(
            read(self.live / "web/index.json")["snapshots"][-1][
                "observation_cutoff_ns"
            ],
            pose_time,
        )
        self.assertEqual(
            apply(self.live, self.packet, available_at_ns=pose_time)["status"],
            "duplicate",
        )
        with self.assertRaisesRegex(ValueError, "conflicting replay"):
            apply(self.live, self.packet, available_at_ns=str(int(pose_time) + 1))

    def test_restart_gap_duplicates_and_concurrent_readers(self):
        self.send(0)
        first = digest(self.live / "web/s00000/static.spz")
        with self.assertRaisesRegex(ValueError, "missing sequence 1"):
            self.send(2)
        self.assertEqual(self.send(0, received_unix_ns="123")["status"], "duplicate")
        with self.assertRaisesRegex(ValueError, "conflicting replay"):
            self.send(0, keyframe=False)
        with patch(
            "cfsd.geometry.session.commit_view",
            side_effect=RuntimeError("writer interrupted"),
        ):
            with self.assertRaisesRegex(RuntimeError, "writer interrupted"):
                self.send(1)
        self.assertEqual(len(read(self.live / "web/index.json")["snapshots"]), 1)
        self.assertEqual(self.send(1)["status"], "recovered")
        errors = []
        counts = set()
        stop = threading.Event()

        def reader():
            try:
                while not stop.is_set():
                    gen = (self.live / "latest").resolve(strict=True)
                    idx = read(gen / "index.json")
                    tr = read(gen / "trajectory.json")
                    counts.add(len(idx["snapshots"]))
                    self.assertEqual(
                        tr["groups"][-1]["observed_until_ns"],
                        idx["requested_cutoff_ns"],
                    )
                    for row in idx["snapshots"]:
                        self.assertTrue(
                            (self.live / "web" / row["path"] / "static.spz").is_file()
                        )
                    time.sleep(0.001)
            except BaseException as error:
                errors.append(error)

        th = threading.Thread(target=reader)
        th.start()
        try:
            for seq in (2, 3, 4):
                self.send(seq)
        finally:
            stop.set()
            th.join()
        self.assertFalse(errors)
        self.assertGreaterEqual(len(counts), 2)
        self.assertEqual(digest(self.live / "web/s00000/static.spz"), first)
        seal(self.live, self.tmp / "portable")
        self.assertEqual(
            len(read(self.tmp / "portable/web/trajectory.json")["groups"]), 5
        )

    def test_changed_future_and_truncation(self):
        from PIL import Image
        import numpy as np

        first = self.send(0)
        self.send(1)
        original = digest(self.live / "web/s00001/static.spz")

        def tree():
            return {
                str(p.relative_to(root)): digest(p)
                for root in [(self.live / "build/s00000").resolve()]
                for p in root.rglob("*")
                if p.is_file()
            }

        initial = tree()
        self.live = self.tmp / "modified"
        self.send(0)
        self.assertEqual(tree(), initial)
        f = self.message["frames"][0]
        dep = self.inputs / f["depth_path"]
        np.save(dep, np.load(dep) * 0.8)
        f["depth_sha256"] = digest(dep)
        rgb = self.inputs / f["rgb_path"]
        with Image.open(rgb) as image:
            size = image.size
        Image.new("RGB", size, (12, 34, 56)).save(rgb)
        f["rgb_sha256"] = digest(rgb)
        self.send(1)
        self.assertEqual(tree(), initial)
        self.assertNotEqual(digest(self.live / "web/s00001/static.spz"), original)
        self.assertEqual(first["static_points"], 1690)
