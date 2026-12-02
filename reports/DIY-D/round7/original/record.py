"""Record the original Pittsburgh viewer after the trained map has decoded."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("viewer", help="Viewer HTML URL, without a query")
    parser.add_argument("scene", help="Pittsburgh scene directory relative to viewer")
    parser.add_argument("out", type=Path, help="New directory for the video and evidence")
    parser.add_argument("--chromium", help="Path to Chromium, if installed separately")
    args = parser.parse_args()
    if "?" in args.viewer:
        parser.error("Pass the viewer URL and scene folder separately")
    query = urlencode(dict(d=args.scene, t=0, play=0, view="tesla", lite=0, dpr=1))
    url = args.viewer + "?" + query
    args.out.mkdir(parents=True, exist_ok=False)
    size = {"width": 1280, "height": 720}
    with TemporaryDirectory(dir=args.out) as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        page = browser.new_page(viewport=size, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("requestfailed", lambda req: errors.append(f"{req.url} {req.failure}"))
        response = page.goto(url, wait_until="domcontentloaded", timeout=90000)
        if response is None or not response.ok:
            raise RuntimeError(f"Viewer navigation failed: {response} {errors}")
        page.wait_for_function("window.__fsd?.ready && __fsd.nStatic > 0 && __fsd.frames > 1",
                               timeout=180000)
        page.wait_for_function("window.__fsd.carGlb && __fsd.traffic > 0", timeout=90000)
        asset_hashes = {}
        for path in ("timeline.json", "static.spz"):
            asset = page.request.get(f"{args.viewer.rsplit('/', 1)[0]}/{args.scene}/{path}")
            if not asset.ok:
                raise RuntimeError(f"{path}: HTTP {asset.status}")
            asset_hashes[path] = hashlib.sha256(asset.body()).hexdigest()
            asset.dispose()
        raw = Path(tmp) / "capture.webm"
        events = []

        def snapshot(label):
            state = page.evaluate("""() => {
                const {t, frames, nStatic, carGlb, traffic, errors, lite} = window.__fsd;
                return {t, frames, nStatic, carGlb, traffic, errors, lite};
            }""")
            events.append({"shot": label, **state})
            page.screenshot(path=args.out / (label + ".png"))

        with page.screencast.start(path=raw, size=size):
            snapshot("start-tesla")
            page.locator("#play").click()
            page.wait_for_function("window.__fsd.t >= 3", timeout=45000)
            page.locator("#play").click()
            page.locator("#tl").evaluate("""slider => {
                slider.value = "8";
                slider.dispatchEvent(new Event("input", {bubbles: true}));
            }""")
            page.wait_for_function("Math.abs(window.__fsd.t - 8) < 0.005")
            page.wait_for_timeout(1200)
            snapshot("8s-tesla")
            page.locator("#bTop").click()
            page.wait_for_timeout(2000)
            snapshot("8s-top")
            page.locator("#bTesla").click()
            page.wait_for_timeout(1800)
        if errors or events[-1]["errors"]:
            raise RuntimeError(f"Viewer reported incomplete assets: {errors} {events[-1]['errors']}")
        video = args.out / "pittsburgh.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(raw), "-an", "-c:v",
                        "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(video)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f",
                        "null", "-"], check=True)
        evidence = {"url": url, "chromium": browser.version, "viewport": size,
                    "assets_sha256": asset_hashes, "shots": events,
                    "mp4_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}
        (args.out / "capture.json").write_text(json.dumps(evidence, indent=2) + "\n")
        browser.close()


if __name__ == "__main__":
    main()
