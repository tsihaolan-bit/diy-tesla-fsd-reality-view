from dataclasses import replace
import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from cfsd.enhance.d_export import validate_source
from cfsd.enhance.demand import Demand
from cfsd.enhance.fixture import generate
from cfsd.enhance.frames import load_frame
from cfsd.enhance.imaging import mock


class Round2(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        generate(self.root/"input")
        self.a = load_frame(self.root/"input/000/frame.json")

    def test_stale_paint_and_inflight_after_selection(self):
        entered, release = Event(), Event()
        def slow(f):
            entered.set()
            if not release.wait(4):
                raise TimeoutError("test gate")
            return mock(f)
        s = Demand(slow)
        self.addCleanup(s.worker.close)
        self.addCleanup(release.set)
        a = self.a
        follow = s.select(a, "follow")
        first = s.request(follow, a)
        self.assertTrue(entered.wait(2))
        self.assertIs(s.request(follow, a), first)
        side = s.select(a, "side")
        pending = s.request(side, a)
        fresh = replace(a, snapshot="snapshot2")
        new = s.select(fresh, "side")
        self.assertEqual(pending.wait(1)["status"], "invalidated")
        release.set()
        self.assertEqual(first.wait(2)["status"], "invalidated")
        s.request(new, fresh).wait(2)
        self.assertIsNotNone(s.display(new, fresh).key)
        self.assertIsNone(s.display(follow, a))
        self.assertFalse(s.accept(side, a))
        s.disconnect()
        self.assertFalse(s.accept(new, fresh))
        with self.assertRaisesRegex(ValueError, "obsolete selection"):
            s.request(new, fresh)
        restored = s.select(fresh, "side")
        self.assertNotEqual(restored, new)
        self.assertEqual(s.display(restored, fresh).reason, "no_key")

    def test_repeated_selection_reuses_key_and_measures_reprojection(self):
        s = Demand()
        self.addCleanup(s.worker.close)
        token = s.select(self.a, "follow")
        s.request(token, self.a).wait(2)
        later = load_frame(self.root/"input/001/frame.json")
        self.assertEqual(s.select(later, "follow"), token)
        view = s.display(token, later)
        self.assertGreater(view.reproject_ms, 0)
        self.assertIs(view.key.frame, self.a)
        self.assertFalse(s.accept(token, self.a))

    def test_source_time_rejection(self):
        source = dict(snapshot_id="s",scene_id="g",clock_domain="sensor",units="m",pixel_center="half_integer",
                      axes="FLU",depth="optical Z metres; 0 unknown",observation_cutoff_ns="20",
                      observed_until_ns="20",current_frames=["f"],source_frames=[{
                          "frame_id":"f","first_ns":"18","last_ns":"20","rgb_ns":"19",
                          "resources":{"depth":{"capture_ns":"21"}}}])
        with self.assertRaisesRegex(ValueError,"exposure"):
            validate_source(source, source, source)

    def test_real_d_frames_switch_then_disconnect(self):
        root = Path(__file__).resolve().parents[3]/"reports/DIY-C/round2/common-full"
        old = load_frame(root/"s00001/follow/geometry.json")
        side = load_frame(root/"s00001/side/geometry.json")
        newer = load_frame(root/"s00002/bev/geometry.json")
        entered, release = Event(), Event()
        def delayed(f):
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test gate")
            return mock(f)
        s = Demand(delayed)
        self.addCleanup(s.worker.close)
        self.addCleanup(release.set)
        old_token = s.select(old, "follow")
        old_job = s.request(old_token, old)
        self.assertTrue(entered.wait(2))
        side_token = s.select(side, "side")
        side_job = s.request(side_token, side)
        s.disconnect()
        new_token = s.select(newer, "bev")
        shown = s.display(new_token, newer)
        self.assertIs(shown.rgb, newer.rgb)
        release.set()
        self.assertEqual(old_job.wait(2)["status"], "invalidated")
        self.assertEqual(side_job.wait(2)["status"], "invalidated")
        self.assertFalse(s.accept(old_token, old))
        self.assertFalse(s.accept(side_token, side))
        self.assertTrue(s.accept(new_token, newer))
        self.assertIs(s.display(new_token, newer).rgb, newer.rgb)

    def test_laptop_preflight_no_gpu(self):
        seq = self.root/"input/sequence.json"
        # An existing file exercises presence only. A preflight must not deserialize it.
        cmd = [sys.executable, "-m", "cfsd.enhance.laptop_v2", str(seq), str(self.root/"future"),
               "--mode", "nf", "--weights"]
        good = run([*cmd,str(seq)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(good.stdout)["status"], "ready")
        self.assertFalse((self.root/"future").exists())
        bad = run([*cmd,str(self.root/"absent")],capture_output=True,text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)["downgrade"], "off")
