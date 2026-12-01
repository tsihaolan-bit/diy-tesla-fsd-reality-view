"""CPU negative controls and disocclusion check on an actual published D snapshot."""
import argparse
import gzip
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from projection import render, rigid, witnesses
from plancheck import active_arm
from verify_scene import read, require, verify_one, write


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("build","web","wasm"):
        p.add_argument(key,type=Path)
    a = p.parse_args()
    index = read(a.build/"index.json")
    entry = index["snapshots"][0]
    for case, diagnostic in [("header","header/layout"),("time","time mismatch"),
                             ("property","missing XYZ/RGB"),("axis","axes/colour")]:
        with TemporaryDirectory() as tmp:
            b,w = Path(tmp)/"build",Path(tmp)/"web"
            name=entry["path"]
            src, dst = b/name, w/name
            shutil.copytree(a.build/name,src)
            shutil.copytree(a.web/name,dst)
            tl=read(dst/"timeline.json")
            if case=="header":
                spz=dst/tl["static"]
                data=bytearray(gzip.decompress(spz.read_bytes()))
                data[:4]=b"BAD!"
                spz.write_bytes(gzip.compress(data,mtime=0))
            elif case=="time":
                tl["frames"][0]["t"]+=1
                write(dst/"timeline.json",tl)
            elif case=="property":
                ply=src/"static.ply"
                ply.write_bytes(ply.read_bytes().replace(b"uchar green\n",b"uchar other\n",1))
            else:
                from plyfile import PlyData
                ply=src/"static.ply"
                model=PlyData.read(ply, mmap=False)
                model["vertex"].data["y"] *= -1
                model.write(ply)
            try:
                verify_one(b,w,entry,index,a.wasm)
            except ValueError as exc:
                require(diagnostic in str(exc), f"unexpected rejection: {exc}")
                print("PASS rejected", case, str(exc))
            else:
                raise AssertionError(f"accepted corrupt input: {case}")
    marker=witnesses()
    pose=rigid(marker["T_world_camera"])
    flipped=pose.copy()
    flipped[:3,0]*=-1
    try:
        rigid(flipped)
    except ValueError:
        print("PASS rejected reflected camera")
    else:
        raise AssertionError("accepted left-handed camera")
    # Two points share the centre ray. A moving near point exposes the far blue point.
    xyz=np.array([[7.,-2,1],[5.,-2,1]])
    color=np.array([[0,0,255],[255,0,0]])
    before=render(xyz,color,pose,marker["K"],(97,65))
    xyz[1,1]-=.5
    after=render(xyz,color,pose,marker["K"],(97,65))
    require(before[32,48].tolist()==[255,0,0] and after[32,48].tolist()==[0,0,255],"z-buffer reveal")
    print("PASS stationary camera, moving foreground exposes blue background at (48,32)")
    # Fabricated strings validate the parser only; they never enter a benchmark record.
    example='ParameterSequence 3 "fixed-pose measure" =\nTimer "Raytracing"; GPU; avg 9;'
    for suffix in ["", '\nRay tracing extensions not available - falling back to a raster pipeline.',
                   '\nParameterSequence 4 "capture" =\nTimer "DLSS"; GPU; avg 3;']:
        try:
            active_arm(example+suffix,"rr")
        except ValueError:
            continue
        raise AssertionError("accepted unproven RR")
    print("PASS rejected three simulated invalid RR logs (no device run)")


if __name__=="__main__":
    main()
