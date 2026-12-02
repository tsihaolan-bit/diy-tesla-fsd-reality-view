"""Fresh zero-step sky-filtered fusion, native Vulkan SR Quality and VFR encode."""
import json
import math
import os
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import sys
import time
from timing import Timings

WORK = Path(os.environ["COMPARE_WORK"])
OUT = Path(os.environ["COMPARE_OUT"])
BASE = WORK.parent / "f-private"
OLD, SOURCE = BASE / "kitti-v75", BASE / "kitti-v77"
DIY = OLD / "diy"
RIG = SOURCE / "rig"
EVENTS = {}
START = float(os.environ["COMPARE_START"])
TIMING = Timings(START, OUT/"events.json")


def event(key):
    TIMING.event(key)
    EVENTS[key] = TIMING.record[key]


def preprocess():
    import cv2
    import numpy as np
    from rv.depth import DepthCache
    from rv.segment import Segmenter
    registered = next((RIG/"cache").glob("v3_*"))
    target = OUT/"registered"/registered.name
    shutil.copytree(registered, target)
    cache = DepthCache(str(target))
    seg = Segmenter(str(OLD/"yolo11x-seg.pt"), device="cuda")
    for cam in ("image_02", "image_03"):
        _, images, _ = cache.load(cam)
        h,w = images.shape[1:3]
        s = 768/max(w,h)
        size = (round(w*s/16)*16, round(h*s/16)*16)
        cache.build_masks(cam, seg, [cv2.resize(im, size, interpolation=cv2.INTER_AREA) for im in images])
    del seg
    script = WORK/"F/cfsd/neural-graphics/kitti0009_sky_filter.py"
    text = script.read_text(encoding="utf8")
    assert text.count('(work/"cache")') == 1
    text = text.replace('(work/"cache")', '(output.parent/"registered")')
    namespace = {"__name__":"fixed_sky_filter","__file__":str(script)}
    exec(compile(text, str(script), "exec"), namespace)
    namespace["run"](SOURCE, DIY, OUT/"filtered")


def fuse():
    import cv2
    import numpy as np
    import torch
    # Windows OpenCV file APIs cannot open a non-ASCII absolute path.
    cv2.imread = lambda path, flags=cv2.IMREAD_COLOR: cv2.imdecode(np.fromfile(path,dtype=np.uint8),flags)
    def imwrite(path, data, params=()):
        ok, encoded = cv2.imencode(Path(path).suffix,data,params)
        if ok:
            encoded.tofile(path)
        return ok
    cv2.imwrite = imwrite
    text = (DIY/"run.py").read_text(encoding="utf8")
    anchor = '            fr = f"front/f{i:05d}.jpg"'
    assert text.count(anchor) == 1
    text = text.replace(anchor, '            if i == 50:\n                torch.cuda.synchronize()\n                event("map_complete_s")\n'+anchor)
    sys.argv = ["run.py","rig","--rig",str(RIG),"--model","S","--depth-w","768","--max-depth","35",
                "--device","cuda","--fuse-device","cuda","--memory","fuse","--voxel","0.08",
                "--segment","1","--seg-model",str(OLD/"yolo11x-seg.pt"),"--static","points","--live","none",
                "--views","none","--cache",str(OUT/"filtered/cache"),"--bundle",str(OUT/"bundle"),"--out",str(OUT/"out")]
    exec(compile(text, str(DIY/"run.py"),"exec"), {"__file__":str(DIY/"run.py"),"__name__":"__main__","event":event})
    subprocess.run([sys.executable,"-B",str(DIY/"tools/export_web3d.py"), str(OUT/"bundle"),str(OUT/"scene")],check=True)


