"""Record actual Pittsburgh playback in the author's unmodified Viewer."""

import argparse
import hashlib
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from playwright.sync_api import sync_playwright

from .__main__ import REPO, write_json
from .e2e_video import Screencast, VIEWPORT
from .offline import digest
from .offline_browser import wait_until


STATE = """() => {
    const d = window.__fsd, canvas = document.getElementById('gl');
    const gl = canvas.getContext('webgl2'), debug = gl.getExtension('WEBGL_debug_renderer_info');
    const ui = id => document.getElementById(id);
    return {seconds:d.t, frames:d.frames, points:d.nStatic, active:d.spark.activeSplats, lite:d.lite,
      renderer:debug && gl.getParameter(debug.UNMASKED_RENDERER_WEBGL),
      drawing_buffer:[gl.drawingBufferWidth,gl.drawingBufferHeight], title:ui('title').textContent,
      slider_max:Number(ui('tl').max), photo:ui('frontImg').naturalWidth, errors:d.errors};
}"""


def viewer_url(page, entry):
    if urlsplit(entry).path.endswith("/viewer3d.html"):
        return entry
    page.goto(entry, wait_until="domcontentloaded", timeout=35000)
    found = page.locator('iframe[src*="viewer3d.html"], a[href*="viewer3d.html"]')
    for item in found.all():
        url = urljoin(page.url, item.get_attribute("src") or item.get_attribute("href"))
        if any(label in dict(parse_qsl(urlsplit(url).query)).get("d", "").lower() for label in ("pittsburgh", "04994d08")):
            return url
    raise ValueError("The official entry did not expose a Pittsburgh Viewer URL; supply its verified iframe URL")


def proxy_options(url):
    authority = urlsplit(url).hostname
    if authority in {"localhost", "127.0.0.1", "::1"}:
        return {}
    value = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if not value:
        return {}
    uri = urlsplit(value)
    host = uri.hostname + (f":{uri.port}" if uri.port else "")
    proxy = {"server": f"{uri.scheme}://{host}"}
    if uri.username is not None:
        proxy.update(username=uri.username, password=uri.password or "")
    return {"proxy": proxy}


def record(page, args, report):
    assets = {}

    def response(item):
        uri = urlsplit(item.url)
        name = Path(uri.path).name
        if item.ok and name in {"viewer3d.html", "timeline.json", "static.spz", "static_lite.spz"}:
            assets[name] = item

    page.on("response", response)
    report["stage"] = "official entry"
    url = urlsplit(viewer_url(page, args.entry))
    query = dict(parse_qsl(url.query))
    if not any(label in query.get("d", "").lower() for label in ("pittsburgh", "04994d08")):
        raise ValueError("Expected the official Pittsburgh scene in the unmodified Viewer")
    query.update(t="0", view="tesla", play="0", dpr=str(args.dpr))
    if args.lite:
        query["lite"] = "1"
    report["stage"] = "author Viewer navigation"
    report["viewer_url"] = urlunsplit(url._replace(query=urlencode(query)))
    page.goto(report["viewer_url"], wait_until="domcontentloaded", timeout=35000)
    report["stage"] = "trained map and front photo first paint"
    wait_until(page, "() => window.__fsd?.ready && __fsd.nStatic > 0 && __fsd.spark.activeSplats > 0 && document.querySelector('#frontImg').naturalWidth > 0", timeout=120)
    ready = page.evaluate(STATE)
    if ready["errors"] or ready["slider_max"] < 8:
        raise ValueError(f"Invalid Pittsburgh Viewer first paint: {ready}")
    report["ready"] = ready

    def note(event, hold=850):
        page.wait_for_timeout(hold)
        report["events"].append({"action": event, "monotonic_ns": str(time.monotonic_ns()), **page.evaluate(STATE)})

    report["stage"] = "Viewer operation"
    video = Screencast(page, args.out / "frames")
    video.start()
    try:
        note("paused chase at the start")
        page.locator("#play").click(timeout=15000)
        wait_until(page, "() => __fsd.t >= 1.5", timeout=75)
        page.locator("#play").click(timeout=15000)
        note("play and pause")
        page.locator("#tl").evaluate("el => {el.value = '8'; el.dispatchEvent(new Event('input', {bubbles:true}));}")
        wait_until(page, "() => Math.abs(__fsd.t - 8) < .01", timeout=40)
        note("seek to 8.0 s")
        page.locator("#bTop").click(timeout=15000)
        note("top camera at 8.0 s", 2100)
        page.locator("#bTesla").click(timeout=15000)
        note("chase camera at 8.0 s", 2100)
        l = page.locator("#bFront")
        l.click(timeout=15000)
        note("hide front photo")
        l.click(timeout=15000)
        note("restore front photo")
    finally:
        video.stop()
    report["stage"] = "MP4 encode and decode"
    mp4 = args.out / "pittsburgh-viewer.mp4"
    video.encode("ffmpeg", mp4, time.monotonic_ns(), args.out / "encode.log")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", mp4, "-f", "null", "-"], check=True, timeout=120)
    report["mp4"] = {"sha256": digest(mp4), "captured_frames": len(video.frames)}
    report["assets"] = {}
    for name in ("viewer3d.html", "timeline.json", "static_lite.spz" if ready["lite"] else "static.spz"):
        try:
            item = assets[name]
            data = item.body()
            uri = urlsplit(item.url)
            receipt = {"origin_path": urlunsplit(uri._replace(query="", fragment="")),
                       "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        except Exception as error:
            receipt = {"error": str(error)}
        report["assets"][name] = receipt
    report["status"] = "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entry", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--dpr", type=float, default=.45)
    parser.add_argument("--lite", action="store_true", help="use the author's published Lite map when present")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if args.out.is_relative_to(REPO):
        parser.error("Use a fresh private output directory outside the checkout")
    args.out.mkdir(parents=True)
    report = {"status": "failed", "entry": args.entry, "viewport": VIEWPORT, "events": []}
    try:
        with sync_playwright() as api:
            browser = api.chromium.launch(executable_path=args.chromium,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
                **proxy_options(args.entry))
            report["chromium"] = browser.version
            record(browser.new_page(viewport=VIEWPORT), args, report)
            browser.close()
    except Exception as error:
        report["error"] = str(error)
        parser.exit(1, f"{report.get('stage', 'browser launch')}: {error}\n")
    finally:
        write_json(args.out / "receipt.json", report)


if __name__ == "__main__":
    main()
