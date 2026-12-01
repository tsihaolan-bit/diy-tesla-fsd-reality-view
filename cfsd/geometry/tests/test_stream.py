"""Exercise the normal streaming entry point with independently constructed observations."""

import copy
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from cfsd.geometry import stream as geometry
from cfsd.geometry.inputs import read, write

SAMPLE = Path(__file__).resolve().parents[3] / "reports/DIY-D/round3/first-input"


def files(path):
    return {
        p.relative_to(path): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in path.rglob("*")
        if p.is_file()
    }


class StreamTest(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.root = Path(space.name)
        self.src = self.root / "source"
        shutil.copytree(SAMPLE, self.src)
        self.path = self.src / "observations.json"

    def exposures(self, n):
        doc = read(self.path)
        rig = read(self.src / "rig.json")
        ds = read(self.src / "depth.json")
        snap = read(self.src / "snapshot.json")
        row = doc["observations"][0]
        first = int(row["timestamp_ns"])
        for i in range(1, n):
            stamp = str(first + i * 100_000_000)
            fid = f"front-{i:04d}"
            rgb = f"rgb/{i}.png"
            depth = f"depth/{i}.npy"
            old = rig["frames"]["front"][0]
            shutil.copyfile(self.src / old[1], self.src / rgb)
            shutil.copyfile(self.src / row["depth_path"], self.src / depth)
            rig["frames"]["front"].append([i / 10, rgb, copy.deepcopy(old[2])])
            doc["observations"].append(
                dict(
                    row,
                    rig_index=i,
                    frame_id=fid,
                    timestamp_ns=stamp,
                    epoch_ns=stamp,
                    depth_timestamp_ns=stamp,
                    depth_path=depth,
                )
            )
            ds["frames"].append(
                dict(ds["frames"][0], frame_id=fid, path=depth, timestamp_ns=stamp)
            )
            snap["frames"].append(
                dict(snap["frames"][0], frame_id=fid, rig_index=i, timestamp_ns=stamp)
            )
            doc["observation_cutoff_ns"] = stamp
        for f, data in [
            ("observations", doc),
            ("rig", rig),
            ("depth", ds),
            ("snapshot", snap),
        ]:
            write(self.src / (f + ".json"), data)
        return doc

    def test_future_mutation_and_live_first_chunk(self):
        self.exposures(3)
        out = self.root / "before"
        rgbd = geometry.observation

        def inspect_live(root, frame):
            if frame["frame_id"] == "front-0001":
                self.assertIn("first_chunk_ready", (out / "events.jsonl").read_text())
                self.assertEqual(len(read(out / "web/index.json")["snapshots"]), 1)
                self.assertTrue((out / "web/s00000/front/current.jpg").is_file())
            return rgbd(root, frame)

        with patch.object(geometry, "observation", inspect_live):
            geometry.stream(self.path, out, seconds=(0.2,))
        Image.new("RGB", (64, 40), (11, 22, 33)).save(self.src / "rgb/2.png")
        p = self.src / "depth/2.npy"
        np.save(p, np.load(p) * 0.75)
        other = self.root / "after"
        geometry.stream(self.path, other, seconds=(0.2,))
        for kind in ("build", "web"):
            for name in ("s00000", "s00001"):
                self.assertEqual(files(out / kind / name), files(other / kind / name))
        self.assertNotEqual(
            (out / "web/s00002/static.spz").read_bytes(),
            (other / "web/s00002/static.spz").read_bytes(),
        )

    def test_rejections_allow_subsequent_valid_frame(self):
        doc = self.exposures(3)
        del doc["observations"][0]["depth_path"]
        write(self.path, doc)
        rig = read(self.src / "rig.json")
        rig["frames"]["front"][1][2][0][0] = 0
        write(self.src / "rig.json", rig)
        out = self.root / "out"
        geometry.stream(self.path, out)
        errors = [x["error"] for x in read(out / "diagnostics.json")]
        self.assertEqual(
            errors,
            ["ValueError: missing registered depth", "ValueError: expected SE(3) pose"],
        )
        self.assertTrue((out / "web/s00002/static.spz").is_file())

    def test_ray_range_cannot_be_used_as_optical_z(self):
        ds = read(self.src / "depth.json")
        ds["frames"][0]["registration"] = "ray_range"
        write(self.src / "depth.json", ds)
        with self.assertRaisesRegex(ValueError, "no publishable"):
            geometry.stream(self.path, self.root / "out")
        self.assertIn(
            "inconsistent depth metadata",
            read(self.root / "out/diagnostics.json")[0]["error"],
        )

    def test_off_axis_millimetre_point_and_default_views(self):
        doc = read(self.path)
        doc["views"] = []
        row = doc["observations"][0]
        row["depth_unit"] = "mm"
        write(self.path, doc)
        rig = read(self.src / "rig.json")
        rig["cams"]["front"]["K"] = [[4, 0, 32], [0, 4, 20], [0, 0, 1]]
        write(self.src / "rig.json", rig)
        ds = read(self.src / "depth.json")
        ds["frames"][0]["unit"] = "mm"
        write(self.src / "depth.json", ds)
        raster = np.zeros((40, 64), dtype="uint16")
        raster[19, 34] = 2000
        np.save(self.src / row["depth_path"], raster)
        geometry.stream(self.path, self.root / "point")
        folder = self.root / "point/build/s00000"
        with np.load(folder / "bundle/static.npz") as cloud:
            x, y, z = cloud["xyz"][0]
        meta = read(folder / "source.json")
        np.testing.assert_allclose([x, y, z], [2.55, -1, 1.74], atol=1e-6)
        world = np.asarray(meta["T_source_world_local"]) @ [x, y, z, 1]
        np.testing.assert_allclose(world, [1015.05, -76, 22.74, 1], atol=1e-6, rtol=0)
        # Optical right=-ego left, down=-ego up; project by hand at the integer pixel centre.
        np.testing.assert_allclose(
            [32 + 4 * (-y) / (x - 0.55), 20 + 4 * (1.24 - z) / (x - 0.55)],
            [34, 19],
            atol=1e-6,
        )
        self.assertEqual(set(meta["views"]), {"follow", "side", "bev"})
