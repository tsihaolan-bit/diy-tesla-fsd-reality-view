from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from rv.sources import load_rig
from cfsd.geometry.cloud import observation, project, transform
from cfsd.geometry.fixture import make, T0
from cfsd.geometry.inputs import K_edge, load, read, write
from cfsd.geometry.pipeline import build, export, publish
from cfsd.geometry.verify import verify


class GeometryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "input"
        self.truth = self.root / "answers"
        make(self.source, self.truth)
        self.input = self.source / "observations.json"

    def build_at(self, name, source=None, **opts):
        dest = self.root / name
        publish(build, dest, source or self.input, **opts)
        return dest

    def test_future_and_oracle_independence(self):
        full = self.build_at("full")
        shutil.rmtree(self.truth)
        early = self.build_at("early", cutoff=T0)
        # A completely different future measurement can influence the later snapshot only.
        d = np.load(self.source / "depth-1.npy")
        np.save(self.source / "depth-1.npy", d // 2)
        changed = self.build_at("changed")

        def files(folder):
            return {
                p.relative_to(folder): p.read_bytes()
                for p in folder.rglob("*")
                if p.is_file()
            }

        self.assertEqual(files(full / "s00000"), files(early / "s00000"))
        self.assertEqual(files(full / "s00000"), files(changed / "s00000"))
        self.assertNotEqual(
            (full / "s00001/static.ply").read_bytes(),
            (changed / "s00001/static.ply").read_bytes(),
        )
        (self.source / "depth-1.npy").unlink()
        self.build_at("early-with-missing-future", cutoff=T0)

    def test_units_same_geometry(self):
        src = self.root / "metres"
        make(src, depth_unit="m")
        m = self.build_at("metric", src / "observations.json")
        mm = self.build_at("mm")
        for snap in ("s00000", "s00001"):
            self.assertEqual(
                (m / snap / "static.ply").read_bytes(),
                (mm / snap / "static.ply").read_bytes(),
            )
            obj = Path(snap) / "bundle/objects/current.npz"
            with np.load(m / obj) as metres, np.load(mm / obj) as millimetres:
                for field in ("xyz", "rgb"):
                    np.testing.assert_array_equal(metres[field], millimetres[field])
            np.testing.assert_array_equal(
                np.load(m / snap / "views/side/depth.npy"),
                np.load(mm / snap / "views/side/depth.npy"),
            )

    def test_dynamic_no_trail_and_decoded_exports(self):
        b = self.build_at("build")
        web = self.root / "web"
        publish(export, web, b)
        summary = verify(b, web, self.truth)
        a, z = [
            np.load(b / k / "bundle/objects/current.npz")["xyz"]
            for k in ("s00000", "s00001")
        ]
        self.assertLess(a[:, 1].max(), z[:, 1].min())
        with np.load(b / "s00001/bundle/static.npz") as data:
            rgb = data["rgb"].astype(int)
            self.assertFalse(
                np.any((rgb[:, 0] > rgb[:, 1] * 2) & (rgb[:, 2] > rgb[:, 1]))
            )
        self.assertGreater(summary[1]["dynamic"]["count"], 0)
        for snap in summary:
            self.assertEqual(len(snap["views"]), 3)
            for stats in snap["views"].values():
                self.assertTrue(0 < stats["supported"] < stats["pixels"])

    def test_rig_and_half_pixel_zbuffer(self):
        rig = load_rig(self.source)
        self.assertEqual(len(rig.master), 2)
        f = load(self.input)["frames"][0]
        k = f["K"]
        target = np.array([[63.5, 40.5, 1], [63.5, 40.5, 1], [64.01, 39.99, 1]])
        points = (target @ np.linalg.inv(k).T) * np.array([[2], [7], [3]])
        idx, v, u, z = project(transform(points, f["T_world_camera"]), f)
        np.testing.assert_array_equal(
            np.column_stack((idx, v, u)), [[2, 39, 64], [0, 40, 63]]
        )
        np.testing.assert_allclose(z, [3, 2])
        integer = k.copy()
        integer[:2, 2] -= 0.5
        np.testing.assert_array_equal(K_edge(integer, "integer"), k)

    def test_real_lidar_extrinsic_and_id(self):
        scene = load(self.input)
        f = scene["frames"][0]
        raw = np.load(self.source / f["lidar_path"])
        self.assertFalse(np.allclose(f["T_world_lidar"], f["T_world_camera"]))
        _, v, u, _ = project(transform(raw, f["T_world_lidar"]), f)
        self.assertTrue(((v % 7 == 0) & (u % 7 == 0)).all())
        xyz, _, _ = observation(self.source, dict(f, depth_path=None))
        self.assertEqual(len(xyz), len(raw))
        doc = read(self.input)
        doc["lidars"]["synthetic_lidar"]["frame_id"] = "other"
        write(self.input, doc)
        with self.assertRaisesRegex(ValueError, "frame/unit"):
            load(self.input)

    def test_time_cutoff_and_metadata(self):
        data = read(self.input)
        f = data["observations"][0]
        f["lidar_timestamp_ns"] = str(T0 + 1_000_000)
        f["lidar_path"] = "future-absent.npy"
        write(self.input, data)
        path = self.build_at("cut", cutoff=T0) / "s00000"
        meta = read(path / "source.json")
        self.assertEqual(meta["observed_until_ns"], str(T0))
        self.assertEqual(meta["current_frames"], ["obs-0"])
        self.assertEqual(read(path / "bundle/timeline.json")["frames"][0]["t"], 0)
        self.assertEqual(meta["world_origin_m"], [12.0, -7.0, 0.0])
        f["valid_path"] = "../absent"
        write(self.input, data)
        with self.assertRaisesRegex(ValueError, "outside input"):
            self.build_at("bad", cutoff=T0)
        self.assertFalse((self.root / "bad").exists())
