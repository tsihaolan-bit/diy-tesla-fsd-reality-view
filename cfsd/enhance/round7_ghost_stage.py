"""Expose the filtered SPZ in an independent E session with identical poses and media."""

import argparse
import shutil
from pathlib import Path

from .d_export import digest
from .frames import read_json, write_json


def stage(scene, fixdir, lockfile, out):
    lock = read_json(lockfile)
    report = read_json(fixdir / "fix.json")
    if report["lock_sha"] != digest(lockfile):
        raise ValueError("unrecognized geometry experiment")
    out.mkdir(parents=True, exist_ok=False)
    shutil.copytree(scene / "build", out / "build")
    web = out / "web"
    web.mkdir()
    rows = {r["snapshot"]: r for r in report["rows"]}
    output_hashes = {}
    for src in (scene / "web").iterdir():
        dst = web / src.name
        if src.name not in rows:
            (shutil.copytree if src.is_dir() else shutil.copyfile)(src, dst)
            continue
        row = rows[src.name]
        candidate = (fixdir / (src.name + ".spz")).resolve()
        if (
            digest(candidate) != row["after_sha"]
            or digest(src / "static.spz") != lock["snapshots"][src.name]
        ):
            raise ValueError("baseline or candidate changed")
        dst.mkdir()
        for item in src.iterdir():
            if item.name == "static.spz":
                shutil.copyfile(candidate, dst / item.name)
            elif item.name == "timeline.json":
                tl = read_json(item)
                if tl["n_static"] != row["points"]:
                    raise ValueError("unrecognized timeline")
                tl["n_static"] = row["kept"]
                write_json(dst / item.name, tl)
            else:
                (shutil.copytree if item.is_dir() else shutil.copyfile)(
                    item, dst / item.name
                )
        output_hashes[src.name] = digest(dst / "static.spz")
    lock["snapshots"] = {k: output_hashes[k] for k in lock["snapshots"]}
    write_json(out / "candidate-lock.json", lock)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("scene", "fixdir", "lockfile", "out"):
        p.add_argument(name, type=Path)
    stage(**vars(p.parse_args()))
