"""Record a separate CPU browser session and export a playable H.264 MP4."""

import argparse
import base64
import json
import re
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from .__main__ import read_json, write_json
from .e2e import viewer_service
from .e2e_browser import first_geometry, snapshot, switch_side, verify_original
from .e2e_sync import rig_frames, select_sync_side, sync_event, sync_state, verify_sync_original
from .offline import digest
from .offline_browser import CHROMIUM_ARGS, attach, wait_until

VIEWPORT = {"width": 1000, "height": 700}


class Screencast:
    def __init__(self, page, folder, *, every_nth_frame=1):
        self.session = page.context.new_cdp_session(page)
        self.folder = folder
        self.every_nth_frame = every_nth_frame
        folder.mkdir()
        self.frames = []
        self.session.on("Page.screencastFrame", self.add_frame)

    def add_frame(self, event):
        arrival = time.monotonic_ns()
        path = self.folder / f"frame{len(self.frames):06d}.jpg"
        path.write_bytes(base64.b64decode(event["data"]))
        self.frames.append({"file": path.name, "monotonic_ns": str(arrival)})
        self.session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    def start(self):
        self.session.send("Page.startScreencast", {
            "format": "jpeg", "quality": 84, "maxWidth": VIEWPORT["width"], "maxHeight": VIEWPORT["height"],
            "everyNthFrame": self.every_nth_frame,
        })

    def stop(self):
        self.session.send("Page.stopScreencast")
        self.session.detach()

    def encode(self, ffmpeg, target, ended, log):
        if len(self.frames) < 12:
            raise ValueError(f"Screencast only yielded {len(self.frames)} frames")
        cuts = []
        for i, frame in enumerate(self.frames):
            end = int(self.frames[i + 1]["monotonic_ns"]) if i + 1 < len(self.frames) else ended
            duration = max(.001, (end - int(frame["monotonic_ns"])) / 1e9)
            cuts.extend((f"file '{frame['file']}'", f"duration {duration:.6f}"))
        cuts.append(f"file '{self.frames[-1]['file']}'")
        manifest = self.folder / "frames.ffconcat"
        manifest.write_text("ffconcat version 1.0\n" + "\n".join(cuts) + "\n")
        with log.open("wb") as output:
            subprocess.run([
                ffmpeg, "-hide_banner", "-nostdin", "-f", "concat", "-safe", "1", "-i", str(manifest),
                "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p,fps=24",
                "-threads", "2", "-c:v", "libx264", "-preset", "fast",
                "-crf", "22", "-pix_fmt", "yuv420p", "-color_range", "tv",
                "-movflags", "+faststart", str(target),
            ], check=True, stdout=output, stderr=subprocess.STDOUT, timeout=100)


def labels(receipt):
    data = receipt["input"]
    if data["source"] == "synthetic" and data["recording"] == "diy-b-turn-occlusion":
        width, height = data["resolutions"][0]
        return (f"Procedural synthetic capture · {width}×{height} source",
                "Depth: simulated registered optical Z · Pose: procedural ego trajectory")
    descriptor = data.get("source_descriptor") or {}
    if descriptor.get("data_class") == "public indoor RGB-D":
        return ("Open3D Redwood · public synthetic indoor RGB-D · scheduled 10 Hz",
                "Depth: registered optical Z in mm · Pose: published camera-to-world odometry")
    if descriptor.get("data_class") == "synthetic ROS 2 protocol":
        return ("Synthetic ROS 2 SQLite protocol fixture · not an Isaac recording",
                "Depth: converted sensor rays to optical Z · Pose: synthetic ROS transform")
    provenance = data.get("capture_provenance") or {}
    return (f"Capture: {data['source']} · {data['clock_domain']}",
            f"Depth: {provenance.get('depth_source', 'unspecified')} · Pose: {provenance.get('pose_source', 'unspecified')}")


def overlay(page, payload):
    page.evaluate("""data => {
        document.getElementById('agent-a-inset')?.remove();
        if (!data) return;
        const pane = document.createElement('aside');
        pane.id = 'agent-a-inset';
        Object.assign(pane.style, {position:'fixed', left:'20px', top:'118px', zIndex:'10000',
          background:'#0a1219', color:'#eff8ff', border:'1px solid #456778', borderRadius:'8px',
          padding:'10px', width:'252px', font:'12px/1.4 system-ui', pointerEvents:'none',
          boxShadow:'0 4px 20px #0008'});
        for (const line of data.heading) {
            const row = document.createElement('div');
            row.textContent = line;
            pane.append(row);
        }
        const image = document.createElement('img');
        image.src = data.url; image.alt = 'Original RGB for this observed cutoff';
        Object.assign(image.style, {display:'block', width:'160px', height:'100px',
          objectFit:'contain', imageRendering:'pixelated', margin:'8px 0'});
        pane.append(image);
        for (const line of data.details) {
            const row = document.createElement('div');
            row.textContent = line;
            pane.append(row);
        }
        document.body.append(pane);
    }""", payload)
    if payload:
        wait_until(page, "() => document.querySelector('#agent-a-inset img')?.naturalWidth > 0", timeout=15)


