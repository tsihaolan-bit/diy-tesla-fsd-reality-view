"""Bind the original 1x exposure clock and independent vehicle layers into one Vulkan scene."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bind import scene_file, vkgs_project
from trajectory import Trajectory
from vehicle_pose import add_motion


def prepared_project(scene):
    path = scene / "drive.vkgs" if scene.is_dir() else scene
    if path.suffix.lower() == ".vkgs" and path.is_file():
        project = json.loads(path.read_bytes())
        if "diyReplay" in project:
            return path, project
    return None, None


def save_project(project, output):
    path = output / "drive.vkgs"
    path.write_text(json.dumps(project, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    return path


def replay_project(scene, output, sr=True):
    prepared, project = prepared_project(scene)
    if prepared:
        for layer in project["splatSets"]:
            source = scene_file(prepared.parent, layer["path"])
            target = scene_file(output, layer["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(source, target)
        if project.get("diyMotion", {}).get("version") != 1:
            add_motion(project, output)
        project["renderer"]["dlssEnabled"] = sr
        return save_project(project, output)
    if scene.is_file():
        scene = scene.parent
    scene = scene.resolve()
    assets = output / "assets"
    assets.mkdir()
    layers = []
    ids = {}

    def add_layer(path, expected=None):
        if path not in ids:
            if path.suffix.lower() != ".spz":
                raise ValueError(f"expected SPZ layer: {path}")
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    digest.update(chunk)
            sha = digest.hexdigest()
            if expected is not None and sha != expected:
                raise ValueError(f"SPZ SHA-256 differs: {path}")
            name = f"assets/{sha}.spz"
            if not (output / name).exists():
                shutil.copyfile(path, output / name)
            ids[path] = len(layers)
            layers.append(("static" if not layers else f"exposure-{len(layers)}", {"file": name}))
        return ids[path]

    keys = []
    tracks = None
    if (scene / "replay.json").is_file():
        manifest = json.loads((scene / "replay.json").read_bytes())
        info = manifest.get("tracks")
        if info:
            data = scene_file(scene, info["file"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise ValueError("vehicle tracks SHA-256 differs")
            tracks = json.loads(data)
        static = manifest["static"]
        add_layer(scene_file(scene, static["file"]), static["sha256"])
        lookup = {a["sha256"]: a for a in manifest["assets"]}
        for frame in manifest["frames"]:
            if frame["view"] != "tesla":
                continue
            obj = frame["objects"]
            layer = 0
            if obj and frame["objectPoints"]:
                layer = add_layer(scene_file(scene, lookup[obj]["file"]), obj)
            keys.append((frame["sourceTime"], frame["camera"], layer))
    elif (scene / "timeline.json").is_file():
        timeline = json.loads((scene / "timeline.json").read_bytes())
        add_layer(scene_file(scene, timeline["static"]))
        if timeline.get("tracks"):
            tracks = json.loads(scene_file(scene, timeline["tracks"]).read_bytes())
        poses = Trajectory(timeline["frames"])
        for frame in timeline["frames"]:
            cam, _ = poses.sample(frame["t"], "tesla")
            layer = add_layer(scene_file(scene, frame["objects"])) if frame.get("objects") else 0
            keys.append((frame["t"], cam, layer))
    else:
        raise ValueError("select the native directory with replay.json, or an author export with timeline.json")
    if not keys:
        raise ValueError("no follow-camera exposures")
    project = vkgs_project(keys[0][1], [], layers)
    for layer in project["splats"]:
        layer["show"] = layer["splatSetId"] in (0, keys[0][2])
    project["renderer"].update(pipeline=3, dlssEnabled=sr, dlssSizeMode=1)
    # Store individual exposure times, not video ticks. Instance zero is the permanent map.
    project["diyReplay"] = [{"t": t - keys[0][0], "eye": cam["eye"], "ctr": cam["ctr"], "layer": layer}
                            for t, cam, layer in keys]
    if any(b["t"] <= a["t"] for a, b in zip(project["diyReplay"], project["diyReplay"][1:])):
        raise ValueError("source timestamps must increase")
    add_motion(project, output, tracks)
    return save_project(project, output)
