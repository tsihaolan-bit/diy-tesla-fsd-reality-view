"""Run one CPU scene demo or replay a verified local result without network."""

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

from .__main__ import REPO, read_json, write_json
from .e2e import REPO_URL, hardware, phase, process, run_case, viewer_service
from .e2e_recording import open_recording, prefix
from .offline import digest, inventory, matches, safe_path, verify
from .public_rgbd import prepare_redwood
from .sensor_replay import SENSOR_LOCK, local_dependencies, materialize_peers

PY = [sys.executable, "-B", "-m"]
PROFILES = {
    "default": {"voxel": .12, "dpr": .55, "viewport": (800, 560)},
    "high": {"voxel": .03, "dpr": 1.0, "viewport": (1280, 800)},
}
SAMPLES = ("redwood", "synthetic", "ros", "episode", "capture")


def stage_input(args, case, receipt, seconds):
    src = args.input
    b = args.root / "peers/B"
    episode = None
    if args.sample == "redwood":
        src = case / "redwood-input"
        if (b / "cfsd/sensors/public_capture.py").is_file():
            process(receipt, "redwood_prepare", [*PY, "cfsd.sensors.public_capture", "redwood",
                    "--archive", args.input, "--output", src], b, case, timeout=args.budget_seconds)
            src = src / "observed"
            receipt["redwood"] = read_json(src / "source.json")
        else:
            with phase(receipt, "redwood_prepare"):
                receipt["redwood"] = prepare_redwood(args.input, src)
    if args.sample == "ros":
        cfg = read_json(safe_path(src, "config.json"))
        if cfg.get("source") == "isaac" and not args.authorized_isaac:
            raise ValueError("Isaac bag requires explicit user authorization")
        converted = case / "episode"
        process(receipt, "b_bag_convert", [*PY, "cfsd.sensors.isaac_convert", "--format", "bag",
                "--input", src, "--output", converted, "--seconds", args.bag_seconds], b, case,
                timeout=args.budget_seconds)
        src = converted
    with phase(receipt, "unpack_stage"):
        if args.sample in {"ros", "episode"}:
            episode_path = safe_path(src, "episode.json")
            episode = read_json(episode_path)
            package_path = safe_path(src, "PACKAGE-SHA256.json")
            if package_path.is_file():
                sealed = read_json(package_path)["root_file_digests"]["episode.json"]
                if not matches(episode_path, sealed):
                    raise ValueError("B episode metadata does not match the package checksum")
            if episode["source"] == "isaac" and not args.authorized_isaac:
                raise ValueError("Isaac episode requires explicit user authorization")
            receipt["episode"] = {
                "manifest_sha256": digest(episode_path), "source_format": episode.get("source_format"),
                "raw_input_sha256": (episode.get("input") or {}).get("sha256"),
                "recording": episode.get("recording"), "window": episode.get("window"),
                "pose_input": episode.get("pose_input"), "depth_input": episode.get("depth_input"),
                "evaluation_read": False,
            }
            args.admission = "diagnostic" if len(episode["mapping_cameras"]) == 1 else "multi-required"
            src = safe_path(src, "observed")
            sealed = (episode.get("output_sha256sums") or {}).get("observed")
            if sealed and not matches(src / "SHA256SUMS", sealed):
                raise ValueError("B observed manifest does not match the episode checksum")
        with open_recording(src) as access:
            receipt["input"] = prefix(access, case / "capture", seconds, episode=episode,
                                      authorized_isaac=args.authorized_isaac)
    if args.sample in {"redwood", "ros", "episode"}:
        receipt["input"]["source_descriptor"]["data_class"] = (
            "public indoor RGB-D" if args.sample == "redwood" else
            "synthetic ROS 2 protocol" if receipt["input"]["source"] == "synthetic" else
            "Isaac recorded episode" if receipt["input"]["source"] == "isaac" else "converted recording"
        )
    if args.sample == "redwood":
        receipt["input"]["source_descriptor"].setdefault("sensor", receipt["redwood"].get("sensor"))
        receipt["input"]["source_descriptor"].setdefault("pose_source", "published camera-to-world odometry.log")
    if episode:
        receipt["input"]["source_descriptor"].update(
            sensor=episode.get("depth_input"), pose_source=episode.get("pose_input"))
    if args.admission == "auto":
        receipt["admission_selection"] = args.admission = (
            "diagnostic" if len(receipt["input"]["camera_counts"]) == 1 else "multi-required")
    if args.front_camera is None:
        args.front_camera = next(iter(receipt["input"]["camera_counts"]))


def metrics(case):
    result = dict(case["metrics_ms"])
    stages = case["stages"]
    if "b_bag_convert" in stages:
        result["bag_conversion_ms"] = stages["b_bag_convert"]["elapsed_ms"]
    if "d_fusion" in stages:
        result.setdefault("offline_to_complete_scene_ms", round((
            int(stages["d_fusion"]["end_ns"]) - int(case["offline_start_ns"])) / 1e6, 3))
    return result


