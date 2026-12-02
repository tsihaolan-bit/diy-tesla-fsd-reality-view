"""Make the repaired KITTI map open in the existing local web viewer or by double-click."""
import argparse
import base64
import hashlib
import json
from pathlib import Path


def build(private):
    site = private / "kitti-v75/site"
    source = (site / "KITTI-0009-static.html").read_text(encoding="utf-8")
    export = private / "kitti-coverage-d9a109460bc22fe5"
    data = (export / "scene/static.spz").read_bytes()
    receipt = json.loads((export / "result.json").read_bytes())
    assert hashlib.sha256(data).hexdigest() == receipt["outputs"]["scene/static.spz"]
    count = json.loads((export / "scene/timeline.json").read_bytes())["n_static"]
    scene = dict(label="修复后的静态地图", count=count, data=base64.b64encode(data).decode("ascii"))
    left, marker, rest = source.partition("const scenes=")
    _, after, right = rest.partition(", select=document")
    if not (marker and after):
        raise ValueError("Unexpected offline viewer template")
    page = left + marker + json.dumps([scene], ensure_ascii=False) + after + right
    page = page.replace("KITTI 0009 静态地图", "KITTI 0009 修复后的静态地图")
    page = page.replace('<select aria-label="地图版本"', '<select hidden aria-label="地图版本"')
    poses = json.loads((private / "kitti-v77/sky-fix/follow-all/frames.json").read_bytes())
    camera = min(poses, key=lambda row: abs(row["time"] - 2.5))["camera"]
    if page.count(";wide();") != 1:
        raise ValueError("Missing viewer camera initialization")
    initial = f';c.target.fromArray({camera["ctr"]});camera.position.fromArray({camera["eye"]});c.update();'
    page = page.replace(";wide();", initial)
    path = site / "KITTI-0009-repaired.html"
    staging = path.with_suffix(".html.tmp")
    staging.write_text(page, encoding="utf-8")
    staging.replace(path)
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    build(parser.parse_args().private.resolve())
