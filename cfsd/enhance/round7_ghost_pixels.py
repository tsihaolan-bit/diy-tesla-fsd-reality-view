"""Compare actual E framebuffer pixels after checking pose, time, canvas and source identity."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .d_export import digest
from .frames import read_json, write_json


def compare(before, after, out):
    out.mkdir(parents=True, exist_ok=False)
    rows = {}
    images = {}
    for role, folder in (("before", before), ("after", after)):
        rows[role] = {r["label"]: r for r in read_json(folder / "audit.json")["rows"]}
        required = {
            "single-0",
            "single-1",
            "single-2",
            "switch-0",
            "switch-1",
            "switch-2",
            "history-1",
            "resume-2",
        }
        if not required.issubset(rows[role]):
            raise ValueError(
                f"incomplete {role} browser trials: {sorted(required - rows[role].keys())}"
            )
        images[role] = {}
        for label, r in rows[role].items():
            p = folder / (label + ".png")
            if digest(p) != r["png_sha256"]:
                raise ValueError("framebuffer PNG hash mismatch")
            images[role][label] = np.asarray(Image.open(p).convert("RGB")).astype(
                np.int16
            )
    trials = {}
    for role, records in rows.items():
        for label, r in records.items():
            ref = records["single-" + str(r["input"])]
            np.testing.assert_allclose(
                r["camera_world"], ref["camera_world"], atol=1e-7, rtol=0
            )
            np.testing.assert_allclose(
                r["projection"], ref["projection"], atol=1e-8, rtol=0
            )
            if r["snapshot"] != ref["snapshot"]:
                raise ValueError("wrong geometry while switching")
            delta = np.max(
                np.abs(images[role][label] - images[role][ref["label"]]), axis=2
            )
            trials[role + "/" + label] = {
                "pixels_changed": int((delta > 0).sum()),
                "over_2": int((delta > 2).sum()),
                "max_channel_delta": int(delta.max()),
                "png_sha": r["png_sha256"],
            }
    paired = []
    for i in range(3):
        name = f"single-{i}"
        a, b = rows["before"][name], rows["after"][name]
        np.testing.assert_allclose(
            a["camera_world"], b["camera_world"], atol=1e-7, rtol=0
        )
        np.testing.assert_allclose(a["projection"], b["projection"], atol=1e-8, rtol=0)
        selected = b["selected"] if "selected" in b else b["current"]
        if (a["selected"]["cutoff_ns"], a["selected"]["frame_id"], a["ego_pose"]) != (
            selected["cutoff_ns"],
            selected["frame_id"],
            b["ego_pose"],
        ):
            raise ValueError("before/after clocks or original differ")
        left, right = (images[k][name] for k in ("before", "after"))
        delta = np.abs(left - right).max(axis=2)
        bg = np.asarray(Image.open(before / (name + "-off.png")).convert("RGB")).astype(
            np.int16
        )
        if a["spark_off_png_sha256"] != digest(before / (name + "-off.png")):
            raise ValueError("background hash mismatch")

        def converter(v):
            return Image.fromarray(v.astype(np.uint8))

        cover = (np.abs(left - bg).max(axis=2) > 8) | (
            np.abs(right - bg).max(axis=2) > 8
        )
        yy, xx = np.nonzero(cover)
        box = (
            max(0, int(xx.min()) - 8),
            max(0, int(yy.min()) - 8),
            min(a["width"], int(xx.max()) + 9),
            min(a["height"], int(yy.max()) + 9),
        )
        page = Image.new("RGB", (a["width"] * 2, a["height"] + 230), (251, 250, 247))
        draw = ImageDraw.Draw(page)
        font = ImageFont.truetype("DejaVuSans.ttf", 20)
        for j, (title, data) in enumerate(
            (
                ("Original static map", left),
                ("Rebuilt static map + current vehicle", right),
            )
        ):
            raw = converter(data)
            x = j * a["width"]
            page.paste(raw, (x, 38))
            draw.text((x + 14, 7), title, font=font, fill="#272727")
            crop = raw.crop(box)
            crop.thumbnail((a["width"] - 20, 147))
            scale = min((a["width"] - 20) / crop.width, 147 / crop.height)
            crop = crop.resize(
                (round(crop.width * scale), round(crop.height * scale)),
                Image.Resampling.NEAREST,
            )
            page.paste(crop, (x + 10, a["height"] + 74))
        draw.text(
            (12, a["height"] + 43),
            f"{a['selected']['frame_id']}    Fixed-camera detail, same crop on both sides",
            font=font,
            fill="#272727",
        )
        page.save(out / (name + ".png"))
        static_only = after / (name + "-static.png")
        vehicle_pixels = None
        if static_only.exists():
            clean = np.asarray(Image.open(static_only).convert("RGB")).astype(np.int16)
            vehicle_pixels = int((np.abs(right - clean).max(axis=2) > 2).sum())
        paired.append(
            {
                "frame": selected["frame_id"],
                "cutoff_ns": selected["cutoff_ns"],
                "changed_pixels": int((delta > 0).sum()),
                "vehicle_toggle_over_2": vehicle_pixels,
                "over_2": int((delta > 2).sum()),
                "crop_xyxy": box,
                "before_png": a["png_sha256"],
                "after_png": b["png_sha256"],
                "comparison_sha": digest(out / (name + ".png")),
            }
        )
    write_json(
        out / "pixels.json",
        {
            "pose": read_json(after / "audit.json")["pose"],
            "pairs": paired,
            "within_each_geometry": trials,
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("before", "after", "out"):
        p.add_argument(arg, type=Path)
    compare(**vars(p.parse_args()))
