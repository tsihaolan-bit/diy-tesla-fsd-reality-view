"""Interrupt a consumer after a released prefix, then replay the complete original journal."""

from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys
import time
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def verify(feed, reference, work):
    work.mkdir(parents=True)
    view = work / "feed"
    view.mkdir()
    out = work / "live"
    lines = (feed / "receipts.jsonl").read_bytes().splitlines(keepends=True)

    def publish(rows):
        for line in rows:
            chunk = Path(json.loads(line)["path"]).parent
            if not (view / chunk).exists():
                shutil.copytree(feed / chunk, view / chunk)
        with (view / "receipts.jsonl").open("ab") as f:
            f.writelines(rows)

    shutil.copyfile(feed / "feed.json", view / "feed.json")
    publish(lines[:18])
    args = [
        sys.executable,
        "-B",
        "-m",
        "cfsd.geometry.session_follow",
        str(view),
        str(out),
        "--warm-export",
        "--packed",
        "--source-ready",
        "--voxel",
        ".075",
        "--samples",
        "7000",
        "--points",
        "48000",
        "--checkpoint-every",
        "20",
    ]
    with subprocess.Popen(args) as p:
        try:
            end = time.monotonic() + 60
            while time.monotonic() < end:
                if p.poll() is not None:
                    raise RuntimeError("consumer exited before interruption")
                log = out / "ack.jsonl"
                if log.exists() and len(log.read_bytes().splitlines()) == 18:
                    break
                time.sleep(0.02)
            else:
                raise TimeoutError("prefix did not finish")
        finally:
            p.terminate()
    assert read(out / "latest/event.json")["sequence"] == 17
    publish(lines[18:])
    shutil.copyfile(feed / "complete.json", view / "complete.json")
    subprocess.run(args, check=True, timeout=90)
    result = read(out / "feed-result.json")
    assert result["duplicates"] == 18 and result["accepted_total"] == 41
    assets = {}
    for name in ["web/index.json", "web/trajectory.json"] + [
        f"{kind}/{s['path']}/{file}"
        for s in read(reference / "web/index.json")["snapshots"]
        for kind, file in [("web", "static.spz"), ("build", "static.ply")]
    ]:
        assert digest(out / name) == digest(reference / name)
        assets[name] = digest(out / name)
    return dict(interrupted_after_sequence=17, result=result, identical=assets)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("feed", "reference", "work", "output"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    write(a.output, verify(a.feed, a.reference, a.work))
