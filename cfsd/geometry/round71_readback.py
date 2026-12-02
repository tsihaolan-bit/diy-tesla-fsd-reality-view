"""Compare pinned E framebuffer readbacks at C's locked world camera."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from .round7_rig import digest, put


def compare(before, after, fixed, out):
    out.mkdir(parents=True, exist_ok=False)
    records = []
    for root in (before, after):
        rows = {r["name"]: r for r in json.loads((root / "browser.json").read_text())}
        for label, r in rows.items():
            assert digest(root / (label + ".png")) == r["screenshot_sha256"]
            assert r["active_iframes"] == 1 and len(r["renderers"]) == 1
            assert sum(m["layer"] == "static" for m in r["mounted"]) == 1
            assert sum(m["layer"] == "dynamic" for m in r["mounted"]) == int(
                root == after
            )
        records.append(rows)
    checks = {}
    for label in records[0]:
        old, new = [r[label] for r in records]
        assert (old["source_clock"], old["frame"]) == (
            new["source_clock"],
            new["frame"],
        )
        assert (
            old["width"] == new["width"] == 960
            and old["height"] == new["height"] == 420
        )
        for k in ("projection", "camera_world", "ego_pose"):
            np.testing.assert_allclose(old[k], new[k], rtol=0, atol=1e-8)
        imgs = [
            np.asarray(Image.open(d / (label + ".png")).convert("RGB"), dtype=int)
            for d in (before, after)
        ]
        delta = np.abs(imgs[0] - imgs[1])
        checks[label] = dict(
            source=old["frame"],
            cutoff=old["source_clock"],
            changed_pixels=int(np.any(delta > 0, axis=2).sum()),
            rgb_mae=float(delta.mean()),
        )
    trials = {}
    for tag, root, rows in zip(["before", "after"], [before, after], records):
        for label in ["switch-last", "resumed-last", "history-middle"]:
            base = "switch-middle" if label == "history-middle" else "single-last"
            a, b = rows[label], rows[base]
            assert a["spz_sha256"] == b["spz_sha256"] and a["frame"] == b["frame"]
            for k in ("projection", "camera_world"):
                np.testing.assert_allclose(a[k], b[k], rtol=0, atol=1e-8)
            imgs = [
                np.asarray(Image.open(root / (k + ".png")).convert("RGB"), dtype=int)
                for k in (label, base)
            ]
            trials[f"{tag}/{label}"] = int(np.any(imgs[0] != imgs[1], axis=2).sum())
    put(out / "comparison.json", dict(paired=checks, same_map_different_loading=trials))
    # Crop and enlarge identically for legibility. The full original readbacks are also published.
    sheet = Image.new("RGB", (820, 490), "white")
    pen = ImageDraw.Draw(sheet)
    for j, (root, title) in enumerate(
        [
            (before, "Original static map"),
            (after, "Filtered static map + current vehicle"),
        ]
    ):
        y = 74 + 202 * j
        im = Image.open(root / "single-last.png").convert("RGB")
        sheet.paste(
            im.crop((310, 153, 720, 242)).resize((820, 178), Image.Resampling.NEAREST),
            (0, y + 22),
        )
        pen.text((9, y + 4), title, fill="black")
    r = records[1]["single-last"]
    view = np.linalg.inv(np.array(r["camera_world"]).reshape(4, 4).T)
    projection = np.array(r["projection"]).reshape(4, 4).T
    for folder in sorted((fixed / "build").glob("s[0-9]*")):
        source = json.loads((folder / "source.json").read_text())["current_frames"][0]
        with np.load(folder / "bundle/objects/current.npz") as d:
            x, y, z = np.median(d["xyz"], axis=0)
        screen = projection @ view @ [x, z, -y, 1]
        u = (screen[0] / screen[3] + 1) * 480
        column = round((u - 310) * 2)
        pen.text((column - 9, 34), str(int(source[-6:])), fill="#147c79")
        pen.line((column, 52, column, 67), fill="#147c79", width=2)
    pen.text(
        (9, 6),
        "KITTI 04 | source exposure of the van at each marked position | current = 50",
        fill="black",
    )
    sheet.save(out / "same-camera.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("before", "after", "fixed", "out"):
        p.add_argument(k, type=Path)
    compare(**vars(p.parse_args()))
