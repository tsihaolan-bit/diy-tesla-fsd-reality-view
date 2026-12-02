"""Read Agent E's native synchronized replay and verify actual browser pixels."""

import hashlib
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from .__main__ import read_json
from .offline import digest, safe_path
from .offline_browser import CHROMIUM_ARGS, attach, wait_until


def sync_state(page):
    return page.evaluate("window.diySyncReplay.inspect()")


def sync_event(page, event_type, *, after=0, timeout=45):
    wait_until(page, """config => window.diySyncReplay?.events()
        .slice(config.after).some(event => event.type === config.kind)""",
               arg={"after": after, "kind": event_type}, timeout=timeout)
    return page.evaluate("""config => window.diySyncReplay.events()
        .slice(config.after).find(event => event.type === config.kind)""",
                         {"after": after, "kind": event_type})


def select_sync_side(page):
    count = page.evaluate("window.diySyncReplay.events().length")
    start = time.monotonic_ns()
    page.locator('[data-view="side"]').evaluate("(b) => b.click()")
    event = sync_event(page, "view_switch_drawn", after=count)
    return start, time.monotonic_ns(), event


def verify_sync_original(page, case, current, catalog, b_frames, rig):
    if not (current["original_decoded"] and current["geometry_active"]):
        raise ValueError("E selected point did not expose both original and rendered geometry")
    b = b_frames[current["frame_id"]]
    found = next(row for row in catalog["snapshots"] if row["snapshot_id"] == current["geometry_id"])
    published = found.get("cutoff", found["observed"])
    if (b["camera_id"] != current["sensor_id"] or b["timestamp_ns"] != current["captured_at_ns"]
            or int(current["captured_at_ns"]) > int(current["cutoff_ns"])
            or published["ns"] != current["geometry_cutoff_ns"]
            or published["clock_domain"] != current["clock_domain"]
            or found["observed"]["clock_domain"] != current["clock_domain"]
            or not int(found["observed"]["ns"]) <= int(published["ns"]) <= int(current["cutoff_ns"])):
        raise ValueError("B source exposure or D/E cutoff identity differs")
    if (current["frame_id"] != page.locator("#frame-id").text_content()
            or current["captured_at_ns"] not in page.locator("#captured").text_content()
            or current["geometry_cutoff_ns"] not in page.locator("#geometry-cutoff").text_content()):
        raise ValueError("E's visible labels disagree with synchronized state")
    image = safe_path(case / "rig", rig["frames"][b["camera_id"]][b["rig_index"]][1])
    browser_hash = page.locator("#original img").evaluate("""async image => {
        const canvas = document.createElement('canvas');
        canvas.width = image.naturalWidth;
        canvas.height = image.naturalHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(image, 0, 0);
        const b = await crypto.subtle.digest('SHA-256', ctx.getImageData(0, 0, canvas.width, canvas.height).data);
        return Array.from(new Uint8Array(b), x => x.toString(16).padStart(2, '0')).join('');
    }""")
    with Image.open(image) as raw:
        if browser_hash != hashlib.sha256(raw.convert("RGBA").tobytes()).hexdigest():
            raise ValueError("E rendered original pixels differ from the B capture")
    return {"camera_id": b["camera_id"], "frame_id": b["frame_id"], "exposure_ns": b["timestamp_ns"],
            "clock_domain": current["clock_domain"], "rgb_sha256": digest(image),
            "display_rgba_sha256": browser_hash, "geometry_cutoff_ns": current["geometry_cutoff_ns"],
            "replay_cutoff_ns": current["cutoff_ns"]}


def select_paired_tick(page, scene, *, latest):
    replay = scene["sensor_replay"]
    camera = replay["primary_camera_id"]
    choices = [index for index, tick in enumerate(replay["ticks"])
               if tick.get("geometry_id") and tick["originals"].get(camera) in replay["originals"]]
    if not choices:
        raise ValueError("E catalog exposes no shared original and geometry tick")
    index = choices[-1] if latest else choices[0]
    page.locator("#timeline").evaluate("""(slider, index) => {
      slider.value = index; slider.dispatchEvent(new Event('input'));
    }""", index)
    wait_until(page, """target => {
      const state = window.diySyncReplay.inspect().current;
      return state?.index === target && state.geometry_active && state.original_decoded;
    }""", arg=index, timeout=40)
    return sync_state(page)["current"]


def rig_frames(case):
    b = read_json(case / "rig/snapshot.json")
    return {frame["frame_id"]: frame for frame in b["frames"]}, read_json(case / "rig/rig.json")


def run_sync(args, result, save):
    catalog = read_json(args.case / "catalog.json")["scenes"][0]
    indexed = read_json(args.case / "d/web/index.json")["snapshots"][0]
    b_frames, rig = rig_frames(args.case)
    origin = args.origin.rstrip("/") + "/"
    result["chrome_start_ns"] = str(time.monotonic_ns())
    save()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
        result["chromium"] = browser.version
        page = browser.new_page(viewport={"width": args.viewport[0], "height": args.viewport[1]}, device_scale_factor=1)
        attach(page, result, origin)
        result["navigate_ns"] = str(time.monotonic_ns())
        save()
        page.goto(origin + f"sync?dpr={args.dpr}", wait_until="domcontentloaded", timeout=25000)
        result["document_ns"] = str(time.monotonic_ns())
        save()
        first = sync_event(page, "geometry_first_paint")
        result["first_frame_ns"] = str(time.monotonic_ns())
        if first["geometry_id"] != indexed["snapshot_id"] or first["geometry_cutoff_ns"] != indexed["observation_cutoff_ns"]:
            raise ValueError("E painted a different geometry than D's first published chunk")
        result["e_first_paint"] = first
        result["geometry"] = page.evaluate("document.querySelector('#geometry iframe.active').contentWindow.diyObserverBridge.info()")
        if "SwiftShader" not in (result["geometry"]["renderer"] or ""):
            raise ValueError("Expected Chromium SwiftShader software WebGL2")
        result["canvas_px"] = page.evaluate("""() => {
            const c = document.querySelector('#geometry iframe.active').contentDocument.querySelector('canvas');
            return [c.width, c.height];
        }""")
        save()
        start, end, side = select_sync_side(page)
        result.update(switch_start_ns=str(start), switch_presented_ns=str(end), e_switch_event=side)
        if side["geometry_id"] != first["geometry_id"] or side["view"] != "side" or side["eye"] == first["eye"]:
            raise ValueError("E's side-view event did not prove a new projection of the first snapshot")
        save()
        result["original"] = verify_sync_original(page, args.case, sync_state(page)["current"], catalog, b_frames, rig)
        if result["external_requests"] or result["request_failures"] or result["errors"]:
            raise ValueError("E recorded page errors, failed resources or external requests")
    result["status"] = "passed"