def verify_pair(page, case, scenes, rows, index, stage, receipt, result):
    item = rows[index]
    source = read_json(case / "d/build" / item["path"] / "source.json")
    row = scenes["snapshots"][index]
    first_geometry(page, row["snapshot_id"], row["observed"]["ns"])
    original = verify_original(page, case, row, source)
    page.locator('[data-mode="geometry"]').evaluate("(button) => button.click()")
    first_geometry(page, row["snapshot_id"], row["observed"]["ns"])
    url = next(c["media"]["url"] for c in row["cameras"] if c["camera_id"] == original["camera_id"])
    source_lines = labels(receipt)
    relative_ms = (int(original["exposure_ns"]) - int(receipt["input"]["window_origin_ns"])) / 1e6
    overlay(page, {
        "url": url, "heading": [stage, "B original RGB · same historical D snapshot", source_lines[0]],
        "details": [
            f"{original['camera_id']} · {original['frame_id']}",
            f"Exposure: {original['exposure_ns']} ns",
            f"D observed through: {row['observed']['ns']} ns",
            f"Source-relative exposure: {relative_ms:.3f} ms",
            source_lines[1], "Video clock = browser wall time; no capture wall time inferred.",
        ],
    })
    result["events"].append({
        "stage": stage, "index": index, "clock_ns": str(time.monotonic_ns()), "original": original,
        "observed_until_ns": row["observed"]["ns"], "snapshot_id": row["snapshot_id"],
    })


def record_sync(page, args, case, receipt, scene, result):
    first = sync_event(page, "geometry_first_paint")
    b_frames, rig = rig_frames(case)

    def note(stage):
        current = sync_state(page)["current"]
        checked = verify_sync_original(page, case, current, scene, b_frames, rig)
        source, provenance = labels(receipt)
        page.evaluate("""lines => {
            document.getElementById('agent-a-caption')?.remove();
            const p = document.createElement('aside');
            p.id = 'agent-a-caption';
            Object.assign(p.style, {position:'fixed', bottom:'10px', left:'16px', right:'16px',
              background:'#0a1219', color:'#eff8ff', border:'1px solid #456778', padding:'9px',
              borderRadius:'8px', font:'12px/1.4 system-ui', zIndex:'9999', pointerEvents:'none'});
            p.textContent = lines.join(' | ');
            document.body.append(p);
        }""", [
            stage, source, provenance,
            "Exposure and geometry cutoffs use the capture clock above. Video uses browser wall time.",
        ])
        result["events"].append({"stage": stage, "clock_ns": str(time.monotonic_ns()),
                                 "current": current, "original": checked})

    camera = Screencast(page, args.out / "frames")
    camera.start()
    try:
        note("1. Follow, synchronized original and 3D")
        page.wait_for_timeout(1900)
        start, end, side = select_sync_side(page)
        if side["geometry_id"] != first["geometry_id"] or side["eye"] == first["eye"]:
            raise ValueError("Side view did not draw the first geometry from a different eye")
        result["side_switch_wall_ms"] = (end - start) / 1e6
        note("2. Side, render from a new eye")
        page.wait_for_timeout(2000)
        page.locator("#play").evaluate("(button) => button.click()")
        wait_until(page, """() => {
            const replay = window.diySyncReplay.inspect();
            return replay.current.index >= 1 && replay.current.original_decoded;
        }""", timeout=25)
        if sync_state(page)["playing"]:
            page.locator("#play").evaluate("(button) => button.click()")
        wait_until(page, "() => !window.diySyncReplay.inspect().playing", timeout=10)
        selected = sync_state(page)["current"]["index"]
        note("3. Paused after advancing original exposures")
        page.wait_for_timeout(1900)
        if sync_state(page)["current"]["index"] != selected:
            raise ValueError("The paused replay advanced without input")
        page.locator("#timeline").evaluate("""slider => {
            slider.value = 0; slider.dispatchEvent(new Event('input'));
        }""")
        wait_until(page, """() => {
            const replay = window.diySyncReplay.inspect();
            return !replay.playing && replay.current.index === 0 && replay.current.original_decoded;
        }""", timeout=25)
        note("4. Historical jump, first exposure while paused")
        page.wait_for_timeout(2300)
        ended = time.monotonic_ns()
    finally:
        camera.stop()
    return camera, ended


