"""Render the final welding map and compare causal releases from one held-out camera."""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
from factory_map import K, frame, load_poses, pixels
from welding_online import metrics


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def encoder(exe, dest, w, h, fps):
    temp = dest.with_suffix(".tmp.mp4")
    command = [str(exe), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temp)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        try:
            yield proc.stdin
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg failed")
    temp.replace(dest)


@torch.no_grad()
def compare(private, out):
    out.mkdir(parents=True, exist_ok=True)
    old = private/"welding/run-film"
    work = private/"welding/full"
    full = work/"train30000"
    raw = private/"welding/raw"
    prev = json.loads((old/"measurements.json").read_bytes())
    cam, idx = prev["holdout"], prev["pass_index"]
    target = np.array(prev["cam_to_world"])
    assert np.array_equal(np.asarray(prev["K"]), K)
    poses = load_poses(raw)[cam]
    poses[:, :3, 3] -= json.loads((work/"map.json").read_bytes())["origin"]
    assert np.allclose(poses[idx], target, atol=1e-5)
    with ExitStack() as stack:
        archives = {kind+"_"+cam: stack.enter_context(zipfile.ZipFile(raw/f"{kind}_{cam}.zip"))
                    for kind in ("image", "depth")}
        gt = pixels(frame(archives,"image",cam,idx))[:,:,::-1].copy()
        dep = pixels(frame(archives,"depth",cam,idx)).view("<f4").reshape(640,640)
        valid = (dep>.2)&(dep<32)&np.isfinite(dep)
    assert np.array_equal(gt, np.array(Image.open(old/"sensor.png")))
    spec = importlib.util.spec_from_file_location("gsplat_cuda",private/"kitti-v77/torch-ext/link-private/gsplat_cuda.pyd")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules["gsplat.csrc"] = module
    from gsplat import rasterization
    sys.path.insert(0, str(private/"kitti-v75/diy/tools"))
    from export_web3d import encode_spz
    tensor = lambda x: torch.as_tensor(x, device="cuda", dtype=torch.float32).contiguous()
    intrinsics = tensor(K)[None]
    def renderer(path):
        with np.load(path) as data:
            args = [tensor(data[key]) for key in ("xyz","quats","scales","opacity","rgb")]
            args[-1] /= 255
        def render(pose):
            image, _, _ = rasterization(*args,tensor(np.linalg.inv(pose))[None],intrinsics,640,640,
                                         near_plane=.2, far_plane=65., packed=False)
            return (image[0].clamp(0,1)*255).round().byte().cpu().numpy()
        return render

    final_render = renderer(full/"static.npz")
    final = final_render(target)
    Image.fromarray(final).save(out/"final.png")
    with np.load(full/"static.npz") as st:
        packed = encode_spz(st["xyz"],st["rgb"],float(st["sigma"]),scales=st["scales"],quats=st["quats"],alphas=st["opacity"])
        (full/"map.spz").write_bytes(packed)
    rows = {}
    crop = np.s_[445:629,32:352]
    def scores(image):
        return dict(sensor=metrics(image,gt,valid), final=metrics(image,final,valid),
                    grating_sensor=metrics(image[crop],gt[crop],valid[crop]))
    for key in ("1","5","15","plus30","plus60","plus120"):
        item = prev["results"][key]
        name = key+"s.png" if key.isdecimal() else item["label"]+".png"
        im = np.array(Image.open(old/name))
        rows[key] = dict(ready_s=item["ready_s"],steps=item["steps"],**scores(im))
        assert abs(rows[key]["sensor"]["psnr"]-item["trained"]["psnr"])<1e-8
    repeat = private/"welding/replay45-complete"
    strict = json.loads((repeat/"deadlines.json").read_bytes())
    assert strict["ingested"]==prev["ingested"] and np.allclose(strict["cam_to_world"],target)
    assert strict["inputs_revision"]==prev["revision"] and np.array_equal(strict["K"],K)
    replay = {}
    for key,item in strict["results"].items():
        im = np.array(Image.open(repeat/(key+"s.png")))
        assert item["ready_s"]<=int(key)
        assert np.array_equal(im,np.array(Image.open(repeat/(item["label"]+".png"))))
        replay[key] = dict(**item,**scores(im))
    rows["45"] = dict(replay["45"])
    shutil.copyfile(repeat/"45s.png",out/"45s.png")
    stages = {}
    for s in (1000,4000,12000):
        path=work/f"train{s}"
        im = renderer(path/"static.npz")(target)
        if s in (4000,12000):
            Image.fromarray(im).save(out/f"step-{s}.png")
        stages[s] = dict(**json.loads((path/"milestone.json").read_bytes()),**scores(im))
    final_score = metrics(final,gt,valid)
    threshold = dict(max_psnr_gap_db=1.,max_ssim_gap=.02)
    for row in list(rows.values()) + list(stages.values()) + list(replay.values()):
        row["near_final"] = (abs(row["sensor"]["psnr"]-final_score["psnr"])<=1.
                             and abs(row["sensor"]["ssim"]-final_score["ssim"])<=.02)
    labels = ["经过后 1 秒","经过后 5 秒","经过后 15 秒","经过后 45 秒","完整 30,000 步","模拟相机原图"]
    images = [Image.open(p).convert("RGB") for p in (old/"1s.png",old/"5s.png",old/"15s.png",
              out/"45s.png",out/"final.png",old/"sensor.png")]
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",23)
    sheet=Image.new("RGB",(1440,1040),(20,26,30))
    draw=ImageDraw.Draw(sheet)
    for j,(im,label) in enumerate(zip(images,labels)):
        x,y=j%3*480,j//3*520
        draw.text((x+10,y+3),label,font=font,fill="white")
        sheet.paste(im.resize((480,480),Image.Resampling.LANCZOS),(x,y+40))
    sheet.save(out/"comparison.jpg",quality=95)
    # A 1:1 crop of the foreground grating makes the near-field error easier to inspect.
    detail=Image.new("RGB",(960,448),(20,26,30))
    draw=ImageDraw.Draw(detail)
    for j,(im,label) in enumerate(zip(images,labels)):
        x,y=j%3*320,j//3*224
        draw.text((x+7,y+3),label,font=font,fill="white")
        detail.paste(im.crop((32,445,352,629)),(x,y+40))
    detail.save(out/"grating.jpg",quality=97)

    ffmpeg=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    with encoder(ffmpeg,out/"same-view.mp4",640,688,10) as stream:
        for label,im in zip(labels,images):
            canvas=Image.new("RGB",(640,688),(20,26,30))
            ImageDraw.Draw(canvas).text((12,7),label,font=font,fill="white")
            canvas.paste(im,(0,48))
            frame_bytes=canvas.tobytes()
            for _ in range(20):
                stream.write(frame_bytes)
    # Original 10 Hz right-facing pose trajectory. Frame 30 is the same held-out camera.
    with encoder(ffmpeg,out/"final-drive.mp4",640,640,10) as stream:
        for i in range(90,211):
            image=final_render(poses[i])
            if i==idx:
                assert np.array_equal(image, final) or np.max(np.abs(image.astype(int)-final)) <= 1
            stream.write(image.tobytes())
    result = dict(scene=prev["scene"],dataset_revision=prev["revision"],holdout=cam,frame=idx,
                  valid_pixels=int(valid.sum()),cam_to_world=target.tolist(),K=K.tolist(),
                  online=rows,strict_replay=replay,backlog_at_15=strict["backlog_at_15"],
                  batch_milestones=stages,final_sensor=final_score,threshold=threshold,
                  grating_xyxy=[32,445,352,629],final_grating_sensor=metrics(final[crop],gt[crop],valid[crop]),
                  resources=json.loads((full/"resources.json").read_bytes()),
                  trainer=json.loads((full/"train_gs.json").read_bytes()),
                  map=json.loads((work/"map.json").read_bytes()),
                  files={p.name:digest(p) for p in [full/"map.spz",full/"static.npz",old/"measurements.json",
                              *sorted(out.glob("*.png")),*sorted(out.glob("*.jpg")),*sorted(out.glob("*.mp4"))]})
    (out/"scores.json").write_text(json.dumps(result,indent=2),encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    compare(a.private.resolve(),a.out.resolve())
