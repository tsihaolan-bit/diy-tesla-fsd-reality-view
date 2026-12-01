"""Benchmark bounded B/D/E replay from a read-only recording on one CPU host."""

import argparse
import csv
import json
import os
import platform
import re
import signal
import statistics
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .__main__ import REPO, read_json, write_json
from .e2e_recording import open_recording, prefix
from .offline import digest
from .sensor_replay import ENV, SENSOR_LOCK, local_dependencies, materialize_peers

REPO_URL = "https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git"
MEASURES = [
    "unpack_stage_ms", "b_sync_ms", "first_geometry_from_fusion_ms", "fusion_ms",
    "export_ms", "d_stream_wall_ms", "d_read_backproject_ms",
    "viewer_start_ms", "first_viewer_frame_ms", "camera_switch_ms",
    "offline_to_first_viewer_frame_ms", "offline_to_switch_complete_ms",
]


def delta(start, end):
    return round((int(end) - int(start)) / 1_000_000, 3)


@contextmanager
def phase(receipt, name):
    entry = {"start_ns": str(time.monotonic_ns()), "exit_code": None}
    receipt["stages"][name] = entry
    try:
        yield entry
    except BaseException as exc:
        if entry["exit_code"] is None:
            entry["exit_code"] = 1
        entry["error"] = str(exc)
        raise
    else:
        entry["exit_code"] = 0
    finally:
        entry["end_ns"] = str(time.monotonic_ns())
        entry["elapsed_ms"] = delta(entry["start_ns"], entry["end_ns"])


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def process(receipt, name, argv, cwd, case, *, watch=None, timeout=180):
    with phase(receipt, name) as entry:
        cmd = list(map(str, argv))
        path = case / f"{name}.log"
        entry.update(argv=cmd, cwd=str(cwd), log=path.name)
        with path.open("wb") as stream, subprocess.Popen(
            cmd, cwd=cwd, env=ENV, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
        ) as child:
            try:
                deadline = time.monotonic() + timeout
                while child.poll() is None:
                    if watch:
                        watch()
                    if time.monotonic() >= deadline:
                        entry["exit_code"] = 124
                        raise TimeoutError(f"{name} timed out after {timeout}s. See {path.name}")
                    time.sleep(.05 if watch else .025)
                entry["exit_code"] = child.returncode
                if child.returncode:
                    raise ValueError(f"{name} exited {child.returncode}. See {path.name}")
                if watch:
                    watch()
            finally:
                stop(child)


def detect_geometry(case, report):
    """D writes source.json last. Observe its staging output before atomic publish."""
    if "first_geometry" in report:
        return
    output = case / "d"
    candidates = [*output.glob("tmp*/result/s*/source.json"), *output.glob("build/s*/source.json")]
    for file in sorted(candidates):
        try:
            source = read_json(file)
            bundle = file.parent / "bundle"
            if (source["static_points"] < 1 or not (bundle / "timeline.json").stat().st_size
                    or not (bundle / "static.npz").stat().st_size):
                continue
        except (ValueError, KeyError, OSError):
            continue
        report["first_geometry"] = {
            "monotonic_ns": str(time.monotonic_ns()), "snapshot_id": source["snapshot_id"],
            "observed_until_ns": source["observed_until_ns"], "static_points": source["static_points"],
            "publication_state": "staged" if file.parent.parent.name == "result" else "published",
            "poll_interval_ms": 50,
        }
        return


def detect_chunk(case, report):
    if "first_geometry" in report:
        return
    path = case / "d/events.jsonl"
    if not path.is_file():
        return
    line = path.read_text().splitlines()[0:1]
    if not line:
        return
    try:
        event = json.loads(line[0])
    except ValueError:
        return
    if event["event"] == "first_chunk_ready" and event["static_points"] > 0:
        report["first_geometry"] = {
            "monotonic_ns": str(time.monotonic_ns()), "snapshot_id": event["snapshot_id"],
            "observed_until_ns": event["observation_cutoff_ns"], "static_points": event["static_points"],
            "publication_state": "published and SPZ round-trip verified by D",
            "producer_elapsed_ms": event["elapsed_ms"], "poll_interval_ms": 50,
        }


