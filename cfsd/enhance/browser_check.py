"""Offline SwiftShader browser test using Agent E's served observer, on localhost."""
import argparse
import hashlib
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from .frames import asset, read_json, write_json


def check(url, source_path, view_path, output, chromium="/usr/bin/chromium", known_point=None):
    if urlsplit(url).hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("local E observer URL required")
    source, view = read_json(source_path), read_json(view_path)
    geometry = read_json(asset(view_path.parent, view["geometry"]))
    dv = source["views"][geometry["view_type"]]
    depth = np.load(asset(source_path.parent, dv["depth"]), allow_pickle=False)
    with Image.open(asset(view_path.parent, view["pixel_masks"]["ai_repair"])) as im:
        repair = np.array(im) != 0
    if not repair.any():
        raise ValueError("choose a snapshot with a visible repaired pixel")
    known = None
    if known_point:
        known = read_json(known_point)
        if known["frame_id"] not in view["source_frame_ids"]:
            raise ValueError("known point exposure absent from selected snapshot")
        world = np.linalg.solve(source["T_source_world_local"], [*known["source_world_point_m"], 1])
        optical = np.linalg.solve(dv["T_world_camera"], world)[:3]
        half = np.asarray(dv["K"]) @ optical
        half = half / half[2]
        x, y = np.floor(half[:2]).astype(int)
        assert optical[2] > 0 and 0 <= y < depth.shape[0] and 0 <= x < depth.shape[1]
        assert repair[y,x] and abs(depth[y,x] - optical[2]) < 0.001
    else:
        y, x = np.argwhere(repair)[repair.sum()//2]
        half = np.array([x+.5, y+.5, 1])
        optical = np.linalg.solve(dv["K"], half) * depth[y, x]
        world = np.asarray(dv["T_world_camera"]) @ np.r_[optical, 1]
    c = np.asarray(geometry["K"]) @ (np.asarray(geometry["T_cw"]) @ world)[:3]
    integer_uv = half[:2] - .5
    np.testing.assert_allclose(c[:2]/c[2], integer_uv, atol=1e-9)
    with Image.open(asset(view_path.parent, view["enhanced_rgb"])) as im:
        enhanced = np.array(im.convert("RGB"))
    with Image.open(asset(view_path.parent, geometry["rgb_path"])) as im:
        raw = np.array(im.convert("RGB"))
    layer = np.where(repair[..., None], enhanced, raw)
    output.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, args=[
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-dev-shm-usage", "--no-sandbox"])
        page = browser.new_page(viewport={"width":1200, "height":800})
        page.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).netloc == urlsplit(url).netloc
                   else route.abort())
        start = perf_counter()
        page.goto(url)
        catalog = page.request.get(url.rstrip("/")+"/library.json").json()
        records = catalog["scenes"][0]["snapshots"]
        index = next(i for i,r in enumerate(records) if r["snapshot_id"] == view["snapshot_id"])
        if index:
            page.wait_for_function("() => window.diyObserver?.inspect().status === 'ready'")
            page.locator("#timeline").evaluate("(el,i) => {el.value=i;el.dispatchEvent(new Event('input',{bubbles:true}))}", index)
        page.wait_for_function("sid => window.diyObserver?.inspect().current === sid",
                               arg=view["snapshot_id"], timeout=20000)
        ready_ms = (perf_counter()-start)*1000
        layer_start = perf_counter()
        page.locator("#ai").check()
        page.locator('[data-mode="ai_repair"]').click()
        image = page.locator("#media-view img")
        image.wait_for(state="visible")
        image.evaluate("im => im.decode()")
        decode_ms = (perf_counter()-layer_start)*1000
        probe = image.evaluate("""async (im, p) => {
          const camera = p.T.map(row => row.reduce((s, n, j) => s+n*p.world[j],0));
          const uv = p.K.map(row => row.reduce((s,n,j) => s+n*camera[j],0));
          const u = uv[0]/uv[2], v = uv[1]/uv[2];
          const canvas = document.createElement('canvas');
          canvas.width=im.naturalWidth; canvas.height=im.naturalHeight;
          const ctx=canvas.getContext('2d'); ctx.drawImage(im,0,0);
          const rgba=ctx.getImageData(0,0,canvas.width,canvas.height).data;
          const hash=await crypto.subtle.digest('SHA-256',rgba);
          return {u,v,width:canvas.width,height:canvas.height, url:im.getAttribute('src'),
                  rgba_sha256:Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,'0')).join(''),
                  http_resource_ms: performance.getEntriesByName(im.currentSrc).map(e => e.duration),
                  rgb:[...ctx.getImageData(Math.round(u),Math.round(v),1,1).data].slice(0,3)};
        }""", dict(T=geometry["T_cw"], K=geometry["K"], world=world.tolist()))
        expected = hashlib.sha256(Image.fromarray(layer).convert("RGBA").tobytes()).hexdigest()
        assert probe["rgba_sha256"] == expected and probe["rgb"] == enhanced[y,x].tolist()
        np.testing.assert_allclose([probe["u"],probe["v"]], integer_uv, atol=1e-9)
        state = page.evaluate("window.diyObserver.inspect()")
        assert "swiftshader" in state["renderer"]["renderer"].lower()
        page.screenshot(path=output/"e-browser.png", full_page=True)
        summary = dict(snapshot=view["snapshot_id"], view_type=geometry["view_type"],
                       source_json_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest(),
                       view_json_sha256=hashlib.sha256(view_path.read_bytes()).hexdigest(),
                       source_known_point=known, world_xyz=world[:3].tolist(), D_half_pixel=half[:2].tolist(), C_integer_center_uv=integer_uv.tolist(), sampled_pixel=[int(x),int(y)],
                       D_axial_depth_m=float(depth[y,x]), browser=probe, browser_version=browser.version,
                       renderer=state["renderer"]["renderer"], local_navigate_and_select_ms=ready_ms,
                       ai_select_and_decode_ms=decode_ms, provenance=page.locator("#provenance").inner_text(),
                       screenshot_sha256=hashlib.sha256((output/"e-browser.png").read_bytes()).hexdigest())
        write_json(output/"browser.json", summary)
        browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    for field in ("source_path", "view_path", "output"):
        p.add_argument(field, type=Path)
    p.add_argument("--known-point", type=Path)
    check(**vars(p.parse_args()))
