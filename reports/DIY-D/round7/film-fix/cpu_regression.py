"""Run the private CPU regression with a real B rig, an author checkout and test masks."""

import argparse
import tempfile
from pathlib import Path
import json, sys, shutil
import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
for arg in ("rig", "upstream", "repair_tools", "e_launcher"):
    parser.add_argument(arg, type=Path)
args = parser.parse_args()
sys.path[:0] = [
    str(args.repair_tools.resolve()),
    str(args.upstream.resolve() / "tools"),
]
from repair_objects import CurrentObjects
from repair_geometry import Splat, clean
from repair_scene import repair
import repair_scene
from train_export import digest
from export_web3d import encode_spz
from PIL import Image

private = tempfile.TemporaryDirectory(prefix="kitti-film-regression-")
root = Path(private.name)
arc = root / "kitti-v77"
arc.mkdir(exist_ok=True)
rig = args.rig.resolve()
old = root / "kitti-v75"
old.mkdir(exist_ok=True)
for p, to in ((arc / "rig", rig), (old / "diy", args.upstream.resolve())):
    if not p.exists():
        p.symlink_to(to)
dest = arc / "site/color"
dest.mkdir(exist_ok=True, parents=True)
(dest / "objects").mkdir(exist_ok=True)
cache = arc / "cache/v3_kitti-0009-multisensor_S_768"
cache.mkdir(parents=True, exist_ok=True)
meta = json.loads((rig / "capture.json").read_bytes())
origin = np.array(meta["frames"][0]["cameras"]["image_02"]["T_world_ego"])[:3, 3]
xyz = []
colors = []
frames = []
bframes = []
bundle = arc / "bundle"
(bundle / "objects").mkdir(parents=True, exist_ok=True)
for cam in meta["color_cameras"]:
    dp = next((rig / "cache").glob("*/" + cam + ".depth.npy"))
    arr = np.load(dp, mmap_mode="r")
    if not (cache / dp.name).exists():
        (cache / dp.name).symlink_to(dp)
    masks = np.lib.format.open_memmap(
        cache / (cam + ".mask.npy"), mode="w+", dtype=np.uint8, shape=arr.shape
    )
    masks[:, 190:250, 400:700] = 1
    del masks
for i, r in enumerate(meta["frames"]):
    cam = "image_02"
    M = np.array(r["cameras"][cam]["T_world_camera"])
    K = np.array(meta["calibration"][cam]["K"])
    depth = np.load(cache / (cam + ".depth.npy"), mmap_mode="r")[i]
    y, x = np.nonzero((depth > 1) & (depth < 35))
    u, v = x[::500], y[::500]
    z = depth[v, u].astype(float)
    pts = (
        np.c_[(u - K[0, 2]) * z / K[0, 0], (v - K[1, 2]) * z / K[1, 1], z] @ M[:3, :3].T
        + M[:3, 3]
        - origin
    )
    rgb = np.array(Image.open(rig / r["cameras"][cam]["image"]).convert("RGB"))[v, u]
    mask = (u >= 400) & (u < 700) & (v >= 190) & (v < 250)
    xyz.append(pts)
    colors.append(rgb)
    obj = f"objects/f{i:05}"
    np.savez(bundle / (obj + ".npz"), xyz=pts[mask], rgb=rgb[mask])
    (dest / (obj + ".spz")).write_bytes(encode_spz(pts[mask], rgb[mask], 0.028))
    mat = np.array(r["cameras"][cam]["T_world_ego"])
    mat[:3, 3] -= origin
    t = (
        int(r["cameras"][cam]["timestamp_ns"])
        - int(meta["frames"][0]["cameras"][cam]["timestamp_ns"])
    ) / 1e9
    frame = dict(t=t, ground=-0.92, front=None, T_we=mat.tolist(), objects=obj + ".npz")
    bframes.append(frame)
    frames.append(dict(frame, T_we=mat.ravel().tolist(), objects=obj + ".spz"))
