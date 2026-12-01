"""Prepare, verify and serve the original viewer as a local offline fixture."""

import argparse
import functools
import hashlib
import html
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .__main__ import BASELINE, PROFILES, REPO, count_spz, read_json, write_json

LOCK_PATH = Path(__file__).with_name("browser-lock.json")
CDN = "https://cdn.jsdelivr.net/npm/"
LIGHT_POINTS = 55000
LIGHT_DYNAMIC = 3000
VIEWS = {"follow": "tesla", "side": "side", "top": "top"}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' blob:; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "worker-src 'self' blob: data:; connect-src 'self' blob: data:; media-src 'self' blob:")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def matches(path, expected):
    return path.is_file() and digest(path) == expected


def copy_verified(source, target, expected=None):
    expected = expected or digest(source)
    if matches(target, expected):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    shutil.copyfile(source, temporary)
    if not matches(temporary, expected):
        temporary.unlink()
        raise ValueError(f"Source hash disagrees for {source}")
    temporary.replace(target)
    return True


def inventory(root):
    return {
        path.relative_to(root).as_posix(): digest(path)
        for path in sorted(root.rglob("*")) if path.is_file()
    }


def safe_path(root, name):
    relative = Path(name)
    path = (root / relative).resolve()
    if relative.is_absolute() or ".." in relative.parts or not path.is_relative_to(root.resolve()):
        raise ValueError(f"Invalid relative path: {name}")
    return path


def vendor_name(url, lock):
    parsed = urlsplit(url)
    if (not url.startswith(CDN) or parsed.query or parsed.fragment
            or not any(url.startswith(f"{CDN}{name}@{version}/") for name, version in lock["versions"].items())):
        raise ValueError(f"Unexpected dependency URL: {url}")
    return url.removeprefix(CDN).replace("three@0.180.0/", "three/", 1).replace(
        "@sparkjsdev/spark@2.4.0/", "@sparkjsdev/spark/", 1
    )


def dependencies(root, seed_cache, allow_download=True):
    lock = read_json(LOCK_PATH)
    stats = {"reused": [], "seeded": [], "downloaded": []}
    for url, info in lock["files"].items():
        relative = vendor_name(url, lock)
        target = safe_path(root, relative)
        expected = info["sha256"]
        if matches(target, expected):
            stats["reused"].append(relative)
            continue
        cached = seed_cache / hashlib.sha256(url.encode()).hexdigest() if seed_cache else None
        if cached and matches(cached, expected):
            copy_verified(cached, target, expected)
            stats["seeded"].append(relative)
            continue
        if not allow_download:
            raise ValueError(f"Missing verified dependency: {relative}")
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                if response.geturl() != url:
                    raise ValueError(f"Unexpected redirect: {response.geturl()}")
                content = response.read(8_000_001)
            if (len(content) > 8_000_000 or hashlib.sha256(content).hexdigest() != expected
                    or "bytes" in info and info["bytes"] != len(content)):
                raise ValueError("dependency hash or size disagrees with browser-lock.json")
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(target.suffix + ".part")
            temporary.write_bytes(content)
            temporary.replace(target)
            stats["downloaded"].append(relative)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Dependency {relative}: {exc}") from exc
    return stats


def run_cli(arguments, log):
    started = time.monotonic()
    with log.open("w", encoding="utf-8") as stream:
        child = subprocess.run(arguments, cwd=REPO, stdout=stream, stderr=subprocess.STDOUT,
                               timeout=240, text=True)
    if child.returncode:
        raise ValueError(f"CLI exited {child.returncode}: {log}")
    return round((time.monotonic() - started) * 1000, 3)


def cached_build(root, name, command):
    """Publish a verified source stage only after its CLI succeeds."""
    directory = root / name
    marker = root / f"{name}.json"
    if marker.is_file() and directory.is_dir():
        hashes = read_json(marker)["files"]
        if all(matches(safe_path(directory, path), value) for path, value in hashes.items()):
            return directory, None
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp) / "output"
        elapsed = run_cli(command(stage), root / f"{name}.log")
        hashes = inventory(stage)
        if not hashes:
            raise ValueError(f"Empty source stage: {name}")
        if directory.exists():
            shutil.rmtree(directory)
        stage.replace(directory)
        write_json(marker, {"files": hashes})
    return directory, elapsed


def viewer_document():
    original = (REPO / "viewer/viewer3d.html").read_text(encoding="utf-8")
    for package, version in read_json(LOCK_PATH)["versions"].items():
        original = original.replace(f"{CDN}{package}@{version}/", f"./vendor/{package}/")
    return original


