"""Record actual offline controls in the original DIY synthetic street viewer."""

import argparse
import json
import subprocess
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from .__main__ import REPO, read_json, write_json
from .browser import state
from .e2e_video import Screencast, VIEWPORT
from .offline import OfflineHandler, digest, verify
from .offline_browser import CHROMIUM_ARGS, attach, open_view, playback, wait_until


def record(args, receipt):
    checked = verify(args.package)
    if checked["error"]:
        raise ValueError(checked["error"])
    manifest = read_json(args.package / "package_manifest.json")
    if manifest["profile"] != "original" or manifest["source"] != "synthetic":
        raise ValueError("Use the locked original synthetic street package")
    tier = manifest["tiers"]["lite"]
    receipt.update(package_sha256=digest(args.package / "package_manifest.json"), tier=tier,
                   source_snapshot_id=manifest["source_snapshot_id"])
    handler = partial(OfflineHandler, directory=args.package / "web")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}/"
        try:
            with sync_playwright() as api:
                browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
                page = browser.new_page(viewport=VIEWPORT)
                attach(page, receipt, origin)
                open_view(page, origin + tier["url"].replace("dpr=0.55", "dpr=0.42") + "&view=tesla",
                          tier["static_points"], receipt["load"], lambda: None)
                camera = Screencast(page, args.out / "frames")
                camera.start()
                try:
                    page.evaluate("""() => {
                        const label = document.createElement('div');
                        label.textContent = 'Original DIY · procedural synthetic street · lite preview';
                        Object.assign(label.style, {position:'fixed', zIndex:10000, top:'8px',
                          left:'12px', background:'#111d28', color:'white', font:'14px system-ui',
                          padding:'8px', pointerEvents:'none'});
                        document.body.append(label);
                    }""")
                    page.wait_for_timeout(1800)
                    playback(page, receipt["interaction"], lambda: None)
                    before = state(page)
                    page.locator("#bTop").click(timeout=15_000)
                    wait_until(page, "n => window.__fsd.frames > n + 3", arg=before["frames_rendered"], timeout=30)
                    receipt["top_view"] = state(page)
                    page.wait_for_timeout(2300)
                    end = time.monotonic_ns()
                finally:
                    camera.stop()
        finally:
            server.shutdown()
            thread.join()
    if any(receipt[key] for key in ("errors", "request_failures", "external_requests")):
        raise ValueError("Original viewer recorded network or page errors")
    target = args.out / "reference.mp4"
    camera.encode("ffmpeg", target, end, args.out / "ffmpeg.log")
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,pix_fmt:format=duration",
        "-of", "json", str(target),
    ], text=True))
    if probe["streams"] != [{"codec_name": "h264", "pix_fmt": "yuv420p"}]:
        raise ValueError("Unexpected reference video format")
    receipt.update(status="passed", video_sha256=digest(target), probe=probe, captured=len(camera.frames))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=lambda path: Path(path).resolve())
    parser.add_argument("--out", required=True, type=lambda path: Path(path).resolve())
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    if args.out.is_relative_to(REPO) or args.out.is_relative_to(args.package):
        parser.error("Use a new private output directory outside the checkout and package")
    args.out.mkdir(parents=True)
    result = {"status": "failed", "error": None, "source": "synthetic original DIY",
              "load": {}, "interaction": {}, "errors": [], "request_failures": [], "external_requests": []}
    try:
        record(args, result)
    except Exception as error:
        result["error"] = str(error)
    write_json(args.out / "reference.json", result)
    print(json.dumps({key: result[key] for key in ("status", "error")}))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
