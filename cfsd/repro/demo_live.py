"""Measure a single local browser session while independently paced inputs arrive."""

import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from .__main__ import REPO, read_json, write_json
from .e2e import delta, normalize_capture, phase, process, stop, viewer_args, viewer_service
from .e2e_sync import rig_frames, select_paired_tick, select_sync_side, sync_event, sync_state, verify_sync_original
from .latency_metrics import HISTORY_SOURCE_SECONDS, RESUME_SOURCE_SECONDS, align_arrivals, source_anchor
from .offline import digest
from .offline_browser import CHROMIUM_ARGS, attach, wait_until
from .sensor_replay import ENV

MODULE = Path(__file__).resolve().parent


def worker_events(path):
    if not path.is_file():
        return []
    lines = path.read_text(errors="replace").splitlines()
    return [json.loads(line) for line in lines if line.startswith("{") and line.endswith("}")]


def high_water_rss(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    except FileNotFoundError:
        pass
    return 0


def observer_command(args, case):
    if native_producer(args):
        capture = read_json(case / "capture/capture.json")
        fields = ("timestamp_ns", "depth_timestamp_ns", "lidar_timestamp_ns", "pose_timestamp_ns")
        cutoff = max(int(row[field]) for row in capture["frames"] if row.get("depth_path")
                     for field in fields if row.get(field) is not None)
    else:
        rig = read_json(case / "rig/observations.json")
        selected = args.cameras or [args.front_camera]
        cutoff = max(max(int(frame["timestamp_ns"]), int(frame["depth_timestamp_ns"]))
                     for frame in rig["observations"] if frame.get("depth_timestamp_ns")
                     and frame["camera_id"] in selected)
    return [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--offline", "--port", "0",
            "--live-export", case / "d", "--b-capture", case / "rig",
            "--a-package", args.root / "a-package", "--final-cutoff-ns", cutoff]


def native_producer(args):
    return (args.b_feed or args.sample == "synthetic") and (args.root / "peers/B/cfsd/sensors/timed_replay.py").is_file()


def exercise_history(page, report, anchor):
    elapsed = time.monotonic_ns() - anchor
    if "history_operation" not in report:
        if elapsed < HISTORY_SOURCE_SECONDS * 1_000_000_000:
            return
        report["history_operation"] = history = {
            "requested_source_ms": HISTORY_SOURCE_SECONDS * 1000,
        }
        try:
            page.locator("#timeline").evaluate("""slider => {
                slider.value = 0; slider.dispatchEvent(new Event('input'));
            }""")
            wait_until(page, """() => {
                const state = window.diySyncReplay.inspect().current;
                return state?.index === 0 && state.geometry_active && state.original_decoded &&
                       state.view === "follow" && !window.diySyncReplay.liveStatus().realtime;
            }""", timeout=20)
            # A catalog update can restore the old slider position while the first seek settles.
            # Re-issue the selection once the confirmed display is at the historical cutoff.
            if page.locator("#timeline").input_value() != "0":
                page.locator("#timeline").evaluate("""slider => {
                    slider.value = 0; slider.dispatchEvent(new Event('input'));
                }""")
            wait_until(page, "() => document.querySelector('#timeline').value === '0'", timeout=8)
            before = sync_state(page)["current"]
            start, end, result = select_sync_side(page)
            if result["geometry_id"] != before["geometry_id"] or page.evaluate("window.diySyncReplay.liveStatus().realtime"):
                raise ValueError("Side projection changed history identity")
            history.update(press_since_source_origin_ms=delta(anchor, start),
                           draw_since_source_origin_ms=delta(anchor, end),
                           switch_ms=delta(start, end), before=before, side=result)
        except Exception as error:
            history["error"] = str(error)
            history["viewer_events"] = page.evaluate("window.diySyncReplay.events().slice(-10)")
    elif elapsed >= RESUME_SOURCE_SECONDS * 1_000_000_000:
        history = report["history_operation"]
        if "resumed_host_ns" not in history:
            page.locator('[data-view="follow"]').evaluate("(b) => b.click()")
            page.locator("#live-mode").evaluate("(b) => b.click()")
            history["resumed_host_ns"] = str(time.monotonic_ns())
            history["resume_since_source_origin_ms"] = delta(anchor, history["resumed_host_ns"])


def watched_session(args, case, report, page, origin, browser):
    page.goto(origin + f"sync?live=1&dpr={args.dpr}", wait_until="domcontentloaded", timeout=25_000)
    wait_until(page, """() => window.diySyncReplay?.liveStatus().live &&
        document.querySelector('#status').textContent.startsWith('等待')""", timeout=20)
    report["wait_screen_seen_ns"] = str(time.monotonic_ns())
    report["e_adapter"] = "E native live session with Spark pixel checks"
    delivered = []

    def record(_, event):
        delivered.append({**event, "host_observed_ns": str(time.monotonic_ns())})

    page.expose_binding("aSessionPaintObserved", record)
    page.evaluate("""() => {
        for (const kind of ["geometry_first_paint", "view_drawn", "view_switch_drawn"]) {
            window.addEventListener('diy:' + kind, event => void window.aSessionPaintObserved(event.detail));
        }
    }""")
    cmd = [
        sys.executable, "-B", MODULE / "demo_worker.py", "--rig", case / "rig",
        "--inbox", case / "packets", "--session", case / "d", "--pace", args.pace, "--voxel", args.voxel,
        "--samples", args.sample_limit, "--points", args.point_limit, "--camera",
        *(args.cameras or [args.front_camera]),
    ]
    if native_producer(args):
        if args.cameras:
            raise ValueError("Select cameras when generating the B source for native timed replay")
        cmd += ["--b-checkout", args.root / "peers/B", "--capture", case / "capture", "--fault", args.fault]
        if args.delay_ms is not None:
            cmd += ["--delay-ms", args.delay_ms]
        if args.warm_export:
            cmd += ["--warm-export"]
    elif args.fault != "normal" or args.delay_ms is not None:
        raise ValueError("Transport simulation needs B's native timed replay")
    cmd = list(map(str, cmd))
    path = case / "d_live.log"
    anchor = None
    with phase(report, "d_live") as entry:
        entry.update(argv=cmd, log=path.name, cwd=str(args.root / "peers/D"))
        with path.open("wb") as output, subprocess.Popen(
            cmd, cwd=args.root / "peers/D", env=ENV, stdout=output, stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as child:
            try:
                deadline = time.monotonic() + args.budget_seconds
                while child.poll() is None:
                    report["sampled_d_peak_rss_kib"] = max(report.get("sampled_d_peak_rss_kib", 0), high_water_rss(child.pid))
                    if time.monotonic() >= deadline:
                        entry["exit_code"] = 124
                        raise TimeoutError(f"D live exceeded {args.budget_seconds}s. See {path.name}")
                    if args.delay_ms is not None and not args.defer_history:
                        anchor = anchor or source_anchor(case)
                        if anchor is not None:
                            exercise_history(page, report, anchor)
                    page.wait_for_timeout(100)
                if args.delay_ms is not None and anchor is not None:
                    exercise_history(page, report, anchor)
                entry["exit_code"] = child.returncode
                if child.returncode:
                    raise ValueError(f"D live exited {child.returncode}. See {path.name}")
            finally:
                stop(child)
                report["browser_paint_events"] = delivered
    events = worker_events(path)
    arrivals = [event for event in events if event["event"] == "arrival"]
    applied = [event for event in events if event["event"] == "applied"]
    snapshots = [event for event in applied if event.get("snapshot")]
    if (not snapshots or events[-1]["event"] != "complete"
            or len(applied) != events[-1]["processed_batches"]):
        raise ValueError("Missing D milestones or received/applied batch mismatch")
    first, final = snapshots[0], snapshots[-1]
    last_input = int(arrivals[-1]["arrival_ns"])
    report["first_geometry"] = first
    report["last_input"] = arrivals[-1]
    report["final_geometry"] = final
    report["d_summary"] = {
        "received_batches": len(arrivals), "applied_batches": len(applied),
        "duplicates": sum(event["event"] == "duplicate" for event in events),
        "out_of_order": sum(event["event"] == "buffered_out_of_order" for event in events),
        "missing_primary": sum(bool(event.get("primary_missing")) for event in arrivals),
        "snapshots": len(snapshots), "queue_peak": max(event["queued"] for event in arrivals),
        "max_process_rss_kib": max(event["peak_rss_kib"] for event in applied),
        "input_schedule_span_ms": delta(arrivals[0]["arrival_ns"], last_input),
        "direct_source_origin": arrivals[0]["observation_cutoff_ns"],
        "d_fusion_total_ms": round(sum(event["fusion_ms"] for event in applied), 3),
        "discarded_samples": sum(event["discarded_samples"] for event in applied),
        "evicted_voxels": sum(event["evicted_voxels"] for event in applied),
    }
    report["metrics_ms"].update(
        first_geometry_from_fusion_ms=delta(entry["start_ns"], first["host_ns"]),
        fusion_ms=report["d_summary"]["d_fusion_total_ms"],
        d_stream_wall_ms=entry["elapsed_ms"],
        offline_to_complete_scene_ms=delta(report["offline_start_ns"], final["host_ns"]),
        last_input_to_final_geometry_ms=delta(last_input, final["host_ns"]),
    )
    final_identity = final["snapshot"]["snapshot_id"]
    if args.delay_ms is not None:
        report["sender_origin_ns"] = arrivals[0]["sent_ns"]
    with phase(report, "e_catchup"):
        wait_until(page, """identity => window.diySyncReplay?.events().some(e =>
            e.type === "view_drawn" && e.geometry_id === identity && e.changed_pixels > 0)""",
                   arg=final_identity, timeout=55)
        page.wait_for_timeout(25)
        first_draw = next(event for event in delivered if event["type"] == "geometry_first_paint")
        final_draw = next(event for event in delivered if event["type"] == "view_drawn"
                          and event["geometry_id"] == final_identity)
        if (first_draw["changed_pixels"] < 1 or first_draw["geometry_id"] not in
                {event["snapshot"]["snapshot_id"] for event in snapshots}
                or final_draw["changed_pixels"] < 1):
            raise ValueError("Browser did not prove published D pixels")
        if int(first_draw["host_observed_ns"]) < int(first["host_ns"]):
            raise ValueError("The observed pixel time predates publication of D's first geometry")
        report["first_valid_pixels"] = first_draw
        report["final_valid_pixels"] = final_draw
        report["first_pixels_before_last_input"] = int(first_draw["host_observed_ns"]) < last_input
        report["first_pixels_from_first_chunk"] = first_draw["geometry_id"] == first["snapshot"]["snapshot_id"]
        report["metrics_ms"].update(
            offline_to_first_viewer_frame_ms=delta(report["offline_start_ns"], first_draw["host_observed_ns"]),
            first_pixel_lead_over_last_input_ms=delta(first_draw["host_observed_ns"], last_input),
            last_input_to_catchup_ms=delta(last_input, final_draw["host_observed_ns"]),
        )
        if (args.pace == "source" and report["d_summary"]["input_schedule_span_ms"] > 20_000
                and not (report["first_pixels_before_last_input"] and report["first_pixels_from_first_chunk"])):
            raise ValueError("The paced long run failed first-chunk-before-final-input acceptance")
    with phase(report, "e_camera_switch"):
        start, end, side = select_sync_side(page)
        if side["geometry_id"] != final_identity or side["eye"] == final_draw["eye"]:
            raise ValueError("The side camera did not draw a new projection of the final geometry")
        report["camera_switch"] = side
        report["metrics_ms"]["camera_switch_ms"] = delta(start, end)
        ready = sync_event(page, "final_snapshot_interaction_ready", timeout=15)
        if ready["geometry_id"] != final_identity or ready["rendered_snapshot_id"] != final_identity:
            raise ValueError("E did not confirm final snapshot interaction")
        report["final_interaction_event"] = ready
        report["metrics_ms"]["offline_to_final_interactive_ms"] = delta(report["offline_start_ns"], time.monotonic_ns())
        report["e_live_status"] = page.evaluate("window.diySyncReplay.liveStatus()")
        scene = page.evaluate("async () => (await (await fetch('/live.json')).json()).scene")
        b_frames, rig = rig_frames(case)
        current = sync_state(page)["current"]
        if not current["original_decoded"]:
            report["final_geometry_tick_has_no_original"] = current["cutoff_ns"]
            current = select_paired_tick(page, scene, latest=True)
            page.wait_for_timeout(300)
        report["verified_original"] = verify_sync_original(page, case, current, scene, b_frames, rig)
        if not page.evaluate("window.diySyncReplay.liveStatus().realtime"):
            page.locator("#live-mode").evaluate("(button) => button.click()")
    if args.delay_ms is not None:
        report["latency"] = align_arrivals(arrivals, delivered, snapshots, args.delay_ms)
        operation = report.get("history_operation", {})
        if not args.defer_history and ("resumed_host_ns" not in operation or "side" not in operation):
            raise ValueError("The scripted side switch and resume were not proven; see history_operation")
    if browser["external_requests"] or browser["request_failures"] or browser["errors"]:
        raise ValueError("Live Viewer recorded errors or unexpected network traffic")


def run_live(args, case, seconds, repeat, *, stage_input):
    case.mkdir()
    report = {"schema_version": 1, "status": "failed", "error": None, "case": case.name,
              "prefix_seconds": seconds, "repeat": repeat, "stages": {}, "metrics_ms": {},
              "offline_start_ns": str(time.monotonic_ns())}
    browser_report = {"errors": [], "external_requests": [], "request_failures": []}
    try:
        stage_input(args, case, report, seconds)
        normalize_capture(args, case, report)
        with viewer_service(case, args.root, report, log_name="e_live_server.log",
                            command=observer_command(args, case)) as origin:
            with sync_playwright() as api:
                chrome = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
                browser_report["chromium"] = chrome.version
                page = chrome.new_page(viewport={"width": args.viewport[0], "height": args.viewport[1]},
                                       device_scale_factor=1)
                attach(page, browser_report, origin)
                if args.record_operation:
                    from .demo_live_video import record_live
                    with record_live(page, case, report, history_after_input=args.defer_history):
                        watched_session(args, case, report, page, origin, browser_report)
                else:
                    watched_session(args, case, report, page, origin, browser_report)
                    if args.verify_history:
                        from .demo_live_video import verify_history
                        with phase(report, "e_history"):
                            verify_history(page, case, report, history_after_input=True)
                        report["metrics_ms"]["history_side_switch_ms"] = report["history_operation"]["switch_ms"]
        index = case / "d/web/index.json"
        report["index"] = "d/web/index.json"
        report["index_sha256"] = digest(index)
        report["snapshots"] = read_json(index)["snapshots"]
        process(report, "e_catalog", viewer_args(case, args.root / "a-package", "--inspect"),
                args.root / "peers/E", case)
        (case / "e_catalog.log").rename(case / "catalog.json")
        report["stages"]["e_catalog"]["log"] = "catalog.json"
        report["catalog_sha256"] = digest(case / "catalog.json")
        report["status"] = "passed"
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        report["offline_end_ns"] = str(time.monotonic_ns())
        report["browser"] = browser_report
        report["metrics_ms"].update({name + "_ms": report["stages"][name]["elapsed_ms"]
                                     for name in ("unpack_stage", "b_sync", "e_start") if name in report["stages"]})
        live_log = case / "d_live.log"
        if live_log.is_file():
            events = worker_events(live_log)
            report["partial_counts"] = {label: sum(event["event"] == label for event in events)
                                        for label in ("arrival", "applied")}
            report["observed_d_peak_rss_kib"] = max(
                (event.get("peak_rss_kib", 0) for event in events), default=0)
        write_json(case / "result.json", report)
        print(json.dumps({k: report[k] for k in ("case", "status", "error", "metrics_ms")}), flush=True)
    return report
