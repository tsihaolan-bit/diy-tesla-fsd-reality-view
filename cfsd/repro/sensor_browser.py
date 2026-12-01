"""Verify B/D/E snapshot identity and actual rendered camera pixels in Chromium."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import sync_playwright

from .__main__ import count_spz, write_json
from .browser import screenshot
from .offline_browser import CHROMIUM_ARGS, attach, elapsed, wait_until
from .sensor_replay import verify_sensor


def inspect_snapshot(page, row, index, root, out, result, persist):
    start = time.monotonic()
    check = {"snapshot_id": row["snapshot_id"], "cutoff_ns": row["cutoff_ns"],
             "index": index, "step": "geometry", "cameras": []}
    result["snapshots"].append(check)
    persist()
    page.locator('[data-mode="geometry"]').evaluate("(button) => button.click()")
    page.locator("#timeline").evaluate("""(slider, i) => {
        slider.value = i; slider.dispatchEvent(new Event('input'));
    }""", index)
    wait_until(page, """snapshot => {
        const s = window.diyObserver?.inspect();
        return s?.current === snapshot && s.status === 'ready' && s.renderer?.frames > 0;
    }""", arg=row["snapshot_id"], timeout=40)
    actual = page.evaluate("window.diyObserver.inspect()")
    expected = count_spz(root / "d/web" / row["path"] / "static.spz")
    observed = page.locator("#observed").text_content()
    if (actual["renderer"]["staticSplats"] != expected or actual["scope"] != "cutoff"
            or row["observed_ns"] not in observed or row["clock_domain"] not in observed):
        raise ValueError(f"E geometry identity or observation clocks disagree: {row['snapshot_id']}")
    check.update(geometry_ms=elapsed(start), observed_label=observed, renderer=actual["renderer"])
    screenshot(page, out, f"{index:03d}-geometry.png", result)
    check["step"] = "camera_pixels"
    persist()
    page.locator('[data-mode="original"]').evaluate("(button) => button.click()")
    available = page.locator("#original-camera option").evaluate_all("(options) => options.map(option => option.value)")
    if set(available) != {photo["camera_id"] for photo in row["photos"]}:
        raise ValueError(f"E browser camera availability differs from D: {available}")
    check["camera_notice"] = page.locator("#camera-notice").text_content()
    for photo in row["photos"]:
        camera = photo["camera_id"]
        page.locator("#original-camera").select_option(camera)
        wait_until(page, """p => {
            const i = document.querySelector('#media-view img');
            const s = window.diyObserver.inspect();
            return s.original === p.camera_id && i?.naturalWidth > 0 && new URL(i.src).pathname === p.e_url;
        }""", arg=photo, timeout=25)
        pixels = page.locator("#media-view img").evaluate("""(image) => {
            const canvas = document.createElement('canvas');
            canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(image, 0, 0);
            return [...ctx.getImageData(0, 0, canvas.width, canvas.height).data];
        }""")
        with Image.open(root / "rig" / photo["b_rgb"]) as source:
            expected_pixels = source.convert("RGBA").tobytes()
        if bytes(pixels) != expected_pixels:
            raise ValueError(f"E displayed pixels differ from B's image: {photo['frame_id']}")
        check["cameras"].append({**photo, "browser_rgba_sha256": hashlib.sha256(expected_pixels).hexdigest()})
    screenshot(page, out, f"{index:03d}-original.png", result)
    check["step"] = "verified"
    persist()


def run(args, result, persist):
    receipt = verify_sensor(args.root)
    origin = args.origin.rstrip("/") + "/"
    if urlsplit(origin).hostname != "127.0.0.1":
        raise ValueError("Use a loopback IPv4 origin")
    result.update(peers=receipt["peers"], a_sha=receipt["a_sha"],
                  actual_input_sha256sums=receipt["actual_input_sha256sums"])
    indices = set(receipt["browser_selection"])
    # Include the real dropout snapshot if present.
    gap = next((i for i, row in enumerate(receipt["snapshots"])
                if {p["camera_id"] for p in row["photos"]} == {"left"}), None)
    if gap is not None:
        indices.add(gap)
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
        result["chromium"] = browser.version
        page = browser.new_page(viewport={"width": 940, "height": 640}, device_scale_factor=1)
        attach(page, result, origin)
        page.goto(origin + "?dpr=0.55", wait_until="domcontentloaded", timeout=20000)
        wait_until(page, "() => window.diyObserver?.inspect().status === 'ready'", timeout=45)
        for i in sorted(indices):
            inspect_snapshot(page, receipt["snapshots"][i], i, args.root, args.out, result, persist)
        if result["external_requests"] or result["request_failures"] or result["errors"]:
            raise ValueError("E browser recorded failed or external requests")
    result["status"] = "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result = {"status": "incomplete", "error": None, "external_requests": [], "request_failures": [],
              "errors": [], "screenshots": {}, "snapshots": []}

    def persist():
        write_json(args.out / "browser_result.json", result)

    try:
        run(args, result, persist)
    except Exception as exc:
        result.update(status="failed", error=str(exc))
    persist()
    print(json.dumps({"status": result["status"], "error": result["error"], "out": str(args.out)}))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
