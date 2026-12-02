"""Build the isolated SR Viewer once, then open a DIY scene or Vulkan project."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SAMPLE = "https://github.com/nvpro-samples/vk_gaussian_splatting.git"
REVISION = "d9253468591e03ede90ee519d81d500f444362ef"
PATCH = HERE / "viewer.patch"
OVERLAY = {
    HERE / "sr_display.cpp": "src/dlss_denoiser.cpp",
    HERE.parent / "sr_quality.hpp": "src/sr_quality.hpp",
    HERE / "FindVulkanExtra.cmake": "cmake/FindVulkanExtra.cmake",
}


def run(*args, cwd=None):
    subprocess.run(list(map(str, args)), cwd=cwd, check=True)


def prepare(cache, playback=False):
    patches = [PATCH]
    core_patch = HERE / "framebuffer.patch"
    overlay = OVERLAY
    if playback:
        patches = [HERE / "f-sr-quality.patch", HERE / "drive.patch"]
        overlay = {
            HERE / "FindVulkanExtra.cmake": "cmake/FindVulkanExtra.cmake",
            HERE / "drive_replay.cpp": "src/drive_replay.cpp",
            HERE / "drive_replay.hpp": "src/drive_replay.hpp",
        }
    signature = hashlib.sha256(REVISION.encode())
    inputs = [*patches, *overlay]
    if playback:
        inputs.extend([core_patch, HERE / "msvc_link_unicode.py"])
    for file in inputs:
        signature.update(file.read_bytes())
    root = cache / signature.hexdigest()[:16]
    source = root / "renderer"
    if source.is_dir():
        return root
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        checkout = Path(tmp) / "renderer"
        run("git", "init", "-q", checkout)
        run("git", "config", "core.autocrlf", "false", cwd=checkout)
        run("git", "remote", "add", "origin", SAMPLE, cwd=checkout)
        run("git", "fetch", "--depth=1", "origin", REVISION, cwd=checkout)
        run("git", "checkout", "--detach", REVISION, cwd=checkout)
        run("git", "submodule", "update", "--init", "--depth", "1", cwd=checkout)
        for patch in patches:
            run("git", "apply", patch, cwd=checkout)
        if playback:
            run("git", "apply", core_patch, cwd=checkout / "nvpro_core2")
        for src, dest in overlay.items():
            shutil.copyfile(src, checkout / dest)
        checkout.rename(source)
    return root


def build(cache, playback=False):
    root = prepare(cache, playback)
    source = root / "renderer"
    binary = source / "_bin/Release" / ("vk_gaussian_splatting.exe" if os.name == "nt" else "vk_gaussian_splatting")
    stamp = root / "release.complete"
    if not (stamp.is_file() and binary.is_file()):
        configure = ["cmake", "-S", source, "-B", root / "build", "-DUSE_DLSS=ON",
                     "-DDISABLE_DEFAULT_SCENE=ON", "-DCMAKE_BUILD_TYPE=Release", "-DDLSS_VERSION=310.5.0",
                     "-DNVPRO_CORE2_OUTPUT_DIR=" + str(source)]
        for name in ("DLSS_ROOT_OVERRIDE", "Slang_ROOT"):
            if os.environ.get(name):
                configure.append(f"-D{name}={Path(os.environ[name]).resolve()}")
        if os.name == "nt":
            from windows_tools import activate
            activate(cache)
            if playback:
                configure += [f"-DCMAKE_CXX_LINKER_LAUNCHER={sys.executable};{HERE / 'msvc_link_unicode.py'}"]
            configure += ["-G", "Ninja", "-DCMAKE_C_COMPILER=cl", "-DCMAKE_CXX_COMPILER=cl"]
        run(*configure)
        run("cmake", "--build", root / "build", "--config", "Release", "--target", "vk_gaussian_splatting", "--parallel", "4")
        if not binary.is_file():
            raise FileNotFoundError(f"expected Viewer at {binary}")
        stamp.touch()
    return binary


def select_project(scene, view, tmp):
    if scene.is_file() and scene.suffix.lower() == ".vkgs":
        return scene
    if scene.is_file() and scene.name == "timeline.json":
        scene = scene.parent
    if scene.is_file() and scene.suffix.lower() == ".spz":
        if not (scene.parent / "timeline.json").is_file():
            return scene
        timeline = json.loads((scene.parent / "timeline.json").read_bytes())
        if (scene.parent / timeline["static"]).resolve() != scene:
            raise ValueError("pass the timeline's static SPZ or the whole scene to retain the foreground")
        scene = scene.parent
    project = scene / f"handoff-{view}.vkgs"
    if project.is_file():
        return project
    if (scene / "timeline.json").is_file():
        # Bind just the frozen exposure. The original export and any existing pack stay in place.
        sys.path.insert(0, str(HERE.parent))
        from bind import Trajectory, asset, vkgs_project
        timeline = json.loads((scene / "timeline.json").read_bytes())
        frames = timeline["frames"]
        trajectory = Trajectory(frames)
        time = min(frames[0]["t"] + 2, frames[-1]["t"])
        primary, index = trajectory.sample(time, view)
        alternate, _ = trajectory.sample(time, "tesla" if view == "side" else "side")
        (tmp / "assets").mkdir()
        static = asset(scene, timeline["static"], tmp)
        if not static["points"] or static["points"] != timeline["n_static"]:
            raise ValueError("static SPZ size differs from timeline")
        layers = [("static", static)]
        if frames[index].get("objects"):
            current = asset(scene, frames[index]["objects"], tmp)
            if current["points"] > timeline["obj_cap"]:
                raise ValueError("current object layer exceeds timeline capacity")
            if current["points"]:
                layers.append(("current", current))
        project = tmp / "display.vkgs"
        project.write_text(json.dumps(vkgs_project(primary, [primary, alternate], layers)), encoding="utf-8")
        return project
    raise ValueError(f"no .vkgs, static .spz or author timeline.json at {scene}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    default_map = None
    if os.name == "nt":
        f_root = Path(r"D:\挑战杯CFSD\f-private\kitti-v75")
        native = f_root / "native-color-new"
        default_map = native if (native / "handoff-side.vkgs").is_file() else f_root / "site/color-locked"
    p.add_argument("map", type=Path, nargs="?", default=default_map, help="existing .vkgs, native pack directory, .spz, or author web export")
    p.add_argument("--mode", choices=["native", "sr"], default="native")
    p.add_argument("--view", choices=["tesla", "side"], default="side")
    base = Path(os.getenv("LOCALAPPDATA") or os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache")
    p.add_argument("--cache", type=Path, default=base / "CFSD" / "vk-sr")
    p.add_argument("--viewer", type=Path, help="use an already built CFSD SR Viewer")
    args = p.parse_args()
    if not args.map:
        p.error("supply a DIY export, native pack, or project")
    cache = args.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        project = select_project(args.map.resolve(), args.view, Path(tmp))
        exe = args.viewer.resolve() if args.viewer else build(cache)
        if args.viewer:
            # The stock RR binary would silently ignore the SR startup option.
            help_text = subprocess.run([str(exe), "--help"], cwd=exe.parent, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, check=False).stdout
            if b"--diyDisplay" not in help_text:
                raise ValueError("the selected executable does not implement the CFSD Super Resolution mode")
        option = "--inputProject" if project.suffix.lower() == ".vkgs" else "--inputFile"
        print(f"Map: {args.map.resolve()}\nViewer: {exe}\nRequested: {args.mode}", flush=True)
        run(exe, "--size", "1280", "720", "--pipeline", "2", "--diyDisplay", int(args.mode == "sr"),
            option, project.name, cwd=project.parent)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
