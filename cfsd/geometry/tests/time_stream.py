"""Measure the D CLI including imports and simultaneous parent/exporter RSS on Linux."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns, sleep


def rss_kib(group):
    pages = 0
    for status in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = status.read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) == group:
                pages += int(fields[21])
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return pages * os.sysconf("SC_PAGE_SIZE") // 1024


def measure(source, output, duration):
    command = [
        sys.executable,
        "-m",
        "cfsd.geometry.stream",
        str(source),
        str(output),
        "--duration-s",
        str(duration),
    ]
    start = perf_counter_ns()
    peak = 0
    with subprocess.Popen(
        command, stdout=subprocess.DEVNULL, start_new_session=True
    ) as proc:
        while proc.poll() is None:
            peak = max(peak, rss_kib(proc.pid))
            sleep(0.01)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, command)
    if not peak:
        raise RuntimeError("Linux process-group RSS measurement unavailable")
    elapsed = (perf_counter_ns() - start) / 1e6
    sizes = {
        kind: sum(f.stat().st_size for f in (output / kind).rglob("*") if f.is_file())
        for kind in ("build", "web")
    }
    return dict(
        duration_s=duration,
        process_wall_ms=elapsed,
        tree_peak_rss_kib_sampled=peak,
        polling_interval_s=0.01,
        logical_bytes=sizes,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("duration", type=float)
    a = p.parse_args()
    print(json.dumps(measure(a.source, a.output, a.duration), indent=2))
