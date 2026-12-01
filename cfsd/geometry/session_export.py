"""Materialize one committed generation as a portable B/D/E/F exchange directory."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from .inputs import check, read


def seal(session, destination):
    check(not destination.exists(), "output exists")
    generation = (session / "latest").resolve(strict=True)
    index = read(generation / "index.json")
    traj = read(generation / "trajectory.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "scene"
        stage.mkdir()
        for kind in ("build", "web"):
            dest = stage / kind
            dest.mkdir()
            for name in ("index.json", "trajectory.json"):
                shutil.copyfile(generation / name, dest / name)
            for row in index["snapshots"]:
                name = row["path"]
                shutil.copytree(session / kind / name, dest / name)
            for group in traj["groups"]:
                for photo in group["originals"]:
                    if photo["available"]:
                        name = photo["path"]
                        (dest / name).parent.mkdir(exist_ok=True)
                        shutil.copyfile(session / kind / name, dest / name)
        stage.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    seal(a.session, a.output)
