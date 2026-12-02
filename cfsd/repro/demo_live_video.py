"""Record the native live waiting, growth and history states in a separate run."""

import json
import subprocess
import time
from contextlib import contextmanager

from .__main__ import write_json
from .e2e_sync import rig_frames, sync_state, verify_sync_original
from .e2e_video import Screencast
from .offline import digest
from .offline_browser import wait_until


def verify_history(page, case, report):
    final = report["final_valid_pixels"]["geometry_id"]
    first = report["first_valid_pixels"]["geometry_id"]
    page.wait_for_timeout(1600)
    page.locator("#timeline").evaluate("""slider => {
      slider.value = 0; slider.dispatchEvent(new Event('input'));
    }""")
    wait_until(page, """identity => {
      const replay = window.diySyncReplay.inspect();
      return !window.diySyncReplay.liveStatus().realtime && replay.current?.index === 0 &&
             replay.current.geometry_id === identity && replay.current.original_decoded &&
             replay.current.geometry_active;
    }""", arg=first, timeout=25)
    scene = page.evaluate("async () => (await (await fetch('/live.json')).json()).scene")
    frames, rig = rig_frames(case)
    historical = verify_sync_original(page, case, sync_state(page)["current"], scene, frames, rig)
    page.wait_for_timeout(1700)
    if sync_state(page)["current"]["index"] != 0:
        raise ValueError("Viewer advanced while held at a historical time")
    page.locator("#live-mode").evaluate("(button) => button.click()")
    wait_until(page, """identity => window.diySyncReplay.liveStatus().realtime &&
        window.diySyncReplay.inspect().current?.geometry_id === identity""", arg=final, timeout=25)
    page.wait_for_timeout(1900)
    return historical


@contextmanager
def record_live(page, case, report):
    out = case / "video"
    out.mkdir()
    result = {"separate_from_benchmark": True, "status": "failed", "error": None}
    camera = Screencast(page, out / "frames")
    camera.start()
    try:
        try:
            yield
            result["verified_history"] = verify_history(page, case, report)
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
