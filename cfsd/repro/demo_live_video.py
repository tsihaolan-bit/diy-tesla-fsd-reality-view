"""Record the native live waiting, growth and history states in a separate run."""

import json
import subprocess
import time
from contextlib import contextmanager

from .__main__ import write_json
from .closed_replay import select_archived_side
from .e2e import delta
from .e2e_sync import rig_frames, select_paired_tick, sync_state, verify_sync_original
from .e2e_video import Screencast
from .offline import digest
from .offline_browser import wait_until


def verify_history(page, case, report, history_after_input):
    final = report["final_valid_pixels"]["geometry_id"]
    page.wait_for_timeout(1600)
    scene = page.evaluate("async () => (await (await fetch('/live.json')).json()).scene")
    paused = None
    if history_after_input:
        page.locator("#live-mode").evaluate("button => button.click()")
        wait_until(page, "() => !window.diySyncReplay.liveStatus().realtime", timeout=10)
        paused = time.monotonic_ns()
    current = select_paired_tick(page, scene, latest=False)
    frames, rig = rig_frames(case)
    historical = verify_sync_original(page, case, current, scene, frames, rig)
    if history_after_input:
        page.locator('[data-view="follow"]').evaluate("button => button.click()")
        wait_until(page, """identity => {
            const current = window.diySyncReplay.inspect().current;
            return current?.geometry_id === identity && current.view === 'follow' && current.geometry_active;
        }""", arg=current["geometry_id"], timeout=25)
        follow = page.evaluate("""identity => window.diySyncReplay.events().find(event =>
            event.type === 'view_drawn' && event.geometry_id === identity && event.view === 'follow' &&
            event.rendered_snapshot_id === identity && event.changed_pixels > 0)
        """, current["geometry_id"])
        if not follow:
            raise ValueError("No confirmed historical follow pixels to compare with side view")
        pressed = time.monotonic_ns()
        side = select_archived_side(page, current["geometry_id"], follow["eye"])
        seen = time.monotonic_ns()
    page.wait_for_timeout(1700)
    if sync_state(page)["current"]["index"] != current["index"]:
        raise ValueError("Viewer advanced while held at a historical time")
    if history_after_input:
        before_resume = page.evaluate("window.diySyncReplay.events().length")
    page.locator("#live-mode").evaluate("(button) => button.click()")
    resumed = time.monotonic_ns()
    wait_until(page, """identity => window.diySyncReplay.liveStatus().realtime &&
        window.diySyncReplay.inspect().current?.geometry_id === identity""", arg=final, timeout=25)
    if history_after_input:
        wait_until(page, """p => window.diySyncReplay.events().slice(p.before).some(event =>
            event.type === 'view_drawn' && event.rendered_snapshot_id === p.final && event.changed_pixels > 0)
        """, arg={"before": before_resume, "final": final}, timeout=35)
        resumed_visible = time.monotonic_ns()
    page.wait_for_timeout(1900)
    if history_after_input:
        origin = report.get("sender_origin_ns", report["offline_start_ns"])
        report["history_operation"] = {
            "phase": "after_input", "pause_since_source_origin_ms": delta(origin, paused),
            "press_since_source_origin_ms": delta(origin, pressed), "draw_since_source_origin_ms": delta(origin, seen),
            "resume_since_source_origin_ms": delta(origin, resumed), "switch_ms": side["elapsed_ms"],
            "resume_visible_since_source_origin_ms": delta(origin, resumed_visible),
            "side": side, "held_rgb_frame_id": historical["frame_id"], "returned_snapshot_id": final,
        }
    return historical


@contextmanager
def record_live(page, case, report, *, history_after_input=False):
    out = case / "video"
    out.mkdir()
    result = {"separate_from_benchmark": True, "status": "failed", "error": None}
    camera = Screencast(page, out / "frames", every_nth_frame=2)
    camera.start()
    try:
        try:
            yield
            result["verified_history"] = verify_history(page, case, report, history_after_input)
            result["milestones"] = {key: report[key] for key in (
                "wait_screen_seen_ns", "first_valid_pixels", "final_valid_pixels", "camera_switch",
            )}
            ended = time.monotonic_ns()
        finally:
            camera.stop()
        target = out / "operation.mp4"
        camera.encode("ffmpeg", target, ended, out / "ffmpeg.log")
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(target),
        ], text=True))
        stream, = probe["streams"]
        if stream["codec_name"] != "h264" or stream["pix_fmt"] != "yuv420p":
            raise ValueError("Live operation video is not the expected H.264 format")
        if "latency" in report:
            result["source_start_video_ms"] = (int(report["latency"]["sender_origin_ns"])
                                               - int(camera.frames[0]["monotonic_ns"])) / 1e6
            result["history_operation"] = report["history_operation"]
        result.update(status="passed", video_sha256=digest(target), frames_captured=len(camera.frames),
                      codec=stream["codec_name"], size=[stream["width"], stream["height"]],
                      fps=stream["avg_frame_rate"], duration_s=probe["format"]["duration"])
    except Exception as exc:
        result["error"] = str(exc)
        raise
    finally:
        write_json(out / "video.json", result)
