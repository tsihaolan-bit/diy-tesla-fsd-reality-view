"""Serve the Agent E observer and a thin runtime extension of DIY viewer3d.html."""

import argparse
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .catalog import Library, MEDIA, read_json, relative
from .raster import ppm_as_png

MODULE = Path(__file__).resolve().parent
ROOT = MODULE.parents[1]
STATIC = MODULE / "static"
OFFLINE_CSP = (
    "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' blob:; "
    "style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; connect-src 'self' data: blob:; "
    "object-src 'none'; base-uri 'none'; form-action 'none'"
)
PINS = {
    "three": ("0.180.0", ("build/three.module.js", "build/three.core.js",
             "examples/jsm/controls/OrbitControls.js", "examples/jsm/geometries/RoundedBoxGeometry.js",
             "examples/jsm/loaders/GLTFLoader.js", "examples/jsm/loaders/KTX2Loader.js",
             "examples/jsm/environments/RoomEnvironment.js", "examples/jsm/libs/meshopt_decoder.module.js")),
    "@sparkjsdev/spark": ("2.4.0", ("dist/spark.module.min.js",)),
}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unsupported upstream viewer revision: {old[:75]}")
    return text.replace(old, new)


def local_imports(text):
    return (text.replace("https://cdn.jsdelivr.net/npm/three@0.180.0/", "/deps/three/")
            .replace("https://cdn.jsdelivr.net/npm/@sparkjsdev/spark@2.4.0/", "/deps/spark/"))


def extended_viewer(upstream, local_dependencies):
    text = upstream.read_text(encoding="utf-8")
    if local_dependencies:
        text = local_imports(text)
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
    def __init__(self, *args, library, dependencies, rendered, offline=False, **kwargs):
        self.library = library
        self.dependencies = dependencies
        self.rendered = rendered
        self.offline = offline
        super().__init__(*args, **kwargs)

    def payload(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        if self.offline:
            self.send_header("Content-Security-Policy", OFFLINE_CSP)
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
        payload = path.read_bytes()
        if suffix == "ppm":
            payload = ppm_as_png(payload)
        self.payload(payload, mime)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/library.json":
                self.payload(json.dumps({"scenes": self.library.scenes}).encode(), "application/json")
            elif path == "/render/viewer3d.html":
                self.payload(self.rendered, "text/html; charset=utf-8")
            elif path == "/upstream/viewer3d.html":
                upstream = ROOT / "viewer/viewer3d.html"
                if self.offline:
                    self.payload(local_imports(upstream.read_text(encoding="utf-8")).encode(),
                                 "text/html; charset=utf-8")
                else:
                    self.file(upstream)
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
    parser.add_argument("--b-capture", type=Path, help="B normalized output with snapshot.json and rig.json (for --d-export)")
    parser.add_argument("--deps", type=Path, help="private node_modules containing upstream's pinned packages")
    parser.add_argument("--offline", action="store_true", help="require matching local dependencies and reject external page resources")
    parser.add_argument("--inspect", action="store_true", help="print the normalized catalog and exit")
    parser.add_argument("--port", type=int, default=8775)
    args = parser.parse_args()
    if args.b_capture and not args.d_export:
        parser.error("--b-capture requires --d-export; --library v2.0 can declare b_capture")
    if args.offline and not args.deps:
        parser.error("--offline requires --deps pointing to pinned local node_modules")
    try:
        library = Library(manifest=args.library, bundle=args.bundle, d_export=args.d_export, b_capture=args.b_capture)
        if args.deps:
            for package, (version, files) in PINS.items():
                root = args.deps / package
                if read_json(root / "package.json")["version"] != version:
                    raise ValueError(f"{package} must be {version}")
                absent = next((name for name in files if not (root / name).is_file()), None)
                if absent:
                    raise ValueError(f"Missing pinned file: {package}/{absent}")
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))
    if args.inspect:
        print(json.dumps({"scenes": library.scenes}, ensure_ascii=False))
        return
    rendered = extended_viewer(ROOT / "viewer/viewer3d.html", bool(args.deps))
    handler = partial(Handler, library=library, dependencies=args.deps, rendered=rendered, offline=args.offline)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Observer: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
