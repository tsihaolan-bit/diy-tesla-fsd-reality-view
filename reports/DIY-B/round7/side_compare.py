"""Compare fresh, sequential and history side views with one fixed SPZ and pose."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from cfsd.sensors.common import read_json, write_json


def _catalog(full, snapshots, sequence, final):
    replay = full["scene"]["sensor_replay"]
    ids = {row["snapshot_id"] for row in snapshots}
    # One exact source frame per geometry cutoff. No repeated video frames.
    ticks = [row for row in replay["ticks"] if row["geometry_id"] in ids
             and row["cutoff_ns"] == row["geometry_id"].rsplit("@", 1)[-1]]
    assert len(ticks) == len(snapshots)
    original_ids = {original for tick in ticks for original in tick["originals"].values()}
    return {**full, "revision": sequence + 1, "sequence": sequence, "cutoff_ns": ticks[-1]["cutoff_ns"],
            "final_snapshot_id": snapshots[-1]["snapshot_id"] if final else None,
            "scene": {**full["scene"], "snapshots": snapshots,
                      "sensor_replay": {**replay, "ticks": ticks,
                                        "originals": {i: replay["originals"][i] for i in original_ids}}}}


def compare(origin, export, output, mode, candidate=None, single_only=False, current_layer=False):
    with urlopen(urljoin(origin, "/live.json"), timeout=30) as response:
        full = json.load(response)
    all_snapshots = full["scene"]["snapshots"]
    assert len(all_snapshots) >= 3
    selected = [all_snapshots[0], all_snapshots[len(all_snapshots) // 2], all_snapshots[-1]]
    cutoff_for = {row["observation_cutoff_ns"]: row for row in read_json(export / "web/index.json")["snapshots"]}
    mapped = {}
    for row in selected:
        key = cutoff_for[row["cutoff"]["ns"]]["path"]
        root = export / "web" / key
        bundle = read_json(root / "timeline.json")
        assert current_layer or bundle["obj_cap"] == 0
        static = root / bundle["static"]
        objects = bundle["frames"][0]["objects"]
        mapped[row["snapshot_id"]] = {"frame_id": row["cameras"][0]["frame_id"], "cutoff_ns": row["cutoff"]["ns"],
                                      "sha256": hashlib.sha256(static.read_bytes()).hexdigest(),
                                      "points": bundle["n_static"], "dynamic_point_cap": bundle["obj_cap"],
                                      "object_file_sha256": hashlib.sha256((root / objects).read_bytes()).hexdigest()
                                      if objects else None}
    final = selected[-1]["snapshot_id"]
    if candidate is not None:
        receipt = read_json(candidate / "receipt.json")
        assert receipt["before_sha256"] == mapped[final]["sha256"]
        assert receipt["source_frame_id"] == mapped[final]["frame_id"]
        candidate_spz = (candidate / "static.spz").read_bytes()
        assert hashlib.sha256(candidate_spz).hexdigest() == receipt["after_sha256"]
        candidate_url = f"{origin}/bundles/{selected[-1]['bundle']}"
        mapped[final] = {**mapped[final], "sha256": receipt["after_sha256"], "points": receipt["after_points"]}
    output.mkdir(parents=True, exist_ok=False)
    records = {}
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path="/usr/bin/chromium", args=[
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        runs = (("candidate" if candidate is not None else "single", False),)
        if candidate is None and not single_only:
            runs += (("switched", True),)
        for run, history in runs:
            page = browser.new_page(viewport={"width": 960, "height": 660})
            page.set_default_timeout(35000)
            issues, external, downloads = [], [], []
            page.on("pageerror", lambda err: issues.append(str(err)))
            page.on("request", lambda req: downloads.append(req.url) if req.url.endswith("static.spz") else None)
            state = _catalog(full, selected[:1] if history else selected[-1:], 0, not history)

            def route(request):
                if not request.request.url.startswith(origin + "/"):
                    external.append(request.request.url)
                    request.abort()
                elif request.request.url.endswith("/live.json"):
                    request.fulfill(json=state)
                elif candidate is not None and request.request.url == candidate_url + "/static.spz":
                    request.fulfill(content_type="application/octet-stream", body=candidate_spz)
                elif candidate is not None and request.request.url == candidate_url + "/timeline.json":
                    timeline = request.fetch().json()
                    request.fulfill(json={**timeline, "n_static": receipt["after_points"]})
                elif "/render/viewer3d.html?" in request.request.url:
                    response = request.fetch()
                    source = response.text()
                    marker = 'const simple = buildCar(tl.car || {}); car.add(simple);'
                    assert source.count(marker) == 1
                    # The upstream car=0 disables its GLB, but still draws a procedural ego.
                    request.fulfill(response=response, body=source.replace(marker, marker + ' car.visible = false;'))
                else:
                    request.continue_()

            def drawn(snapshot, view="side", after=0):
                return page.wait_for_function("""([snapshot, view, after]) => window.diySyncReplay?.events()
                  .find(e => e.type === 'view_drawn' && e.geometry_id === snapshot
                      && e.view === view && e.elapsed_ms >= after && e.changed_pixels > 0)""",
                      arg=[snapshot, view, after]).json_value()

            def capture(name, event):
                iframe = page.locator("#geometry iframe.active")
                assert iframe.count() == 1 and event["rendered_snapshot_id"] == event["geometry_id"]
                bridge = iframe.evaluate("i => i.contentWindow.diyObserverBridge.info()")
                assert bridge["snapshot"] == event["geometry_id"] and event["render_path"] == mode
                path = output / (name + ".png")
                page.frame_locator("#geometry iframe.active").locator("canvas#gl").screenshot(path=path)
                records[name] = {"asset": mapped[event["geometry_id"]], "geometry_id": event["geometry_id"],
                                 "frame_id": event["frame_id"], "canvas_buffer": [event["width"], event["height"]],
                                 "local_pose": event["local_pose"], "eye": event["eye"],
                                 "visible_iframes": iframe.count(), "bridge": bridge,
                                 "image": path.name, "image_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                assert records[name]["frame_id"] == mapped[event["geometry_id"]]["frame_id"]

            page.route("**/*", route)
            page.goto(urljoin(origin, f"/sync?live=1&renderer={mode}&anchor=vehicle&dpr=.35"), wait_until="domcontentloaded")
            drawn(selected[0]["snapshot_id"] if history else final, "follow")
            page.locator("[data-view=side]").click()
            capture("first" if history else run, drawn(selected[0]["snapshot_id"] if history else final))
            if history:
                for i, name in enumerate(("middle", "switched"), 1):
                    state = _catalog(full, selected[:i+1], i, i == 2)
                    capture(name, drawn(selected[i]["snapshot_id"]))
                page.locator("#live-mode").click()
                now = page.evaluate("performance.now()")
                page.locator("#timeline").evaluate("""element => {
                    element.value = '1'; element.dispatchEvent(new Event('input', {bubbles:true}));
                }""")
                capture("history", drawn(selected[1]["snapshot_id"], after=now))
                now = page.evaluate("performance.now()")
                page.locator("#live-mode").click()
                capture("resumed", drawn(final, after=now))
            assert not issues and not external
            if not history:
                assert len(set(downloads)) == 1, downloads
            records[run]["unique_static_urls"] = sorted(set(downloads))
            page.close()

    def difference(a, b):
        with Image.open(output / records[a]["image"]) as first, Image.open(output / records[b]["image"]) as second:
            lhs, rhs = (np.array(image.convert("RGB"), dtype=np.int16) for image in (first, second))
        assert records[a]["asset"] == records[b]["asset"] and lhs.shape == rhs.shape
        for field in ("eye", "target"):
            np.testing.assert_allclose(records[a]["local_pose"][field], records[b]["local_pose"][field], rtol=0, atol=1e-6)
        np.testing.assert_allclose(records[a]["eye"], records[b]["eye"], rtol=0, atol=1e-6)
        delta = np.max(abs(lhs-rhs), axis=2)
        return {"size": list(lhs.shape[:2][::-1]), "different_pixels": int(np.count_nonzero(delta)),
                "different_over_two_codes": int(np.count_nonzero(delta > 2)), "max_channel_delta": int(delta.max())}

    result = {"scene": full["scene"]["scene_id"], "backend": "Chromium SwiftShader", "mode": mode,
              "test_ego_and_traffic_hidden": True, "captures": records}
    if "switched" in records:
        result.update(single_vs_switched=difference("single", "switched"),
                      middle_vs_history=difference("middle", "history"), single_vs_resumed=difference("single", "resumed"))
    write_json(output / "side.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("export", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=("resident", "bundle"), default="resident")
    parser.add_argument("--candidate", type=Path, help="Optional single-load diagnostic SPZ and its source receipt")
    parser.add_argument("--single-only", action="store_true")
    parser.add_argument("--current-layer", action="store_true", help="Allow a repaired map's measured vehicle layer")
    compare(**vars(parser.parse_args()))
