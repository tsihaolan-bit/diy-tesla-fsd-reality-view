"""Re-run the dual-camera route with an out-of-order arrival, pause and killed writer."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from cfsd.geometry.inputs import read, write
from cfsd.geometry.packets import packets
from cfsd.geometry.session import apply, digest
from cfsd.geometry.tests.round2_common import relative_files


def compare(rig, baseline, work):
    feed = work / "arrivals"
    out = work / "live"
    results = {}
    source = iter(packets(rig, feed, ["front", "left"], 30))
    with (work / "ack.jsonl").open("w") as log:

        def submit(path):
            response = apply(out, path)
            log.write(json.dumps(response) + "\n")
            log.flush()

        for path in source:
            seq = int(path.parent.name)
            if seq == 50:
                stable = read(out / "web/index.json")
                late = next(source)
                try:
                    submit(late)
                except ValueError as e:
                    results["out_of_order"] = str(e)
                else:
                    raise AssertionError("future batch admitted")
                time.sleep(0.2)
                assert read(out / "web/index.json") == stable
                with (out / ".lock").open() as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    try:
                        submit(path)
                    except BlockingIOError as e:
                        results["backpressure"] = str(e)
                    else:
                        raise AssertionError("parallel writer admitted")
                submit(path)
                submit(late)
                repeat = apply(out, path)
                assert repeat["status"] == "duplicate"
                results["delayed_repeat"] = repeat
            elif seq == 125:
                old = read(out / "latest/event.json")
                run = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        __name__
                        if __name__ != "__main__"
                        else "cfsd.geometry.tests.session_faults",
                        "--kill-before-publish",
                        str(out),
                        str(path),
                    ]
                )
                assert run.returncode == 79 and old == read(out / "latest/event.json")
                ack = apply(out, path)
                assert ack["status"] == "recovered"
                results["killed_writer"] = dict(
                    exit=79, visible_before_retry=old["sequence"], retry=ack
                )
            else:
                submit(path)
    assert read(baseline / "web/index.json") == read(out / "web/index.json")
    assert read(baseline / "web/trajectory.json") == read(out / "web/trajectory.json")
    counts = {}
    for row in read(out / "web/index.json")["snapshots"]:
        for kind in ("web", "build"):
            sub = Path(kind) / row["path"]
            files = relative_files(out / sub)
            assert files == relative_files(baseline / sub)
            counts[str(sub)] = len(files)
    results.update(
        identical_files=counts,
        trajectory_groups=len(read(out / "web/trajectory.json")["groups"]),
        index_sha256=digest(out / "web/index.json"),
    )
    return results


if __name__ == "__main__":
    if sys.argv[1] == "--kill-before-publish":
        from cfsd.geometry import session

        session.commit_view = lambda *args: os._exit(79)
        session.apply(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        p = argparse.ArgumentParser(description=__doc__)
        for k in ("rig", "baseline", "work", "report"):
            p.add_argument(k, type=Path)
        a = p.parse_args()
        a.work.mkdir(parents=True)
        write(a.report, compare(a.rig, a.baseline, a.work))
