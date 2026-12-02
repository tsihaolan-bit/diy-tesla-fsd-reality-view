"""Serve the Agent E observer and a thin runtime extension of DIY viewer3d.html."""

import argparse
from functools import partial
from hashlib import file_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .catalog import Library, MEDIA, ns, read_json, relative
from .live import LiveLibrary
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
             "examples/jsm/environments/RoomEnvironment.js", "examples/jsm/libs/meshopt_decoder.module.js",
             "examples/jsm/utils/WorkerPool.js", "examples/jsm/libs/ktx-parse.module.js",
             "examples/jsm/libs/zstddec.module.js", "examples/jsm/math/ColorSpaces.js",
             "examples/jsm/utils/BufferGeometryUtils.js", "examples/jsm/postprocessing/Pass.js")),
    "@sparkjsdev/spark": ("2.4.0", ("dist/spark.module.min.js",)),
}
A_VENDOR_LOCK = "8370fe740ee2b508b0c87a0031e1417f0a343c05c8dfcd7abe5295cea497cdf1"


def dependencies_for(npm, a_package):
    if a_package:
        root = relative(a_package, "web")
        manifest = read_json(relative(a_package, "package_manifest.json"))
        if manifest.get("schema_version") != 1 or manifest.get("vendor_lock_sha256") != A_VENDOR_LOCK:
            raise ValueError("A package does not use the supported Three.js/Spark dependency lock")
        assets = {name: expected for name, expected in manifest["files"].items() if name.startswith("vendor/")}
        for package, (_, files) in PINS.items():
            for name in (*files, "LICENSE"):
                key = f"vendor/{package}/{name}"
                if key not in assets:
                    raise ValueError(f"Missing pinned entry in A package: {key}")
        for name, expected in assets.items():
            with relative(root, name).open("rb") as data:
                if file_digest(data, "sha256").hexdigest() != expected:
                    raise ValueError(f"A package dependency SHA-256 differs: {name}")
        return relative(root, "vendor")
    if npm:
        for package, (version, files) in PINS.items():
            root = relative(npm, package)
            if read_json(root / "package.json")["version"] != version:
                raise ValueError(f"{package} must be {version}")
            absent = next((name for name in files if not (root / name).is_file()), None)
            if absent:
                raise ValueError(f"Missing pinned file: {package}/{absent}")
    return npm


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
    text = replace_once(text, "renderer.setAnimationLoop(frame);",
                        'if (qs.get("quiet") !== "1") renderer.setAnimationLoop(observerFrame);')
    text = replace_once(text, "  const stat = new SplatMesh({", "  measureStaticStart();\n  const stat = new SplatMesh({")
    text = replace_once(text, "dbg.ready = true; dbg.nStatic",
                        "measureStaticReady(); dbg.ready = true; requestDraw(); dbg.nStatic")
    text = replace_once(text, "p.z = grdA[i] + (grdA[j] - grdA[i]) * a;",
                        'if (qs.get("anchor") !== "camera") p.z = grdA[i] + (grdA[j] - grdA[i]) * a;')
    text = replace_once(text, "  car.add(carShadow(tl.car || {}));", """
  if (qs.get("anchor") === "camera") {
    markSensor();
    PRESETS.tesla = { cam: [-0.65, 0.35, 0], tgt: [1.4, 0, 0] };
    PRESETS.side = { cam: [-0.55, 0.4, 1.15], tgt: [1.2, 0, 0] };
    PRESETS.top = { cam: [0.7, 3.3, 0], tgt: [1.05, 0, 0] };
  } else {
  car.add(carShadow(tl.car || {}));""")
    text = replace_once(text, '    .catch((e) => { dbg.errors.push("car glb: " + e); });',
                        '    .catch((e) => { dbg.errors.push("car glb: " + e); });\n  }')
    text = replace_once(text, "const spark = new SparkRenderer", "let spark = new SparkRenderer")
    text = replace_once(text, "  world.add(stat);", """  stat.userData.snapshotId = tl.title;
  world.add(stat);
  if (qs.get("resident") === "1") frontMap = { mesh: stat, spark, timeline: tl };""")
    text = replace_once(text, "  world.add(objMesh);",
                        "  objMesh.userData.snapshotId = tl.title;\n  world.add(objMesh);")
    # All geometry views use the parent's explicit snapshots and the original presets.
    text = replace_once(text, "boot().catch(fail);",
                        (STATIC / "resident.js").read_text(encoding="utf-8") + "\n" +
                        (STATIC / "bridge.js").read_text(encoding="utf-8") + "\nboot().catch(fail);")
    return text.encode()


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, library, dependencies, rendered, offline=False, **kwargs):
        self.library = library
        self.dependencies = dependencies
        self.rendered = rendered
        self.offline = offline
        super().__init__(*args, **kwargs)

    def payload(self, data, content_type, status=200, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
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
        if mime.startswith("video/") and self.headers.get("Range"):
            first, last = video_range(self.headers["Range"], len(payload))
            length = len(payload)
            if first >= last:
                self.payload(b"", mime, 416, {"Content-Range": f"bytes */{length}"})
                return
            self.payload(payload[first:last], mime, 206,
                         {"Content-Range": f"bytes {first}-{last - 1}/{length}", "Accept-Ranges": "bytes"})
        else:
            self.payload(payload, mime)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/library.json":
                self.payload(json.dumps({"scenes": self.library.scenes}).encode(), "application/json")
            elif path == "/live.json" and isinstance(self.library, LiveLibrary):
                self.payload(self.library.response(), "application/json")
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
            elif path in {"/sync", "/sync/", "/sync.mjs", "/sync.css", "/generated.mjs"}:
                self.file(STATIC / ("sync.html" if path.rstrip("/") == "/sync" else path[1:]))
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


def video_range(field, length):
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", field)
    if not match or not any(match.groups()):
        return 0, 0
    left, right = match.groups()
    if not left:
        return max(0, length - int(right)), length
    return int(left), min(length, int(right) + 1) if right else length


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--library", type=Path, help="v0.1 observer library JSON")
    source.add_argument("--bundle", type=Path, help="unmodified single DIY web export")
    source.add_argument("--d-export", type=Path, help="D output directory containing web/index.json and build/")
    source.add_argument("--live-export", type=Path, help="D session directory, which may not exist yet")
    parser.add_argument("--b-capture", type=Path, help="B normalized output with snapshot.json and rig.json (for --d-export)")
    parser.add_argument("--c-results", type=Path, help="optional C enhancement index directory (for --d-export)")
    parser.add_argument("--c-review", type=Path, help="optional C side comparison directory with layers.json")
    parser.add_argument("--generated-review", type=Path, help="optional fixed-camera result with generated.json")
    parser.add_argument("--final-cutoff-ns", help="expected final D geometry cutoff of this live session")
    parser.add_argument("--link-delay-ms", type=int, help="display the packet feeder's configured application delay")
    deps = parser.add_mutually_exclusive_group()
    deps.add_argument("--deps", type=Path, help="private node_modules containing upstream's pinned packages")
    deps.add_argument("--a-package", type=Path, help="A's hash-locked offline package root (local vendor resources)")
    parser.add_argument("--offline", action="store_true", help="require matching local dependencies and reject external page resources")
    parser.add_argument("--inspect", action="store_true", help="print the normalized catalog and exit")
    parser.add_argument("--port", type=int, default=8775)
    args = parser.parse_args()
    if (args.b_capture or args.c_results or args.c_review or args.generated_review) and not (args.d_export or args.live_export):
        parser.error("--b-capture and --c-results require a D export or equivalent fields in --library v2.0")
    if args.final_cutoff_ns is not None and not args.live_export:
        parser.error("--final-cutoff-ns applies only to --live-export")
    if args.link_delay_ms is not None and (not args.live_export or not 0 <= args.link_delay_ms <= 30000):
        parser.error("--link-delay-ms needs --live-export and an integer in [0, 30000]")
    if args.offline and not (args.deps or args.a_package):
        parser.error("--offline requires --deps or --a-package with pinned local JavaScript")
    try:
        if args.live_export:
            final_cutoff = ns(args.final_cutoff_ns) if args.final_cutoff_ns is not None else None
            library = LiveLibrary(args.live_export, args.b_capture, args.c_results, final_cutoff, args.c_review,
                                  link_delay_ms=args.link_delay_ms, generated_review=args.generated_review)
        else:
            library = Library(manifest=args.library, bundle=args.bundle, d_export=args.d_export,
                              b_capture=args.b_capture, c_results=args.c_results, c_review=args.c_review,
                              generated_review=args.generated_review)
        dependencies = dependencies_for(args.deps, args.a_package)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))
    if args.inspect:
        print(library.response().decode() if args.live_export else
              json.dumps({"scenes": library.scenes}, ensure_ascii=False))
        return
    rendered = extended_viewer(ROOT / "viewer/viewer3d.html", bool(dependencies))
    handler = partial(Handler, library=library, dependencies=dependencies, rendered=rendered, offline=args.offline)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Observer: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
