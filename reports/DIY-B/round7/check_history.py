"""Seek a published historical snapshot and resume live on the same offline viewer."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(origin, trial):
    d_events = [json.loads(line) for line in (trial / "d.jsonl").read_text().splitlines()]
    expected = {event["d"]["snapshot"]["snapshot_id"]: event["d"]
                for event in d_events if event["d"]["snapshot"] is not None}
    exports = {event["snapshot"]["path"]: _hash(
               trial / "d/versions" / f"{event['sequence']:05d}" /
               "web" / event["snapshot"]["path"] / "static.spz") for event in expected.values()}

    def live():
        return page.evaluate("async () => await (await fetch('/live.json')).json()")

    def drawn(snapshot, after=0):
        return page.wait_for_function("""({snapshot, after}) => window.diySyncReplay?.events().find(
            e => e.type === 'view_drawn' && e.geometry_id === snapshot &&
            e.elapsed_ms >= after && e.changed_pixels > 0)""", arg={"snapshot": snapshot, "after": after},
            timeout=60000).json_value()

    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path="/usr/bin/chromium",
                                      args=["--use-gl=angle", "--use-angle=swiftshader",
                                            "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 800, "height": 560})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(urljoin(origin, "/sync?live=1&dpr=.25"), wait_until="domcontentloaded")
        started = live()
        assert started["sequence"] == d_events[-1]["d"]["sequence"]
        scene = started["scene"]
        final_id = started["final_snapshot_id"]
        assert final_id == d_events[-1]["d"]["snapshot"]["snapshot_id"]
        assert {row["snapshot_id"] for row in scene["snapshots"]} == set(expected)
        middle = scene["snapshots"][len(scene["snapshots"]) // 2]
        mid_id = middle["snapshot_id"]
        drawn(final_id)
        tick_idx = next(i for i, row in enumerate(scene["sensor_replay"]["ticks"]) if row["geometry_id"] == mid_id)
        frame_id = scene["sensor_replay"]["ticks"][tick_idx]["originals"][scene["primary_camera_id"]]
        page.locator("#live-mode").click()
        after = page.evaluate("performance.now()")
        page.locator("#timeline").evaluate("""(element, index) => {
          element.value = String(index); element.dispatchEvent(new Event('input', {bubbles: true}));
        }""", tick_idx)
        history = drawn(mid_id, after)
        state = page.evaluate("window.diySyncReplay.inspect().current")
        assert state["frame_id"] == frame_id and state["original_decoded"] and state["geometry_id"] == mid_id
        assert history["frame_id"] == frame_id and history["rendered_snapshot_id"] == mid_id
        assert not page.evaluate("window.diySyncReplay.liveStatus().realtime")
        assert live()["final_snapshot_id"] == final_id
        after = page.evaluate("performance.now()")
        page.locator("#live-mode").click()
        resumed = drawn(final_id, after)
        assert resumed["rendered_snapshot_id"] == final_id
        assert not errors
    for name, digest in exports.items():
        assert _hash(trial / "d/web" / name / "static.spz") == digest
    return {"historical_frame": frame_id, "historical_snapshot": mid_id, "history_pixels": history["changed_pixels"],
            "resumed_frame": resumed["frame_id"], "final_snapshot": final_id, "resumed_pixels": resumed["changed_pixels"],
            "unchanged_spz": exports, "page_errors": errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("trial", type=Path)
    print(json.dumps(check(**vars(parser.parse_args())), indent=2))
