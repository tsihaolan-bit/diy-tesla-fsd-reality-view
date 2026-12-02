"""Prove or record browser replay of a completed read-only D scene after input stops."""

import argparse
import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from .__main__ import REPO, read_json, write_json
from .e2e import process, viewer_args, viewer_service
from .e2e_sync import rig_frames, sync_state, verify_sync_original
from .e2e_video import Screencast
from .offline import digest
from .offline_browser import CHROMIUM_ARGS, attach, wait_until


def paired_positions(scene):
    replay = scene["sensor_replay"]
    primary = replay["primary_camera_id"]
    candidates = {}
    for index, tick in enumerate(replay["ticks"]):
        identity = tick["geometry_id"]
        if identity and tick["originals"].get(primary) in replay["originals"]:
            candidates.setdefault(identity, index)
    snapshots = scene["snapshots"]
    ordered = [item["snapshot_id"] for item in snapshots if item["snapshot_id"] in candidates]
    if len(ordered) < 2 or ordered[-1] != snapshots[-1]["snapshot_id"]:
        raise ValueError("E catalog lacks paired original and geometry times through the final snapshot")
    return [(key, candidates[key]) for key in dict.fromkeys((ordered[0], ordered[len(ordered) // 2], ordered[-1]))]


def seek(page, target, index):
    page.locator("#timeline").evaluate("""(slider, i) => {
        slider.value = i; slider.dispatchEvent(new Event('input'));
    }""", index)
    wait_until(page, """p => {
        const replay = window.diySyncReplay;
        const state = replay.inspect().current;
        return state?.index === p.index && state.geometry_id === p.target && state.original_decoded &&
               state.geometry_active && replay.events().some(event => event.type === "view_drawn" &&
                     event.geometry_id === p.target && event.rendered_snapshot_id === p.target &&
                     event.changed_pixels > 0);
    }""", arg={"target": target, "index": index}, timeout=60)
    return sync_state(page)["current"]


def select_archived_side(page, target, before):
    probe = """async p => {
        const replay = window.diySyncReplay;
        const state = replay.inspect().current;
        if (state?.geometry_id !== p.target || state.view !== 'side' || !state.original_decoded) return null;
        const bridge = document.querySelector('#geometry iframe.active')?.contentWindow.diyObserverBridge;
        if (bridge?.info().snapshot !== p.target) return null;
        const current = () => {
            const selection = replay.inspect().current;
            return selection?.geometry_id === p.target && selection.view === 'side' &&
                document.querySelector('#geometry iframe.active')?.contentWindow.diyObserverBridge === bridge;
        };
        const shown = replay.events().findLast(event => event.type === 'view_drawn' && event.view === 'side' &&
            event.rendered_snapshot_id === p.target && event.changed_pixels > 0);
        const pixels = shown ?? await bridge.probeGeometry(current, performance.now() + 2500);
        if (!pixels || pixels.changed_pixels <= 0 || pixels.camera !== 'side' ||
            !current() || Math.hypot(...pixels.eye.map((x, i) => x - p.before[i])) <= .01) return null;
        return {...state, ...pixels, rendered_snapshot_id: p.target, method: 'spark_framebuffer_difference'};
    }"""
    start = time.monotonic_ns()
    page.locator('[data-view="side"]').evaluate("button => button.click()")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        side = page.evaluate(probe, {"target": target, "before": before})
        if side:
            return {**side, "elapsed_ms": (time.monotonic_ns() - start) / 1e6}
        page.wait_for_timeout(300)
    raise TimeoutError("Side view did not prove changed framebuffer pixels on the selected snapshot in 30s")


def run(args, report):
    case = args.matrix / args.case
    index = case / "d/web/index.json"
    proof = read_json(case / "result.json")
    if not index.is_file() or not proof.get("final_geometry"):
        raise ValueError("Choose a run with a completed, measured D session")
    report.update(input_sha256=proof["input"]["prefix_sha256"], geometry_index_sha256=digest(index),
                  d_final_snapshot=proof["final_geometry"]["snapshot"]["snapshot_id"],
                  peers=read_json(args.matrix / "demo.json")["peers"], live_run_status=proof["status"])
    process(report, "closed_catalog", viewer_args(case, args.matrix / "a-package", "--inspect"),
            args.matrix / "peers/E", args.out)
    scene = read_json(args.out / "closed_catalog.log")["scenes"][0]
    positions = paired_positions(scene)
    frames, rig = rig_frames(case)
    capture = None
    with viewer_service(case, args.matrix, report, log_name=str(args.out / "e_server.log")) as origin:
        with sync_playwright() as api:
            browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
            page = browser.new_page(viewport={"width": 960, "height": 672})
            attach(page, report, origin)
            page.goto(origin + f"sync?index={positions[0][1]}&dpr={args.dpr}", wait_until="domcontentloaded")
            capture = Screencast(page, args.out / "video-frames") if args.record else None
            if capture:
                asset = proof["input"]["source_descriptor"]
                caption = asset.get("robot") or asset.get("data_class") or "Original RGB-D"
                page.evaluate("""source => {
                    const label = document.createElement('aside');
                    Object.assign(label.style,{position:'fixed',zIndex:9999,top:'8px',left:'265px',
                        background:'#0f1d28',color:'white',padding:'8px',font:'13px system-ui',
                        pointerEvents:'none'});
                    label.textContent = source + ' · Pure DIY archived replay';
                    document.body.append(label);
                }""", caption)
                capture.start()
            try:
                for ordinal, (target, position) in enumerate(positions):
                    current = seek(page, target, position)
                    pair = verify_sync_original(page, case, current, scene, frames, rig)
                    drawn = page.evaluate("""target => window.diySyncReplay.events().find(event =>
                        event.type === 'view_drawn' && event.rendered_snapshot_id === target && event.changed_pixels > 0)
                    """, target)
                    report["views"].append({"snapshot_id": target, "original": pair, "index": position,
                                            "drawn": drawn, "verified_ns": str(time.monotonic_ns())})
                    if capture:
                        page.wait_for_timeout(1700)
                    if ordinal == 1:
                        report["historical_side"] = select_archived_side(page, target, drawn["eye"])
                        page.wait_for_timeout(1600 if capture else 200)
                end = time.monotonic_ns()
            finally:
                if capture:
                    capture.stop()
    if any(report[name] for name in ("errors", "request_failures", "external_requests")):
        raise ValueError("Archived replay recorded page or network errors")
    if capture:
        target = args.out / "operation.mp4"
        capture.encode("ffmpeg", target, end, args.out / "ffmpeg.log")
        report.update(video_sha256=digest(target), screencast_frames=len(capture.frames))
    report["status"] = "passed"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--matrix", type=lambda value: Path(value).resolve(), required=True)
    cli.add_argument("--case", required=True)
    cli.add_argument("--out", type=lambda value: Path(value).resolve(), required=True)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    cli.add_argument("--dpr", type=float, default=.35)
    args = cli.parse_args()
    if (not re.fullmatch(r"[a-z][a-z0-9-]*-[0-9]+", args.case)
            or any(args.out.is_relative_to(root) for root in (REPO, args.matrix))):
        cli.error("Select a safe case name and a new private output directory")
    args.out.mkdir(parents=True)
    report = {"status": "failed", "error": None, "views": [], "stages": {},
              "errors": [], "request_failures": [], "external_requests": []}
    try:
        run(args, report)
    except Exception as error:
        report["error"] = str(error)
    write_json(args.out / "closed-replay.json", report)
    print(json.dumps({key: report[key] for key in ("status", "error")}))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
