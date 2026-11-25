#!/usr/bin/env python3
"""Static website of the 3D reality view: runs in each visitor's browser (WebGL2), no GPU server.

  python tools/build_site.py [--src out/all] [--lite out/lite] [--thumbs DIR] [--out out/site]

Collects the browser viewer (viewer/viewer3d.html), its car / traffic models, the exported scenes
(tools/export_web3d.py -> <src>/web3d/<folder>) and the share video into one folder that any static host serves as is
(Cloudflare R2 behind a custom domain, a website's own folder, ...):

  index.html          scene list (viewer/site_index.html filled in), share video on top
  viewer3d.html       the viewer; opened as viewer3d.html?d=scenes/<name>&home=index.html
  assets/             car.glb + car.json (our car), traffic/*.opt.glb (other vehicles)
  scenes/<name>/      static.spz, static_lite.spz (phones), objects/, front/, timeline.json, tracks.json
  media/              share video, thumbnails
  DEPLOY.md           how to upload it

--lite DIR holds <folder>.static_lite.spz per scene: the same scene exported with --max-static 1000000 (phones and
small-memory devices load it; the viewer picks it automatically, ?lite=0/1 forces). --thumbs DIR holds <name>.jpg.
"""
import argparse
import gzip
import json
import os
import shutil
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (name in the site, exported folder in <src>/web3d, title, source line, start time of the link (s))
SCENES = [
    ("pittsburgh", "av2-04994d08-gs", "Pittsburgh, Strip District", "Argoverse 2 · 7 cameras · trained splat map", 0),
    ("miami", "av2-182ba3f7-gs", "Miami", "Argoverse 2 · 7 cameras · trained splat map", 0),
]
VIDEO = ("reality_av2-04994d08_share3.mp4", "pittsburgh.mp4", "pittsburgh")
CREDITS = ("A fan-made DIY project inspired by the Reality View in Tesla FSD v15. Not affiliated with or endorsed by Tesla. "
           "Scenes: Argoverse 2 (Argo AI, CC BY-NC-SA 4.0, non-commercial). Our car: third-party 3D model of a 2024 Model 3, "
           "provenance and licence unverified. Other vehicles: tevy.dev (CC0). Rendering: Spark + three.js (MIT).")


def spz_count(path):
    """number of splats in a (gzip) .spz file"""
    with gzip.open(path, "rb") as f:
        head = f.read(16)
    magic, version, n = struct.unpack("<III", head[:12])
    return n


def tree_bytes(d):
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs)


