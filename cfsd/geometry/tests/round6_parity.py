"""Compare published geometry and history across implementations, including NPZ members."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def signature(live):
    files = {}
    for tree in ("web", "build"):
        for file in (live / tree).rglob("*"):
            if file.is_file():
                files[file.relative_to(live).as_posix()] = digest(file)
        # Published checkpoints are directory symlinks in live sessions.
        for row in read(live / tree / "index.json")["snapshots"]:
            folder = live / tree / row["path"]
            for file in folder.rglob("*"):
                if not file.is_file():
                    continue
                key = file.relative_to(live).as_posix()
                if file.suffix == ".npz":
                    with ZipFile(file) as z:
                        files[key] = {
                            n: hashlib.sha256(z.read(n)).hexdigest()
                            for n in sorted(z.namelist())
                        }
                else:
                    files[key] = digest(file)
    return files


def compare(a, b):
    left, right = signature(a), signature(b)
    changed = sorted(
        k for k in left.keys() | right.keys() if left.get(k) != right.get(k)
    )
    return dict(
        files=len(left),
        changed=changed,
        tree_sha256=hashlib.sha256(
            json.dumps(left, sort_keys=True).encode()
        ).hexdigest(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("a", "b", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    result = compare(a.a, a.b)
    write(a.out, result)
    if result["changed"]:
        raise SystemExit("published trees differ")
