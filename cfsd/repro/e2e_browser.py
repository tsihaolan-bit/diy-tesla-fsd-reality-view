"""Use the pinned E viewer to time a finished software-rendered camera switch."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import sync_playwright

from .__main__ import read_json, write_json
from .offline import digest, safe_path
from .offline_browser import CHROMIUM_ARGS, attach, wait_until

CLOCK = "same host time.monotonic_ns"


def snapshot(page):
    return page.evaluate("window.diyObserver.inspect()")


def finish_frame(page):
    page.evaluate("""() => {
        const canvas = document.querySelector('#renderers iframe.active')?.contentDocument.querySelector('canvas');
        const gl = canvas?.getContext('webgl2');
        if (!gl || gl.isContextLost()) throw new Error('Missing active WebGL2 context');
        gl.finish();
    }""")


def first_geometry(page, expected, observed):
    wait_until(page, """id => {
        const info = window.diyObserver?.inspect();
        return info?.current === id && info.status === 'ready' && info.renderer?.frames > 0
            && info.renderer.activeSplats > 0 && info.renderer.staticSplats > 0;
    }""", arg=expected, timeout=45)
    data = snapshot(page)
    if "SwiftShader" not in (data["renderer"]["renderer"] or ""):
        raise ValueError("Expected Chromium SwiftShader software WebGL2")
    if observed not in page.locator("#observed").text_content():
        raise ValueError(f"E's visible cutoff disagrees with D: {observed}")
    finish_frame(page)
    return data


def switch_side(page, previous):
    start = time.monotonic_ns()
    page.locator('[data-camera="side"]').evaluate("(button) => button.click()")
    old = previous["renderer"]
    deadline = time.monotonic() + 40
    last = None
    while time.monotonic() < deadline:
        candidate = snapshot(page)
        d = candidate["renderer"]
        eye = d["eye"]
        if (candidate["current"] == previous["current"] and d["camera"] == "side"
                and d["frames"] >= old["frames"] + 2 and last == eye and eye != old["eye"]):
            finish_frame(page)
            return start, time.monotonic_ns(), candidate
        last = eye
        time.sleep(.15)
    raise TimeoutError("E side preset did not render a stable new camera pose in 40 s")


def verify_original(page, case, snapshot_row, source):
    rig_dir = case / "rig"
    picture = next((x for x in source["originals"] if x.get("available") and x["direction"] == "front"), None)
    if picture is None:
        picture = next(x for x in source["originals"] if x.get("available"))
    actual = next(c for c in snapshot_row["cameras"] if c["camera_id"] == picture["camera_id"])
    if actual["frame_id"] != picture["frame_id"] or actual["captured"]["ns"] != picture["timestamp_ns"]:
        raise ValueError("E original camera ID or timestamp differs from D")
    b = read_json(rig_dir / "snapshot.json")
    f = next(f for f in b["frames"] if f["frame_id"] == picture["frame_id"])
    rig = read_json(rig_dir / "rig.json")
    image = safe_path(rig_dir, rig["frames"][f["camera_id"]][f["rig_index"]][1])
    if (f["camera_id"] != picture["camera_id"] or f["timestamp_ns"] != picture["timestamp_ns"]
            or digest(image) != picture["sha256"]):
        raise ValueError("B original image and D do not match")

    page.locator('[data-mode="original"]').evaluate("(button) => button.click()")
    page.locator("#original-camera").select_option(picture["camera_id"])
    wait_until(page, """config => {
        const info = window.diyObserver.inspect();
        const i = document.querySelector('#media-view img');
        return info.original === config.camera && i?.naturalWidth > 0
            && new URL(i.src).pathname === config.url;
    }""", arg={"camera": picture["camera_id"], "url": actual["media"]["url"]}, timeout=20)
    notice = page.locator("#camera-notice").text_content()
    if picture["frame_id"] not in notice or picture["timestamp_ns"] not in notice:
        raise ValueError("E visible original label does not identify the selected exposure")
    pixels = page.locator("#media-view img").evaluate("""image => {
        const canvas = document.createElement('canvas');
        canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(image, 0, 0);
        return [...ctx.getImageData(0, 0, canvas.width, canvas.height).data];
    }""")
    with Image.open(image) as pic:
        if bytes(pixels) != pic.convert("RGBA").tobytes():
            raise ValueError("E displayed image pixels differ from B")
    return {
        "camera_id": f["camera_id"], "frame_id": f["frame_id"], "exposure_ns": f["timestamp_ns"],
        "clock_domain": b["observation_clock_domain"], "rgb_sha256": picture["sha256"],
        "display_rgba_sha256": hashlib.sha256(bytes(pixels)).hexdigest(), "label": notice,
    }


def run(args, result, save):
    origin = args.origin.rstrip("/") + "/"
    if urlsplit(origin).hostname != "127.0.0.1":
        raise ValueError("E benchmark must use a loopback IPv4 endpoint")
    viewer = read_json(args.case / "catalog.json")["scenes"][0]
    item = read_json(args.case / "d/web/index.json")["snapshots"][0]
    source = read_json(args.case / "d/build" / item["path"] / "source.json")
    row = viewer["snapshots"][0]
    if not (viewer["scene_id"] == source["scene_id"] and item["snapshot_id"] == row["snapshot_id"]
            and row["observed"]["ns"] == source["observed_until_ns"]
            and row["observed"]["clock_domain"] == source["clock_domain"]):
        raise ValueError("E catalog and D first snapshot identity differ")
    result["chrome_start_ns"] = str(time.monotonic_ns())
    save()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
        result["chromium"] = browser.version
        page = browser.new_page(viewport={"width": args.viewport[0], "height": args.viewport[1]}, device_scale_factor=1)
        attach(page, result, origin)
        result["navigate_ns"] = str(time.monotonic_ns())
        save()
        page.goto(origin + f"?dpr={args.dpr}", wait_until="domcontentloaded", timeout=25000)
        result["document_ns"] = str(time.monotonic_ns())
        save()
        initial = first_geometry(page, item["snapshot_id"], row["observed"]["ns"])
        result["first_frame_ns"] = str(time.monotonic_ns())
        result["geometry"] = initial["renderer"]
        result["canvas_px"] = page.evaluate("""() => {
            const c = document.querySelector('#renderers iframe.active').contentDocument.querySelector('canvas');
            return [c.width, c.height];
        }""")
        save()
        start, end, side = switch_side(page, initial)
        result.update(switch_start_ns=str(start), switch_presented_ns=str(end), side=side["renderer"])
        save()
        result["original"] = verify_original(page, args.case, row, source)
        if result["external_requests"] or result["request_failures"] or result["errors"]:
            raise ValueError("E recorded page errors, failed resources or external requests")
    result["status"] = "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--viewport", type=int, nargs=2, default=[800, 560])
    parser.add_argument("--dpr", type=float, default=.55)
    parser.add_argument("--mode", choices=("observer", "sync"), default="observer")
    args = parser.parse_args()
    report = {"status": "incomplete", "error": None, "clock": CLOCK, "viewport_px": args.viewport, "dpr": args.dpr,
              "external_requests": [], "request_failures": [], "errors": []}

    def save():
        write_json(args.out, report)

    try:
        if args.mode == "sync":
            from .e2e_sync import run_sync

            run_sync(args, report, save)
        else:
            run(args, report, save)
    except Exception as exc:
        report.update(status="failed", error=str(exc))
    save()
    print(json.dumps({"status": report["status"], "error": report["error"]}))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
