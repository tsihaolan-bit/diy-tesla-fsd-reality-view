"""Independent CPU timing of B's registered cache, starting with local four-camera/laser/OXTS data."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    begin=time.perf_counter()
    import numpy as np
    source=a.source.resolve()
    sys.path.insert(0,str(source/"b"))
    from cfsd.sensors import kitti_multisensor as b
    rig=source/"rig"
    rows=json.loads((rig/"capture.json").read_bytes())["frames"]
    def metadata(name, limit):
        bits=name.split("/")
        fname=bits[-2]+"_timestamps.txt" if bits[-1]=="timestamps.txt" else bits[-1]
        data=(rig/"metadata"/fname).read_bytes()
        assert len(data)<=limit
        return data
    def exposure(i,left,right):
        r=rows[i]
        return (tuple((rig/r["cameras"][c]["image"]).read_bytes() for c in b.CAMERAS),
                (rig/r["velodyne_path"]).read_bytes(), np.asarray(r["T_world_ego_at_oxts"]),r["oxts_source_sha256"])
    b._fetch,b._exposure=metadata,exposure
    b.prepare(a.out)
    elapsed=time.perf_counter()-begin
    def hashfile(p):
        with p.open("rb") as fp:
            return hashlib.file_digest(fp,"sha256").hexdigest()
    for p in (a.out/"cache").rglob("*"):
        if p.is_file() and hashfile(p)!=hashfile(rig/p.relative_to(a.out)):
            raise ValueError(f"Rebuilt cache differs: {p.name}")
    print(json.dumps({"seconds":elapsed,"verified_cache":True,"frames":51}))


if __name__=="__main__":
    main()
