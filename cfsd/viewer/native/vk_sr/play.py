"""Open a time-synchronized KITTI follow replay in the native / DLSS Quality window."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from replay_scene import prepared_project, replay_project
from bind import scene_file
from run import build, run


def cached_project(scene, cache):
    path, data = prepared_project(scene)
    if path and data.get("diyMotion", {}).get("version") == 1:
        return path
    root = scene if scene.is_dir() else scene.parent
    if path:
        layers = [layer["path"] for layer in data["splatSets"]]
    elif (root / "replay.json").is_file():
        path = root / "replay.json"
        data = json.loads(path.read_bytes())
        layers = [asset["file"] for asset in data["assets"]]
    else:
        path = root / "timeline.json"
        data = json.loads(path.read_bytes())
        layers = [data["static"], data.get("tracks"), data.get("motionTracks"), *(frame.get("objects") for frame in data["frames"])]
    digest = hashlib.sha256(str(path).encode())
    digest.update(path.read_bytes())
    for name in ("vehicle_pose.py", "replay_scene.py"):
        digest.update(Path(__file__).with_name(name).read_bytes())
    for name in sorted(set(filter(None,layers))):
        info = scene_file(root, name).stat()
        digest.update(repr((name, info.st_size, info.st_mtime_ns, info.st_ctime_ns)).encode())
    target = cache / "scenes" / digest.hexdigest()
    if not (target / "drive.vkgs").is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp) / "pack"
            stage.mkdir()
            replay_project(scene, stage)
            try:
                stage.rename(target)
            except OSError:
                if not (target / "drive.vkgs").is_file():
                    raise
    return target / "drive.vkgs"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(r"D:\挑战杯CFSD\f-private\kitti-v77\native") if os.name == "nt" else None
    parser.add_argument("scene", type=Path, nargs="?", default=default,
                        help="F native pack, author timeline directory, or prepared drive.vkgs")
    parser.add_argument("--mode", choices=["sr", "native"], default="sr")
    parser.add_argument("--prepare", type=Path, help="write a portable replay to a new directory, without opening a window")
    parser.add_argument("--clean-specks", action="store_true",
                        help="apply a conservative static-only 5x5 coverage check before SR")
    parser.add_argument("--viewer", type=Path, help="already built v7.9 replay executable")
    cache = Path(os.getenv("LOCALAPPDATA") or os.getenv("XDG_CACHE_HOME") or Path.home()/".cache")
    parser.add_argument("--cache", type=Path, default=cache / "CFSD/vk-sr")
    args = parser.parse_args()
    if not args.scene or not args.scene.exists():
        parser.error(f"scene unavailable: {args.scene}; pass an existing native pack or author export")
    scene = args.scene.resolve()
    if args.prepare:
        output = args.prepare.resolve()
        if output.exists():
            parser.error("--prepare needs a new output directory")
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            stage = Path(tmp) / "pack"
            stage.mkdir()
            replay_project(scene, stage, args.mode == "sr")
            stage.rename(output)
        print(output / "drive.vkgs")
        return
    cache = args.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    project = cached_project(scene, cache)
    exe = args.viewer.resolve() if args.viewer else build(cache, playback=True)
    if args.viewer:
        help_text = subprocess.run([exe, "--help"], cwd=exe.parent, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT).stdout
        if b"--replayCoverage" not in help_text:
            raise ValueError("this Viewer predates the KITTI motion repair; omit --viewer to build it")
    print(f"Opening {scene} with {exe}", flush=True)
    run(exe, "--diyReplay", "1", "--inputProject", project.name, "--replaySR", int(args.mode == "sr"),
        "--replayCoverage", int(args.clean_specks), cwd=project.parent)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