def viewer_args(case, artifact, *tail):
    return [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--d-export", case / "d",
            "--b-capture", case / "rig", "--a-package", artifact, "--offline", *tail]


@contextmanager
def viewer_service(case, workspace, report, *, log_name="e_server.log", command=None):
    cmd = list(map(str, command or viewer_args(case, workspace / "a-package", "--port", "0")))
    log = case / log_name
    spawn_start = str(time.monotonic_ns())
    with log.open("wb") as output, subprocess.Popen(
        cmd, cwd=workspace / "peers/E", env=ENV, stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
    ) as child:
        try:
            with phase(report, "e_start") as entry:
                entry.update(argv=cmd, log=log.name, start_ns=spawn_start)
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    match = re.search(r"Observer: (http://127\.0\.0\.1:\d+/)", log.read_text(errors="replace"))
                    if match:
                        break
                    if child.poll() is not None:
                        entry["exit_code"] = child.returncode
                        raise ValueError(f"E closed before bind. See {log.name}")
                    time.sleep(.025)
                else:
                    entry["exit_code"] = 124
                    raise TimeoutError(f"E did not bind. See {log.name}")
            yield match[1]
        finally:
            stop(child)
            report["service_shutdown_code"] = child.returncode


def stage_capture(args, case, receipt, seconds):
    with phase(receipt, "unpack_stage"):
        with open_recording(args.recording) as access:
            receipt["input"] = prefix(access, case / "capture", seconds, authorized_isaac=args.authorized_isaac)


def normalize_capture(args, case, receipt):
    capture, rig = case / "capture", case / "rig"
    b = args.root / "peers/B"
    py = [sys.executable, "-B", "-m", "cfsd.sensors"]
    process(receipt, "b_sync", [*py, "build-recording", "--manifest", capture / "capture.json",
            "--calibration", capture / "calibration.json", "--output", rig,
            "--mode", args.admission, "--tolerance-ns", str(args.tolerance_ns)], b, case)
    process(receipt, "b_validate", [*py, "validate-recording", "--data", rig], b, case)
    receipt["admission"] = read_json(rig / "admission.json")
    receipt["rig_observations_sha256"] = digest(rig / "observations.json")