def movie(rows):
    import av
    import numpy as np
    from PIL import Image
    sys.path.insert(0,str(SOURCE/"E/cfsd/viewer/native"))
    from bind import vkgs_project
    scene = OUT/"scene"
    timeline = json.loads((scene/"timeline.json").read_bytes())
    assert len(rows) == len(timeline["frames"]) == 51
    views = []
    # SPZ is FLU. E rotates each instance -90 degrees around X to Vulkan world (x,z,-y).
    basis = np.array([[1,0,0],[0,0,1],[0,-1,0]])
    for i,row in enumerate(rows):
        assert row["index"] == i
        m = np.array(row["T_wc"])
        k = np.array(row["K"])
        assert np.allclose(k[:2,2], [480,270]) and np.isclose(k[0,0],k[1,1])
        eye = basis @ m[:3,3]
        views.append(dict(eye=eye.tolist(),ctr=(eye+basis@m[:3,2]).tolist(),up=(-basis@m[:3,1]).tolist(),
                          fov=math.degrees(2*math.atan(270/k[1,1])),clip=[0.1,3000],dofMode=0))
    assets = [("static",{"file":"scene/"+timeline["static"]})]
    layers = []
    for frame in timeline["frames"]:
        name = frame["objects"]
        assets.append((f"exposure-{len(assets)}",{"file":"scene/"+name}))
        layers.append(len(assets)-1)
    project = vkgs_project(views[0],views,assets)
    for i, obj in enumerate(project["splats"]):
        obj["show"] = i in (0,1)
    (OUT/"drive.vkgs").write_text(json.dumps(project),encoding="utf8")
    commands=['SEQUENCE "load"', '--inputProject "drive.vkgs"', '--sequenceframes 164','--sequenceaverages 1',
              'SEQUENCE "warmup"','--pipeline 3','--srBilinear 0','--dlssEnable 1','--updateData','--sequenceframes 16']
    for i,layer in enumerate(layers):
        commands.append(f'SEQUENCE "exposure {i}"')
        if i:
            commands += ['--saveImageBuffer 0',f'--saveImage "f{i-1:03}.png"']
        commands += [f'--activateCameraPreset {i}',f'--srExposure {layer}',f'--srStep {i}','--sequenceframes 1']
    commands += ['SEQUENCE "finish"','--saveImageBuffer 0','--saveImage "f050.png"','--srStep -1','--sequenceframes 5']
    (OUT/"render.cfg").write_text("\n".join(commands)+"\n",encoding="ascii")
    exe = WORK/"sr-work/_bin/Release/vk_gaussian_splatting.exe"
    with (OUT/"renderer.log").open("wb") as log:
        with subprocess.Popen([str(exe),"--headless","1","--benchmark","1","--size","960","540",
                               "--sequencefile","render.cfg"],cwd=OUT,stdout=log,stderr=subprocess.STDOUT) as process:
            deadline = time.perf_counter()+900
            while not (OUT/"f000_main.png").exists() and process.poll() is None:
                if time.perf_counter()>deadline:
                    process.kill()
                    raise TimeoutError("Vulkan first frame")
                time.sleep(.015)
            first = OUT/"f000_main.png"
            while first.exists():
                try:
                    with Image.open(first) as im:
                        assert im.size==(960,540) and np.asarray(im.convert("RGB")).std()>2
                    event("first_scene_s")
                    break
                except OSError:
                    if process.poll() is not None:
                        raise
                    time.sleep(.01)
            if process.wait(timeout=600) or "first_scene_s" not in EVENTS:
                raise RuntimeError("Capture failed")
    log=(OUT/"renderer.log").read_bytes().decode("utf8","replace")
    if "evaluation succeeded" not in log or "out of range" in log.lower() or log.count("Start loading file ")!=52:
        raise RuntimeError("Missing SR or scene layer")
    ticks=np.array([r["ts_ns"] for r in rows],dtype=np.int64)
    tb=Fraction(1,1_000_000)
    with av.open(str(OUT/"DIY.mp4"),"w",options={"movflags":"+faststart"}) as container:
        stream=container.add_stream("libx264",rate=Fraction(1e9/float(np.median(np.diff(ticks)))).limit_denominator(10000))
        stream.width,stream.height,stream.pix_fmt=960,540,"yuv420p"
        stream.time_base=stream.codec_context.time_base=tb
        stream.options={"crf":"18","preset":"medium","bf":"0"}
        for i,t in enumerate(ticks):
            with Image.open(OUT/f"f{i:03}_main.png") as im:
                frame=av.VideoFrame.from_image(im.convert("RGB"))
            frame.pts=int(round((int(t)-int(ticks[0]))/1000))
            frame.time_base=tb
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    event("video_written_s")


if __name__ == "__main__":
    sys.path.insert(0,str(DIY))
    preprocess()
    fuse()
    movie(json.loads(Path(os.environ["COMPARE_CAMERAS"]).read_bytes()))
