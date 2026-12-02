"""Measure an offline original-viewer run with Chromium's CPU WebGL2 renderer."""

import argparse
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from playwright.sync_api import sync_playwright

from .__main__ import read_json, write_json
from .browser import changed_fraction, screenshot, state
from .offline import VIEWS

CHROMIUM_ARGS = [
    "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    "--disable-background-networking", "--proxy-server=direct://",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
]
CAPTURE_SCRIPT = """(() => {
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
})();"""


def elapsed(start):
    return round((time.monotonic() - start) * 1000, 3)


def attach(page, result, origin):
    page.add_init_script(CAPTURE_SCRIPT)
    page.on("request", lambda req: result["external_requests"].append(req.url)
            if req.url.startswith(("http:", "https:")) and not req.url.startswith(origin) else None)
    page.on("requestfailed", lambda req: result["request_failures"].append([req.url, req.failure])
            if req.failure != "net::ERR_ABORTED" else None)
    page.on("pageerror", lambda error: result["errors"].append(str(error)))
    page.on("response", lambda res: result["request_failures"].append([res.url, res.status])
            if res.status >= 400 else None)
    page.on("console", lambda msg: result["errors"].append(msg.text) if msg.type == "error" else None)


def wait_until(page, function, *, arg=None, timeout):
    # CDP evaluates the probe directly. The browser CSP can keep blocking page eval().
    deadline = time.monotonic() + timeout
    while not page.evaluate(function, arg):
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Browser condition exceeded {timeout}s: {function}")
        time.sleep(0.1)


def open_view(page, url, points, check, persist):
    started = time.monotonic()
    check["step"] = "document"
    persist()
    page.goto(url, wait_until="domcontentloaded", timeout=20000)
    check["document_ms"] = elapsed(started)
    check["step"] = "static_decode"
    persist()
    wait_until(page, "() => window.__fsd?.ready", timeout=45)
    check["static_decode_ms"] = elapsed(started)
    check["step"] = "dynamic_upload"
    persist()
    wait_until(page, "() => window.__fsd.objSwaps > 0", timeout=45)
    check["initial_dynamic_ms"] = elapsed(started)
    check["step"] = "frame_presentation"
    persist()
    wait_until(page, """expected => window.__fsd.spark.activeSplats >= expected
        && document.querySelector('#frontImg').naturalWidth === 640
        && window.__fsd.frames > 1""", arg=points, timeout=45)
    sample = state(page)
    if sample["n_static"] != points or "SwiftShader" not in (sample["renderer"] or ""):
        raise ValueError(f"Unexpected viewer state: {sample}")
    check["frame_presentation_ms"] = elapsed(started)
    check["state"] = sample
    check["canvas"] = page.locator("#gl").evaluate("(canvas) => [canvas.width, canvas.height]")
    check["step"] = "ready"
    persist()


def capture_view(page, name, root, check, output, persist):
    check["step"] = "screenshot"
    persist()
    started = time.monotonic()
    pixels = screenshot(page, root, name, output)
    if len(pixels.resize((32, 20)).getcolors(640)) < 20:
        raise ValueError(f"Insufficient visual variation in {name}")
    check["screenshot_ms"] = elapsed(started)
    check["step"] = "captured"
    persist()
    return pixels


def playback(page, check, persist):
    check["step"] = "history_jump"
    persist()
    started = time.monotonic()
    before = state(page)
    jump = page.locator("#tl").evaluate("""(input) => {
        input.value = 0.5;
        input.dispatchEvent(new Event('input'));
        return +input.value;
    }""")
    wait_until(page, "t => Math.abs(window.__fsd.t - t) < 0.001", arg=jump, timeout=20)
    wait_until(page, "old => window.__fsd.objSwaps > old", arg=before["object_swaps"], timeout=30)
    check["history_jump_ms"] = elapsed(started)
    check["after_jump"] = state(page)
    check["step"] = "playback"
    persist()
    started = time.monotonic()
    page.locator("#play").evaluate("(b) => b.click()")
    wait_until(page, "before => Math.abs(window.__fsd.t - before) > 0.12", arg=jump, timeout=25)
    page.locator("#play").evaluate("(b) => b.click()")
    paused = state(page)
    page.wait_for_timeout(350)
    after = state(page)
    if paused["t"] != after["t"]:
        raise ValueError("Playback pause did not hold the playhead")
    check["play_pause_ms"] = elapsed(started)
    check["after_pause"] = after
    check["step"] = "interactions_complete"
    persist()


def exercise(args, output, persist):
    origin = args.origin.rstrip("/") + "/"
    if urlsplit(origin).hostname != "127.0.0.1":
        raise ValueError("Use a loopback IPv4 origin")
    tier = read_json(args.root / "package_manifest.json")["tiers"][args.tier]
    path = urlsplit(tier["url"])
    base_query = {name: values[0] for name, values in parse_qs(path.query).items()}
    base_query.update(t="0", dpr=str(args.dpr))
    width, height = args.viewport
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
        output["chromium"] = browser.version
        context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
        first = None
        visits = (("cold", "follow"), ("warm", "follow"), ("side", "side"), ("top", "top"))
        if args.history_only:
            visits = (("history", "follow"),)
        elif args.view:
            visits = ((args.view, args.view),)
        for visit, view in visits:
            check = output["stages"][visit] = {}
            query = urlencode({**base_query, "view": VIEWS[view]})
            url = urljoin(origin, path.path + "?" + query)
            page = context.new_page()
            attach(page, output, origin)
            open_view(page, url, tier["static_points"], check, persist)
            if visit in ("warm", "history"):
                playback(page, check, persist)
            else:
                picture = capture_view(page, visit + ".png", args.out, check, output, persist)
                if first is None:
                    first = picture
                else:
                    check["pixel_change_fraction"] = changed_fraction(first, picture)
                    if check["pixel_change_fraction"] < 0.08:
                        raise ValueError(f"View change is too small: {visit}")
                    persist()
            page.close()
        if output["external_requests"] or output["request_failures"] or output["errors"]:
            raise ValueError("Browser recorded external, failed or error requests")
        for check in output["stages"].values():
            if check.get("state", {}).get("viewer_errors"):
                raise ValueError("Original viewer reported an error")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--tier", choices=("full", "lite"), required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--view", choices=VIEWS, help="capture an independent fixed view without interaction tests")
    modes.add_argument("--history-only", action="store_true", help="time the actual history and play/pause controls without screenshots")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--dpr", default=0.55, type=float)
    parser.add_argument("--viewport", nargs=2, default=(768, 512), type=int)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    output = {"status": "incomplete", "error": None, "tier": args.tier, "viewport": args.viewport, "dpr": args.dpr,
              "external_requests": [], "request_failures": [], "errors": [], "screenshots": {}, "stages": {}}

    def persist():
        write_json(args.out / "browser_result.json", output)

    try:
        exercise(args, output, persist)
    except Exception as exc:
        output.update(status="failed", error=str(exc))
    else:
        output["status"] = "passed"
    persist()
    print(json.dumps({"status": output["status"], "error": output["error"], "evidence": str(args.out)}))
    return int(output["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
