"""Check a native/RR pair and print argv. Only inspect existing files; never launch hardware."""
import argparse
import json
import re
from pathlib import Path

from PIL import Image
from verify_scene import child, read, require, sha


def active_arm(log, arm):
    require(re.search(r'falling back to a raster pipeline|device lost|out of range|unknown parameter|failed to load camera',
                      log,re.I) is None, f"{arm} invalid/fallback log")
    section=re.search(r'ParameterSequence\s+\d+\s+"fixed-pose measure"\s*=(.*?)(?:ParameterSequence\s+\d+\s+"|\Z)',
                      log,re.S)
    require(section and re.search(r'Timer\s+"Raytracing"\s*;\s*GPU;\s*avg\s+[1-9]\d*;', section[1]),
            f"{arm} missing measured RT evidence")
    rr=re.search(r'Timer\s+"DLSS"\s*;\s*GPU;\s*avg\s+[1-9]\d*;',section[1])
    if arm=="rr":
        require(rr and not re.search(r'DLSS unsupported|DLSS: Failed|Denoise failed|disabling DLSS',log,re.I),
                "RR unavailable or not executed")
    else:
        require(not rr,"native arm executed RR")


def inspect(shot,web,viewer=None,results=False):
    manifest=read(shot/"shot.json")
    common=None
    commands={}
    for arm in ("native","rr"):
        work=shot/arm
        spec=read(work/"launch.json")
        for key,file in [("config_sha256","sequence.cfg"),("preset_sha256","cameras.json")]:
            require(sha(work/file)==manifest[key],f"{arm} {file} changed")
        require(spec["append_scene_paths_from_web_root"]==manifest["scene"],"scene list differs")
        files=[child(web,row["path"]) for row in manifest["scene"]]
        require(all(sha(path)==row["sha256"] for path,row in zip(files,manifest["scene"])),"scene hash mismatch")
        args=spec["args"].copy()
        switch=args.index("--dlssEnable")+1
        require(args[switch]==str(int(arm=="rr")),"wrong arm")
        normalized=args.copy()
        normalized[switch]="paired"
        require(common is None or common==normalized,"unpaired renderer arguments")
        common=normalized
        commands[arm]=dict(cwd=str(work.resolve()),argv=[str(viewer.resolve()) if viewer else "<viewer>",*args,*map(str,files)])
        if results:
            require(read(work/"exit.json")["returncode"]==0,"viewer did not exit successfully")
            log=(work/"viewer.log").read_text(errors="replace")
            active_arm(log,arm)
            if arm=="rr":
                guides=[]
                for name in ["input","motion","depth"]:
                    with Image.open(work/f"guide_dlss_{name}.png") as im:
                        im.load()
                        guides.append(im.size)
                require(len(set(guides))==1,"RR guide sizes disagree")
            for name in spec["expected_captures"]:
                with Image.open(child(work,name)) as im:
                    im.load()
                    require(list(im.size)==manifest["output_size"],"output size mismatch")
    return commands


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("shot",type=Path)
    p.add_argument("web",type=Path)
    p.add_argument("--viewer",type=Path)
    p.add_argument("--results",action="store_true",help="require logs, RT/RR timers and buffer evidence")
    a=p.parse_args()
    if a.viewer:
        require(a.viewer.is_file(),"viewer executable missing")
    print(json.dumps(inspect(a.shot,a.web,a.viewer,a.results),indent=2))
