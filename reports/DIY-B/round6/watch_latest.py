"""Measure a live E session that catches up automatically, with no input gestures."""

import argparse
import hashlib
import json
from pathlib import Path
import time

from PIL import Image
from playwright.sync_api import sync_playwright
from cfsd.repro.e2e_sync import sync_event, sync_state
from cfsd.repro.offline_browser import CHROMIUM_ARGS, attach, wait_until


def anchor(page):
    samples = []
    for _ in range(13):
        lo = time.monotonic_ns()
        browser_ns = round(page.evaluate("performance.now()") * 1e6)
        hi = time.monotonic_ns()
        samples.append((hi - lo, (lo + hi) // 2 - browser_ns))
    rtt, zero = min(samples)
    return {"host_monotonic_ns_at_browser_zero": str(zero), "rtt_ns": rtt}


def run(origin, trial, final_cutoff, quiet=False):
    origin = origin.rstrip("/") + "/"
    feed = trial / "feed"
    report = {"external_requests": [], "request_failures": [], "errors": [], "status": "failed",
              "interactions": 0, "expected_final_cutoff_ns": final_cutoff, "quiet": quiet}
    try:
        with sync_playwright() as api:
            browser = api.chromium.launch(executable_path="/usr/bin/chromium", args=CHROMIUM_ARGS)
            page = browser.new_page(viewport={"width": 800, "height": 560})
            attach(page, report, origin)
            page.goto(origin + f"sync?live=1&dpr=.35&quiet={int(quiet)}", wait_until="domcontentloaded")
            try:
                wait_until(page, "() => Boolean(window.diySyncReplay?.liveStatus().live)", timeout=15)
                report["before_anchor"] = anchor(page)
                assert not feed.exists()
                (trial / "browser-ready").touch()
                report["first_paint"] = sync_event(page, "geometry_first_paint", timeout=60)
                wait_until(page, """cutoff => {
                    const state = window.diySyncReplay.inspect().current;
                    return state?.geometry_cutoff_ns === cutoff && state.original_decoded &&
                        window.diySyncReplay.liveStatus().realtime &&
                        window.diySyncReplay.events().some(e => e.type === "view_drawn" &&
                            e.geometry_cutoff_ns === cutoff && e.changed_pixels > 0);
                }""", arg=final_cutoff, timeout=95)
                report["after_anchor"] = anchor(page)
                report["state"] = sync_state(page)["current"]
                report["latest"] = page.evaluate("window.diySyncReplay.liveStatus()")
                report["events"] = page.evaluate("window.diySyncReplay.events()")
                report["final_paint"] = next(row for row in report["events"] if row["type"] == "view_drawn"
                                             and row["geometry_cutoff_ns"] == final_cutoff)
                receipts = [json.loads(line) for line in (feed / "receipts.jsonl").read_text().splitlines()]
                folder = (feed / receipts[-1]["path"]).parent
                frame = json.loads((folder / "capture.json").read_bytes())["frames"][0]
                state = report["state"]
                assert frame["frame_id"] == state["frame_id"] and frame["timestamp_ns"] == state["captured_at_ns"]
                with Image.open(folder / frame["rgb_path"]) as observed:
                    expected = hashlib.sha256(observed.convert("RGBA").tobytes()).hexdigest()
                actual = page.locator("#original img").evaluate("""async im => {
                    const canvas = document.createElement("canvas");
                    canvas.width = im.naturalWidth; canvas.height = im.naturalHeight;
                    const ctx = canvas.getContext("2d");
                    ctx.drawImage(im, 0, 0);
                    const rgba = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
                    const digest = await crypto.subtle.digest("SHA-256", rgba);
                    return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('');
                }""")
                assert actual == expected
                assert not any(report[key] for key in ("external_requests", "request_failures", "errors"))
                report.update(status="passed", rgba_sha256=actual, chromium=browser.version)
            finally:
                if page.evaluate("Boolean(window.diySyncReplay)"):
                    report.setdefault("events", page.evaluate("window.diySyncReplay.events()"))
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        (trial / "browser.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("trial", type=Path)
    parser.add_argument("final_cutoff")
    parser.add_argument("--quiet", action="store_true")
    run(**vars(parser.parse_args()))
