"""Prepare and replay the B–D–E sensor handoff through the published CLIs."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

from .__main__ import REPO, read_json, write_json
from .offline import CDN, LOCK_PATH, copy_verified, digest, inventory, matches, safe_path, vendor_name, verify

SENSOR_LOCK = Path(__file__).with_name("sensor-lock.json")
PEER_PATHS = {
    "B": ("cfsd/sensors", "rv", "LICENSE", "NOTICE"),
    "D": ("cfsd/geometry", "tools/export_web3d.py", "rv", "LICENSE", "NOTICE"),
    "E": ("cfsd/viewer", "viewer/viewer3d.html", "LICENSE", "NOTICE"),
}
ENV = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
       "PYTHONDONTWRITEBYTECODE": "1", "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": ""}


def command(args, cwd, log, receipt, name, timeout=600):
    started = time.monotonic()
    entry = {"argv": list(map(str, args)), "cwd": str(cwd), "log": log.name}
    receipt["steps"][name] = entry
    with log.open("wb") as stdout, log.with_suffix(".stderr.log").open("wb") as stderr:
        proc = subprocess.run(entry["argv"], cwd=cwd, env=ENV, stdout=stdout, stderr=stderr, timeout=timeout)
    entry.update(returncode=proc.returncode, elapsed_ms=round((time.monotonic() - started) * 1000, 3))
    if proc.returncode:
        raise ValueError(f"{name}: exit {proc.returncode}; {log.with_suffix('.stderr.log').name}")


def materialize_peers(root, store, spec, local_only):
    if not store.is_dir():
        if local_only:
            raise ValueError(f"Missing private Git object store: {store}")
        subprocess.run(["git", "init", "--bare", str(store)], check=True, capture_output=True)
    git = ["git", "--git-dir", str(store)]
    for key, files in PEER_PATHS.items():
        sha = spec["peers"][key]
        if not re.fullmatch("[0-9a-f]{40}", sha):
            raise ValueError(f"Unpinned peer {key}: {sha}")
        dst = root / "peers" / key
        if (dst / ".peer.json").is_file():
            marker = read_json(dst / ".peer.json")
            if marker["sha"] == sha and all(matches(safe_path(dst, rel), wanted) for rel, wanted in marker["files"].items()):
                continue
            raise ValueError(f"Peer {key} files changed or use a different SHA")
        exists = subprocess.run([*git, "cat-file", "-e", sha + "^{commit}"], capture_output=True)
        if exists.returncode:
            if local_only:
                raise ValueError(f"Missing peer {key} commit in local object store: {sha}")
            subprocess.run([*git, "fetch", "--no-tags", "--depth=1", spec["origin"], sha],
                           check=True, capture_output=True, timeout=45)
        with tempfile.TemporaryDirectory(dir=root) as temp:
            staged = Path(temp) / "checkout"
            staged.mkdir()
            with subprocess.Popen([*git, "archive", sha, *files], stdout=subprocess.PIPE) as child:
                with tarfile.open(fileobj=child.stdout, mode="r|") as archive:
                    archive.extractall(staged, filter="data")
                if child.wait():
                    raise ValueError(f"Cannot obtain peer {key} at {sha}")
            write_json(staged / ".peer.json", {"sha": sha, "files": inventory(staged)})
            dst.parent.mkdir(exist_ok=True)
            staged.replace(dst)


def local_dependencies(demo, root, spec, local_only):
    if verify(demo)["error"]:
        raise ValueError("Original package dependencies failed verification")
    if spec.get("e_protocol") == "a-package":
        package = root / "a-package"
        manifest = read_json(demo / "package_manifest.json")
        for rel, expected in manifest["files"].items():
            target = safe_path(package / "web", rel)
            copy_verified(safe_path(demo / "web", rel), target, expected)
        copy_verified(demo / "package_manifest.json", package / "package_manifest.json")
        return
    vendor = root / "vendor"
    lock = read_json(LOCK_PATH)
    for url, info in lock["files"].items():
        rel = vendor_name(url, lock)
        copy_verified(demo / "web/vendor" / rel, vendor / rel, info["sha256"])
    for path, expected in spec["metadata"].items():
        rel = vendor_name(CDN + path, lock)
        dst = safe_path(vendor, rel)
        if matches(dst, expected):
            continue
        if local_only:
            raise ValueError(f"Missing verified E package metadata: {rel}")
        with urllib.request.urlopen(CDN + path, timeout=15) as response:
            content = response.read(250001)
            if response.geturl() != CDN + path or hashlib.sha256(content).hexdigest() != expected:
                raise ValueError(f"E package metadata hash mismatch: {rel}")
        dst.write_bytes(content)


def stage(root, name, checkout, argv, receipt):
    """Keep completed stages across a retry and replace partial staging only."""
    dst = root / name
    marker = root / f"{name}-stage.json"
    if dst.exists():
        if not marker.is_file():
            raise ValueError(f"Stage has no integrity record: {name}")
        files = read_json(marker)["files"]
        if any(not matches(safe_path(dst, key), hash_) for key, hash_ in files.items()):
            raise ValueError(f"Stage files changed: {name}")
        receipt["steps"][name] = {"reused": True}
        return dst
    with tempfile.TemporaryDirectory(dir=root) as temp:
        output = Path(temp) / "output"
        command(argv(output), checkout, root / f"{name}.log", receipt, name)
        files = inventory(output)
        if not files:
            raise ValueError(f"Stage succeeded without files: {name}")
        output.replace(dst)
        write_json(marker, {"files": files})
    return dst


def check_record(record, expected):
    sums = record / "SHA256SUMS"
    if digest(sums) != expected:
        raise ValueError("B's published SHA256SUMS hash differs")
    entries = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        if name in entries or not matches(safe_path(record, name), sha):
            raise ValueError(f"B input digest failure: {name}")
        entries[name] = sha
    if set(inventory(record)) - {"SHA256SUMS"} != set(entries):
        raise ValueError("B recording file list differs from SHA256SUMS")
    return entries


def check_pipeline(root, receipt, e_catalog):
    rig_dir = root / "rig"
    b_snap = read_json(rig_dir / "snapshot.json")
    b_rig = read_json(rig_dir / "rig.json")
    b_frames = {frame["frame_id"]: frame for frame in b_snap["frames"]}
    d_root = root / "d"
    build = read_json(d_root / "build/index.json")
    index = read_json(d_root / "web/index.json")
    scene, = e_catalog["scenes"]
    if build["snapshots"] != index["snapshots"] or not scene["scene_id"] == b_snap["scene_id"] == index["scene_id"]:
        raise ValueError("Mixed B/D/E scene identity")
    if len(scene["snapshots"]) != len(index["snapshots"]):
        raise ValueError("E dropped D snapshots")
    rows = []
    for item, display in zip(index["snapshots"], scene["snapshots"]):
        name = item["path"]
        source = read_json(safe_path(d_root / "build", f"{name}/source.json"))
        web_source = read_json(safe_path(d_root / "web", f"{name}/source.json"))
        # The web export omits build-only view projection files.
        if {key: value for key, value in source.items() if key != "views"} != web_source:
            raise ValueError(f"Build and Web source differ for {name}")
        cutoff, observed = item["observation_cutoff_ns"], source["observed_until_ns"]
        if not (source["scene_id"] == b_snap["scene_id"] == scene["scene_id"] == index["scene_id"]
                and source["input_snapshot_id"] == b_snap["snapshot_id"]
                and source["snapshot_id"] == item["snapshot_id"] == display["snapshot_id"]
                and source["clock_domain"] == b_snap["observation_clock_domain"] == display["observed"]["clock_domain"]
                and observed == display["observed"]["ns"]
                and source["observation_cutoff_ns"] == cutoff
                and int(observed) <= int(cutoff) <= int(b_snap["observation_cutoff_ns"])):
            raise ValueError(f"Camera clock or snapshot identity differs at {name}")
        for history in source["source_frames"]:
            b_frame = b_frames[history["frame_id"]]
            if history["camera_id"] != b_frame["camera_id"] or history["rgb_ns"] != b_frame["timestamp_ns"]:
                raise ValueError(f"B/D exposure differs at {name}")
        photos = []
        for photo in source["originals"]:
            if not photo["available"]:
                continue
            b_frame = b_frames[photo["frame_id"]]
            b_rgb = b_rig["frames"][photo["camera_id"]][b_frame["rig_index"]][1]
            rgb = digest(safe_path(rig_dir, b_rgb))
            b_captured = b_frame["timestamp_ns"]
            e_photo = next(value for value in display["cameras"] if value["camera_id"] == photo["camera_id"])
            if not (b_frame["camera_id"] == photo["camera_id"] and b_captured == photo["timestamp_ns"]
                    and rgb == photo["sha256"] == digest(safe_path(d_root / "build" / name, photo["path"]))
                    == digest(safe_path(d_root / "web" / name, photo["path"]))
                    and photo["frame_id"] == e_photo["frame_id"] and b_captured == e_photo["captured"]["ns"]
                    and e_photo["captured"]["clock_domain"] == source["clock_domain"]):
                raise ValueError(f"Original photo/time differs from B to E at {name}")
            photos.append({"camera_id": photo["camera_id"], "frame_id": photo["frame_id"],
                           "timestamp_ns": b_captured, "sha256": rgb, "e_url": e_photo["media"]["url"],
                           "b_rgb": b_rgb})
        rows.append({"snapshot_id": item["snapshot_id"], "cutoff_ns": cutoff, "observed_ns": observed,
                     "clock_domain": source["clock_domain"], "photos": photos, "path": name})
    if len(rows) < 3:
        raise ValueError("D output has fewer than three independent snapshots")
    mid_ns = (int(rows[0]["cutoff_ns"]) + int(rows[-1]["cutoff_ns"])) // 2
    middle = min(range(1, len(rows) - 1), key=lambda i: abs(int(rows[i]["cutoff_ns"]) - mid_ns))
    receipt.update(scene_id=b_snap["scene_id"], b_snapshot_id=b_snap["snapshot_id"], source=b_snap["source"],
                   camera_counts={key: len(records) for key, records in b_rig["frames"].items()},
                   snapshot_count=len(rows), snapshots=rows,
                   browser_selection=[0, middle, len(rows) - 1])


def e_command(root, *arguments):
    protocol = read_json(root / "settings.json").get("e_protocol", "deps")
    deps = ("--a-package", root / "a-package") if protocol == "a-package" else ("--deps", root / "vendor")
    return [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--d-export", root / "d",
            "--b-capture", root / "rig", *deps, "--offline", *arguments]


def prepare(args, receipt):
    root = args.root
    root.mkdir(parents=True, exist_ok=True)
    spec = read_json(args.lock)
    expected = spec["recording"][args.variant]
    if spec.get("schema_version") != 1:
        raise ValueError("Unsupported sensor lock version")
    settings = {"peers": spec["peers"], "seed": spec["recording"]["seed"], "variant": args.variant,
                "recording_name": spec["recording"]["name"], "recording_version": spec["recording"]["version"],
                "e_protocol": spec.get("e_protocol", "deps"),
                "actual_input_sha256sums": expected, "sensor_lock_sha256": digest(args.lock)}
    settings_file = root / "settings.json"
    if settings_file.exists() and read_json(settings_file) != settings:
        raise ValueError("Sensor runtime already has a different peer or data lock")
    write_json(settings_file, settings)
    receipt.update(settings)
    receipt["a_sha"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    receipt["a_repro_clean"] = not subprocess.check_output(
        ["git", "status", "--porcelain", "--", "cfsd/repro"], cwd=REPO, text=True)
    materialize_peers(root, args.git_store, spec, args.local_only)
    local_dependencies(args.demo_root, root, spec, args.local_only)
    py = [sys.executable, "-B", "-m"]
    b = root / "peers/B"
    d_checkout = root / "peers/D"
    protocol = spec["recording"].get("b_protocol", "capture")
    if protocol not in ("capture", "strict-recording"):
        raise ValueError(f"Unknown B CLI protocol: {protocol}")
    recording = stage(root, "capture", b, lambda dst: [*py, "cfsd.sensors.capture_sequence", "--variant",
                      args.variant, "--seed", str(settings["seed"]), "--output", dst], receipt)
    receipt["input_files"] = len(check_record(recording, expected))
    build_verb = "build-recording" if protocol == "strict-recording" else "build"
    rig = stage(root, "rig", b, lambda dst: [*py, "cfsd.sensors", build_verb, "--manifest", recording / "capture.json",
                "--calibration", recording / "calibration.json", "--output", dst], receipt)
    check = (["validate-recording", "--data", rig] if protocol == "strict-recording"
             else ["validate-capture", "--data", rig, "--load-rig"])
    command([*py, "cfsd.sensors", *check], b, root / "b-validate.log", receipt, "b_validate")
    d = root / "d"
    d.mkdir(exist_ok=True)
    build = stage(d, "build", d_checkout, lambda dst: [
        *py, "cfsd.geometry", "build", rig / "observations.json", dst, "--front-camera", "front",
        "--require-sync", "--key-every", str(100 if args.variant == "full" else 15), "--voxel", ".12", "--conservative",
    ], receipt)
    stage(d, "web", d_checkout, lambda dst: [*py, "cfsd.geometry", "export", build, dst], receipt)
    command(e_command(root, "--inspect"), root / "peers/E", root / "catalog.json", receipt, "e_inspect")
    check_pipeline(root, receipt, read_json(root / "catalog.json"))
    receipt["input_rig_sha256"] = digest(rig / "observations.json")
    receipt["d_index_sha256"] = digest(d / "web/index.json")
    receipt["catalog_sha256"] = digest(root / "catalog.json")


def verify_sensor(root):
    receipt = read_json(root / "sensor_result.json")
    if receipt.get("schema_version") != 1 or receipt.get("mode") != "sensors":
        raise ValueError("Unsupported sensor replay manifest")
    if receipt["status"] != "ready":
        raise ValueError(f"Sensor package preparation failed: {receipt['error']}")
    for file, expected in receipt["package_files"].items():
        if not matches(safe_path(root, file), expected):
            raise ValueError(f"Missing or modified sensor replay asset: {file}")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "replay"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--demo-root", type=Path)
    parser.add_argument("--git-store", type=Path)
    parser.add_argument("--lock", default=SENSOR_LOCK, type=Path)
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--variant", choices=("short", "full"), default="full")
    parser.add_argument("--port", type=int, default=8819)
    args = parser.parse_args()
    args.root = args.root.resolve()
    if args.root.is_relative_to(REPO):
        parser.error("--root must be outside the checkout")
    receipt = {"schema_version": 1, "mode": "sensors", "status": "failed", "error": None, "steps": {}}
    try:
        if args.action == "prepare":
            if args.demo_root is None:
                parser.error("--demo-root must point to the verified original replay")
            args.demo_root = args.demo_root.resolve()
            args.git_store = (args.git_store or args.root.parent / "peers.git").resolve()
            prepare(args, receipt)
            receipt["package_files"] = {
                name: hash_ for name, hash_ in inventory(args.root).items()
                if not name.endswith((".log", "-stage.json")) and name != "sensor_result.json"
            }
            receipt["status"] = "ready"
            write_json(args.root / "sensor_result.json", receipt)
        else:
            receipt = verify_sensor(args.root)
            if args.action == "replay":
                return subprocess.run(e_command(args.root, "--port", str(args.port)),
                                      cwd=args.root / "peers/E", env=ENV).returncode
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        receipt.update(status="failed", error=str(exc))
        if args.action == "prepare" and args.root.is_dir():
            write_json(args.root / "sensor_result.json", receipt)
    print(json.dumps({key: receipt.get(key) for key in ("status", "error", "snapshot_count", "peers", "steps")},
                     ensure_ascii=False))
    return int(receipt["status"] != "ready")


if __name__ == "__main__":
    raise SystemExit(main())
