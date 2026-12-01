from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from cfsd.enhance.evaluate import cpu_evidence
from cfsd.enhance.exchange import export
from cfsd.enhance.fixture import generate
from cfsd.enhance.frames import load_frame, read_json, write_json
from cfsd.enhance.imaging import correspond, mock
from cfsd.enhance.worker import Enhancer


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        generate(cls.root / "data")
        cls.paths = sorted((cls.root / "data").glob("*/frame.json"))
        cls.f = list(map(load_frame, cls.paths))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_mock_matches_independent_scalar_reference(self):
        f = self.f[0]
        out = f.rgb.copy()
        h, w = f.depth.shape
        for y in range(h):
            for x in range(w):
                if f.dynamic[y, x]:
                    continue
                values = []
                for dy, dx in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
                    v, u = y+dy, x+dx
                    if 0 <= v < h and 0 <= u < w and f.support[v, u] and not f.dynamic[v, u]:
                        if not f.support[y, x] or abs(f.depth[v, u]-f.depth[y, x]) <= .05:
                            values.append(f.rgb[v, u])
                if values:
                    out[y, x] = np.mean(values, axis=0)
        np.testing.assert_array_equal(mock(f), out)

    def test_disabled_is_exact_and_never_invokes_backend(self):
        f = self.f[0]
        with Enhancer(f.scope, lambda _: self.fail(), enabled=False) as worker:
            self.assertEqual(worker.submit(f).wait()["status"], "disabled")
            view = worker.view(f)
            self.assertIs(view.rgb, f.rgb)
            self.assertFalse(view.completion.any() or view.repair.any())

    def test_geometry_reprojection_and_disocclusion(self):
        a, b = self.f[:2]
        iy, ix, ok = correspond(b, a)
        y, x = np.indices(b.depth.shape)
        good = (x < x.shape[1]-1) & (b.support != 0) & (b.dynamic == 0)
        kx = np.minimum(x+1, x.shape[1]-1)
        good &= (a.support[y, kx] != 0) & (a.dynamic[y, kx] == 0)
        np.testing.assert_array_equal(ok, good)
        np.testing.assert_array_equal(ix[ok], (x+1)[ok])
        np.testing.assert_array_equal(iy[ok], y[ok])
        near = replace(b, depth=b.depth/2)
        self.assertFalse(correspond(near, a)[2].any())
        # A static label on a newly exposed pixel still cannot use an old dynamic surface.
        with Enhancer(a.scope) as worker:
            worker.submit(a).wait()
            view = worker.view(b)
            np.testing.assert_array_equal(view.rgb[~ok], b.rgb[~ok])
            self.assertFalse(view.completion.any())
            self.assertTrue(view.repair.any())

    def test_metadata_unknown_and_original_files(self):
        f = self.f[0]
        with Enhancer(f.scope) as worker, TemporaryDirectory() as tmp:
            worker.submit(f).wait()
            view = worker.view(f)
            self.assertTrue(view.completion.any())
            self.assertFalse((view.completion & (f.support != 0)).any())
            self.assertFalse((view.repair & (f.support == 0)).any())
            self.assertFalse(((view.completion | view.repair) & (f.dynamic != 0)).any())
            folder = Path(tmp) / "out"
            export(folder, self.paths[0], f, view, "mock")
            meta = read_json(folder / "view.json")
            for name in ("geometry.png", "depth.npy", "dynamic.png", "support.png"):
                self.assertEqual((folder/name).read_bytes(), (self.paths[0].parent/name).read_bytes())
            self.assertEqual(meta["observed_until_ns"], "1700000000123456789")
            self.assertEqual(meta["keyframe"]["source_frame_ids"], ["sensor-0"])
            self.assertEqual(meta["completion_clock_domain"], "unix")
            self.assertIsInstance(meta["keyframe"]["completed_at_ns"], str)
            self.assertEqual(meta["time_mapping"]["at_origin_ns"], meta["observed_until_ns"])
            self.assertEqual(meta["enhanced_confirmation"], "unconfirmed")
            self.assertEqual(meta["input_confirmation"], "historical")

    def test_expiration_and_future_source(self):
        a, b, c = self.f[:3]
        with Enhancer(a.scope, max_age=.01) as worker:
            worker.submit(b).wait()
            self.assertEqual(worker.view(a).reason, "future_key")
            self.assertEqual(worker.view(replace(c, observed=a.observed)).reason, "future_key")
            self.assertEqual(worker.view(c).reason, "expired")
            self.assertEqual(worker.view(b).reason, "out_of_order_view")
            self.assertEqual(worker.submit(b).wait()["status"], "out_of_order")
        with patch("cfsd.enhance.worker.monotonic_ns", return_value=0) as clock:
            with Enhancer(a.scope, residency=1.0) as worker:
                worker.submit(a).wait()
                clock.return_value = 1_000_000_001
                self.assertEqual(worker.view(a).reason, "expired")

    def test_busy_queue_coalesces_and_waiting_view_is_raw(self):
        a, b, c = self.f[:3]
        entered, release = Event(), Event()
        calls = []
        def slow(f):
            calls.append(f.seq)
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test gate")
            return mock(f)
        with Enhancer(a.scope, slow) as worker:
            first = worker.submit(a)
            self.assertTrue(entered.wait(1))
            self.assertEqual(worker.view(a).reason, "no_key")
            second, third = worker.submit(b), worker.submit(c)
            self.assertEqual(second.wait(1)["status"], "superseded")
            self.assertEqual(worker.submit(b).wait()["status"], "out_of_order")
            release.set()
            self.assertEqual(first.wait(2)["status"], "ready")
            self.assertGreater(third.wait(2)["queue_wait_ms"], 0)
            self.assertEqual(calls, [0, 2])
            self.assertEqual(worker.view(c).key.frame.seq, 2)

    def test_reset_during_inference(self):
        a, b = self.f[:2]
        entered, release = Event(), Event()
        def gated(f):
            entered.set()
            release.wait(2)
            return mock(f)
        new = replace(a, snapshot="snapshot-2")
        with Enhancer(a.scope, gated) as worker:
            active = worker.submit(a)
            self.assertTrue(entered.wait(1))
            pending = worker.submit(b)
            worker.reset(new.scope)
            self.assertEqual(pending.wait()["status"], "invalidated")
            self.assertEqual(worker.submit(b).wait()["status"], "scope_mismatch")
            release.set()
            self.assertEqual(active.wait(2)["status"], "invalidated")
            self.assertEqual(worker.view(new).reason, "no_key")
            worker.submit(new).wait()
            self.assertEqual(worker.view(new).key.frame.snapshot, new.snapshot)

    def test_backend_failure_recovers(self):
        a, b, c = self.f[:3]
        def backend(f):
            if f.seq == 1:
                raise MemoryError("injected failure")
            return mock(f)
        with Enhancer(a.scope, backend) as worker:
            worker.submit(a).wait()
            job = worker.submit(b).wait()
            self.assertEqual(job["error"], "MemoryError: injected failure")
            self.assertIs(worker.view(b).rgb, b.rgb)
            self.assertEqual(worker.view(b).reason, "backend_failed")
            self.assertEqual(worker.submit(c).wait()["status"], "ready")

    def test_fixed_sequence_and_exact_fallback(self):
        with TemporaryDirectory() as tmp:
            result = cpu_evidence(Path(tmp)/"experiment")
        table = result["metrics_rgb_levels"]
        self.assertEqual(table["raw"], table["off"])
        self.assertEqual(table["expired"]["change_from_raw_mae"], 0.0)
        self.assertEqual([r["reason"] for r in result["trace"]["expired"]["frames"][1:]], ["expired"]*8)
        self.assertLess(table["mock"]["supported_mae"], table["raw"]["supported_mae"])
        self.assertLess(table["mock"]["tracked_static_flicker_mae"], table["raw"]["tracked_static_flicker_mae"])
        self.assertEqual(result["feedback_static"][-1]["independent_vs_first_mae"], 0)
        self.assertGreater(result["feedback_static"][-1]["recursive_vs_first_mae"], 0)

    def test_reject_bad_sidecar(self):
        original = read_json(self.paths[0])
        with TemporaryDirectory() as root:
            path = Path(root)/"frame.json"
            for field, value in (("observed_until_ns", 42), ("observation_cutoff_ns", "4"),
                                 ("f_enhancer", "dlss"), ("rgb_path", "../outside.png"), ("rgb_kind", "ai_completion")):
                with self.subTest(field=field):
                    write_json(path, {**original, field: value})
                    with self.assertRaises(ValueError):
                        load_frame(path)
