"""Exercise the unchanged viewer in Chromium using a CPU WebGL2 renderer."""

import argparse
import base64
import hashlib
import io
import json
import mimetypes
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import Error, sync_playwright

from .__main__ import write_json

CDN = "https://cdn.jsdelivr.net/"
CDN_PREFIXES = (
    CDN + "npm/three@0.180.0/",
    CDN + "npm/@sparkjsdev/spark@2.4.0/",
)


def install_cdn_route(page, mode, cache, result):
    if mode == "direct":
        return
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)

    def intercept(route):
        url = route.request.url
        if mode == "blocked":
            route.abort("internetdisconnected")
            return
        if not url.startswith(CDN_PREFIXES):
            result["cdn_errors"].append(f"Unexpected CDN path: {url}")
            route.abort("blockedbyclient")
            return
        filename = cache / hashlib.sha256(url.encode()).hexdigest()
        try:
            if mode == "verified":
                # urllib validates the system trust chain and hostname.
                with urllib.request.urlopen(url, timeout=20) as response:
                    if response.geturl() != url:
                        raise ValueError(f"Unexpected CDN redirect: {response.geturl()}")
                    body = response.read(8_000_001)
                    if not body or len(body) > 8_000_000:
                        raise ValueError(f"Unexpected CDN response size: {len(body)}")
                filename.write_bytes(body)
            else:
                body = filename.read_bytes()
            content_type = mimetypes.guess_type(urllib.parse.urlsplit(url).path)[0] or "application/octet-stream"
            if url.endswith(".js"):
                content_type = "text/javascript"
            result["cdn_assets"][url] = {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
            route.fulfill(status=200, content_type=content_type, body=body,
                          headers={"access-control-allow-origin": "*"})
        except (OSError, ValueError) as exc:
            result["cdn_errors"].append(f"{url}: {exc}")
            route.abort("failed")

    page.route(CDN + "**", intercept)


def screenshot(page, out, name, result):
    # Let the CPU compositor drain before asking Chromium for its rendered pixels.
    page.evaluate("window.__diyCapturePause()")
    session = page.context.new_cdp_session(page)
    try:
        capture = session.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        pixels = base64.b64decode(capture["data"])
    finally:
        session.detach()
        page.evaluate("window.__diyCaptureResume()")
    (out / name).write_bytes(pixels)
    result["screenshots"][name] = hashlib.sha256(pixels).hexdigest()
    return Image.open(io.BytesIO(pixels)).convert("RGB")


def changed_fraction(before, after):
    w, h = before.size
    # Exclude the HUD, front inset and timeline from the camera motion assertion.
    box = (int(w * 0.21), int(h * 0.31), int(w * 0.79), int(h * 0.75))
    diff = ImageChops.difference(before.crop(box), after.crop(box)).convert("L")
    return sum(diff.histogram()[22:]) / (diff.width * diff.height)


def check_errors(result, viewer):
    if (viewer["viewer_errors"] or result["page_errors"] or result["cdn_errors"]
            or result["requests_failed"] or result["http_errors"]
            or any(m["level"] == "error" for m in result["console"])):
        raise ValueError("Viewer recorded resource or runtime errors")


def state(page):
    return page.evaluate("""() => {
        const d = window.__fsd, g = document.querySelector('#gl').getContext('webgl2');
        const ext = g?.getExtension('WEBGL_debug_renderer_info');
        return {
            ready: d?.ready ?? false,
            t: d?.t ?? null,
            n_static: d?.nStatic ?? null,
            active_splats: d?.spark?.activeSplats ?? null,
            frames_rendered: d?.frames ?? 0,
            object_swaps: d?.objSwaps ?? 0,
            glb: Boolean(d?.carGlb),
            viewer_errors: d?.errors ?? [],
            message: document.querySelector('#msgText').textContent,
            front: document.querySelector('#frontImg').getAttribute('src'),
            front_width: document.querySelector('#frontImg').naturalWidth,
            follow: document.querySelector('#bFollow').classList.contains('on'),
            webgl: g?.getParameter(g.VERSION) ?? null,
            renderer: ext ? g.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null,
        };
    }""")


def exercise(page, args, result):
    started = time.monotonic()
    page.goto(args.url, wait_until="domcontentloaded", timeout=30000)
    if args.cdn == "blocked":
        page.wait_for_timeout(1800)
        cold = result["states"]["cold"] = state(page)
        screenshot(page, args.out, "cold-offline.png", result)
        if cold["ready"] or not any("ERR_INTERNET_DISCONNECTED" in item["error"] for item in result["requests_failed"]):
            raise ValueError("Cold offline did not reproduce the expected blocked CDN dependencies")
        return

    page.wait_for_function(
        "expected => window.__fsd?.ready && window.__fsd.objSwaps > 0"
        " && window.__fsd.spark.activeSplats >= expected"
        " && document.querySelector('#frontImg').naturalWidth === 640",
        arg=args.expected_static,
        timeout=args.ready_timeout_ms,
    )
    if args.original_car:
        page.wait_for_function("window.__fsd?.carGlb === true", timeout=30000)
    result["timings_ms"]["viewer_ready"] = round((time.monotonic() - started) * 1000, 3)
    before = result["states"]["loaded"] = state(page)
    if before["n_static"] != args.expected_static or not before["follow"] or before["glb"] != args.original_car:
        raise ValueError(f"Unexpected scene or car state: {before}")
    if "WebGL 2.0" not in (before["webgl"] or "") or "SwiftShader" not in (before["renderer"] or ""):
        raise ValueError(f"Expected CPU WebGL2 renderer: {before['webgl']}, {before['renderer']}")
    follow = screenshot(page, args.out, "01-follow.png", result)
    if args.initial_only:
        check_errors(result, state(page))
        return
    camera_started = time.monotonic()
    page.locator("#bFollow").click()
    if state(page)["follow"]:
        raise ValueError("The follow toggle did not turn off")
    page.locator("#bFollow").click()
    if not state(page)["follow"]:
        raise ValueError("The follow toggle did not turn on")
    page.locator("#bTop").click()
    page.wait_for_timeout(1050)
    result["states"]["top"] = state(page)
    top = screenshot(page, args.out, "02-top.png", result)
    result["timings_ms"]["camera_check"] = round((time.monotonic() - camera_started) * 1000, 3)
    page.locator("#bTesla").click()
    page.wait_for_timeout(1050)
    playback_started = time.monotonic()
    page.locator("#play").click()
    page.wait_for_function(
        """initial => {
            const d = window.__fsd;
            return d.t > 0.32 && d.objSwaps > initial.object_swaps
                && document.querySelector('#frontImg').naturalWidth === 640
                && document.querySelector('#frontImg').getAttribute('src') !== initial.front;
        }""", arg=before, timeout=35000,
    )
    page.locator("#play").click()
    played = result["states"]["after_playback"] = state(page)
    result["timings_ms"]["playback_check"] = round((time.monotonic() - playback_started) * 1000, 3)
    next_view = screenshot(page, args.out, "03-playback-paused.png", result)
    page.wait_for_timeout(400)
    paused = result["states"]["paused"] = state(page)
    result["pixel_change"] = {"camera": changed_fraction(follow, top), "playback": changed_fraction(follow, next_view)}
    if (
        result["pixel_change"]["camera"] < 0.08 or result["pixel_change"]["playback"] < 0.02
        or played["t"] != paused["t"] or played["t"] == before["t"]
    ):
        raise ValueError("Camera or playback change was not observed")
    check_errors(result, paused)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--cdn", choices=("direct", "verified", "blocked", "cached"), default="direct")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--expected-static", type=int)
    parser.add_argument("--original-car", action="store_true")
    parser.add_argument("--initial-only", action="store_true", help="verify and capture only the first rendered view")
    parser.add_argument("--ready-timeout-ms", type=int, default=90000)
    args = parser.parse_args()
    if urllib.parse.urlsplit(args.url).hostname not in ("127.0.0.1", "localhost"):
        parser.error("--url must point to a loopback server")
    if args.cdn in ("verified", "cached") and args.cache is None:
        parser.error("--cache is required for the verified and cached CDN modes")
    if args.cdn != "blocked" and not args.expected_static:
        parser.error("--expected-static is required for a rendering test")
    args.out.mkdir(parents=True, exist_ok=False)
    result = {
        "status": "failed", "error": None, "cdn": args.cdn, "url": args.url,
        "original_car": args.original_car, "initial_only": args.initial_only,
        "console": [], "page_errors": [], "requests_failed": [], "http_errors": [], "states": {},
        "screenshots": {}, "cdn_assets": {}, "cdn_errors": [], "timings_ms": {}, "playwright": None, "chromium": None,
    }
    from importlib.metadata import version

    result["playwright"] = version("playwright")
    try:
        with sync_playwright() as browser_api:
            browser = browser_api.chromium.launch(executable_path=args.chromium, args=[
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            ])
            result["chromium"] = browser.version
            page = browser.new_page(viewport={"width": 1024, "height": 672}, device_scale_factor=1)
            page.add_init_script("""(() => {
                const schedule = requestAnimationFrame.bind(window);
                const pending = [];
                let paused = false;
                window.requestAnimationFrame = callback => schedule(time => {
                    if (paused) pending.push(callback);
                    else callback(time);
                });
                window.__diyCapturePause = () => new Promise(resolve => schedule(() => {
                    paused = true;
                    resolve();
                }));
                window.__diyCaptureResume = () => {
                    paused = false;
                    for (const callback of pending.splice(0)) schedule(callback);
                };
            })();""")
            page.on("console", lambda m: result["console"].append({"level": m.type, "text": m.text}))
            page.on("pageerror", lambda exc: result["page_errors"].append(str(exc)))
            page.on("requestfailed", lambda r: result["requests_failed"].append({"url": r.url, "error": r.failure}))
            page.on("response", lambda r: result["http_errors"].append(
                {"url": r.url, "status": r.status}) if r.status >= 400 else None)
            install_cdn_route(page, args.cdn, args.cache, result)
            try:
                exercise(page, args, result)
            except (Error, ValueError) as exc:
                result["error"] = str(exc)
                try:
                    result["states"]["failure"] = state(page)
                    screenshot(page, args.out, "failure.png", result)
                except Error as diagnostic_error:
                    result["diagnostic_error"] = str(diagnostic_error)
            else:
                result["status"] = "expected_offline_failure" if args.cdn == "blocked" else "passed"
    except Error as exc:
        result["error"] = str(exc)
    write_json(args.out / "browser_result.json", result)
    print(json.dumps({"status": result["status"], "error": result["error"], "evidence": str(args.out)}))
    return int(result["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
