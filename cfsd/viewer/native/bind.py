"""Bind an author export to independent Vulkan sample projects and a timed SR replay."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def spz_info(blob):
    """Validate the complete degree-zero legacy v2 payload emitted by export_web3d."""
    data = gzip.decompress(blob)
    magic, version, count, degree, fractional, flags, reserved = struct.unpack_from("<IIIBBBB", data)
    if (magic, version, degree, flags, reserved) != (0x5053474e, 2, 0, 0, 0):
        raise ValueError("expected the author's degree-zero SPZ v2 layout")
    if fractional > 23 or len(data) != 16 + 19 * count:
        raise ValueError("invalid SPZ coordinate precision or planar payload size")
    return count


def scene_file(root, name):
    path = (root / name).resolve()
    if root not in path.parents or Path(name).is_absolute():
        raise ValueError(f"asset outside source scene: {name}")
    return path


def asset(root, name, output):
    data = scene_file(root, name).read_bytes()
    sha = digest(data)
    info = {"source": name, "sha256": sha, "bytes": len(data)}
    if name.endswith(".spz"):
        info["points"] = spz_info(data)
    else:
        json.loads(data)
    info["file"] = "assets/" + sha + Path(name).suffix
    path = output / info["file"]
    if not path.exists():
        path.write_bytes(data)
    return info


def camera(frame, view):
    # Upstream composes the camera in Three Y-up, around the vehicle yaw only.
    pose = frame["T_we"]
    if len(pose) != 16 or not all(math.isfinite(x) for x in pose) or pose[12:] != [0, 0, 0, 1]:
        raise ValueError("expected a finite row-major affine T_we")
    heading = math.atan2(pose[4], pose[0])
    s, c = math.sin(heading), math.cos(heading)
    base = (pose[3], frame.get("ground", 0), -pose[7])

    def point(offset):
        x, y, z = offset
        return [base[0] + c*x + s*z, base[1] + y, base[2] - s*x + c*z]

    eye, target = ((-12, 8, 0), (8, 0, 0)) if view == "tesla" else ((-3, 4.5, 10), (3, 0.5, 0))
    return {"eye": point(eye), "ctr": point(target), "up": [0, 1, 0], "fov": 60,
            "clip": [0.1, 3000], "dofMode": 0}


def halton(index, base):
    result, factor = 0, 1
    while index:
        index, digit = divmod(index, base)
        factor /= base
        result += digit * factor
    return result - 0.5


def build(root, output, stage):
    (output / "assets").mkdir()
    timeline_bytes = (root / "timeline.json").read_bytes()
    tl = json.loads(timeline_bytes)
    frames = tl["frames"]
    times = [f["t"] for f in frames]
    if not times or not all(map(math.isfinite, times)) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("expected strictly increasing, finite exposure times")
    files = {}
    for name in dict.fromkeys([tl["static"], tl.get("tracks")] + [f.get("objects") for f in frames]):
        if name is not None:
            files[name] = asset(root, name, output)
    static = files[tl["static"]]
    if static["points"] == 0 or static["points"] != tl["n_static"]:
        raise ValueError("static count differs from timeline or map is empty")
    track = files.get(tl.get("tracks"))
    if track and len(json.loads((output / track["file"]).read_bytes())["frames"]) != len(frames):
        raise ValueError("track timeline length differs")
    rows = []
    for view in ("tesla", "side"):
        cameras = [camera(f, view) for f in frames]
        for i, (f, cam) in enumerate(zip(frames, cameras)):
            layers = [("static", static)]
            objects = files.get(f.get("objects"))
            if objects and objects["points"] > tl["obj_cap"]:
                raise ValueError("object layer exceeds author's obj_cap")
            if objects and objects["points"]:
                layers.append(("current", objects))
            project = {"version": 8, "camera": cam, "cameras": cameras if i == 0 else [cam],
                       "renderer": {"pipeline": 0, "lightingEnabled": False, "dlssEnabled": False},
                       "splatSets": [], "splats": []}
            for num, (label, binding) in enumerate(layers):
                project["splatSets"].append({"id": num, "path": binding["file"]})
                project["splats"].append({"splatSetId": num, "name": label, "show": True,
                                          "position": [0, 0, 0], "rotation": [-90, 0, 0], "scale": [1, 1, 1]})
            filename = f"{view}-{i:05}.vkgs"
            (output / filename).write_bytes(encode(project))
            rows.append({"view": view, "exposure": i, "sourceTime": times[i], "viewerTime": round(times[i]-times[0], 6),
                         "camera": cam, "project": filename, "projectSHA256": digest(encode(project)),
                         "objects": objects["sha256"] if objects else None, "objectPoints": objects["points"] if objects else 0,
                         "reset": i == 0, "previous": len(rows)-1 if i else None,
                         "projectionJitterInputPx": [halton(i+1, 2), halton(i+1, 3)]})
    manifest = {"version": 1, "trainingStateDeclared": stage, "title": tl.get("title"),
                "timelineSHA256": digest(timeline_bytes), "static": static, "tracks": track,
                "assets": list(files.values()), "frames": rows}
    (output / "replay.json").write_bytes(encode(manifest))
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path, help="original export_web3d directory containing timeline.json")
    p.add_argument("out", type=Path, help="new, portable output directory")
    p.add_argument("--stage", choices=["reference-seed", "untrained", "trained"], required=True)
    args = p.parse_args()
    out = args.out.resolve()
    root = args.scene.resolve()
    if out.exists() or out == root or root in out.parents:
        p.error("use a new output directory outside the source scene")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=out.parent))
    try:
        manifest = build(root, tmp, args.stage)
        os.rename(tmp, out)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    print(f"{len(manifest['frames'])} projects; static {manifest['static']['sha256']}; "
          f"replay {digest((out/'replay.json').read_bytes())}")


if __name__ == "__main__":
    main()