def save_runs(root, identity, cases):
    samples = [metrics(case) for case in cases if case["status"] == "passed"]
    keys = sorted({key for row in samples for key in row})
    write_json(root / "demo.json", {**identity, "cases": cases, "first_ms": metrics(cases[0]),
               "median_ms": {key: statistics.median(row[key] for row in samples if key in row) for key in keys}})
    with (root / "stages.csv").open("w", newline="", encoding="utf-8") as out:
        fields = ("case", "stage", "start_ns", "end_ns", "elapsed_ms", "exit_code")
        rows = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        rows.writeheader()
        for case in cases:
            for name, data in case["stages"].items():
                rows.writerow({"case": case["case"], "stage": name, **data})


def seal_replay(case, receipt):
    # Seal only local viewer inputs. These paths may include licensed media and stay private.
    files = {
        f"{name}/{relative}": sha
        for name in ("rig", "d") for relative, sha in inventory(case / name).items()
    }
    write_json(case / "replay-inventory.json", files)
    receipt["replay_file_count"] = len(files)
    receipt["replay_inventory_sha256"] = digest(case / "replay-inventory.json")
    write_json(case / "result.json", receipt)


def run(args):
    args.pipeline = "stream"
    settings = PROFILES[args.profile]
    args.voxel = args.voxel if args.voxel is not None else (.025 if args.sample == "redwood" else settings["voxel"])
    args.dpr = settings["dpr"]
    args.viewport = settings["viewport"]
    if args.root.is_relative_to(REPO) or args.root.is_relative_to(args.input) or args.root.is_relative_to(args.a_package):
        raise ValueError("Choose a fresh output outside the checkout and source directories")
    args.root.mkdir(parents=True)
    spec = read_json(SENSOR_LOCK)
    spec.update(origin=REPO_URL, peers={role: getattr(args, role.lower() + "_sha") for role in "BDE"})
    materialize_peers(args.root, args.git_store, spec, not args.fetch)
    local_dependencies(args.a_package, args.root, spec, True)
    identity = {
        "schema_version": 1, "sample": args.sample, "hardware": hardware(), "input": str(args.input),
        "a_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "a_repro_clean": not subprocess.check_output(["git", "status", "--porcelain", "--", "cfsd/repro"],
                                                      cwd=REPO, text=True),
        "clock": "same-host CLOCK_MONOTONIC; capture clock and wall duration separate",
        "peers": spec["peers"], "profile": args.profile, "settings": {
            "voxel": args.voxel, "dpr": args.dpr, "viewport": args.viewport, "pace": args.pace,
            "algorithm": args.algorithm, "budget_seconds": args.budget_seconds, "fault": args.fault,
            "record_operation": args.record_operation, "added_delay_ms": args.delay_ms, "b_timed_feed": args.b_feed,
            "history_during_input": not args.defer_history, "verify_history": args.verify_history,
            "warm_export": args.warm_export,
            "mapping_cameras": args.cameras, "d_sample_limit": args.sample_limit, "d_point_limit": args.point_limit,
        }, "a_package_sha256": digest(args.root / "a-package/package_manifest.json"),
    }
    if args.algorithm == "live":
        from .demo_live import run_live as run_one
    else:
        run_one = run_case
    cases = []
    initial_admission, initial_camera = args.admission, args.front_camera
    for repeat in range(1, args.repeats + 1):
        args.admission, args.front_camera = initial_admission, initial_camera
        case = args.root / f"{args.sample}-{repeat:02d}"
        receipt = run_one(args, case, args.seconds, repeat, stage_input=stage_input)
        if receipt["status"] == "passed":
            seal_replay(case, receipt)
        cases.append(receipt)
        save_runs(args.root, identity, cases)
    return int(any(case["status"] != "passed" for case in cases))


