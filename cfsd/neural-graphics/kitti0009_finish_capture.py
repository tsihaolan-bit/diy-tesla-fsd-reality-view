"""Compare the official D map with sky-fix at E's fixed capture steps."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from kitti0009_normal_speed_pair import encode_frames
from kitti0009_screen_coverage import coverage
from kitti0009_vacated_pixels import project, moving_points, read


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def vehicle_residual(work, candidate):
    """Compare warm/cold SR only where a visible moving vehicle just vacated."""
    sys.path.insert(0, str(work/"film-repair/D2/cfsd/geometry/kitti51"))
    from repair_geometry import Splat
    full = candidate/"combined"
    controls = candidate/"controls"
    assets = candidate/"coverage-native/assets"
    rows = load(full/"exposures.json")
    tracks = load(work/"film-repair/tracks/tracks.json")
    moving = {track["id"] + 1 for track in tracks["tracks"] if not track["static"]}
    sys.path.insert(0,str(work/"film-repair/E2/cfsd/viewer/native/vk_sr"))
    from vehicle_pose import author_boxes
    # Evaluation IDs come from the separate tracker. E's fallback capture boxes
    # use their own local IDs, which cannot be joined to these tracks.
    manifest = load(candidate/"coverage-native/replay.json")
    observed_boxes = author_boxes(tracks, len({frame["exposure"] for frame in manifest["frames"]}))
    points = {}
    transitions = []
    residuals = []
    for idx in range(1, len(rows)):
        prev, now = rows[idx-1:idx+1]
        if prev["exposure"] == now["exposure"]:
            continue
        for row in (prev, now):
            asset = row["objectSPZ"]
            if asset not in points:
                xyz = Splat(assets/(asset+".spz")).xyz[:, [0, 2, 1]].copy() if asset else np.empty((0,3))
                xyz[:, 2] *= -1
                points[asset] = xyz
        old_pts = moving_points(points[prev["objectSPZ"]], observed_boxes[prev["exposure"]], moving)
        uv, visible = project(old_pts, prev["camera"])
        uv = uv[visible]
        effect = abs(read(full,"native",idx-1)-read(controls,"static",idx-1)).max(2)
        old_pts = old_pts[visible][effect[uv[:,1],uv[:,0]] > 12]
        uv, visible = project(old_pts, now["camera"])
        vacated = np.zeros((720,1280),np.uint8)
        vacated[uv[visible,1],uv[visible,0]] = 1
        xy, seen = project(points[now["objectSPZ"]],now["camera"])
        occupied = np.zeros_like(vacated)
        occupied[xy[seen,1],xy[seen,0]] = 1
        static = read(controls,"static",idx)
        mask = (vacated > 0) & (cv2.dilate(occupied,np.ones((7,7),np.uint8)) == 0)
        mask &= (abs(read(full,"native",idx)-static).max(2) <= 4) & (static.max(2) > 12)
        delta = abs(read(full,"srq",idx)-read(controls,"cold",idx)).max(2)[mask]
        if delta.size:
            residuals.append(delta)
            transitions.append(dict(time=now["time"],count=len(delta),above16=int((delta>16).sum())))
    if not residuals:
        raise ValueError("No visible vacated vehicle samples")
    values = np.concatenate(residuals)
    return dict(samples=len(values),above16=int((values>16).sum()),mean=float(values.mean()),
                p95=float(np.percentile(values,95)),transitions=transitions)


def finish(work, export, report):
    root = work/"film-temporal"
    base = root/"baseline-aligned"
    candidate = root/"candidate-aligned"
    full = candidate/"combined"
    controls = candidate/"controls"
    destination = report/"media"
    b,c,k = [load(p/"receipt.json") for p in (base,full,controls)]
    reference = load(work/"sky-fix/follow-all/frames.json")
    for p in (base,full,controls):
        rows = load(p/"frames.json")
        for key in ("time","camera","exposure"):
            if [r[key] for r in rows] != [r[key] for r in reference]:
                raise ValueError(f"{p}: mismatched {key}")
    evidence = load(export/"result.json")
    assert b["exe"] == c["exe"] == k["exe"] and b["pipeline"] == c["pipeline"] == k["pipeline"] == 3
    assert b["map"] == evidence["inputs"]["scene/static.spz"]
    assert c["map"] == k["map"] == evidence["outputs"]["scene/static.spz"]
    assert b["modes"]["srq"]["raySampleAndJitter"] == c["modes"]["srq"]["raySampleAndJitter"] == k["modes"]["cold"]["raySampleAndJitter"]
    comparison=destination/"KITTI-0009-fixed-follow-1x.mp4"
    toggle=destination/"KITTI-0009-fixed-native-sr-1x.mp4"
    encode_frames([base/"srq",full/"srq"],["训练前 · 天空修复","训练后 · 保覆盖与时序修复"],work/"encoding",comparison)
    shutil.copyfile(full/"trained-native-srq-1x.mp4",toggle)
    screen = coverage(root,base/"srq",full/"srq")
    residual = vehicle_residual(work,candidate)
    still=destination/"KITTI-0009-fixed-road.jpg"
    canvas=Image.new("RGB",(960,3*302),(27,31,35))
    draw=ImageDraw.Draw(canvas)
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",20)
    for i,(folder,label) in enumerate([(base/"srq","训练前 · 天空修复"),
            (work/"sky-fix/trained-follow/srq","旧训练版"),(full/"srq","训练后 · 本次修复")]):
        with Image.open(folder/"f055_main.png") as image:
            # Full native-width centre region, same crop across all three rows.
            canvas.paste(image.crop((270,335,1230,605)),(0,i*302+32))
        draw.text((12,i*302+2),f"{label}    1.833 s",font=font)
    canvas.save(still,quality=92)
    timing={}
    for name,mode in [("baseline_srq",b["modes"]["srq"]),*c["modes"].items(),*k["modes"].items()]:
        durations = [ms for _,ms in mode["gpu_samples"]]
        timing[name] = dict(mean_ms=float(np.mean(durations)),p95_ms=mode["p95_ms"],frames=len(mode["frames"]),log_sha256=mode["log"])
    primary = dict(D="390a80dd8276501da220368207aee081790fa02b",E="1c59c12abb9a3b3a89f2a5568549f4ceba93f342",
        task="289a9f072e7ce97df898a416cc3c56178fbe01b6",D_receipt=evidence,renderer=c["exe"],
        projects={p.name:sha(p/"survey.vkgs") for p in (base,full,controls)},timing=timing,
        road=screen,vacated_vehicle_warm_cold=residual,attribution_sha256=sha(full/"attribution.json"),
        media={p.name:sha(p) for p in (comparison,toggle,still)})
    (report/"film-final.json").write_text(json.dumps(primary,indent=2)+"\n",encoding="utf8")
    print(timing,residual["samples"],residual["p95"],primary["media"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("work","export","report"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    finish(args.work.resolve(),args.export.resolve(),args.report.resolve())
