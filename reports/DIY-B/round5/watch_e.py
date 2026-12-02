"""Capture real E paint events and bind the browser clock to the same host as B."""

import argparse
import hashlib
import json
from pathlib import Path
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from cfsd.repro.e2e_sync import select_sync_side, sync_event, sync_state
from cfsd.repro.offline_browser import CHROMIUM_ARGS, attach, wait_until


def midpoint_anchor(page):
    anchors = []
    for _ in range(15):
        before = time.monotonic_ns()
        now = round(page.evaluate("performance.now()") * 1e6)
        after = time.monotonic_ns()
        anchors.append((after - before, before + (after - before) // 2 - now))
    rtt, zero = min(anchors)
    return {"rtt_ns": rtt, "browser_zero_host_monotonic_ns": str(zero)}


def run(origin, feed, output, cutoff):
    origin = origin.rstrip("/") + "/"
    result = {"external_requests": [], "errors": [], "request_failures": []}
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path="/usr/bin/chromium", args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 800, "height": 560})
        attach(page, result, origin)
        page.goto(origin + "sync?live=1&dpr=.35", wait_until="domcontentloaded")
        wait_until(page, "() => Boolean(window.diySyncReplay?.liveStatus().live)", timeout=15)
        anchor = midpoint_anchor(page)
        assert not feed.exists()
        (output / "browser-ready").touch()
        first = sync_event(page, "geometry_first_paint", timeout=50)
        wait_until(page, """cut => window.diySyncReplay?.events().some(e =>
            e.type === "view_drawn" && e.geometry_cutoff_ns === cut)""", arg=cutoff, timeout=90)
        begin, end, side = select_sync_side(page)
        last = sync_event(page, "final_snapshot_interaction_ready", timeout=20)
        after = midpoint_anchor(page)
        state = sync_state(page)["current"]
        assert state["geometry_cutoff_ns"] == cutoff and state["original_decoded"]
        receipts = [json.loads(line) for line in (feed / "receipts.jsonl").read_text().splitlines()]
        chunk = (feed / receipts[-1]["path"]).parent
        frame, = json.loads((chunk / "capture.json").read_bytes())["frames"]
        assert state["frame_id"] == frame["frame_id"] and state["captured_at_ns"] == frame["timestamp_ns"]
        with Image.open(chunk / frame["rgb_path"]) as image:
            expected = hashlib.sha256(image.convert("RGBA").tobytes()).hexdigest()
        actual = page.locator("#original img").evaluate("""async image => {
            const canvas = document.createElement("canvas");
            canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(image, 0, 0);
            const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
            const hash = await crypto.subtle.digest("SHA-256", pixels);
            return [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, '0')).join('');
        }""")
        assert expected == actual, "Browser RGB differs from the arriving sensor asset"
        assert not any(result[key] for key in ("external_requests", "errors", "request_failures"))
        result.update(status="passed", chromium=browser.version, anchor_before=anchor, anchor_after=after,
                      first=first, final=last, side=side, state=state, side_probe_host_ms=(end-begin)/1e6,
                      display_rgba_sha256=actual, events=page.evaluate("window.diySyncReplay.events()"))
        (output / "browser.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("feed", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("cutoff")
    run(**vars(parser.parse_args()))
