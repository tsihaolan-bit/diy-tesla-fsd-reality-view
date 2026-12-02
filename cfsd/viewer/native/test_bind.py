import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


def read(path):
    return json.loads(path.read_bytes())


class BindingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.scene = self.base / "scene"
        self.scene.mkdir()
        for name, n in (("static", 2), ("car", 1), ("empty", 0)):
            data = struct.pack("<IIIBBBB", 0x5053474e, 2, n, 0, 9, 0, 0) + bytes(n * 19)
            (self.scene / f"{name}.spz").write_bytes(gzip.compress(data, mtime=0))
        self.frames = []
        for i, obj in enumerate(["car.spz", None, "empty.spz"]):
            pose = [1,0,0,i, 0,1,0,0, 0,0,1,3, 0,0,0,1]
            self.frames.append({"t": 10+1.5*i, "T_we": pose, "ground": -1, "objects": obj})
        self.tl = {"static":"static.spz", "n_static":2, "obj_cap":1, "frames":self.frames}
        self.out = self.base / "pack"

    def bind(self):
        (self.scene/"timeline.json").write_text(json.dumps(self.tl))
        return subprocess.run([sys.executable, "-B", Path(__file__).with_name("bind.py"), self.scene,
                               self.out, "--stage", "untrained"], text=True, capture_output=True)

    def test_dynamic_removal_cuts_and_anchor(self):
        result = self.bind()
        self.assertEqual(result.returncode, 0, result.stderr)
        m = read(self.out/"replay.json")
        for a in m["assets"]:
            self.assertEqual(hashlib.sha256((self.out/a["file"]).read_bytes()).hexdigest(), a["sha256"])
        for r in m["frames"]:
            proj = read(self.out/r["project"])
            self.assertEqual([x["name"] for x in proj["splats"]], ["static","current"] if r["exposure"]==0 else ["static"])
        rows = read(self.out/"trajectory.json")
        self.assertEqual(len(rows), 182)
        self.assertEqual([i for i,r in enumerate(rows) if r["reset"]], [0,91])
        for i,r in enumerate(rows):
            self.assertEqual(r["previous"], None if r["reset"] else i-1)
        cam = read(self.out/"handoff-tesla.vkgs")["camera"]
        self.assertAlmostEqual(cam["eye"][0], -12+2/1.5)
        self.assertEqual(cam["eye"][1:], [7,0])
        self.assertEqual(m["anchors"][0]["exposure"], 1)
        self.assertNotEqual(self.bind().returncode, 0)

    def test_measured_track_capture_uses_exact_exposure(self):
        sys.path.insert(0, str(Path(__file__).parent / "vk_sr" / "capture"))
        from sequence import bind_capture
        times = [frame["t"] for frame in self.frames]
        tracks = {"coordinateFrame": "world_FLU", "times": times,
                  "types": {"car": [4, 2, 1.5]},
                  "tracks": [{"id": 4, "type": "car", "scale": 1, "stretch": 1}],
                  "frames": [[[4, 3, 2, 0, 0.2]], [], []]}
        self.tl.update(motionTracks="motion-tracks.json", tracks="templates.json")
        (self.scene / "templates.json").write_text(json.dumps({"frames": [[], [], []]}))
        (self.scene / "motion-tracks.json").write_text(json.dumps(tracks))
        result = self.bind()
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = read(self.out / "replay.json")
        track = manifest["motionTracks"]
        rows = [r for r in read(self.out / "trajectory.json") if r["view"] == "side"]
        layer_ids = {rows[0]["objects"]: 1}
        project = {}
        receipts = bind_capture(self.out, project, rows, layer_ids)
        for row in receipts:
            self.assertEqual(row["boxSource"], "d-motion-tracks")
            expected = [[5, 3, 0.75, -2, 0.2, 2, 0.75, 1]] if row["exposure"] == 0 else []
            self.assertEqual(row["boxes"], expected)
        tracks["times"] = [times[1], times[0], times[2]]
        data = json.dumps(tracks).encode()
        (self.out / track["file"]).write_bytes(data)
        track["sha256"] = hashlib.sha256(data).hexdigest()
        (self.out / "replay.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "exposure clock"):
            bind_capture(self.out, project, rows, layer_ids)

    def test_incomplete_asset_and_outside_reference(self):
        (self.scene/"car.spz").write_bytes(gzip.compress(bytes(16)))
        result = self.bind()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.out.exists())
        self.frames[0]["objects"] = "../foreign.spz"
        self.assertIn("outside source scene", self.bind().stderr)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
