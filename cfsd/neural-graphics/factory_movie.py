"""Encode Vulkan readbacks at sensor time with a separately labelled source camera."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import zipfile

from PIL import Image,ImageDraw,ImageFont
from factory_capture import START,FPS


def movie(private,stage,mode,dest,compare=False,folder=None):
    root=private/"factory"
    capture_dir=root/stage/(folder or mode)
    report=json.loads((capture_dir/"receipt.json").read_bytes())
    if compare or folder is None:
        baseline=json.loads((root/"baseline/native/receipt.json").read_bytes())
        assert report["camera_sha256"]==baseline["camera_sha256"]
    ffmpeg=private/"kitti-v77/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    size=(1920,768) if compare else (2240,1080)
    frames=range(4*FPS,10*FPS) if compare else range(report["frames"])
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",23)
    small=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",19)
    label=("原生融合" if stage=="baseline" else f'{stage.removeprefix("train")} 步训练')+(" · DLSS Quality" if mode=="srq" else " · 原生")
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix(".partial.mp4")
    command=[str(ffmpeg),"-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{size[0]}x{size[1]}",
             "-r",str(FPS),"-i","-","-an","-c:v","libx264","-crf","19","-preset","fast","-pix_fmt","yuv420p","-movflags","+faststart",str(tmp)]
    with zipfile.ZipFile(root/"raw/image_lcam_front.zip") as z,subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
        for i in frames:
            photo=START+int(round(i*10/FPS))
            with Image.open(io.BytesIO(z.read(f"image_lcam_front/{photo:06}_lcam_front.png"))) as src:
                ref=src.convert("RGB")
            canvas=Image.new("RGB",size,(23,30,36));draw=ImageDraw.Draw(canvas)
            with Image.open(capture_dir/f"f{i:03}_main.png") as im:
                canvas.paste(im.convert("RGB").resize((960,540)) if compare else im.convert("RGB"),(960,0) if compare else (0,0))
            if compare:
                with Image.open(root/"baseline/native"/f"f{i:03}_main.png") as im:
                    canvas.paste(im.convert("RGB").resize((960,540)),(0,0))
                canvas.paste(ref.resize((196,196)),(22,555))
                draw.text((238,559),"左前相机原图",font=font)
                draw.text((238,600),f"源帧 {photo} · {photo/10:.1f} s",font=small)
                draw.text((570,567),"左  /  训练前原生融合",font=font)
                draw.text((1000,567),"右  /  "+label,font=font)
                draw.text((570,658),"相同镜头、曝光与地图坐标 · 1× 源时间 · 小车为位姿示意模型",font=small)
                draw.text((570,707),"CMU TartanGround · AbandonedFactory2 / P1000 · CC BY 4.0",font=small)
            else:
                x=1938
                draw.text((x,50),"室内工厂 / 环视重建",font=font)
                draw.text((x,103),label,font=small)
                if folder and folder.startswith("follow-"):
                    angle = "后方跟随 → 侧后" if i < 4.5*FPS else ("侧向观察" if i < 9*FPS else "高位俯视")
                    draw.text((x,150),angle,font=small)
                canvas.paste(ref.resize((284,284)),(x,250))
                draw.text((x,549),"仿真左前相机原图",font=font)
                draw.text((x,600),f"源帧 {photo} · {photo/10:.1f} s",font=small)
                draw.text((x,719),"主画面为第三人称重建",font=small)
                draw.text((x,752),"小车为位姿示意模型",font=small)
                draw.text((x,910),"CMU TartanGround",font=small)
                draw.text((x,945),"AbandonedFactory2 / P1000",font=small)
                draw.text((x,980),"CC BY 4.0",font=small)
            encoder.stdin.write(canvas.tobytes())
        encoder.stdin.close()
        if encoder.wait():raise RuntimeError("FFmpeg encode failed")
    tmp.replace(dest)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("private",type=Path);p.add_argument("stage");p.add_argument("mode");p.add_argument("dest",type=Path);p.add_argument("--compare",action="store_true")
    p.add_argument("--folder",help="Capture folder for a different camera trajectory")
    a=p.parse_args();movie(a.private.resolve(),a.stage,a.mode,a.dest.resolve(),a.compare,a.folder)