DEPLOY = """# Deploying the static reality view

Everything in this folder is static: upload it as is. Visitors' browsers do all the rendering (WebGL2).
Size: {total}. The largest single file is {largest}, so every file fits Cloudflare's cache (512 MB limit
on the Free / Pro / Business plans).

## Cloudflare R2
1. Create a bucket (e.g. `reality-view`) and connect a custom domain to it (Settings -> Custom Domains; the domain's
   DNS must be on Cloudflare). Do not share the `r2.dev` URL: it is rate limited and not cached.
2. Create an R2 API token (Object Read & Write) and an rclone remote `r2` (type s3, provider Cloudflare, your account's
   endpoint `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).
3. Upload:

       rclone copy . r2:reality-view/ --exclude DEPLOY.md --header-upload "Cache-Control: public, max-age=86400" -P

4. Open `https://<your domain>/index.html`. (R2 does not map `/` to `index.html` by itself: link to `/index.html`, or add
   a Transform Rule that rewrites `/` to `/index.html`.)

Egress (downloads) is free on R2; reads count as Class B requests (10 million a month free).

## On your website
- Simplest: link to the page above, or embed it:
  `<iframe src="https://<your domain>/index.html" style="width:100%;aspect-ratio:16/10;border:0" allow="fullscreen"></iframe>`
- Or copy this whole folder into your site's public directory (any static host works; no special headers needed).
- Pages on one domain, data on another (R2): open the viewer with an absolute scene URL,
  `viewer3d.html?d=https://<r2 domain>/scenes/pittsburgh`, and allow your site's origin on the bucket
  (R2 -> bucket -> Settings -> CORS policy):

      [{{"AllowedOrigins": ["https://<your site>"], "AllowedMethods": ["GET", "HEAD"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 86400}}]

## Notes
- three.js, Spark and the KTX2 transcoder load from cdn.jsdelivr.net (pinned versions).
- Phones and devices with <= 4 GB memory load `static_lite.spz` (~1M splats); `?lite=0` / `?lite=1` forces it.
- Scenes: {scenes}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "out", "all"))
    ap.add_argument("--lite", default=os.path.join(ROOT, "out", "lite"))
    ap.add_argument("--thumbs", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "site"))
    a = ap.parse_args()
    tmp = a.out.rstrip("/") + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "scenes"))
    os.makedirs(os.path.join(tmp, "media"))
    shutil.copy(os.path.join(ROOT, "viewer", "viewer3d.html"), tmp)
    os.makedirs(os.path.join(tmp, "assets"))
    for f in ("car.glb", "car.json"):
        shutil.copy(os.path.join(a.src, "assets", f), os.path.join(tmp, "assets", f))
    shutil.copytree(os.path.join(a.src, "assets", "traffic"), os.path.join(tmp, "assets", "traffic"))

    site = {"scenes": [], "video": None, "credits": CREDITS}
    for name, folder, title, source, t0 in SCENES:
        src = os.path.join(a.src, "web3d", folder)
        if not os.path.isfile(os.path.join(src, "timeline.json")):
            print(f"skip {name}: no {src}/timeline.json")
            continue
        dst = os.path.join(tmp, "scenes", name)
        shutil.copytree(src, dst)
        tl = json.load(open(os.path.join(dst, "timeline.json")))
        lite = os.path.join(a.lite, folder + ".static_lite.spz")
        lite_bytes = None
        if os.path.isfile(lite):
            shutil.copy(lite, os.path.join(dst, "static_lite.spz"))
            tl["static_lite"], tl["n_static_lite"] = "static_lite.spz", spz_count(lite)
            json.dump(tl, open(os.path.join(dst, "timeline.json"), "w"), separators=(",", ":"))
        full = tree_bytes(dst) - (os.path.getsize(os.path.join(dst, "static_lite.spz")) if "static_lite" in tl else 0)
        if "static_lite" in tl:
            lite_bytes = full - os.path.getsize(os.path.join(dst, tl.get("static", "static.spz"))) + \
                os.path.getsize(os.path.join(dst, "static_lite.spz"))
        dur = tl["frames"][-1]["t"] - tl["frames"][0]["t"]
        thumb = os.path.join(a.thumbs, name + ".jpg") if a.thumbs else ""
        if thumb and os.path.isfile(thumb):
            shutil.copy(thumb, os.path.join(tmp, "media", name + ".jpg"))
            thumb = f"media/{name}.jpg"
        else:
            thumb = ""
        n = tl.get("n_static", 0)
        site["scenes"].append({"name": name, "dir": f"scenes/{name}", "title": title, "t": t0, "thumb": thumb,
                               "meta": f"{source} · {n / 1e6:.1f}M splats", "duration": round(dur, 1),
                               "bytes": full, "bytes_lite": lite_bytes})
        print(f"{name}: {folder}, {n / 1e6:.2f}M splats, {full / 1e6:.0f} MB"
              + (f" (lite {tl['n_static_lite'] / 1e6:.2f}M splats, {lite_bytes / 1e6:.0f} MB)" if lite_bytes else ""))
    vsrc, vname, vposter = VIDEO
    if os.path.isfile(os.path.join(a.src, vsrc)):
        shutil.copy(os.path.join(a.src, vsrc), os.path.join(tmp, "media", vname))
        poster = f"media/{vposter}.jpg" if os.path.isfile(os.path.join(tmp, "media", vposter + ".jpg")) else ""
        site["video"] = {"src": f"media/{vname}", "poster": poster}

    page = open(os.path.join(ROOT, "viewer", "site_index.html")).read()
    a0, a1 = page.index("/*SITE*/") + len("/*SITE*/"), page.index("/*END*/")
    page = page[:a0] + json.dumps(site, ensure_ascii=False).replace("</", "<\\/") + page[a1:]
    open(os.path.join(tmp, "index.html"), "w").write(page)

    files = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs]
    total = sum(os.path.getsize(f) for f in files)
    big = max(files, key=os.path.getsize)
    largest = f"{os.path.relpath(big, tmp)} ({os.path.getsize(big) / 1e6:.0f} MB)"
    open(os.path.join(tmp, "DEPLOY.md"), "w").write(DEPLOY.format(
        total=f"{total / 1e6:.0f} MB in {len(files) + 1} files", largest=largest,
        scenes=", ".join(s["name"] for s in site["scenes"])))
    shutil.rmtree(a.out, ignore_errors=True)
    os.replace(tmp, a.out)
    print(f"-> {a.out}: {total / 1e6:.0f} MB, {len(files) + 1} files; largest {largest}")


if __name__ == "__main__":
    main()