def prepare(args):
    out = args.root
    out.mkdir(parents=True, exist_ok=True)
    settings = out / "settings.json"
    target = {"schema_version": 1, "mode": "original", "profile": args.profile,
              "upstream_sha": BASELINE, "vendor_lock_sha256": digest(LOCK_PATH)}
    if settings.exists() and read_json(settings) != target:
        raise ValueError("Run directory has a different profile or lock; use a new root")
    write_json(settings, target)

    web = out / "web"
    stats = dependencies(web / "vendor", args.seed_cache, not args.no_download)
    source, source_ms = cached_build(out, "source", lambda path: [
        sys.executable, "-B", "-m", "cfsd.repro", "--out", str(path), "--profile", args.profile,
    ])
    lite, lite_ms = cached_build(out, "lite", lambda path: [
        sys.executable, "-B", "tools/export_web3d.py", str(source / "bundle"), str(path),
        "--max-static", str(LIGHT_POINTS), "--obj-max", str(LIGHT_DYNAMIC),
    ])
    assets = {}
    for name, directory in (("synth", source / "web/synth"), ("synth-lite", lite)):
        for relative, sha in inventory(directory).items():
            if copy_verified(directory / relative, web / name / relative, sha):
                assets[f"{name}/{relative}"] = "copied"
    for name in ("LICENSE", "NOTICE"):
        copy_verified(REPO / name, web / name)
    (web / "viewer3d.html").write_text(viewer_document(), encoding="utf-8")
    full = read_json(web / "synth/timeline.json")
    light = read_json(web / "synth-lite/timeline.json")
    tiers = {}
    items = []
    for tier, name, timeline in (("full", "synth", full), ("lite", "synth-lite", light)):
        static = count_spz(web / name / timeline["static"])
        if static != timeline["n_static"]:
            raise ValueError(f"{tier} static SPZ count disagrees with timeline")
        url = f"viewer3d.html?d={name}&car=0&play=0&dpr=0.55"
        tiers[tier] = {"url": url, "source_static_points": full["n_static"], "static_points": static,
                       "dynamic_point_cap": timeline["obj_cap"], "frames": len(timeline["frames"]),
                       "static_sha256": digest(web / name / timeline["static"]),
                       "source_static_sha256": digest(web / "synth" / full["static"])}
        for view, preset in VIEWS.items():
            items.append(f'<li><a href="{html.escape(url + "&view=" + preset)}">{tier} · {view}</a></li>')
    index = '<!doctype html><meta charset="utf-8"><title>DIY offline demo</title>'
    (web / "index.html").write_text(index + "<h1>Synthetic street replay</h1><ul>" + "".join(items) + "</ul>", encoding="utf-8")
    write_json(out / "package_manifest.json", {
        **target, "source": "synthetic", "tiers": tiers,
        "source_snapshot_id": read_json(web / "synth/scene_metadata.json")["snapshot_id"],
        "licenses": {"viewer": "Apache-2.0", "three": "MIT", "@sparkjsdev/spark": "MIT"},
        "files": inventory(web),
    })
    result = {"status": "ready", "error": None, "web": "web", "dependencies": stats,
              "source_build_ms": source_ms, "lite_export_ms": lite_ms, "web_assets_copied": sorted(assets)}
    write_json(out / "prepare_result.json", result)
    return result


def verify(root):
    manifest = read_json(root / "package_manifest.json")
    if manifest.get("schema_version") != 1 or manifest.get("vendor_lock_sha256") != digest(LOCK_PATH):
        raise ValueError("Unsupported package version or dependency lock")
    web = root / "web"
    missing, bad = [], []
    lock = read_json(LOCK_PATH)
    for url, spec in lock["files"].items():
        name = "vendor/" + vendor_name(url, lock)
        if manifest["files"].get(name) != spec["sha256"]:
            bad.append(name)
    for name, expected in manifest["files"].items():
        path = safe_path(web, name)
        if not path.is_file():
            missing.append(name)
        elif digest(path) != expected and name not in bad:
            bad.append(name)
    extra = sorted(set(inventory(web)) - set(manifest["files"]))
    result = {"status": "failed" if missing or bad or extra else "ready",
              "missing": missing, "hash_mismatches": bad, "untracked": extra}
    details = [f"{label}: {', '.join(paths)}" for label, paths in (
        ("Missing", missing), ("Invalid hashes", bad), ("Untracked", extra),
    ) if paths]
    result["error"] = ". ".join(details) or None
    return result


class OfflineHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


def replay(root, port):
    result = verify(root)
    if result["error"]:
        raise ValueError(result["error"])
    handler = functools.partial(OfflineHandler, directory=root / "web")
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "replay"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--profile", choices=PROFILES, default="original")
    parser.add_argument("--seed-cache", type=Path)
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--port", type=int, default=8817)
    args = parser.parse_args()
    args.root = args.root.resolve()
    if args.root.is_relative_to(REPO):
        parser.error("--root must be outside the checkout")
    try:
        if args.action == "replay":
            replay(args.root, args.port)
            return 0
        result = prepare(args) if args.action == "prepare" else verify(args.root)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        result = {"status": "failed", "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False))
    return int(result["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
