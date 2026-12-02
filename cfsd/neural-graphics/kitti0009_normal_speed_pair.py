"""Encode the matched KITTI drive at its original clock, without blending frames."""
import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont


def encode(root, dest, toggle):
    folders = ["new-native","new-srq"] if toggle else ["base-srq","new-srq"]
    labels = ["修复图 · 原生 720p","修复图 · SR Quality"] if toggle else [
        "训练前 sky-fix · SR Quality","保覆盖修复 · SR Quality"]
    left,right=[json.loads((root/f/"verified.json").read_bytes()) for f in folders]
    if left["frames"]!=151 or right["frames"]!=151 or left["trajectory"]!=right["trajectory"] or left["exe"]!=right["exe"]:
        raise ValueError("Different clocks, frame count or executable")
    if toggle and left["static"]!=right["static"]:
        raise ValueError("Map mismatch")
    encode_frames([root/f for f in folders],labels,root.parent/"encoding",dest)


def encode_frames(folders, labels, encoding, dest):
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",26)
    ff=encoding/"imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    cmd=[str(ff),"-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","2560x768",
         "-r","30","-i","-","-an","-c:v","libx264","-crf","18","-preset","fast",
         "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(151):
            canvas=Image.new("RGB",(2560,768),(26,31,36))
            draw=ImageDraw.Draw(canvas)
            for ix,folder in enumerate(folders):
                with Image.open(folder/f"f{i:03}_main.png") as im:
                    canvas.paste(im.convert("RGB"),(1280*ix,48))
                draw.text((1280*ix+14,3),labels[ix],font=font,fill="white")
                draw.text((1280*(ix+1)-245,3),f"KITTI 0009   {i/30:.2f} s",font=font,fill="white")
            proc.stdin.write(canvas.tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError("ffmpeg failed")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("--toggle",action="store_true")
    a=p.parse_args()
    encode(a.root.resolve(),a.dest.resolve(),a.toggle)
