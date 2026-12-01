"""Decode C's offline comparison panels and verify E's actual optional composite pixels."""

import argparse
import hashlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from .frames import mask_image, read_json, write_json


def check(url, package, panels, output):
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("use the local E replay")
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    handler = partial(SimpleHTTPRequestHandler, directory=str(panels.resolve()))
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), handler) as httpd,
        sync_playwright() as pw,
    ):
        server = Thread(target=httpd.serve_forever, daemon=True)
        server.start()
        panels_url = f"http://127.0.0.1:{httpd.server_port}/index.html"
        browser = pw.chromium.launch(
            executable_path="/usr/bin/chromium",
            args=[
                "--no-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--disable-dev-shm-usage",
            ],
        )
        page = browser.new_page(viewport=dict(width=1200, height=800))
        page.route(
            "**/*",
            lambda r: (
                r.continue_()
                if urlsplit(r.request.url).netloc
                in (urlsplit(panels_url).netloc, urlsplit(url).netloc)
                else r.abort()
            ),
        )
        page.goto(panels_url)
        panels_checked = page.locator(
            "section"
        ).evaluate_all("""async els => {
        let n=0; for(const el of els){const s=el.querySelector('select'),im=el.querySelector('img');
        for(const opt of s.options){s.value=opt.value;s.dispatchEvent(new Event('change'));await im.decode();
        if(im.naturalWidth!==64||im.naturalHeight!==40)throw Error(opt.value);n++}
        s.selectedIndex=0;s.dispatchEvent(new Event('change'));await im.decode()}return n}""")
        results["local_layers_decoded"] = panels_checked
        page.goto(url)
        page.wait_for_function(
            "()=>window.diyObserver?.inspect().status==='ready'", timeout=60000
        )
        page.locator("#timeline").evaluate(
            "(el)=>{el.value=2;el.dispatchEvent(new Event('input',{bubbles:true}))}"
        )
        row = next(
            r
            for r in read_json(package / "index.json")["views"]
            if r["source_path"] == "s00124" and r["view_type"] == "side"
        )
        page.wait_for_function(
            "s=>window.diyObserver.inspect().current===s",
            arg=row["snapshot_id"],
            timeout=60000,
        )
        page.locator('[data-camera="side"]').click()
        page.locator("#ai").check()
        vp = package / row["view"]
        v = read_json(vp)
        g = read_json(vp.parent / v["geometry"])
        with Image.open(vp.parent / g["rgb_path"]) as im:
            base = np.array(im.convert("RGB"))
        with Image.open(vp.parent / v["enhanced_rgb"]) as im:
            enh = np.array(im.convert("RGB"))
        results["snapshot_id"] = row["snapshot_id"]
        for kind, caption in (("ai_repair", "AI 修复"), ("ai_completion", "AI 补全")):
            page.locator(f'[data-mode="{kind}"]').click()
            page.wait_for_function(
                "s=>document.querySelector('#media-view figcaption:last-of-type') && "
                "[...document.querySelectorAll('#media-view figcaption')].some(x=>x.textContent.includes(s))",
                arg=caption,
            )
            val = page.locator(
                "#media-view canvas"
            ).evaluate("""async c=>{
            const bytes=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
            return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('')}""")
            mask = mask_image(vp.parent / v["pixel_masks"][kind]) != 0
            expected = Image.fromarray(np.where(mask[..., None], enh, base)).convert(
                "RGBA"
            )
            assert val == hashlib.sha256(expected.tobytes()).hexdigest()
            results[kind] = dict(pixels=int(mask.sum()), rgba_sha256=val)
            if kind == "ai_repair":
                page.screenshot(path=output / "e-synthetic.png")
        page.locator("#ai").uncheck()
        assert (
            page.locator('[data-mode="geometry"]').get_attribute("aria-pressed")
            == "true"
        )
        page.locator('[data-camera="top"]').click()
        assert (
            page.locator('[data-camera="top"]').get_attribute("aria-pressed") == "true"
        )
        state = page.evaluate("window.diyObserver.inspect()")
        assert state["current"] == row["snapshot_id"] and state["status"] == "ready"
        results.update(
            geometry_after_ai_off=True,
            renderer=state["renderer"],
            browser=browser.version,
        )
        browser.close()
        httpd.shutdown()
        server.join()
    write_json(output / "browser.json", results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    for name in ("package", "panels", "output"):
        p.add_argument(name, type=Path)
    check(**vars(p.parse_args()))
