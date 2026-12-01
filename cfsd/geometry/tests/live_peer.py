"""Poll a fixed E live reader as a separate D process consumes B's published receipts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from cfsd.geometry.inputs import write


def observe(feed, output):
    from cfsd.viewer.live import LiveLibrary

    live = LiveLibrary(output, None)
    states = []

    def sample():
        d = json.loads(live.response())
        state = dict(
            status=d["status"],
            revision=d["revision"],
            sequence=d.get("sequence"),
            cutoff_ns=d.get("cutoff_ns"),
            error=d.get("error"),
        )
        if not states or state != states[-1]:
            states.append(state)

    sample()
    with subprocess.Popen(
        [sys.executable, "-m", "cfsd.geometry.session_follow", str(feed), str(output)],
        stdout=subprocess.DEVNULL,
    ) as worker:
        while worker.poll() is None:
            sample()
            time.sleep(0.025)
        if worker.returncode:
            raise subprocess.CalledProcessError(worker.returncode, worker.args)
    sample()
    assert states[0]["status"] == "waiting" and states[-1]["status"] == "live"
    assert len(live.scenes[0]["snapshots"]) == 7
    return dict(
        states=states,
        final_snapshots=len(live.scenes[0]["snapshots"]),
        discarded=live.discarded,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("feed", "output", "report"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    write(a.report, observe(a.feed, a.output))