def record(args, result):
    case = args.matrix / args.case
    receipt = read_json(case / "result.json")
    if receipt["status"] != "passed":
        raise ValueError("Choose a passing previously built case")
    rows = read_json(case / "d/web/index.json")["snapshots"]
    scene = read_json(case / "catalog.json")["scenes"][0]
    if len(rows) < 2:
        raise ValueError("Video needs two or more cached historical snapshots")
    with viewer_service(case, args.matrix, result, log_name=str(args.out / "server.log")) as origin:
        with sync_playwright() as api:
            browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)
            attach(page, result, origin)
            if args.mode == "sync":
                page.goto(origin + "sync?dpr=0.55", wait_until="domcontentloaded", timeout=25000)
                camera, ended = record_sync(page, args, case, receipt, scene, result)
            else:
                page.goto(origin + "?dpr=0.55", wait_until="domcontentloaded", timeout=25000)
                camera, ended = record_observer(page, args, case, receipt, scene, rows, result)
    if result["external_requests"] or result["request_failures"] or result["errors"]:
        raise ValueError("Browser recorded page, resource or external errors during screencast")
    target = args.out / "operation.mp4"
    camera.encode(args.ffmpeg, target, ended, args.out / "ffmpeg.log")
    probe = subprocess.check_output([args.ffprobe, "-v", "error", "-show_streams", "-show_format",
                                    "-of", "json", str(target)], text=True)
    media = json.loads(probe)
    stream, = media["streams"]
    if stream["codec_name"] != "h264" or float(media["format"]["duration"]) < 5 or stream["pix_fmt"] != "yuv420p":
        raise ValueError("Rendered MP4 failed format validation")
    result.update(status="passed", video_sha256=digest(target), source_status=receipt["input"]["source"],
                  frames_captured=len(camera.frames), duration_s=media["format"]["duration"],
                  codec=stream["codec_name"], size=[stream["width"], stream["height"]],
                  fps=stream["avg_frame_rate"], frames_encoded=int(stream["nb_frames"]))


def record_observer(page, args, case, receipt, scene, rows, result):
    first_geometry(page, rows[0]["snapshot_id"], scene["snapshots"][0]["observed"]["ns"])
    camera = Screencast(page, args.out / "frames")
    camera.start()
    try:
        verify_pair(page, case, scene, rows, 0, "1. Follow · verified original and reconstruction", receipt, result)
        page.wait_for_timeout(1800)
        previous = snapshot(page)
        switch_side(page, previous)
        verify_pair(page, case, scene, rows, 0, "2. Side · new view of the same observed snapshot", receipt, result)
        page.wait_for_timeout(1700)
        overlay(page, None)
        page.locator("#play").evaluate("(button) => button.click()")
        wait_until(page, """() => document.querySelector('#play').getAttribute('aria-pressed') === 'true'""", timeout=10)
        wait_until(page, """id => {
            const state = window.diyObserver.inspect();
            return state.status === 'ready' && state.current && state.current !== id;
        }""", arg=rows[0]["snapshot_id"], timeout=35)
        page.locator("#play").evaluate("(button) => button.click()")
        wait_until(page, """() => document.querySelector('#play').getAttribute('aria-pressed') === 'false'""", timeout=10)
        active = snapshot(page)["current"]
        selected = next(i for i, item in enumerate(rows) if item["snapshot_id"] == active)
        verify_pair(page, case, scene, rows, selected, "3. Pause after replay advances", receipt, result)
        page.wait_for_timeout(1750)
        if snapshot(page)["current"] != active:
            raise ValueError("E paused playhead moved")
        overlay(page, None)
        page.locator("#timeline").evaluate("""slider => {
            slider.value = 0; slider.dispatchEvent(new Event('input'));
        }""")
        verify_pair(page, case, scene, rows, 0, "4. Paused history · back to the first source exposure", receipt, result)
        page.wait_for_timeout(2200)
        ended = time.monotonic_ns()
    finally:
        camera.stop()
    return camera, ended


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--case", default="30s-01")
    parser.add_argument("--mode", choices=("observer", "sync"), default="observer")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    if not re.fullmatch(r"(?:[0-9]+s|[a-z][a-z0-9-]*)-[0-9]+", args.case):
        parser.error("--case must be a benchmark case name like 30s-01 or redwood-01")
    args.matrix = args.matrix.resolve()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"status": "failed", "error": None, "events": [], "stages": {}, "external_requests": [],
              "request_failures": [], "errors": [], "separate_from_benchmark": True}
    try:
        record(args, report)
    except Exception as exc:
        report["error"] = str(exc)
    write_json(args.out / "video.json", report)
    print(json.dumps({k: report[k] for k in ("status", "error")}))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
