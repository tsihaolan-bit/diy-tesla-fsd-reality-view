"""Check track binding across translated/rotated SPZ exposures, overlap and a gap."""
import gzip
import math
from pathlib import Path
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vehicle_pose import add_motion, match, native_box


def write_exposure(path, vehicles):
    # Deterministic asymmetric orientations and two separated rectangular point sets.
    positions = []
    for cx, cy, yaw in vehicles:
        co, si = math.cos(yaw), math.sin(yaw)
        for i in range(-10, 11):
            for j in range(-4, 5):
                for z in (0, 0.7, 1.4):
                    positions.append((cx+co*i/5-si*j/5, cy+si*i/5+co*j/5, z))
    payload = bytearray(struct.pack("<IIIBBBB", 0x5053474e, 2, len(positions), 0, 12, 0, 0))
    for point in positions:
        for coord in point:
            payload.extend(round(coord*4096).to_bytes(3, "little", signed=True))
    path.write_bytes(gzip.compress(payload + bytes(10*len(positions)), mtime=0))


def check():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_exposure(root/"a.spz", [(7, 4, 0), (7,-4,0.1)])
        write_exposure(root/"b.spz", [(7.4,4,0.2), (7.3,-4,0.1)])
        keys = [{"t": i/10, "layer": layer} for i,layer in enumerate([1,2,0,2])]
        project = {"diyReplay": keys, "splatSets": [{"id": 1, "path": "a.spz"}, {"id": 2, "path": "b.spz"}]}
        add_motion(project, root)
        first, second, gap, last = [sorted(k["boxes"],key=lambda b:b[3]) for k in keys]
        assert len(first) == len(second) == len(last) == 2 and not gap
        assert [b[0] for b in first] == [b[0] for b in second]
        assert abs(second[0][1]-first[0][1]-0.4)<0.01
        assert abs(second[0][4]-first[0][4]-0.2)<0.015
        assert not {b[0] for b in second}.intersection(b[0] for b in last)
        # Equal-cost hypotheses have no reusable identity.
        previous=[native_box(t,x,0,0,0,4,2,1.5) for t,x in [(1,0.1),(2,-0.1)]]
        current=[native_box(0,0,0,0,0,4,2,1.5)]
        assert match(current,previous,0.1,3)==4 and current[0][0]==3
        tracks={"types":{"car":[4,2,1.5]},"tracks":[{"id":9,"type":"car","scale":1,"stretch":1}],
                "frames":[[[9,1,2,0,0]],[[9,2,2,0,0.25]],[],[[9,3,2,0,0.5]]]}
        add_motion(project,root,tracks)
        assert keys[1]["boxes"]==[[10,2,0.75,-2,0.25,2,0.75,1]]
        assert project["diyMotion"]["source"]=="author-tracks"
        print("two SPZ vehicles retained identity across motion; gap, ambiguity and authored pose passed")


if __name__ == "__main__":
    check()
