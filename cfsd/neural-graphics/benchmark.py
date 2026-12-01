"""Prepare one repeatable, bounded vkgs comparison arm. --run launches the viewer."""
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
from contextlib import ExitStack
from pathlib import Path


def digest(path):
    with path.open("rb") as f:
        checksum = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["native", "rr", "sr", "dlaa"])
    p.add_argument("scene", type=Path)
    p.add_argument("camera", type=Path, help="single INRIA camera preset JSON")
    p.add_argument("out", type=Path, help="new private directory for this arm")
    p.add_argument("--viewer", type=Path, default=Path("vk_gaussian_splatting.exe"))
    p.add_argument("--gpu", type=int, default=0, help="vkgs adapter index, verify via viewer log")
    p.add_argument("--height", type=int, choices=[1080, 1440], default=1080)
    p.add_argument("--run", action="store_true")
    a = p.parse_args()
    if a.mode in {"sr", "dlaa"}:
        print(f"SKIP {a.mode}: no independent feature entry point at the pinned revision")
        return
    scene, camera, viewer = [x.resolve() for x in (a.scene, a.camera, a.viewer)]
    if not scene.is_file() or not camera.is_file() or (a.run and not viewer.is_file()):
        p.error("Missing input file")
    if len(json.loads(camera.read_text(encoding="utf-8"))) != 1:
        p.error("Expected exactly one fixed camera")
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    width = {1080: 1920, 1440: 2560}[a.height]
    cfg = out / "sequence.cfg"
    shutil.copyfile(camera, out / "fixed-camera.json")
    cfg.write_text(f'''SEQUENCE "load scene"
--sequenceframes 8
--sequenceaverages 1
--sequenceresetframes 0

SEQUENCE "warmup"
--sequenceframes 48
--sequenceaverages 32
--sequenceresetframes 8
--loadCameraPresets "fixed-camera.json"
--activateCameraPreset 1

SEQUENCE "measure"
--sequenceframes 96
--sequenceaverages 64
--sequenceresetframes 8

SEQUENCE "capture"
--sequenceframes 4
--sequenceaverages 1
--sequenceresetframes 0
--saveImageBuffer { -1 if a.mode == "rr" else 0 }
--saveImage "frame.png"
''', encoding="ascii")
    cmd = [str(viewer), "--benchmark", "1", "--headless", "1", "--forcegpu", str(a.gpu),
           "--size", str(width), str(a.height), "--pipeline", "2", "--maxShDegree", "0",
           "--rtxSortStrategy", "0", "--dlssEnable", str(int(a.mode == "rr")),
           "--sequencefile", str(cfg), str(scene)]
    record = dict(status="prepared", mode=a.mode, intended_output=[width, a.height],
                  scene_sha256=digest(scene), camera_sha256=digest(camera), argv=cmd,
                  viewer_sha256=digest(viewer) if viewer.is_file() else None)
    manifest = out / "run.json"
    def save():
        manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    save()
    if not a.run:
        print("PREPARED; no process launched")
        return

    fields = ["timestamp", "index", "name", "driver_version", "memory.total", "memory.used",
              "utilization.gpu", "power.draw", "temperature.gpu"]
    with ExitStack() as stack:
        if shutil.which("nvidia-smi"):
            telemetry = stack.enter_context((out / "device.csv").open("w", newline=""))
            csv.writer(telemetry).writerow(fields)
            telemetry.flush()
            smi = subprocess.Popen(["nvidia-smi", "--query-gpu=" + ",".join(fields),
                                    "--format=csv,noheader,nounits", "--loop-ms=500"],
                                   stdout=telemetry, stderr=subprocess.DEVNULL)
            stack.callback(smi.wait)
            stack.callback(smi.kill)
        with (out / "viewer.log").open("wb") as log:
            try:
                rc = subprocess.run(cmd, cwd=out, timeout=60, stdout=log, stderr=subprocess.STDOUT).returncode
            except subprocess.TimeoutExpired:
                record["status"] = "timeout"
                save()
                raise
    log = (out / "viewer.log").read_text(encoding="utf-8", errors="replace")
    evidence = [out / "frame_main.png"]
    if a.mode == "rr":
        evidence += [out / f"frame_dlss_{name}.png" for name in ["input", "motion", "depth"]]
    missing = [x.name for x in evidence if not x.is_file() or x.stat().st_size == 0]
    failed = re.search(r"DLSS unsupported|DLSS: Failed|DLSS: Denoise failed|temporarily disabling DLSS|out of range|Failed to load camera|unknown parameter", log, re.I)
    record.update(returncode=rc, missing=missing, diagnostic=failed.group() if failed else None)
    ok = rc == 0 and not missing and not failed and '"measure"' in log
    record["status"] = "captured_needs_review" if ok else "incomplete"
    save()
    print(record["status"])
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
