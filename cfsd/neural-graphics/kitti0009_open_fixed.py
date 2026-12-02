"""Open the repaired KITTI map at an exact recorded pose, then allow free camera motion."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def open_map(private, mode, stage, t, pipeline="rt"):
    repair = private / "kitti-v77/sky-fix"
    trained = repair / "native-trained"
    native = trained if stage == "trained" or (stage == "auto" and (trained / "replay.json").is_file()) else repair / "native"
    rows = json.loads((native / "trajectory.json").read_bytes())
    rows = [r for r in rows if r["view"] == "side"]
    if not rows[0]["time"] <= t <= rows[-1]["time"]:
        raise ValueError("Time outside captured KITTI trajectory")
    row = min(rows, key=lambda r: abs(r["time"] - t))
    project = json.loads((native / f'side-{row["exposure"]:05d}.vkgs').read_bytes())
    reference = private / "kitti-v77/compare51/frames.json"
    camera = row["camera"]
    if reference.is_file():
        for anchor in json.loads(reference.read_bytes()):
            if anchor["time"] == row["time"] and anchor["exposure"] == row["exposure"]:
                camera = anchor["camera"]
                break
    project["camera"] = camera
    project["cameras"] = [camera]
    project["renderer"].update(pipeline=2 if pipeline == "rt" else 3, dlssEnabled=mode == "sr", dlssSizeMode=1)
    exe = private / "kitti-v75/sr-work/_bin/Release/vk_gaussian_splatting.exe"
    with tempfile.NamedTemporaryFile(dir=native, suffix=".vkgs", mode="w",
                                     delete_on_close=False, encoding="utf8") as tmp:
        json.dump(project, tmp)
        tmp.close()
        subprocess.run([str(exe), "--inputProject", Path(tmp.name).name, "--size", "1280", "720"],
                       cwd=native, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("--mode", choices=["sr", "native"], default="sr")
    parser.add_argument("--stage", choices=["auto", "fusion", "trained"], default="auto")
    parser.add_argument("--time", type=float, default=2.5)
    parser.add_argument("--pipeline", choices=["rt", "hybrid"], default="rt")
    args = parser.parse_args()
    open_map(args.private.resolve(), args.mode, args.stage, args.time, args.pipeline)