def run_case(args, case, seconds, repeat, *, stage_input=stage_capture):
    case.mkdir()
    out = {"schema_version": 1, "status": "failed", "error": None, "prefix_seconds": seconds,
           "repeat": repeat, "stages": {}, "case": case.name, "metrics_ms": {}}
    started = time.monotonic_ns()
    out["offline_start_ns"] = str(started)
    try:
        stage_input(args, case, out, seconds)
        provenance = out["input"]["capture_provenance"] or {}
        data_class = out["input"].get("source_descriptor", {}).get("data_class")
        if data_class:
            out["data_class"] = data_class
        elif (out["input"]["source"] == "synthetic" or provenance.get("nature") == "synthetic"
                or provenance.get("acquisition") == "procedural"):
            out["data_class"] = "synthetic regression"
        else:
            out["data_class"] = out["input"]["source"]
        py = [sys.executable, "-B", "-m"]
        d = args.root / "peers/D"
        rig = case / "rig"
        normalize_capture(args, case, out)
        geometry = case / "d"
        if args.pipeline == "stream":
            process(out, "d_fusion", [*py, "cfsd.geometry.stream", rig / "observations.json", geometry,
                    "--camera", args.front_camera, "--voxel", str(args.voxel)],
                    d, case, watch=lambda: detect_chunk(case, out), timeout=getattr(args, "budget_seconds", 180))
            events = [json.loads(line) for line in (geometry / "events.jsonl").read_text().splitlines()]
            complete = events[-1]
            if complete["event"] != "complete":
                raise ValueError("D stream did not complete")
            out["d_events"] = events
            out["metrics_ms"].update(
                d_stream_wall_ms=out["stages"]["d_fusion"]["elapsed_ms"],
                d_read_backproject_ms=round(complete["load_backproject_ms"], 3),
                fusion_ms=round(complete["fusion_ms"], 3),
                export_ms=round(sum(event.get("export_verify_publish_ms", 0) for event in events), 3),
            )
        else:
            geometry.mkdir()
            sync_flag = "--sync-rig" if args.admission == "diagnostic" else "--require-sync"
            process(out, "d_fusion", [*py, "cfsd.geometry", "build", rig / "observations.json",
                    geometry / "build", "--front-camera", args.front_camera, sync_flag,
                    "--key-every", str(args.key_every), "--voxel", str(args.voxel), "--conservative"],
                    d, case, watch=lambda: detect_geometry(case, out))
            process(out, "d_export", [*py, "cfsd.geometry", "export", geometry / "build", geometry / "web"], d, case)
        if "first_geometry" not in out:
            raise ValueError("D did not publish a usable first geometry bundle")
        index = geometry / "web/index.json"
        out["index"] = index.relative_to(case).as_posix()
        out["index_sha256"] = digest(index)
        snapshots = read_json(index)["snapshots"]
        out["snapshots"] = [
            {**item, **{k: read_json(geometry / "web" / item["path"] / "source.json")[k]
                        for k in ("static_points", "dynamic_points", "observed_until_ns")}}
            for item in snapshots
        ]
        e = args.root / "peers/E"
        process(out, "e_catalog", viewer_args(case, args.root / "a-package", "--inspect"), e, case)
        (case / "e_catalog.log").rename(case / "catalog.json")
        out["stages"]["e_catalog"]["log"] = "catalog.json"
        out["catalog_sha256"] = digest(case / "catalog.json")
        with viewer_service(case, args.root, out) as origin:
            observer = case / "browser.json"
            process(out, "e_browser", [
                *py, "cfsd.repro.e2e_browser", "--origin", origin, "--case", case, "--out", observer,
                "--chromium", args.chromium, "--viewport", *args.viewport, "--dpr", args.dpr,
                "--mode", "sync" if args.pipeline == "stream" else "observer",
            ], REPO, case, timeout=150)
        out["status"] = "passed"
    except (KeyError, ValueError, TypeError, OSError, TimeoutError, subprocess.SubprocessError) as exc:
        out["error"] = str(exc)
    finally:
        end = time.monotonic_ns()
        out["offline_end_ns"] = str(end)
        observer = case / "browser.json"
        if observer.is_file():
            out["browser"] = read_json(observer)
        for name, key in (("unpack_stage", "unpack_stage_ms"), ("b_sync", "b_sync_ms"),
                          ("d_fusion", "fusion_ms"), ("d_export", "export_ms"), ("e_start", "viewer_start_ms")):
            if name in out["stages"] and key not in out["metrics_ms"]:
                out["metrics_ms"][key] = out["stages"][name]["elapsed_ms"]
        if "first_geometry" in out:
            out["metrics_ms"]["first_geometry_from_fusion_ms"] = delta(
                out["stages"]["d_fusion"]["start_ns"], out["first_geometry"]["monotonic_ns"])
        visible = out.get("browser", {})
        if "first_frame_ns" in visible:
            out["metrics_ms"].update(
                first_viewer_frame_ms=delta(visible["navigate_ns"], visible["first_frame_ns"]),
                offline_to_first_viewer_frame_ms=delta(started, visible["first_frame_ns"]),
            )
        if "switch_presented_ns" in visible:
            out["metrics_ms"].update(
                camera_switch_ms=delta(visible["switch_start_ns"], visible["switch_presented_ns"]),
                offline_to_switch_complete_ms=delta(started, visible["switch_presented_ns"]),
            )
        write_json(case / "result.json", out)
        print(json.dumps({k: out[k] for k in ("case", "status", "error", "metrics_ms")}), flush=True)
    return out


def hardware():
    cpu = None
    if Path("/proc/cpuinfo").is_file():
        cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                    if line.startswith("model name")), None)
    return {"cpu": cpu, "visible_logical_cpus": os.cpu_count(), "architecture": platform.machine(),
            "platform": platform.system(), "python": platform.python_version()}


