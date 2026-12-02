"""Keep one isolated copy of the upstream CLI warm for a serial live consumer."""

import json
from contextlib import contextmanager, redirect_stdout
import subprocess
import sys
from .pipeline import EXPORTER


@contextmanager
def worker():
    with subprocess.Popen(
        [sys.executable, "-u", "-m", "cfsd.geometry.export_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:

        def export(bundle, destination):
            child.stdin.write(json.dumps([str(bundle), str(destination)]) + "\n")
            child.stdin.flush()
            if child.stdout.readline() != "OK\n":
                raise RuntimeError("SPZ exporter exited before acknowledgement")

        try:
            yield export
        finally:
            child.stdin.close()


if __name__ == "__main__":
    import runpy

    with redirect_stdout(sys.stderr):
        entry = runpy.run_path(str(EXPORTER))["main"]
    for line in sys.stdin:
        src, dst = json.loads(line)
        sys.argv = [str(EXPORTER), src, dst, "--no-tracks"]
        with redirect_stdout(sys.stderr):
            entry()
        print("OK", flush=True)
