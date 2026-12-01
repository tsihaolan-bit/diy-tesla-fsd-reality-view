"""Serve the Agent E observer and a thin runtime extension of DIY viewer3d.html."""

import argparse
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .catalog import Library, MEDIA, read_json, relative

MODULE = Path(__file__).resolve().parent
ROOT = MODULE.parents[1]
STATIC = MODULE / "static"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unsupported upstream viewer revision: {old[:75]}")
    return text.replace(old, new)


def extended_viewer(upstream, local_dependencies):
    text = upstream.read_text(encoding="utf-8")
    if local_dependencies:
        text = text.replace("https://cdn.jsdelivr.net/npm/three@0.180.0/", "/deps/three/")
        text = text.replace("https://cdn.jsdelivr.net/npm/@sparkjsdev/spark@2.4.0/", "/deps/spark/")
    text = replace_once(text, "</style>", """
  #bar, #hud, #front { display:none !important; }
  </style>""")
    # Object I/O moves to the prepare/activate boundary in the extension.
    text = replace_once(text, "    objRequest(fi);", "")
    photo_line = next(line for line in text.splitlines() if line.startswith("    if (fr.front) { frontImg.src"))
    text = replace_once(text, photo_line, "")
    text = replace_once(text, "renderer.setAnimationLoop(frame);", "renderer.setAnimationLoop(observerFrame);")
    text = replace_once(text, "dbg.ready = true; dbg.nStatic", "dbg.ready = true; requestDraw(); dbg.nStatic")
    # All geometry views use the parent's explicit snapshots and the original presets.
    text = replace_once(text, "boot().catch(fail);",
                        (STATIC / "bridge.js").read_text(encoding="utf-8") + "\nboot().catch(fail);")
    return text.encode()


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, library, dependencies, rendered, **kwargs):
        self.library = library
        self.dependencies = dependencies
        self.rendered = rendered
        super().__init__(*args, **kwargs)

    def payload(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def file(self, path):
        suffix = path.suffix[1:].lower()
        mime = {
            **MEDIA, "spz": "application/octet-stream", "json": "application/json",
            "js": "text/javascript", "mjs": "text/javascript", "css": "text/css",
            "html": "text/html; charset=utf-8", "wasm": "application/wasm",
        }.get(suffix)
        if not mime:
            raise FileNotFoundError
        self.payload(path.read_bytes(), mime)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/library.json":
                self.payload(json.dumps({"scenes": self.library.scenes}).encode(), "application/json")
            elif path == "/render/viewer3d.html":
                self.payload(self.rendered, "text/html; charset=utf-8")
            elif path == "/upstream/viewer3d.html":
                self.file(ROOT / "viewer/viewer3d.html")
            elif path in {"/", "/observer.mjs", "/state.mjs", "/style.css"}:
                self.file(STATIC / ("index.html" if path == "/" else path[1:]))
            elif match := re.fullmatch(r"/bundles/(\d+)/(.+)", path):
                self.file(self.library.bundle_assets[int(match[1])][match[2]])
            elif match := re.fullmatch(r"/layers/(\d+)", path):
                self.file(self.library.layer_assets[match[1]])
            elif self.dependencies and (match := re.fullmatch(r"/deps/(three|spark)/(.+)", path)):
                package = "three" if match[1] == "three" else "@sparkjsdev/spark"
                self.file(relative(self.dependencies / package, match[2]))
            else:
                self.send_error(404)
        except (KeyError, ValueError, FileNotFoundError):
            self.send_error(404)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--library", type=Path, help="v0.1 observer library JSON")
    source.add_argument("--bundle", type=Path, help="unmodified single DIY web export")
    source.add_argument("--d-export", type=Path, help="D output directory containing web/index.json and build/")
    parser.add_argument("--deps", type=Path, help="private node_modules containing upstream's pinned packages")
    parser.add_argument("--port", type=int, default=8775)
    args = parser.parse_args()
    library = Library(manifest=args.library, bundle=args.bundle, d_export=args.d_export)
    if args.deps:
        for package, version in (("three", "0.180.0"), ("@sparkjsdev/spark", "2.4.0")):
            if read_json(args.deps / package / "package.json")["version"] != version:
                parser.error(f"{package} must be {version}")
    rendered = extended_viewer(ROOT / "viewer/viewer3d.html", bool(args.deps))
    handler = partial(Handler, library=library, dependencies=args.deps, rendered=rendered)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Observer: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
