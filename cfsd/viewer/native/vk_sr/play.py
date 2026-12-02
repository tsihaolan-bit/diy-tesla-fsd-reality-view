"""Open a time-synchronized KITTI follow replay in the native / DLSS Quality window."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from replay_scene import replay_project
from run import build, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(r"D:\挑战杯CFSD\f-private\kitti-v77\native") if os.name == "nt" else None
    parser.add_argument("scene", type=Path, nargs="?", default=default,
                        help="F native pack, author timeline directory, or prepared drive.vkgs")
    parser.add_argument("--mode", choices=["sr", "native"], default="sr")
    parser.add_argument("--prepare", type=Path, help="write a portable replay to a new directory, without opening a window")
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
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        # Use a prepared pack directly; support either an individual project or its directory.
        prepared = scene / "drive.vkgs" if scene.is_dir() else scene
        if prepared.suffix.lower() == ".vkgs" and prepared.is_file() and "diyReplay" in json.loads(prepared.read_bytes()):
            project = prepared
        else:
            project = replay_project(scene, Path(tmp), args.mode == "sr")
        exe = args.viewer.resolve() if args.viewer else build(cache, playback=True)
        if args.viewer:
            help_text = subprocess.run([exe, "--help"], cwd=exe.parent, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT).stdout
            if b"--diyReplay" not in help_text:
                raise ValueError("this Viewer lacks the v7.9 exposure clock; omit --viewer to build it")
        print(f"Opening {scene} with {exe}", flush=True)
        run(exe, "--diyReplay", "1", "--inputProject", project.name, "--replaySR", int(args.mode == "sr"),
            cwd=project.parent)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
