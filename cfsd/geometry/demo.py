"""Render an offline contact sheet and animated preview from published DIY snapshots."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .cloud import project
from .inputs import K_edge, read, write
from .session import digest


def render(scene, output, packets=None):
    output.mkdir(parents=True, exist_ok=False)
    index = read(scene / "build/index.json")
    frames = []
    records = []
    for item in index["snapshots"]:
        folder = scene / "build" / item["path"]
        source = read(folder / "source.json")
        images = [p for p in source["originals"] if p["available"]]
        if not images:
            continue
        photo = next((p for p in images if p.get("direction") == "front"), images[0])
        if packets:
            packet = read(packets / (item["path"] + ".json"))
            frame = next(
                f for f in packet["frames"] if f["frame_id"] == photo["frame_id"]
            )
            cam = dict(
                size=[frame["image_width"], frame["image_height"]],
                K=K_edge(frame["K"], packet["header"]["pixel_center"]),
                T_world_camera=photo["T_world_camera"],
            )
        else:
            cam = next(iter(source["views"].values()))
        with np.load(folder / "bundle/static.npz") as cloud:
            xyz, rgb = cloud["xyz"], cloud["rgb"]
        if source.get("dynamic_points"):
            with np.load(folder / "bundle/objects/current.npz") as objects:
                xyz = np.vstack((xyz, objects["xyz"]))
                rgb = np.vstack((rgb, objects["rgb"]))
        width, height = cam["size"]
        scale = min(384 / width, 240 / height)
        w, h = max(1, round(width * scale)), max(1, round(height * scale))
        K = np.diag([w / width, h / height, 1]) @ cam["K"]
        ids, v, u, _ = project(
            xyz,
            dict(
                K=K,
                T_world_camera=np.array(cam["T_world_camera"]),
                image_width=w,
                image_height=h,
            ),
        )
        raster = np.full((h, w, 3), 20, np.uint8)
        raster[v, u] = rgb[ids]
        canvas = Image.new("RGB", (768, 275), (20, 20, 20))
        with Image.open(folder / photo["path"]) as im:
            raw = im.convert("RGB")
            raw.thumbnail((384, 240))
            # Enlarge small test sensors with nearest-neighbour display.
            k = min(384 / raw.width, 240 / raw.height)
            raw = raw.resize(
                (round(raw.width * k), round(raw.height * k)), Image.Resampling.NEAREST
            )
            canvas.paste(raw, ((384 - raw.width) // 2, (240 - raw.height) // 2))
        canvas.paste(Image.fromarray(raster), (384 + (384 - w) // 2, (240 - h) // 2))
        t = (int(source["observation_cutoff_ns"]) - int(source["origin_ns"])) / 1e9
        draw = ImageDraw.Draw(canvas)
        draw.text(
            (8, 247),
            f"{photo['camera_id']}   {photo['frame_id']}   {t:.3f} s",
            fill="white",
        )
        draw.text(
            (392, 247),
            f"DIY geometry   {len(xyz):,} points   {item['path']}",
            fill="white",
        )
        frames.append(canvas)
        records.append(
            dict(
                snapshot=item["snapshot_id"],
                cutoff_ns=item["observation_cutoff_ns"],
                source_frame=photo["frame_id"],
                source_sha256=photo["sha256"],
                points=len(xyz),
                rendered_pixels=len(ids),
                spz_sha256=digest(scene / "web" / item["path"] / "static.spz"),
            )
        )
    if not frames:
        raise ValueError("no published snapshots paired with an original")
    frames[0].save(
        output / "preview.gif",
        save_all=True,
        append_images=frames[1:],
        duration=650,
        loop=0,
    )
    sheet = Image.new("RGB", (768, 825))
    for i, j in enumerate((0, len(frames) // 2, -1)):
        sheet.paste(frames[j], (0, 275 * i))
    sheet.save(output / "first-middle-last.png")
    write(
        output / "frames.json",
        dict(scene=index["scene_id"], display_frame_ms=650, snapshots=records),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--packets",
        type=Path,
        help="render the calibrated original viewpoint at each snapshot",
    )
    a = p.parse_args()
    render(a.scene, a.output, a.packets)
