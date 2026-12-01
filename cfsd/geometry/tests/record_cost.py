"""Time a new process per build/export and index-only replay against persisted snapshots."""

import argparse
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter_ns
import numpy as np
from ..inputs import read, write
from ..replay import ReplayIndex


def timed_cli(args):
    start = perf_counter_ns()
    subprocess.run(
        [sys.executable, "-m", "cfsd.geometry", *map(str, args)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return (perf_counter_ns() - start) / 1e6


def measure(work, outputs):
    result = {}
    for variant, interval in (("short", 15), ("full", 100)):
        root = outputs / ("common-" + variant)
        pack = root / "build"
        web = root / "web"
        build = timed_cli(
            [
                "build",
                work / (variant + "-rig") / "observations.json",
                pack,
                "--require-sync",
                "--key-every",
                interval,
                "--front-camera",
                "front",
                "--voxel",
                0.12,
                "--conservative",
            ]
        )
        export = timed_cli(["export", pack, web])
        epochs = [
            int(g["observed_until_ns"]) for g in read(web / "trajectory.json")["groups"]
        ]
        cold = timed_cli(["replay", web, "--at-ns", epochs[-1]])
        start = perf_counter_ns()
        cache = ReplayIndex(web)
        init = (perf_counter_ns() - start) / 1e6
        latencies = []
        for t in epochs:
            start = perf_counter_ns()
            r = cache.lookup(t)
            latencies.append((perf_counter_ns() - start) / 1e6)
            assert int(r["observation_cutoff_ns"]) <= t
        sizes = {
            k: sum(p.stat().st_size for p in (root / k).rglob("*") if p.is_file())
            for k in ("build", "web")
        }
        result[variant] = dict(
            build_ms=build,
            export_ms=export,
            cold_process_replay_ms=cold,
            warm_cache_init_ms=init,
            hot_index_only_ms=latencies,
            hot_p50_ms=float(np.median(latencies)),
            hot_p95_ms=float(np.quantile(latencies, 0.95)),
            bytes=sizes,
            snapshots=len(cache.rows),
            epochs=len(epochs),
        )
    cpu = next(
        (
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        platform.machine(),
    )
    result["environment"] = dict(
        cpu=cpu,
        python=platform.python_version(),
        numpy=np.__version__,
        notes="Single process per CLI, OPENBLAS/OMP=1. OS page cache not flushed. Hot lookup returns a row only.",
    )
    write(outputs / "cost.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("outputs", type=Path)
    a = p.parse_args()
    measure(a.work, a.outputs)