def replay(args):
    if not re.fullmatch(r"[a-z][a-z0-9-]*-[0-9]+", args.case):
        raise ValueError("Invalid demo case name")
    case = args.root / args.case
    receipt = read_json(case / "result.json")
    if receipt["status"] != "passed":
        raise ValueError("Choose a passing run")
    if digest(case / "d/web/index.json") != receipt["index_sha256"]:
        raise ValueError("Cached D index hash differs")
    if verify(args.root / "a-package")["error"]:
        raise ValueError("Cached A JavaScript package failed verification")
    spec = read_json(SENSOR_LOCK)
    spec.update(origin=REPO_URL, peers=read_json(args.root / "demo.json")["peers"])
    materialize_peers(args.root, args.root / "peers", spec, True)
    out = args.out.resolve()
    if out.is_relative_to(REPO) or out.is_relative_to(args.root):
        raise ValueError("Use a fresh private verification directory outside the replay tree")
    out.mkdir(parents=True)
    result = {"status": "failed", "error": None, "stages": {}}
    try:
        if digest(case / "rig/observations.json") != receipt["rig_observations_sha256"]:
            raise ValueError("Cached B observations hash differs")
        result["checked_cache_members"] = 0
        inventory_path = case / "replay-inventory.json"
        if digest(inventory_path) != receipt["replay_inventory_sha256"]:
            raise ValueError("Cached inventory changed")
        for relative, expected in read_json(inventory_path).items():
            if not matches(safe_path(case, relative), expected):
                raise ValueError(f"Cached viewer input hash differs: {relative}")
            result["checked_cache_members"] += 1
        with viewer_service(case, args.root, result, log_name=str(out / "server.log")) as origin:
            print(origin + "sync", flush=True)
            if args.serve:
                try:
                    while True:
                        time.sleep(.5)
                except KeyboardInterrupt:
                    pass
            else:
                process(result, "pixel_check", [*PY, "cfsd.repro.e2e_browser", "--origin", origin, "--case",
                        case, "--out", out / "browser.json", "--mode", "sync", "--chromium", args.chromium],
                        REPO, out)
        result["status"] = "passed"
    except (ValueError, OSError, KeyError) as exc:
        result["error"] = str(exc)
        raise
    finally:
        write_json(out / "replay.json", result)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    run_cli = commands.add_parser("run")
    run_cli.add_argument("--sample", choices=SAMPLES, required=True)
    for name in ("input", "a-package", "git-store"):
        run_cli.add_argument("--" + name, type=lambda path: Path(path).resolve(), required=True)
    for role in "bde":
        run_cli.add_argument(f"--{role}-sha", required=True)
    run_cli.add_argument("--fetch", action="store_true")
    run_cli.add_argument("--algorithm", choices=("whole", "live"), default="whole")
    run_cli.add_argument("--pace", choices=("source", "max"), default="source")
    run_cli.add_argument("--fault", choices=("normal", "missing-front", "pause-resume", "network-faults"),
                         default="normal")
    run_cli.add_argument("--profile", choices=PROFILES, default="default")
    run_cli.add_argument("--seconds", type=int)
    run_cli.add_argument("--bag-seconds", type=int, choices=(5, 30), default=5)
    run_cli.add_argument("--repeats", type=int, default=1)
    run_cli.add_argument("--budget-seconds", type=int, default=120)
    run_cli.add_argument("--front-camera")
    run_cli.add_argument("--cameras", nargs="+", help="D live mapping cameras; default is the primary RGB-D")
    run_cli.add_argument("--sample-limit", type=int, default=400000)
    run_cli.add_argument("--point-limit", type=int, default=150000)
    run_cli.add_argument("--voxel", type=float)
    run_cli.add_argument("--admission", choices=("auto", "diagnostic", "multi-required"), default="auto")
    run_cli.add_argument("--tolerance-ns", type=int, default=20_000_000)
    run_cli.add_argument("--authorized-isaac", action="store_true")
    run_cli.add_argument("--b-feed", action="store_true", help="use pinned B timed replay for its real capture package")
    run_cli.add_argument("--delay-ms", type=int, help="fixed sensor transport delay in the 1× comparison")
    run_cli.add_argument("--record-operation", action="store_true", help="capture a separate live operation run")
    run_cli.add_argument("--defer-history", action="store_true", help="measure without interrupts from history controls")
    run_cli.add_argument("--verify-history", action="store_true", help="verify history and live resume after timed catch-up")
    run_cli.add_argument("--warm-export", action="store_true", help="use the pinned D build's persistent SPZ exporter")
    replay_cli = commands.add_parser("replay")
    replay_cli.add_argument("--case", required=True)
    replay_cli.add_argument("--out", type=Path, required=True)
    replay_cli.add_argument("--serve", action="store_true", help="keep the local viewer open until Ctrl-C")
    for cli in (run_cli, replay_cli):
        cli.add_argument("--root", type=lambda path: Path(path).resolve(), required=True)
        cli.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    if args.operation == "run" and (min(args.seconds if args.seconds is not None else 1, args.repeats, args.budget_seconds, args.sample_limit, args.point_limit) < 1
            or args.tolerance_ns < 0 or (args.voxel is not None and args.voxel <= 0)):
        parser.error("Use a positive duration, budget, repeat count and voxel size")
    if args.operation == "run" and args.delay_ms is not None and (
            args.delay_ms < 0 or not (args.b_feed or args.sample == "synthetic") or args.fault != "normal"
            or args.algorithm != "live" or args.pace != "source"):
        parser.error("Use live 1× B timed replay and normal transport for a fixed-delay comparison")
    if args.operation == "run" and args.warm_export and (
            args.algorithm != "live" or not (args.b_feed or args.sample == "synthetic")):
        parser.error("The warm exporter requires live B timed replay")
    if args.operation == "run" and args.record_operation and (args.algorithm != "live" or args.repeats != 1):
        parser.error("Use a single separate live run for operation video")
    if args.operation == "run" and args.verify_history and (
            args.algorithm != "live" or not args.defer_history or args.record_operation):
        parser.error("Verify history after live timing, with --defer-history and without recording")
    try:
        return (run if args.operation == "run" else replay)(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Demo failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