xyz = np.vstack(xyz)
colors = np.vstack(colors)
np.savez(
    bundle / "static.npz",
    xyz=xyz,
    rgb=colors,
    w=np.ones(len(xyz)),
    sigma=0.056,
    voxel=0.08,
)
(bundle / "timeline.json").write_text(json.dumps(dict(frames=bframes)))
(dest / "static.spz").write_bytes(encode_spz(xyz, colors, 0.056))
(dest / "timeline.json").write_text(
    json.dumps(dict(frames=frames, static="static.spz", obj_sigma=0.028, tracks=None))
)
# The release pins the real F archive. Pin these two fixture files only in this test process.
repair_scene.F_SPZ = digest(dest / "static.spz")
repair_scene.F_TIMELINE = digest(dest / "timeline.json")
out = repair(root)
res = json.loads((out / "site/result.json").read_bytes())
assert (
    len(res["frames"]) == 51
    and res["static"]["kept"] > 0
    and res["static"]["kept"] < len(xyz)
)
print("export:", len(frames), res["static"], res.get("tracker"), out, flush=True)
new = out / "site/trained"
tl = json.loads((new / "timeline.json").read_bytes())
assert (
    max(len(Splat(new / f["objects"]).xyz) for f in frames) == tl["obj_cap"]
    and digest(dest / "static.spz") == repair_scene.F_SPZ
)
assert out == repair(root)
print("retry: identical published path; source unchanged.")
spec = {
    "id": 0,
    "scale": 1.0,
    "stretch": 1.0,
    "static": False,
    "seen": 20,
    "type": "car",
}
track = dict(
    frames=[[[0, i * 0.2, 0.0, 0.0, 0.0]] for i in range(9)],
    tracks=[spec],
    types={"car": [4.0, 2.0, 1.5]},
)
worker = CurrentObjects(track)
rng = np.random.default_rng(123)
seed = rng.uniform([-0.8, -0.35, 0.35], [0.8, 0.35, 0.95], (70, 3))
for i in range(9):
    pts = seed + np.array([i * 0.2, 0.0, 0.0])
    rgb = np.ones_like(pts) * 0.3
    rad = np.full(len(pts), 0.028)
    updated, _, _, count = worker.apply(i, i * 0.1, pts, rgb, rad)
    assert count == int(i >= 2)
    assert np.max(np.abs(updated.mean(0) - pts.mean(0))) < 0.03 and len(
        updated
    ) <= 2 * len(pts)
print("moving car: fallback for two frames, one object-local instance for seven.")
track["frames"][-1] = []
pts = seed + [9.0, 0.0, 0.0]
updated, _, _, count = worker.apply(8, 1.0, pts, rgb, rad)
assert count == 0 and np.array_equal(pts, updated)
print("no track: only current observation.")

import subprocess

subprocess.run(
    [
        sys.executable,
        "-B",
        str(args.e_launcher.resolve() / "vk_sr/play.py"),
        str(new),
        "--mode",
        "native",
        "--prepare",
        str(root / "e-replay"),
    ],
    check=True,
)
print("E replay SHA-256:", digest(root / "e-replay/drive.vkgs"))
print("Fixture scene hashes:", res["static_spz_sha256"], res["timeline_sha256"])
print(
    "Object layers retained:",
    sum(f["output"] for f in res["frames"]),
    "/",
    sum(f["input"] for f in res["frames"]),
)
# Feed a deterministic subset of this fixture to the same sky-map option.
sample = Splat(dest / "static.spz")
subset = np.ones(len(sample.xyz), bool)
subset[::8] = False
reference = root / "test-sky.spz"
sample.write(reference, subset)
filtered = repair(root, reference)
stats = json.loads((filtered / "site/result.json").read_bytes())
assert filtered != out and stats["sky"]["additional_removed"] > 0
assert stats["sky"]["spz_sha256"] == digest(reference)
print("Subset transfer:", stats["sky"], "final static", stats["static"]["kept"])
private.cleanup()