def summarize(root, metadata, results):
    table = root / "timings.csv"
    keys = ["prefix_seconds", "repeat", "case", "status", "error", *MEASURES]
    with table.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        for case in results:
            writer.writerow({**{key: case.get(key) for key in keys[:5]}, **case["metrics_ms"]})
    groups = {}
    for seconds in sorted({case["prefix_seconds"] for case in results}):
        rows = [case for case in results if case["prefix_seconds"] == seconds]
        passed = [case for case in rows if case["status"] == "passed"]
        groups[str(seconds)] = {
            "first": rows[0]["metrics_ms"], "samples": len(rows), "passed": len(passed),
            "failures": [{"repeat": row["repeat"], "error": row["error"]} for row in rows if row not in passed],
            "median_ms": {name: statistics.median([r["metrics_ms"][name] for r in passed])
                          for name in MEASURES if passed and all(name in r["metrics_ms"] for r in passed)},
        }
    write_json(root / "benchmark.json", {**metadata, "groups": groups, "runs": results})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "recording", "a-package", "git-store"):
        parser.add_argument("--" + name, type=Path, required=True)
    for role in ("b", "d", "e"):
        parser.add_argument(f"--{role}-sha", required=True)
    parser.add_argument("--durations", nargs="+", type=int, default=[5, 30])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--front-camera", default="front")
    parser.add_argument("--pipeline", choices=("batch", "stream"), default="batch",
                        help="select Round 2 batch or Round 3 D stream and E synchronized replay")
    parser.add_argument("--admission", choices=("multi-required", "diagnostic"), default="multi-required")
    parser.add_argument("--tolerance-ns", type=int, default=20_000_000)
    parser.add_argument("--voxel", type=float, default=.12)
    parser.add_argument("--key-every", type=int, default=100)
    parser.add_argument("--dpr", type=float, default=.55)
    parser.add_argument("--viewport", type=int, nargs=2, default=[800, 560])
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--fetch", action="store_true", help="obtain explicitly pinned Git commits before timing")
    parser.add_argument("--authorized-isaac", action="store_true", help="input is an Isaac capture authorized by the user")
    args = parser.parse_args()
    for name in ("root", "recording", "a_package", "git_store"):
        setattr(args, name, getattr(args, name).resolve())
    if (args.root.is_relative_to(REPO) or args.root.is_relative_to(args.recording)
            or args.root.is_relative_to(args.a_package) or args.repeats < 1
            or any(seconds < 1 for seconds in args.durations) or len(set(args.durations)) != len(args.durations)
            or args.voxel <= 0 or args.key_every < 1 or args.tolerance_ns < 0):
        parser.error("Use a new external root and positive timing configuration")
    args.root.mkdir(parents=True, exist_ok=False)
    spec = read_json(SENSOR_LOCK)
    spec.update(origin=REPO_URL, peers={role.upper(): getattr(args, role + "_sha") for role in ("b", "d", "e")})
    materialize_peers(args.root, args.git_store, spec, not args.fetch)
    local_dependencies(args.a_package, args.root, spec, True)
    metadata = {
        "schema_version": 1, "clock": "same-host CLOCK_MONOTONIC (time.monotonic_ns, decimal ns strings)",
        "hardware": hardware(), "peers": spec["peers"],
        "a_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "a_repro_clean": not subprocess.check_output(["git", "status", "--porcelain", "--", "cfsd/repro"], cwd=REPO, text=True),
        "source_input": str(args.recording), "sources_only": True,
        "a_package_sha256": digest(args.root / "a-package/package_manifest.json"),
        "settings": {k: getattr(args, k) for k in ("durations", "repeats", "front_camera", "pipeline", "admission",
                                                    "tolerance_ns", "voxel", "key_every", "viewport", "dpr")},
        "cache": "fresh per-case output and Chromium profile; verified local JS reused; OS page cache not cleared",
        "capture_clock_separate": True,
    }
    cases = []
    for seconds in args.durations:
        for i in range(1, args.repeats + 1):
            cases.append(run_case(args, args.root / f"{seconds:02d}s-{i:02d}", seconds, i))
            summarize(args.root, metadata, cases)
    return int(any(row["status"] != "passed" for row in cases))


if __name__ == "__main__":
    raise SystemExit(main())
