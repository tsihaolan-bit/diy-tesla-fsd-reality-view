"""Bind the official D export to E's player and reuse the verified sky-fix reference frames."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


def bind(work, export, output):
    shared=work/"film-repair"
    sys.path.insert(0,str(shared/"E/cfsd/viewer/native/vk_sr"))
    from replay_scene import replay_project, save_project
    from vehicle_pose import add_motion
    receipt=json.loads((export/"result.json").read_bytes())
    for name,digest in receipt["outputs"].items():
        with (export/name).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                raise ValueError(name)
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        dest=Path(tmp)/"bound"
        pack=dest/"drive-new"
        pack.mkdir(parents=True)
        path=replay_project(export/"scene",pack,True)
        project=json.loads(path.read_bytes())
        tracks=json.loads((shared/"tracks/tracks.json").read_bytes())
        add_motion(project,pack,tracks)
        save_project(project,pack)
        # Both comparisons use the same immutable baseline renders; do not rerender or re-encode them.
        baseline=dest/"base-srq"
        baseline.mkdir()
        source=shared/"base-srq"
        for p in [source/"verified.json",*sorted(source.glob("f*_main.png"))]:
            os.link(p,baseline/p.name)
        dest.rename(output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("export",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    bind(a.work.resolve(),a.export.resolve(),a.output.resolve())
