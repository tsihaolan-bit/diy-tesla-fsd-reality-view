"""Check E's live first paint, final historical RGB and final view switch with A."""

import argparse
import hashlib
import json
from pathlib import Path
import time

from PIL import Image
from playwright.sync_api import sync_playwright
from cfsd.repro.e2e_sync import select_sync_side, sync_event, sync_state
from cfsd.repro.offline_browser import CHROMIUM_ARGS, attach, wait_until


def run(origin, feed, ready, output, final_cutoff):
    origin = origin.rstrip("/") + "/"
    result = {"external_requests": [], "errors": [], "request_failures": []}
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path="/usr/bin/chromium", args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 800, "height": 560})
        attach(page, result, origin)
        page.goto(origin + "sync?live=1&dpr=.35", wait_until="domcontentloaded")
        wait_until(page, "() => Boolean(window.diySyncReplay?.liveStatus().live)", timeout=15)
        assert not feed.exists()
        ready.touch()
        first = sync_event(page, "geometry_first_paint", timeout=50)
        first_monotonic = time.monotonic_ns()
        wait_until(page, """cut => window.diySyncReplay?.events().some(e =>
            e.type === "view_drawn" && e.geometry_cutoff_ns === cut)""", arg=final_cutoff, timeout=60)
        receipts = [json.loads(line) for line in (feed / "receipts.jsonl").read_text().splitlines()]
        chunk_directory = (feed / receipts[-1]["path"]).parent
        source = json.loads((chunk_directory / "capture.json").read_bytes())
        frame = next(row for row in source["frames"] if row["timestamp_ns"] == final_cutoff)
        page.locator("#camera").select_option(frame["camera_id"])
        wait_until(page, """id => window.diySyncReplay.inspect().current?.frame_id === id
            && window.diySyncReplay.inspect().current.original_decoded""", arg=frame["frame_id"], timeout=15)
        begin, end, side = select_sync_side(page)
        final = sync_event(page, "final_snapshot_interaction_ready", timeout=30)
        state = sync_state(page)["current"]
        assert state["captured_at_ns"] == final_cutoff
        assert state["frame_id"] == frame["frame_id"]
        local = chunk_directory / frame["rgb_path"]
        with Image.open(local) as image:
            pixels = image.convert("RGBA").tobytes()
        shown = page.evaluate("""() => {
          const img = document.querySelector('#original img');
          if (!img) return null;
          const canvas = document.createElement("canvas");
          canvas.width=img.naturalWidth; canvas.height=img.naturalHeight;
          const ctx=canvas.getContext("2d"); ctx.drawImage(img,0,0);
          return [...ctx.getImageData(0,0,canvas.width,canvas.height).data];
        }""")
        assert shown is not None and bytes(shown) == pixels
        events = page.evaluate("window.diySyncReplay.events()")
        start = int(json.loads((feed / "feed.json").read_bytes())["replay_start_monotonic_ns"])
        result.update(status="passed", chromium=browser.version, first=first, final=final, side=side,
                      first_paint_probe_ms=(first_monotonic-start)/1e6, switch_probe_ms=(end-begin)/1e6,
                      end_to_end_probe_ms=(end-start)/1e6, final_state=state,
                      rgba_sha256=hashlib.sha256(pixels).hexdigest(),
                      source_rgb_sha256=hashlib.sha256(local.read_bytes()).hexdigest(), events=events)
        assert not any(result[key] for key in ("external_requests", "errors", "request_failures"))
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("feed", type=Path)
    parser.add_argument("ready", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("final_cutoff")
    run(**vars(parser.parse_args()))
