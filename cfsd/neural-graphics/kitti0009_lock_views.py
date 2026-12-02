"""Present the same reference ego pose, time, ground height and camera in each comparison."""
import argparse
import json
from pathlib import Path
import shutil
import numpy as np

def lock(site, scene):
    source = site / scene
    target = site / (scene + "-locked")
    reference = json.loads((site / "fusion/timeline.json").read_bytes())["frames"]
    timeline = json.loads((source / "timeline.json").read_bytes())
    frames = timeline["frames"]
    assert len(reference) == len(frames) == 41
    for a, b in zip(reference, frames, strict=True):
        assert np.allclose(a["T_we"], b["T_we"], rtol=0, atol=1e-5)
        assert abs((a["t"]-reference[0]["t"])-(b["t"]-frames[0]["t"])) < .002
    shutil.copytree(source, target)
    for a, b in zip(reference, frames, strict=True):
        for key in ("t","T_we","ground"):
            b[key] = a[key]
    (target / "timeline.json").write_bytes((json.dumps(timeline, separators=(",",":"))+"\n").encode())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site",type=Path)
    parser.add_argument("scenes",nargs="+")
    args = parser.parse_args()
    for scene in args.scenes:
        lock(args.site,scene)
