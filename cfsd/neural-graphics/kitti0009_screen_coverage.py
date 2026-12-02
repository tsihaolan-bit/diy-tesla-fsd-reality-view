"""Count dark holes relative to the sky-filtered baseline along the fixed drive."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def coverage(root, baseline=None, repaired=None):
    reference=json.loads((root.parent/"sky-fix/follow-all/frames.json").read_bytes())
    old=json.loads((root.parent/"sky-fix/trained-follow/frames.json").read_bytes())
    assert [(r["time"],r["camera"]) for r in old]==[(r["time"],r["camera"]) for r in reference]
    groups={"old_trained":root.parent/"sky-fix/trained-follow/srq","repaired":repaired or root/"new-srq"}
    result={}
    sample={}
    def brightness(path):
        with Image.open(path) as im:return np.asarray(im.convert("RGB")).max(2)
    for name,folder in groups.items():
        count=0
        holes=0
        for i in range(151):
            filename=f"f{i:03}_main.png"
            base=brightness((baseline or root/"base-srq")/filename)>24
            dark=brightness(folder/filename)<=8
            count+=int(base.sum())
            holes+=int((base&dark).sum())
            if i==55:
                rois={"road":(495,510,755,680),"wall":(1050,345,1200,460),"parked_car":(792,386,863,455)}
                sample[name]={}
                for region,(x,y,u,v) in rois.items():
                    roi=np.s_[y:v,x:u]
                    sample[name][region]=dict(bright_baseline=int(base[roi].sum()),
                                              now_dark=int((base[roi]&dark[roi]).sum()),xyxy=[x,y,u,v])
        result[name]=dict(bright_baseline=count,now_dark=holes,percent=100*holes/count)
    result["rois_at_1p833"]=sample
    (root/"screen.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    coverage(p.parse_args().root.resolve())
